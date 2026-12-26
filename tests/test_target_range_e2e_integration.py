"""End-to-end tests proving service_slos and target_ranges flow through the normal workflow."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.config import settings_manager
from backend.database.repository import repository
from backend.main import app
from backend.remediation.validation_engine import (
    compute_metric_threshold,
    evaluate_validation_result,
)
from backend.schemas import ApprovalStatus, ScenarioType
from backend.workflows.incident_workflow import run_incident_workflow

STRONG_PW = "RootCause#2026!"


def _login_admin(client: TestClient, email: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": STRONG_PW, "full_name": "E2E Config Admin"},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['tokens']['access_token']}"}


def test_a_valid_target_range_propagates_through_normal_workflow() -> None:
    """Test A: Configured target_ranges reach ValidationPlan through run_incident_workflow()."""
    settings_manager.update({"target_ranges": {"cpu_usage": (20.0, 65.0)}})

    for _ in range(3):
        res = run_incident_workflow(scenario_override=ScenarioType.CPU_SPIKE.value, persist=True)

    assert res.status == "incident_created"
    assert res.incident is not None
    assert res.approval_package is not None

    saved = repository.get_approval_package(res.incident.incident_id)
    assert saved is not None
    cpu_src = next(s for s in saved.validation_plan.threshold_sources if s["metric"] == "cpu_usage")
    assert cpu_src["direction"] == "target_range"
    assert cpu_src["success_threshold"] == "20.0% .. 65.0%"
    assert cpu_src["data_source"] == "service_slo"
    assert saved.validation_plan.has_estimated_thresholds is False
    assert saved.execution_status == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"


def test_b_service_slo_propagates_through_normal_workflow_and_api() -> None:
    """Test B: Configured service_slos via PUT /api/v1/settings reach the persisted ValidationPlan."""
    with TestClient(app) as client:
        headers = _login_admin(client, "slo_e2e@rootcause.local")
        upd = client.put(
            "/api/v1/settings",
            json={"service_slos": {"db_connection_usage_pct": 60.0}},
            headers=headers,
        )
        assert upd.status_code == 200, upd.text
        assert upd.json()["service_slos"]["db_connection_usage_pct"] == 60.0

        for _ in range(3):
            run_resp = client.post(
                "/api/v1/workflows/run",
                json={"scenario": ScenarioType.DB_CONNECTION_EXHAUSTION.value},
                headers=headers,
            )
        assert run_resp.status_code == 200, run_resp.text
        payload = run_resp.json()
        assert payload["status"] == "incident_created"
        inc_id = payload["incident"]["incident_id"]

        pkg_resp = client.get(f"/api/v1/approvals/{inc_id}", headers=headers)
        assert pkg_resp.status_code == 200
        vp = pkg_resp.json()["validation_plan"]
        db_src = next(s for s in vp["threshold_sources"] if s["metric"] == "db_connection_usage_pct")
        assert db_src["success_threshold"] == "<= 60.0%"
        assert db_src["data_source"] == "service_slo"
        assert pkg_resp.json()["execution_status"] == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"


@pytest.mark.parametrize("bad_range", [(70.0, 40.0), (50.0, 50.0), (10.0, 120.0), (-5.0, 50.0)])
def test_c_invalid_target_range_rejected_and_never_passes(bad_range: tuple[float, float]) -> None:
    """Test C: Invalid target_ranges flow through workflow as rejected/estimated/INDETERMINATE."""
    settings_manager.update({"target_ranges": {"cpu_usage": bad_range}})

    for _ in range(3):
        res = run_incident_workflow(scenario_override=ScenarioType.CPU_SPIKE.value, persist=True)

    assert res.status == "incident_created"
    assert res.approval_package is not None
    vp = res.approval_package.validation_plan
    assert vp.has_estimated_thresholds is True
    cpu_src = next(s for s in vp.threshold_sources if s["metric"] == "cpu_usage")
    assert cpu_src["data_source"] == "invalid_target_range_rejected"
    assert cpu_src.get("validation_error")

    spec = compute_metric_threshold("cpu_usage", 90.0, 30.0, unit="%", target_range=bad_range)
    assert evaluate_validation_result(40.0, spec) == "INDETERMINATE"


def test_d_missing_configuration_uses_baseline_or_estimated_never_auto_pass_unknown() -> None:
    """Test D: Without SLO/target_range, unknown metrics remain INDETERMINATE and require manual review."""
    settings_manager.update({"service_slos": {}, "target_ranges": {}})
    unk_spec = compute_metric_threshold("custom_unrecognized_metric", 50.0, 10.0, unit="units")
    assert unk_spec["direction"] == "unknown"
    assert unk_spec["is_estimated"] is True
    assert evaluate_validation_result(10.0, unk_spec) == "INDETERMINATE"


def test_e_and_f_db_exhaustion_regression_and_human_approval_gate() -> None:
    """Tests E & F: db_connection_exhaustion works end-to-end and never executes remediation."""
    with TestClient(app) as client:
        headers = _login_admin(client, "gate_e2e@rootcause.local")
        for _ in range(3):
            res = run_incident_workflow(
                scenario_override=ScenarioType.DB_CONNECTION_EXHAUSTION.value,
                persist=True,
            )
        assert res.status == "incident_created"
        assert res.incident is not None
        assert "connection pool exhaustion" in res.incident.probable_root_cause.lower()
        assert res.approval_package is not None
        assert res.approval_package.approval_status == ApprovalStatus.PENDING_APPROVAL
        assert res.approval_package.execution_status == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"

        # Recording human approval MUST NOT change execution_status
        approve_resp = client.post(
            f"/api/v1/approvals/{res.incident.incident_id}/decision",
            json={"decision": "Approved – Not Executed", "comments": "Verified plan; manual execution outside platform."},
            headers=headers,
        )
        assert approve_resp.status_code == 200
        body = approve_resp.json()
        assert body["approval_status"] == "Approved – Not Executed"
        assert body["execution_status"] == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"
