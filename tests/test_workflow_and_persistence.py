"""Tests for LangGraph orchestration, agent communication, persistence, and reports."""

from __future__ import annotations

from backend.database.repository import repository
from backend.reports.report_generator import generate_incident_pdf, generate_incidents_csv
from backend.schemas import ScenarioType
from backend.workflows.incident_workflow import run_incident_workflow


def test_langgraph_workflow_normal_skips_incident_creation() -> None:
    res = run_incident_workflow(scenario_override=ScenarioType.NORMAL.value, persist=True)
    assert res.status == "no_anomaly"
    assert res.incident is None
    assert len(res.agent_executions) == 5
    statuses = {ex.agent_name: ex.execution_status for ex in res.agent_executions}
    assert statuses["Monitoring Agent"] == "completed"
    assert statuses["Anomaly Detection Agent"] == "completed"
    assert statuses["Investigation Agent"] == "skipped"
    assert repository.list_incidents() == []


def test_langgraph_full_execution_and_sqlite_persistence() -> None:
    # Run flagship scenario several ticks so ramp hits full anomaly
    for _ in range(3):
        res = run_incident_workflow(
            scenario_override=ScenarioType.DB_CONNECTION_EXHAUSTION.value,
            persist=True,
        )

    assert res.status == "incident_created"
    assert res.incident is not None
    assert len(res.agent_executions) == 5
    assert all(ex.execution_status == "completed" for ex in res.agent_executions)
    assert "connection pool exhaustion" in res.incident.probable_root_cause.lower()
    assert res.incident.confidence_score >= 70
    assert "READ-ONLY" in res.incident.read_only_verification_status

    # Verify SQLite persistence
    saved = repository.get_incident(res.incident.incident_id)
    assert saved is not None
    assert saved.incident_id == res.incident.incident_id
    assert saved.probable_root_cause == res.incident.probable_root_cause

    agent_runs = repository.list_agent_runs(limit=20)
    assert len(agent_runs) >= 5

    # Verify PDF and CSV report generation
    pdf_bytes = generate_incident_pdf(saved)
    assert pdf_bytes.startswith(b"%PDF-")
    csv_text = generate_incidents_csv([saved])
    assert saved.incident_id in csv_text
    assert "probable_root_cause" in csv_text


def test_concurrent_workflow_executions_and_sqlite_safety() -> None:
    from concurrent.futures import ThreadPoolExecutor

    def _run_one(idx: int):
        return run_incident_workflow(
            scenario_override=ScenarioType.DB_CONNECTION_EXHAUSTION.value,
            persist=True,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_run_one, range(4)))

    assert len(results) == 4
    assert all(r.status == "incident_created" for r in results)
    assert all(r.workflow_duration_ms >= 0.0 for r in results)
    incidents = repository.list_incidents(limit=20)
    assert len(incidents) >= 4

