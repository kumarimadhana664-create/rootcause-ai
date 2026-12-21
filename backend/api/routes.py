"""FastAPI API routes for ROOTCAUSE AI."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from backend.config import settings_manager
from backend.database.repository import repository
from backend.monitoring.prometheus_client import prometheus_client
from backend.monitoring.simulator import SCENARIO_DESCRIPTIONS, SERVICE_DEPENDENCIES, simulator
from backend.reports.report_generator import generate_incident_pdf, generate_incidents_csv
from backend.schemas import (
    DataSourceType,
    IncidentReport,
    ReadOnlyVerification,
    ScenarioType,
    SettingsUpdateRequest,
    WorkflowRunResponse,
)
from backend.workflows.incident_workflow import run_incident_workflow


router = APIRouter(prefix="/api/v1", tags=["rootcause-ai"])


class ScenarioSelectRequest(BaseModel):
    scenario: ScenarioType


class WorkflowRunRequest(BaseModel):
    scenario: ScenarioType | None = None
    persist: bool = True


@router.get("/health")
def get_health() -> dict:
    cfg = settings_manager.get()
    return {
        "status": "ok",
        "app_name": cfg.app_name,
        "environment": cfg.environment,
        "monitoring_mode": cfg.monitoring_mode,
        "read_only": ReadOnlyVerification().model_dump(),
    }


@router.get("/overview")
def get_overview() -> dict:
    cfg = settings_manager.get()
    incidents = repository.list_incidents(limit=100)
    if cfg.monitoring_mode == "prometheus":
        history = repository.list_metric_snapshots(limit=60, data_source=DataSourceType.REAL)
        latest = history[-1] if history else None
        service_health = []
        monitored_services = [latest.service] if latest else ["prometheus-monitored"]
    else:
        history = simulator.get_history(limit=60)
        latest = history[-1] if history else simulator.tick()
        service_health = simulator.get_service_health(latest)
        monitored_services = list(SERVICE_DEPENDENCIES.keys())

    critical_count = sum(1 for inc in incidents if inc.severity.value == "CRITICAL")
    high_count = sum(1 for inc in incidents if inc.severity.value == "HIGH")
    total_anomalies = sum(len(inc.anomalies) for inc in incidents)

    if critical_count > 0 or any(s.status == "critical" for s in service_health):
        overall_health = "CRITICAL"
    elif high_count > 0 or any(s.status == "degraded" for s in service_health):
        overall_health = "DEGRADED"
    else:
        overall_health = "HEALTHY"

    return {
        "overall_health": overall_health,
        "active_incidents": len(incidents),
        "critical_incidents": critical_count,
        "total_anomalies_detected": total_anomalies,
        "monitored_services": monitored_services,
        "service_health": [s.model_dump() for s in service_health],
        "latest_incident": incidents[0].model_dump() if incidents else None,
        "recent_incidents": [inc.model_dump() for inc in incidents[:8]],
        "latest_metrics": latest.model_dump() if latest else None,
        "metric_history": [m.model_dump() for m in history],
        "read_only": True,
    }


@router.get("/metrics/live")
def get_live_metrics(advance: bool = Query(default=False)) -> dict:
    cfg = settings_manager.get()
    prom_status = "disabled (SIMULATED mode)"

    if cfg.monitoring_mode == "prometheus":
        sample, prom_msg = prometheus_client.collect_metrics()
        if sample is not None:
            repository.save_metric_snapshot(sample)
            history = repository.list_metric_snapshots(limit=80, data_source=DataSourceType.REAL)
            return {
                "data_source": sample.data_source.value,
                "prometheus_status": prom_msg,
                "latest": sample.model_dump(),
                "history": [m.model_dump() for m in history],
                "logs": [],
                "events": [],
                "service_health": [],
            }
        prom_status = f"{prom_msg} -> fallback to SIMULATED"

    if advance:
        latest = simulator.tick()
        repository.save_metric_snapshot(latest)
    else:
        hist = simulator.get_history(limit=1)
        latest = hist[-1] if hist else simulator.tick()

    history = simulator.get_history(limit=90)
    return {
        "data_source": latest.data_source.value,
        "prometheus_status": prom_status,
        "scenario": latest.scenario,
        "latest": latest.model_dump(),
        "history": [m.model_dump() for m in history],
        "logs": [l.model_dump() for l in simulator.get_logs(limit=25)],
        "events": [e.model_dump() for e in simulator.get_events(limit=20)],
        "service_health": [s.model_dump() for s in simulator.get_service_health(latest)],
    }


@router.get("/scenarios")
def list_scenarios() -> dict:
    return {
        "current": simulator.get_scenario().value,
        "scenarios": [
            {"id": k, "description": v} for k, v in SCENARIO_DESCRIPTIONS.items()
        ],
    }


@router.post("/simulator/scenario")
def set_simulator_scenario(body: ScenarioSelectRequest) -> dict:
    selected = simulator.set_scenario(body.scenario)
    return {
        "scenario": selected.value,
        "description": SCENARIO_DESCRIPTIONS[selected.value],
        "data_source": "SIMULATED",
    }


@router.post("/workflows/run", response_model=WorkflowRunResponse)
def trigger_workflow(body: WorkflowRunRequest | None = None) -> WorkflowRunResponse:
    req = body or WorkflowRunRequest()
    scenario_val = req.scenario.value if req.scenario else None
    return run_incident_workflow(scenario_override=scenario_val, persist=req.persist)


@router.get("/incidents", response_model=list[IncidentReport])
def list_incidents(limit: int = Query(default=100, ge=1, le=500)) -> list[IncidentReport]:
    return repository.list_incidents(limit=limit)


@router.get("/incidents/export.csv")
def export_incidents_csv() -> Response:
    incidents = repository.list_incidents(limit=500)
    csv_text = generate_incidents_csv(incidents)
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="rootcause_incidents.csv"'},
    )


@router.get("/incidents/{incident_id}", response_model=IncidentReport)
def get_incident_detail(incident_id: str) -> IncidentReport:
    report = repository.get_incident(incident_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")
    return report


@router.get("/incidents/{incident_id}/report.pdf")
def download_incident_pdf(incident_id: str) -> Response:
    report = repository.get_incident(incident_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")
    pdf_bytes = generate_incident_pdf(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{incident_id}_diagnostic_report.pdf"'},
    )


@router.get("/agents/runs")
def get_agent_runs(limit: int = Query(default=50, ge=1, le=200)) -> list[dict]:
    return repository.list_agent_runs(limit=limit)


@router.get("/settings")
def get_settings() -> dict:
    return settings_manager.get().masked_dict()


@router.put("/settings")
def update_settings(body: SettingsUpdateRequest) -> dict:
    updated = settings_manager.update(body.model_dump(exclude_none=True))
    return updated.masked_dict()


@router.get("/prometheus/test")
def test_prometheus_connection(url: str | None = Query(default=None)) -> dict:
    ok, msg = prometheus_client.check_health(base_url=url)
    return {
        "reachable": ok,
        "message": msg,
        "method_used": "GET",
        "read_only_verified": True,
    }
