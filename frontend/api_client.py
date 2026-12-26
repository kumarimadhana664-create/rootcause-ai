"""Frontend data client communicating with FastAPI with Bearer auth.

Security policy:
- When FastAPI IS reachable and returns an HTTP error (401, 403, 404, 409, 422, 500, ...),
  this client NEVER silently falls back to local in-process execution. The HTTP error
  is recorded in ``self.last_error`` and returned/raised cleanly so RBAC and backend
  validation can never be bypassed.
- Local in-process fallback is permitted ONLY when the backend is genuinely unreachable
  (connection/transport error, i.e., ``self.api_connected is False``). Even in offline
  in-process mode, every restricted operation verifies the caller's session token and
  backend ``ROLE_PERMISSIONS`` before executing.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from backend.approval.approval_service import approval_service
from backend.config import settings_manager
from backend.database.repository import repository
from backend.monitoring.prometheus_client import prometheus_client
from backend.monitoring.simulator import SCENARIO_DESCRIPTIONS, SERVICE_DEPENDENCIES, simulator
from backend.reports.report_generator import (
    generate_approval_package_pdf,
    generate_incident_pdf,
    generate_incidents_csv,
)
from backend.schemas import DataSourceType, SettingsUpdateRequest
from backend.security.audit import audit_logger
from backend.security.auth import ROLE_PERMISSIONS, UserRole, auth_service
from backend.security.middleware import performance_monitor
from backend.workflows.incident_workflow import run_incident_workflow


DEFAULT_API_URL = os.getenv("ROOTCAUSE_API_URL", "http://127.0.0.1:8000")


class BackendAPIError(RuntimeError):
    """Raised when the FastAPI backend returns an explicit HTTP error response."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"HTTP {status_code}: {detail}")


def _extract_error_detail(resp: httpx.Response, fallback: str = "Request failed.") -> str:
    try:
        payload = resp.json()
        if isinstance(payload, dict) and payload.get("detail"):
            return str(payload["detail"])
    except Exception:
        pass
    return f"{fallback} (HTTP {resp.status_code})"


class BackendClient:
    """Talks to FastAPI over HTTP with session Bearer token.

    Never bypasses HTTP errors (401/403/404/500) with local execution.
    Offline in-process fallback only runs on genuine transport unavailability
    and still enforces session authentication and RBAC locally.
    """

    def __init__(self, base_url: str = DEFAULT_API_URL) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_connected: bool = False
        self.access_token: str | None = None
        self.refresh_token: str | None = None
        self.last_error: str | None = None
        self.last_status_code: int | None = None

    def set_tokens(self, access_token: str | None, refresh_token: str | None = None) -> None:
        self.access_token = access_token
        self.refresh_token = refresh_token

    def clear_error(self) -> None:
        self.last_error = None
        self.last_status_code = None

    def _headers(self) -> dict[str, str]:
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}

    def _record_http_error(self, resp: httpx.Response, fallback: str = "Request failed.") -> str:
        detail = _extract_error_detail(resp, fallback=fallback)
        self.last_status_code = resp.status_code
        self.last_error = detail
        return detail

    def _require_local_permission(self, permission: str) -> tuple[bool, Any]:
        """Enforce RBAC for offline in-process fallback operations."""
        user = auth_service.verify_access_token(self.access_token or "")
        if user is None:
            self.last_status_code = 401
            self.last_error = "Authentication required. Please sign in again."
            return False, self.last_error
        if permission not in ROLE_PERMISSIONS[user.role]:
            audit_logger.log(
                event_type="rbac.denied",
                action="local_fallback_permission_check",
                status="denied",
                actor_id=user.user_id,
                actor_email=user.email,
                actor_role=user.role.value,
                resource=f"local:{permission}",
                details={"required_permission": permission},
            )
            self.last_status_code = 403
            self.last_error = f"Permission denied: '{permission}' requires a higher role."
            return False, self.last_error
        return True, user

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
        timeout: float = 6.0,
    ) -> tuple[bool, httpx.Response | None, bool]:
        """Execute HTTP request against FastAPI.

        Returns ``(ok, response, backend_reachable)``.
        - ``backend_reachable=True, ok=True``  -> 2xx/3xx response from FastAPI.
        - ``backend_reachable=True, ok=False`` -> 4xx/5xx response from FastAPI (DO NOT fall back locally!).
        - ``backend_reachable=False``          -> network/transport error (FastAPI genuinely offline).
        """
        self.clear_error()
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.request(
                    method,
                    f"{self.base_url}{path}",
                    params=params,
                    json=json_body,
                    headers=self._headers(),
                )
                self.api_connected = True
                if resp.status_code >= 400:
                    self._record_http_error(resp, f"{method} {path} failed")
                    return False, resp, True
                return True, resp, True
        except httpx.HTTPError:
            self.api_connected = False
            return False, None, False

    def _get_json(self, path: str, params: dict | None = None, timeout: float = 5.0) -> tuple[Any | None, bool]:
        """Return ``(data, backend_reachable)``. Never falls back on HTTP errors."""
        ok, resp, reachable = self._request("GET", path, params=params, timeout=timeout)
        if ok and resp is not None:
            return resp.json(), True
        return None, reachable

    def _post_json(
        self, path: str, json_body: dict | None = None, timeout: float = 20.0
    ) -> tuple[Any | None, bool]:
        """Return ``(data, backend_reachable)``. Never falls back on HTTP errors."""
        ok, resp, reachable = self._request("POST", path, json_body=json_body, timeout=timeout)
        if ok and resp is not None:
            return resp.json(), True
        return None, reachable

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def get_auth_status(self) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/auth/status", timeout=2.5)
        if data is not None:
            return data
        if reachable:
            return {
                "has_users": True,
                "hash_algorithm": "argon2id",
                "email_verification_configured": False,
                "password_reset_email_configured": False,
                "error": self.last_error,
            }
        return {
            "has_users": auth_service.count_users() > 0,
            "hash_algorithm": "argon2id",
            "email_verification_configured": False,
            "password_reset_email_configured": False,
        }

    def register(self, email: str, password: str, full_name: str) -> tuple[bool, str]:
        ok, resp, reachable = self._request(
            "POST",
            "/api/v1/auth/register",
            json_body={"email": email, "password": password, "full_name": full_name},
        )
        if reachable and resp is not None:
            if ok:
                return True, "Account created. You can now sign in."
            return False, _extract_error_detail(resp, "Registration failed.")
        try:
            auth_service.register_user(email=email, password=password, full_name=full_name)
            return True, "Account created (local in-process engine). You can now sign in."
        except Exception as exc:
            return False, str(exc)

    def login(self, email: str, password: str) -> tuple[bool, dict[str, Any] | str]:
        ok, resp, reachable = self._request(
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": password},
        )
        if reachable and resp is not None:
            if ok:
                data = resp.json()
                tokens = data.get("tokens", {})
                self.set_tokens(tokens.get("access_token"), tokens.get("refresh_token"))
                return True, data
            return False, _extract_error_detail(resp, "Invalid credentials.")
        try:
            user, tokens = auth_service.authenticate(email=email, password=password)
            self.set_tokens(tokens.get("access_token"), tokens.get("refresh_token"))
            return True, {"user": user.public_dict(), "tokens": tokens}
        except Exception as exc:
            detail = getattr(exc, "detail", str(exc))
            return False, str(detail)

    def logout(self) -> None:
        if self.access_token:
            _ok, _resp, reachable = self._request("POST", "/api/v1/auth/logout")
            if not reachable:
                user = auth_service.verify_access_token(self.access_token)
                if user and user.session_id:
                    auth_service.revoke_session(user.session_id)
        self.set_tokens(None, None)

    def change_password(self, user_id: str, current_password: str, new_password: str) -> tuple[bool, str]:
        ok, resp, reachable = self._request(
            "POST",
            "/api/v1/auth/change-password",
            json_body={"current_password": current_password, "new_password": new_password},
        )
        if reachable and resp is not None:
            if ok:
                return True, resp.json().get("message", "Password updated.")
            return False, _extract_error_detail(resp, "Could not update password.")
        actor = auth_service.verify_access_token(self.access_token or "")
        if actor is None or actor.user_id != user_id:
            return False, "Authentication required. Please sign in again."
        try:
            auth_service.change_password(user_id, current_password, new_password)
            return True, "Password updated. Please sign in again."
        except Exception as exc:
            return False, str(getattr(exc, "detail", exc))

    # ------------------------------------------------------------------
    # Telemetry, Overview & Workflows
    # ------------------------------------------------------------------

    def get_health(self) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/health", timeout=2.0)
        if data is not None:
            return data
        if reachable:
            return {
                "status": "error",
                "error": self.last_error,
                "read_only": {"read_only_enforced": True},
            }
        cfg = settings_manager.get()
        return {
            "status": "local-inprocess",
            "app_name": cfg.app_name,
            "environment": cfg.environment,
            "monitoring_mode": cfg.monitoring_mode,
            "read_only": {"read_only_enforced": True},
        }

    def get_overview(self) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/overview")
        if data is not None:
            return data
        if reachable:
            return {
                "overall_health": "UNKNOWN",
                "total_incidents": 0,
                "active_incidents": 0,
                "resolved_incidents": 0,
                "critical_incidents": 0,
                "pending_approvals": 0,
                "approved_recommendations": 0,
                "total_anomalies_detected": 0,
                "monitored_services": [],
                "service_health": [],
                "latest_incident": None,
                "recent_incidents": [],
                "latest_metrics": {},
                "metric_history": [],
                "data_source": "UNKNOWN",
                "read_only": True,
                "error": self.last_error or "Unable to load overview from backend.",
            }
        allowed, _ = self._require_local_permission("dashboard:read")
        if not allowed:
            return {
                "overall_health": "UNKNOWN",
                "total_incidents": 0,
                "active_incidents": 0,
                "resolved_incidents": 0,
                "critical_incidents": 0,
                "pending_approvals": 0,
                "approved_recommendations": 0,
                "total_anomalies_detected": 0,
                "monitored_services": [],
                "service_health": [],
                "latest_incident": None,
                "recent_incidents": [],
                "latest_metrics": {},
                "metric_history": [],
                "data_source": "UNKNOWN",
                "read_only": True,
                "error": self.last_error,
            }
        cfg = settings_manager.get()
        incidents = repository.list_incidents(limit=100)
        if cfg.monitoring_mode == "prometheus":
            history = repository.list_metric_snapshots(limit=60, data_source=DataSourceType.REAL)
            latest = history[-1] if history else None
            service_health = []
            monitored_services = [latest.service] if latest else ["prometheus-monitored"]
            data_source = "REAL"
        else:
            history = simulator.get_history(limit=60)
            latest = history[-1] if history else simulator.tick()
            service_health = simulator.get_service_health(latest)
            monitored_services = list(SERVICE_DEPENDENCIES.keys())
            data_source = "SIMULATED"
        active_count = sum(1 for i in incidents if i.lifecycle_status != "resolved")
        resolved_count = sum(1 for i in incidents if i.lifecycle_status == "resolved")
        critical_count = sum(1 for i in incidents if i.severity.value == "CRITICAL")
        high_count = sum(1 for i in incidents if i.severity.value == "HIGH")
        packages = repository.list_approval_packages(limit=200)
        pending_approvals = sum(1 for p in packages if p.approval_status.value == "Pending Approval")
        approved_recommendations = sum(1 for p in packages if p.approval_status.value == "Approved – Not Executed")
        overall = (
            "CRITICAL"
            if (critical_count > 0 and active_count > 0) or any(s.status == "critical" for s in service_health)
            else "DEGRADED"
            if (high_count > 0 and active_count > 0) or any(s.status == "degraded" for s in service_health)
            else "HEALTHY"
        )
        return {
            "overall_health": overall,
            "total_incidents": len(incidents),
            "active_incidents": active_count,
            "resolved_incidents": resolved_count,
            "critical_incidents": critical_count,
            "pending_approvals": pending_approvals,
            "approved_recommendations": approved_recommendations,
            "total_anomalies_detected": sum(len(i.anomalies) for i in incidents),
            "monitored_services": monitored_services,
            "service_health": [s.model_dump() for s in service_health],
            "latest_incident": incidents[0].model_dump() if incidents else None,
            "recent_incidents": [i.model_dump() for i in incidents[:8]],
            "latest_metrics": latest.model_dump() if latest else None,
            "metric_history": [m.model_dump() for m in history],
            "data_source": data_source,
            "read_only": True,
        }

    def get_live_metrics(self, advance: bool = False) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/metrics/live", params={"advance": str(advance).lower()})
        if data is not None:
            return data
        if reachable:
            return {
                "data_source": "UNAVAILABLE",
                "prometheus_status": f"Backend error: {self.last_error}",
                "latest": {},
                "history": [],
                "logs": [],
                "events": [],
                "service_health": [],
                "error": self.last_error,
            }
        allowed, _ = self._require_local_permission("metrics:read")
        if not allowed:
            return {
                "data_source": "UNAVAILABLE",
                "prometheus_status": self.last_error,
                "latest": {},
                "history": [],
                "logs": [],
                "events": [],
                "service_health": [],
                "error": self.last_error,
            }
        cfg = settings_manager.get()
        prom_status = "disabled (SIMULATED mode)"
        if cfg.monitoring_mode == "prometheus":
            sample, prom_msg = prometheus_client.collect_metrics()
            if sample is not None:
                repository.save_metric_snapshot(sample)
                hist = repository.list_metric_snapshots(limit=80, data_source=DataSourceType.REAL)
                return {
                    "data_source": sample.data_source.value,
                    "prometheus_status": prom_msg,
                    "latest": sample.model_dump(),
                    "history": [m.model_dump() for m in hist],
                    "logs": [],
                    "events": [],
                    "service_health": [],
                    "unavailable_metrics": sample.unavailable_metrics,
                }
            prom_status = f"UNAVAILABLE — {prom_msg} (showing SIMULATED fallback clearly labeled below)"
        hist = simulator.get_history(1)
        latest = simulator.tick() if (advance or not hist) else hist[-1]
        return {
            "data_source": latest.data_source.value,
            "prometheus_status": prom_status,
            "scenario": latest.scenario,
            "latest": latest.model_dump(),
            "history": [m.model_dump() for m in simulator.get_history(limit=90)],
            "logs": [l.model_dump() for l in simulator.get_logs(limit=25)],
            "events": [e.model_dump() for e in simulator.get_events(limit=20)],
            "service_health": [s.model_dump() for s in simulator.get_service_health(latest)],
            "unavailable_metrics": latest.unavailable_metrics,
        }

    def list_scenarios(self) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/scenarios")
        if data is not None:
            return data
        if reachable:
            return {"current": "normal", "scenarios": [], "error": self.last_error}
        allowed, _ = self._require_local_permission("dashboard:read")
        if not allowed:
            return {"current": "normal", "scenarios": [], "error": self.last_error}
        return {
            "current": simulator.get_scenario().value,
            "scenarios": [{"id": k, "description": v} for k, v in SCENARIO_DESCRIPTIONS.items()],
        }

    def set_scenario(self, scenario: str) -> dict[str, Any]:
        data, reachable = self._post_json("/api/v1/simulator/scenario", {"scenario": scenario})
        if data is not None:
            return data
        if reachable:
            # NEVER fall back locally when FastAPI responded with 401/403/404/422/500
            return {
                "error": self.last_error or "Failed to update scenario.",
                "status_code": self.last_status_code,
            }
        allowed, actor = self._require_local_permission("workflows:run")
        if not allowed:
            return {"error": self.last_error, "status_code": self.last_status_code}
        selected = simulator.set_scenario(scenario)
        audit_logger.log(
            event_type="simulator.scenario",
            action="set_scenario_local_offline",
            actor_id=actor.user_id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            resource=f"scenario:{selected.value}",
        )
        return {
            "scenario": selected.value,
            "description": SCENARIO_DESCRIPTIONS[selected.value],
            "data_source": "SIMULATED",
        }

    def run_workflow(self, scenario: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"persist": True}
        if scenario:
            payload["scenario"] = scenario
        data, reachable = self._post_json("/api/v1/workflows/run", payload, timeout=25.0)
        if data is not None:
            return data
        if reachable:
            # NEVER fall back locally when FastAPI responded with 401/403/404/422/500
            return {
                "status": "error",
                "incident": None,
                "approval_package": None,
                "agent_executions": [],
                "message": self.last_error or "Workflow execution rejected by backend.",
                "error": self.last_error or "Workflow execution rejected by backend.",
                "status_code": self.last_status_code,
            }
        allowed, actor = self._require_local_permission("workflows:run")
        if not allowed:
            return {
                "status": "error",
                "incident": None,
                "approval_package": None,
                "agent_executions": [],
                "message": self.last_error or "Permission denied.",
                "error": self.last_error or "Permission denied.",
                "status_code": self.last_status_code,
            }
        result = run_incident_workflow(scenario_override=scenario, persist=True)
        audit_logger.log(
            event_type="workflow.run",
            action="execute_5_agent_pipeline_local_offline",
            actor_id=actor.user_id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            resource=result.incident.incident_id if result.incident else "no_anomaly",
            details={"scenario": scenario, "status": result.status, "duration_ms": result.workflow_duration_ms},
        )
        return result.model_dump()

    def list_incidents(self) -> list[dict[str, Any]]:
        data, reachable = self._get_json("/api/v1/incidents")
        if data is not None:
            return data
        if reachable:
            return []
        allowed, _ = self._require_local_permission("incidents:read")
        if not allowed:
            return []
        return [inc.model_dump() for inc in repository.list_incidents(limit=100)]

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        data, reachable = self._get_json(f"/api/v1/incidents/{incident_id}")
        if data is not None:
            return data
        if reachable:
            return None
        allowed, _ = self._require_local_permission("incidents:read")
        if not allowed:
            return None
        inc = repository.get_incident(incident_id)
        return inc.model_dump() if inc else None

    def update_incident_lifecycle(
        self,
        incident_id: str,
        lifecycle_status: str,
        resolution_notes: str = "",
        owner_id: str | None = None,
    ) -> dict[str, Any] | None:
        ok, resp, reachable = self._request(
            "PATCH",
            f"/api/v1/incidents/{incident_id}/lifecycle",
            json_body={"lifecycle_status": lifecycle_status, "resolution_notes": resolution_notes},
        )
        if reachable and resp is not None:
            return resp.json() if ok else None
        allowed, actor = self._require_local_permission("incidents:write")
        if not allowed:
            return None
        updated = repository.update_incident_lifecycle(
            incident_id=incident_id,
            lifecycle_status=lifecycle_status,
            resolution_notes=resolution_notes,
            owner_id=owner_id or actor.user_id,
        )
        return updated.model_dump() if updated else None

    def get_incident_pdf_bytes(self, incident_id: str) -> bytes | None:
        ok, resp, reachable = self._request("GET", f"/api/v1/incidents/{incident_id}/report.pdf", timeout=10.0)
        if ok and resp is not None:
            return resp.content
        if reachable:
            return None
        allowed, _ = self._require_local_permission("reports:export")
        if not allowed:
            return None
        inc = repository.get_incident(incident_id)
        return generate_incident_pdf(inc) if inc else None

    def get_incidents_csv_text(self) -> str:
        ok, resp, reachable = self._request("GET", "/api/v1/incidents/export.csv", timeout=10.0)
        if ok and resp is not None:
            return resp.text
        if reachable:
            return ""
        allowed, _ = self._require_local_permission("reports:export")
        if not allowed:
            return ""
        return generate_incidents_csv(repository.list_incidents(limit=500))

    def list_agent_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        data, reachable = self._get_json("/api/v1/agents/runs", params={"limit": limit})
        if data is not None:
            return data
        if reachable:
            return []
        allowed, _ = self._require_local_permission("incidents:read")
        if not allowed:
            return []
        return repository.list_agent_runs(limit=limit)

    def get_performance(self) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/performance")
        if data is not None:
            return data
        if reachable:
            return {"error": self.last_error}
        allowed, _ = self._require_local_permission("metrics:read")
        if not allowed:
            return {"error": self.last_error}
        return performance_monitor.snapshot()

    def get_settings(self) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/settings")
        if data is not None:
            return data
        if reachable:
            return {"error": self.last_error}
        allowed, _ = self._require_local_permission("settings:read")
        if not allowed:
            return {"error": self.last_error}
        return settings_manager.get().masked_dict()

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        ok, resp, reachable = self._request("PUT", "/api/v1/settings", json_body=patch)
        if reachable and resp is not None:
            if ok:
                return resp.json()
            # NEVER fall back locally when FastAPI responded with 401/403/400/422/500
            return {
                "error": self.last_error or "Settings update rejected by backend.",
                "status_code": self.last_status_code,
            }
        allowed, actor = self._require_local_permission("settings:write")
        if not allowed:
            return {"error": self.last_error, "status_code": self.last_status_code}
        validated = SettingsUpdateRequest(**patch)
        clean_patch = validated.model_dump(exclude_none=True)
        updated = settings_manager.update(clean_patch).masked_dict()
        audit_logger.log(
            event_type="settings.updated",
            action="update_settings_local_offline",
            actor_id=actor.user_id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            resource="settings",
            details={k: v for k, v in clean_patch.items() if k != "llm_api_key"},
        )
        return updated

    def test_prometheus(self, url: str) -> dict[str, Any]:
        data, reachable = self._get_json("/api/v1/prometheus/test", params={"url": url})
        if data is not None:
            return data
        if reachable:
            return {
                "reachable": False,
                "message": self.last_error or "Prometheus test rejected by backend.",
                "method_used": "GET",
                "read_only_verified": True,
                "error": self.last_error,
            }
        allowed, _ = self._require_local_permission("integrations:manage")
        if not allowed:
            return {
                "reachable": False,
                "message": self.last_error or "Permission denied.",
                "method_used": "GET",
                "read_only_verified": True,
                "error": self.last_error,
            }
        ok, msg = prometheus_client.check_health(base_url=url)
        return {"reachable": ok, "message": msg, "method_used": "GET", "read_only_verified": True}

    # ------------------------------------------------------------------
    # Admin & Audit (Admin RBAC)
    # ------------------------------------------------------------------

    def list_users(self) -> list[dict[str, Any]]:
        data, reachable = self._get_json("/api/v1/admin/users")
        if data is not None:
            return data
        if reachable:
            return []
        allowed, _ = self._require_local_permission("users:manage")
        if not allowed:
            return []
        return auth_service.list_users()

    def update_user(
        self,
        target_user_id: str,
        actor_dict: dict[str, Any],
        role: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[bool, str]:
        ok, resp, reachable = self._request(
            "PUT",
            f"/api/v1/admin/users/{target_user_id}",
            json_body={"role": role, "is_active": is_active},
        )
        if reachable and resp is not None:
            if ok:
                return True, "User updated."
            return False, _extract_error_detail(resp, "Update failed.")
        allowed, actor = self._require_local_permission("users:manage")
        if not allowed:
            return False, str(self.last_error or "Permission denied.")
        try:
            auth_service.update_user_role_or_status(
                target_user_id=target_user_id,
                actor=actor,
                new_role=UserRole(role) if role else None,
                is_active=is_active,
            )
            return True, "User updated."
        except Exception as exc:
            return False, str(getattr(exc, "detail", exc))

    def list_audit_logs(self, limit: int = 100, event_type: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit}
        if event_type:
            params["event_type"] = event_type
        data, reachable = self._get_json("/api/v1/audit/logs", params=params)
        if data is not None:
            return data
        if reachable:
            return []
        allowed, _ = self._require_local_permission("audit:read")
        if not allowed:
            return []
        return audit_logger.list_logs(limit=limit, event_type=event_type)

    # ------------------------------------------------------------------
    # Level 02: Approval Packages & Human Approval Gate
    # ------------------------------------------------------------------

    def list_approvals(self, approval_status: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": 100}
        if approval_status:
            params["approval_status"] = approval_status
        data, reachable = self._get_json("/api/v1/approvals", params=params)
        if data is not None:
            return data
        if reachable:
            return []
        allowed, _ = self._require_local_permission("approvals:read")
        if not allowed:
            return []
        return [p.model_dump() for p in repository.list_approval_packages(limit=100, approval_status=approval_status)]

    def get_approval_package(self, incident_id: str) -> dict[str, Any] | None:
        data, reachable = self._get_json(f"/api/v1/approvals/{incident_id}")
        if data is not None:
            return data
        if reachable:
            return None
        allowed, _ = self._require_local_permission("approvals:read")
        if not allowed:
            return None
        pkg = repository.get_approval_package(incident_id)
        return pkg.model_dump() if pkg else None

    def generate_approval_package(self, incident_id: str) -> dict[str, Any] | None:
        data, reachable = self._post_json(f"/api/v1/approvals/{incident_id}/generate", {})
        if data is not None:
            return data
        if reachable:
            # NEVER fall back locally when FastAPI responded with 401/403/404/422/500
            return None
        allowed, actor = self._require_local_permission("workflows:run")
        if not allowed:
            return None
        report = repository.get_incident(incident_id)
        if report is None:
            self.last_status_code = 404
            self.last_error = f"Incident '{incident_id}' not found."
            return None
        return approval_service.build_package(report, persist=True, actor_email=actor.email).model_dump()

    def submit_approval_decision(
        self, incident_id: str, decision: str, comments: str = ""
    ) -> tuple[bool, Any]:
        ok, resp, reachable = self._request(
            "POST",
            f"/api/v1/approvals/{incident_id}/decision",
            json_body={"decision": decision, "comments": comments},
        )
        if reachable and resp is not None:
            if ok:
                return True, resp.json()
            return False, _extract_error_detail(resp, "Approval decision failed.")
        allowed, actor = self._require_local_permission("approvals:decide")
        if not allowed:
            return False, str(self.last_error or "Permission denied.")
        try:
            pkg = approval_service.record_decision(
                incident_id=incident_id,
                decision=decision,
                approver=actor,
                comments=comments,
            )
            return True, pkg.model_dump()
        except Exception as exc:
            return False, str(getattr(exc, "detail", exc))

    def get_approval_package_pdf_bytes(self, incident_id: str) -> bytes | None:
        ok, resp, reachable = self._request("GET", f"/api/v1/approvals/{incident_id}/package.pdf", timeout=10.0)
        if ok and resp is not None:
            return resp.content
        if reachable:
            return None
        allowed, _ = self._require_local_permission("reports:export")
        if not allowed:
            return None
        pkg = repository.get_approval_package(incident_id)
        return generate_approval_package_pdf(pkg) if pkg else None


api_client = BackendClient()
