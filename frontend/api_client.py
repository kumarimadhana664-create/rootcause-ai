"""Frontend data client communicating with FastAPI with Bearer auth (and local fallback if API offline)."""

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
from backend.security.auth import UserRole, auth_service
from backend.security.middleware import performance_monitor
from backend.workflows.incident_workflow import run_incident_workflow


DEFAULT_API_URL = os.getenv("ROOTCAUSE_API_URL", "http://127.0.0.1:8000")


class BackendClient:
    """Talks to FastAPI over HTTP with session Bearer token; falls back cleanly if API is offline."""

    def __init__(self, base_url: str = DEFAULT_API_URL) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_connected: bool = False
        self.access_token: str | None = None
        self.refresh_token: str | None = None

    def set_tokens(self, access_token: str | None, refresh_token: str | None = None) -> None:
        self.access_token = access_token
        self.refresh_token = refresh_token

    def _headers(self) -> dict[str, str]:
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
        timeout: float = 6.0,
    ) -> tuple[bool, Any]:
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
                    return False, resp
                return True, resp
        except httpx.HTTPError:
            self.api_connected = False
            return False, None

    def _get_json(self, path: str, params: dict | None = None, timeout: float = 5.0) -> Any | None:
        ok, resp = self._request("GET", path, params=params, timeout=timeout)
        return resp.json() if (ok and resp is not None) else None

    def _post_json(self, path: str, json_body: dict | None = None, timeout: float = 20.0) -> Any | None:
        ok, resp = self._request("POST", path, json_body=json_body, timeout=timeout)
        return resp.json() if (ok and resp is not None) else None

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def get_auth_status(self) -> dict[str, Any]:
        data = self._get_json("/api/v1/auth/status", timeout=2.5)
        if data is not None:
            return data
        return {
            "has_users": auth_service.count_users() > 0,
            "hash_algorithm": "argon2id",
            "email_verification_configured": False,
            "password_reset_email_configured": False,
        }

    def register(self, email: str, password: str, full_name: str) -> tuple[bool, str]:
        ok, resp = self._request(
            "POST",
            "/api/v1/auth/register",
            json_body={"email": email, "password": password, "full_name": full_name},
        )
        if self.api_connected and resp is not None:
            if ok:
                return True, "Account created. You can now sign in."
            try:
                return False, resp.json().get("detail", "Registration failed.")
            except Exception:
                return False, "Registration failed."
        try:
            auth_service.register_user(email=email, password=password, full_name=full_name)
            return True, "Account created (local in-process engine). You can now sign in."
        except Exception as exc:
            return False, str(exc)

    def login(self, email: str, password: str) -> tuple[bool, dict[str, Any] | str]:
        ok, resp = self._request(
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": password},
        )
        if self.api_connected and resp is not None:
            if ok:
                data = resp.json()
                tokens = data.get("tokens", {})
                self.set_tokens(tokens.get("access_token"), tokens.get("refresh_token"))
                return True, data
            try:
                return False, resp.json().get("detail", "Invalid credentials.")
            except Exception:
                return False, "Invalid credentials."
        try:
            user, tokens = auth_service.authenticate(email=email, password=password)
            self.set_tokens(tokens.get("access_token"), tokens.get("refresh_token"))
            return True, {"user": user.public_dict(), "tokens": tokens}
        except Exception as exc:
            detail = getattr(exc, "detail", str(exc))
            return False, str(detail)

    def logout(self) -> None:
        if self.access_token:
            self._request("POST", "/api/v1/auth/logout")
            if not self.api_connected:
                user = auth_service.verify_access_token(self.access_token)
                if user and user.session_id:
                    auth_service.revoke_session(user.session_id)
        self.set_tokens(None, None)

    def change_password(self, user_id: str, current_password: str, new_password: str) -> tuple[bool, str]:
        ok, resp = self._request(
            "POST",
            "/api/v1/auth/change-password",
            json_body={"current_password": current_password, "new_password": new_password},
        )
        if self.api_connected and resp is not None:
            if ok:
                return True, resp.json().get("message", "Password updated.")
            try:
                return False, resp.json().get("detail", "Could not update password.")
            except Exception:
                return False, "Could not update password."
        try:
            auth_service.change_password(user_id, current_password, new_password)
            return True, "Password updated. Please sign in again."
        except Exception as exc:
            return False, str(getattr(exc, "detail", exc))

    # ------------------------------------------------------------------
    # Telemetry, Overview & Workflows
    # ------------------------------------------------------------------

    def get_health(self) -> dict[str, Any]:
        data = self._get_json("/api/v1/health", timeout=2.0)
        if data is not None:
            return data
        cfg = settings_manager.get()
        return {
            "status": "local-inprocess",
            "app_name": cfg.app_name,
            "environment": cfg.environment,
            "monitoring_mode": cfg.monitoring_mode,
            "read_only": {"read_only_enforced": True},
        }

    def get_overview(self) -> dict[str, Any]:
        data = self._get_json("/api/v1/overview")
        if data is not None:
            return data
        incidents = repository.list_incidents(limit=100)
        history = simulator.get_history(limit=60)
        latest = history[-1] if history else simulator.tick()
        service_health = simulator.get_service_health(latest)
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
            "monitored_services": list(SERVICE_DEPENDENCIES.keys()),
            "service_health": [s.model_dump() for s in service_health],
            "latest_incident": incidents[0].model_dump() if incidents else None,
            "recent_incidents": [i.model_dump() for i in incidents[:8]],
            "latest_metrics": latest.model_dump(),
            "metric_history": [m.model_dump() for m in history],
            "data_source": "SIMULATED",
            "read_only": True,
        }

    def get_live_metrics(self, advance: bool = False) -> dict[str, Any]:
        data = self._get_json("/api/v1/metrics/live", params={"advance": str(advance).lower()})
        if data is not None:
            return data
        cfg = settings_manager.get()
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
                }
        hist = simulator.get_history(1)
        latest = simulator.tick() if (advance or not hist) else hist[-1]
        return {
            "data_source": latest.data_source.value,
            "prometheus_status": "disabled (SIMULATED mode)",
            "scenario": latest.scenario,
            "latest": latest.model_dump(),
            "history": [m.model_dump() for m in simulator.get_history(limit=90)],
            "logs": [l.model_dump() for l in simulator.get_logs(limit=25)],
            "events": [e.model_dump() for e in simulator.get_events(limit=20)],
            "service_health": [s.model_dump() for s in simulator.get_service_health(latest)],
        }

    def list_scenarios(self) -> dict[str, Any]:
        data = self._get_json("/api/v1/scenarios")
        if data is not None:
            return data
        return {
            "current": simulator.get_scenario().value,
            "scenarios": [{"id": k, "description": v} for k, v in SCENARIO_DESCRIPTIONS.items()],
        }

    def set_scenario(self, scenario: str) -> dict[str, Any]:
        data = self._post_json("/api/v1/simulator/scenario", {"scenario": scenario})
        if data is not None:
            return data
        selected = simulator.set_scenario(scenario)
        return {"scenario": selected.value, "description": SCENARIO_DESCRIPTIONS[selected.value]}

    def run_workflow(self, scenario: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"persist": True}
        if scenario:
            payload["scenario"] = scenario
        data = self._post_json("/api/v1/workflows/run", payload, timeout=25.0)
        if data is not None:
            return data
        return run_incident_workflow(scenario_override=scenario, persist=True).model_dump()

    def list_incidents(self) -> list[dict[str, Any]]:
        data = self._get_json("/api/v1/incidents")
        if data is not None:
            return data
        return [inc.model_dump() for inc in repository.list_incidents(limit=100)]

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        data = self._get_json(f"/api/v1/incidents/{incident_id}")
        if data is not None:
            return data
        inc = repository.get_incident(incident_id)
        return inc.model_dump() if inc else None

    def update_incident_lifecycle(
        self,
        incident_id: str,
        lifecycle_status: str,
        resolution_notes: str = "",
        owner_id: str | None = None,
    ) -> dict[str, Any] | None:
        ok, resp = self._request(
            "PATCH",
            f"/api/v1/incidents/{incident_id}/lifecycle",
            json_body={"lifecycle_status": lifecycle_status, "resolution_notes": resolution_notes},
        )
        if self.api_connected and resp is not None:
            return resp.json() if ok else None
        updated = repository.update_incident_lifecycle(
            incident_id=incident_id,
            lifecycle_status=lifecycle_status,
            resolution_notes=resolution_notes,
            owner_id=owner_id,
        )
        return updated.model_dump() if updated else None

    def get_incident_pdf_bytes(self, incident_id: str) -> bytes | None:
        ok, resp = self._request("GET", f"/api/v1/incidents/{incident_id}/report.pdf", timeout=10.0)
        if ok and resp is not None:
            return resp.content
        inc = repository.get_incident(incident_id)
        return generate_incident_pdf(inc) if inc else None

    def get_incidents_csv_text(self) -> str:
        ok, resp = self._request("GET", "/api/v1/incidents/export.csv", timeout=10.0)
        if ok and resp is not None:
            return resp.text
        return generate_incidents_csv(repository.list_incidents(limit=500))

    def list_agent_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        data = self._get_json("/api/v1/agents/runs", params={"limit": limit})
        if data is not None:
            return data
        return repository.list_agent_runs(limit=limit)

    def get_performance(self) -> dict[str, Any]:
        data = self._get_json("/api/v1/performance")
        if data is not None:
            return data
        return performance_monitor.snapshot()

    def get_settings(self) -> dict[str, Any]:
        data = self._get_json("/api/v1/settings")
        if data is not None:
            return data
        return settings_manager.get().masked_dict()

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        ok, resp = self._request("PUT", "/api/v1/settings", json_body=patch)
        if ok and resp is not None:
            return resp.json()
        validated = SettingsUpdateRequest(**patch)
        return settings_manager.update(validated.model_dump(exclude_none=True)).masked_dict()

    def test_prometheus(self, url: str) -> dict[str, Any]:
        data = self._get_json("/api/v1/prometheus/test", params={"url": url})
        if data is not None:
            return data
        ok, msg = prometheus_client.check_health(base_url=url)
        return {"reachable": ok, "message": msg, "method_used": "GET", "read_only_verified": True}

    # ------------------------------------------------------------------
    # Admin & Audit (Admin RBAC)
    # ------------------------------------------------------------------

    def list_users(self) -> list[dict[str, Any]]:
        data = self._get_json("/api/v1/admin/users")
        if data is not None:
            return data
        return auth_service.list_users()

    def update_user(
        self,
        target_user_id: str,
        actor_dict: dict[str, Any],
        role: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[bool, str]:
        ok, resp = self._request(
            "PUT",
            f"/api/v1/admin/users/{target_user_id}",
            json_body={"role": role, "is_active": is_active},
        )
        if self.api_connected and resp is not None:
            if ok:
                return True, "User updated."
            try:
                return False, resp.json().get("detail", "Update failed.")
            except Exception:
                return False, "Update failed."
        try:
            actor = auth_service.verify_access_token(self.access_token or "")
            if actor is None:
                return False, "Session expired."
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
        data = self._get_json("/api/v1/audit/logs", params=params)
        if data is not None:
            return data
        return audit_logger.list_logs(limit=limit, event_type=event_type)

    # ------------------------------------------------------------------
    # Level 02: Approval Packages & Human Approval Gate
    # ------------------------------------------------------------------

    def list_approvals(self, approval_status: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": 100}
        if approval_status:
            params["approval_status"] = approval_status
        data = self._get_json("/api/v1/approvals", params=params)
        if data is not None:
            return data
        return [p.model_dump() for p in repository.list_approval_packages(limit=100, approval_status=approval_status)]

    def get_approval_package(self, incident_id: str) -> dict[str, Any] | None:
        data = self._get_json(f"/api/v1/approvals/{incident_id}")
        if data is not None:
            return data
        pkg = repository.get_approval_package(incident_id)
        return pkg.model_dump() if pkg else None

    def generate_approval_package(self, incident_id: str) -> dict[str, Any] | None:
        data = self._post_json(f"/api/v1/approvals/{incident_id}/generate", {})
        if data is not None:
            return data
        report = repository.get_incident(incident_id)
        if report is None:
            return None
        return approval_service.build_package(report, persist=True).model_dump()

    def submit_approval_decision(
        self, incident_id: str, decision: str, comments: str = ""
    ) -> tuple[bool, Any]:
        ok, resp = self._request(
            "POST",
            f"/api/v1/approvals/{incident_id}/decision",
            json_body={"decision": decision, "comments": comments},
        )
        if self.api_connected and resp is not None:
            if ok:
                return True, resp.json()
            try:
                return False, resp.json().get("detail", "Approval decision failed.")
            except Exception:
                return False, "Approval decision failed."
        try:
            actor = auth_service.verify_access_token(self.access_token or "")
            if actor is None:
                return False, "Session expired. Please sign in again."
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
        ok, resp = self._request("GET", f"/api/v1/approvals/{incident_id}/package.pdf", timeout=10.0)
        if ok and resp is not None:
            return resp.content
        pkg = repository.get_approval_package(incident_id)
        return generate_approval_package_pdf(pkg) if pkg else None


api_client = BackendClient()
