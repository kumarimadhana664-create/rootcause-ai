"""Frontend data client communicating with FastAPI (with clean local fallback if API offline)."""

from __future__ import annotations

import os
from typing import Any

import httpx

from backend.config import settings_manager
from backend.database.repository import repository
from backend.monitoring.prometheus_client import prometheus_client
from backend.monitoring.simulator import SCENARIO_DESCRIPTIONS, SERVICE_DEPENDENCIES, simulator
from backend.reports.report_generator import generate_incident_pdf, generate_incidents_csv
from backend.schemas import DataSourceType, SettingsUpdateRequest
from backend.workflows.incident_workflow import run_incident_workflow


DEFAULT_API_URL = os.getenv("ROOTCAUSE_API_URL", "http://127.0.0.1:8000")


class BackendClient:
    """Talks to FastAPI over HTTP; falls back to in-process backend services if API is not running."""

    def __init__(self, base_url: str = DEFAULT_API_URL) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_connected: bool = False

    def _get(self, path: str, params: dict | None = None, timeout: float = 4.0) -> Any | None:
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(f"{self.base_url}{path}", params=params)
                resp.raise_for_status()
                self.api_connected = True
                return resp.json()
        except Exception:
            self.api_connected = False
            return None

    def _post(self, path: str, json_body: dict | None = None, timeout: float = 20.0) -> Any | None:
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(f"{self.base_url}{path}", json=json_body)
                resp.raise_for_status()
                self.api_connected = True
                return resp.json()
        except Exception:
            self.api_connected = False
            return None

    def _put(self, path: str, json_body: dict, timeout: float = 5.0) -> Any | None:
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.put(f"{self.base_url}{path}", json=json_body)
                resp.raise_for_status()
                self.api_connected = True
                return resp.json()
        except Exception:
            self.api_connected = False
            return None

    def get_health(self) -> dict[str, Any]:
        data = self._get("/api/v1/health", timeout=2.0)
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
        data = self._get("/api/v1/overview")
        if data is not None:
            return data
        incidents = repository.list_incidents(limit=100)
        history = simulator.get_history(limit=60)
        latest = history[-1] if history else simulator.tick()
        service_health = simulator.get_service_health(latest)
        critical_count = sum(1 for i in incidents if i.severity.value == "CRITICAL")
        high_count = sum(1 for i in incidents if i.severity.value == "HIGH")
        overall = (
            "CRITICAL"
            if critical_count > 0 or any(s.status == "critical" for s in service_health)
            else "DEGRADED"
            if high_count > 0 or any(s.status == "degraded" for s in service_health)
            else "HEALTHY"
        )
        return {
            "overall_health": overall,
            "active_incidents": len(incidents),
            "critical_incidents": critical_count,
            "total_anomalies_detected": sum(len(i.anomalies) for i in incidents),
            "monitored_services": list(SERVICE_DEPENDENCIES.keys()),
            "service_health": [s.model_dump() for s in service_health],
            "latest_incident": incidents[0].model_dump() if incidents else None,
            "recent_incidents": [i.model_dump() for i in incidents[:8]],
            "latest_metrics": latest.model_dump(),
            "metric_history": [m.model_dump() for m in history],
            "read_only": True,
        }

    def get_live_metrics(self, advance: bool = False) -> dict[str, Any]:
        data = self._get("/api/v1/metrics/live", params={"advance": str(advance).lower()})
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
        data = self._get("/api/v1/scenarios")
        if data is not None:
            return data
        return {
            "current": simulator.get_scenario().value,
            "scenarios": [{"id": k, "description": v} for k, v in SCENARIO_DESCRIPTIONS.items()],
        }

    def set_scenario(self, scenario: str) -> dict[str, Any]:
        data = self._post("/api/v1/simulator/scenario", {"scenario": scenario})
        if data is not None:
            return data
        selected = simulator.set_scenario(scenario)
        return {"scenario": selected.value, "description": SCENARIO_DESCRIPTIONS[selected.value]}

    def run_workflow(self, scenario: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"persist": True}
        if scenario:
            payload["scenario"] = scenario
        data = self._post("/api/v1/workflows/run", payload, timeout=25.0)
        if data is not None:
            return data
        return run_incident_workflow(scenario_override=scenario, persist=True).model_dump()

    def list_incidents(self) -> list[dict[str, Any]]:
        data = self._get("/api/v1/incidents")
        if data is not None:
            return data
        return [inc.model_dump() for inc in repository.list_incidents(limit=100)]

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        data = self._get(f"/api/v1/incidents/{incident_id}")
        if data is not None:
            return data
        inc = repository.get_incident(incident_id)
        return inc.model_dump() if inc else None

    def get_incident_pdf_bytes(self, incident_id: str) -> bytes | None:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(f"{self.base_url}/api/v1/incidents/{incident_id}/report.pdf")
                resp.raise_for_status()
                self.api_connected = True
                return resp.content
        except Exception:
            inc = repository.get_incident(incident_id)
            return generate_incident_pdf(inc) if inc else None

    def get_incidents_csv_text(self) -> str:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(f"{self.base_url}/api/v1/incidents/export.csv")
                resp.raise_for_status()
                self.api_connected = True
                return resp.text
        except Exception:
            return generate_incidents_csv(repository.list_incidents(limit=500))

    def list_agent_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        data = self._get("/api/v1/agents/runs", params={"limit": limit})
        if data is not None:
            return data
        return repository.list_agent_runs(limit=limit)

    def get_settings(self) -> dict[str, Any]:
        data = self._get("/api/v1/settings")
        if data is not None:
            return data
        return settings_manager.get().masked_dict()

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        data = self._put("/api/v1/settings", patch)
        if data is not None:
            return data
        validated = SettingsUpdateRequest(**patch)
        return settings_manager.update(validated.model_dump(exclude_none=True)).masked_dict()

    def test_prometheus(self, url: str) -> dict[str, Any]:
        data = self._get("/api/v1/prometheus/test", params={"url": url})
        if data is not None:
            return data
        ok, msg = prometheus_client.check_health(base_url=url)
        return {"reachable": ok, "message": msg, "method_used": "GET", "read_only_verified": True}


api_client = BackendClient()
