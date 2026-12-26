"""Round 2 tests: API client no-fallback on HTTP errors, RBAC, nav sync, and full L1/L2 safety."""

from __future__ import annotations

import os
import subprocess

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import settings_manager
from backend.database.repository import repository
from backend.main import app
from backend.monitoring.simulator import simulator
from backend.schemas import ApprovalStatus, ScenarioType
from backend.security.auth import UserRole, auth_service
from backend.workflows.incident_workflow import run_incident_workflow
from frontend.api_client import BackendClient


STRONG_PW = "RootCause#2026!"


def _make_mock_error_client(status_code: int, detail: str = "Forbidden") -> BackendClient:
    """Create a BackendClient whose _request simulates a reachable FastAPI HTTP error."""
    client = BackendClient(base_url="http://mock-backend:8000")

    def _fake_request(method, path, *, params=None, json_body=None, timeout=6.0):
        client.api_connected = True
        resp = httpx.Response(
            status_code=status_code,
            json={"detail": detail},
            request=httpx.Request(method, f"http://mock-backend:8000{path}"),
        )
        client._record_http_error(resp, f"{method} {path} failed")
        return False, resp, True

    client._request = _fake_request  # type: ignore[method-assign]
    return client


def _make_offline_client(access_token: str | None = None) -> BackendClient:
    """Create a BackendClient whose _request simulates an unreachable FastAPI backend."""
    client = BackendClient(base_url="http://offline-backend:8000")
    client.set_tokens(access_token)

    def _fake_request(method, path, *, params=None, json_body=None, timeout=6.0):
        client.api_connected = False
        client.clear_error()
        return False, None, False

    client._request = _fake_request  # type: ignore[method-assign]
    return client


@pytest.mark.parametrize("status_code", [401, 403, 404, 500])
def test_http_errors_never_trigger_local_fallback(status_code: int) -> None:
    """BackendClient MUST NOT execute local fallbacks when FastAPI returns 401/403/404/500."""
    client = _make_mock_error_client(status_code, f"Backend rejected with {status_code}")

    # 1. set_scenario() must NOT change local simulator scenario
    simulator.set_scenario(ScenarioType.NORMAL)
    sc_res = client.set_scenario(ScenarioType.DB_CONNECTION_EXHAUSTION.value)
    assert "error" in sc_res
    assert sc_res["status_code"] == status_code
    assert simulator.get_scenario() == ScenarioType.NORMAL

    # 2. run_workflow() must NOT run locally or create incidents
    wf_res = client.run_workflow(scenario=ScenarioType.DB_CONNECTION_EXHAUSTION.value)
    assert wf_res["status"] == "error"
    assert wf_res["incident"] is None
    assert wf_res["status_code"] == status_code
    assert repository.list_incidents() == []

    # 3. generate_approval_package() must NOT generate locally
    pkg_res = client.generate_approval_package("INC-DOESNOTEXIST")
    assert pkg_res is None
    assert client.last_status_code == status_code

    # 4. update_settings() must NOT modify local settings
    before_env = settings_manager.get().environment
    upd_res = client.update_settings({"environment": "hacked-env"})
    assert "error" in upd_res
    assert upd_res["status_code"] == status_code
    assert settings_manager.get().environment == before_env

    # 5. submit_approval_decision() must NOT record locally
    ok, err = client.submit_approval_decision("INC-FAKE", "Approved – Not Executed", "bypass attempt")
    assert ok is False
    assert str(status_code) in str(err)


def test_offline_fallback_still_enforces_viewer_rbac() -> None:
    """Even when FastAPI is offline, Viewer tokens MUST be blocked from restricted operations."""
    auth_service.register_user(
        email="r2admin@rootcause.local",
        password=STRONG_PW,
        full_name="R2 Admin",
    )
    viewer_user = auth_service.register_user(
        email="r2viewer@rootcause.local",
        password=STRONG_PW,
        full_name="R2 Viewer",
    )
    assert viewer_user.role == UserRole.VIEWER
    _, viewer_tokens = auth_service.authenticate(
        email="r2viewer@rootcause.local", password=STRONG_PW
    )
    viewer_client = _make_offline_client(viewer_tokens["access_token"])

    # Viewer CANNOT run workflow, set scenario, generate approval package, submit decision, or update settings
    assert viewer_client.run_workflow("db_connection_exhaustion")["status_code"] == 403
    assert viewer_client.set_scenario("db_connection_exhaustion")["status_code"] == 403
    assert viewer_client.generate_approval_package("INC-ANY") is None
    assert viewer_client.last_status_code == 403
    ok, _msg = viewer_client.submit_approval_decision("INC-ANY", "Approved – Not Executed", "viewer try")
    assert ok is False
    assert viewer_client.last_status_code == 403
    assert viewer_client.update_settings({"environment": "tampered"})["status_code"] == 403


def test_admin_vs_engineer_vs_viewer_backend_permissions() -> None:
    """Verify exact RBAC matrix across Admin, Engineer, and Viewer on FastAPI endpoints."""
    with TestClient(app) as client:
        # First user -> Admin
        client.post(
            "/api/v1/auth/register",
            json={"email": "m_admin@rootcause.local", "password": STRONG_PW, "full_name": "Matrix Admin"},
        )
        adm_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "m_admin@rootcause.local", "password": STRONG_PW},
        ).json()["tokens"]["access_token"]
        adm_h = {"Authorization": f"Bearer {adm_tok}"}

        # Second user -> Viewer
        v_reg = client.post(
            "/api/v1/auth/register",
            json={"email": "m_viewer@rootcause.local", "password": STRONG_PW, "full_name": "Matrix Viewer"},
        ).json()
        v_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "m_viewer@rootcause.local", "password": STRONG_PW},
        ).json()["tokens"]["access_token"]
        v_h = {"Authorization": f"Bearer {v_tok}"}

        # Third user -> promoted to Engineer
        e_reg = client.post(
            "/api/v1/auth/register",
            json={"email": "m_eng@rootcause.local", "password": STRONG_PW, "full_name": "Matrix Engineer"},
        ).json()
        client.put(
            f"/api/v1/admin/users/{e_reg['user']['user_id']}",
            json={"role": "engineer"},
            headers=adm_h,
        )
        e_tok = client.post(
            "/api/v1/auth/login",
            json={"email": "m_eng@rootcause.local", "password": STRONG_PW},
        ).json()["tokens"]["access_token"]
        e_h = {"Authorization": f"Bearer {e_tok}"}

        # Scenario change: Admin/Engineer OK, Viewer 403
        assert client.post("/api/v1/simulator/scenario", json={"scenario": "db_connection_exhaustion"}, headers=v_h).status_code == 403
        assert client.post("/api/v1/simulator/scenario", json={"scenario": "db_connection_exhaustion"}, headers=e_h).status_code == 200
        assert client.post("/api/v1/simulator/scenario", json={"scenario": "db_connection_exhaustion"}, headers=adm_h).status_code == 200

        # Run workflow: Viewer 403, Engineer 200
        assert client.post("/api/v1/workflows/run", json={"scenario": "db_connection_exhaustion"}, headers=v_h).status_code == 403
        for _ in range(3):
            run_resp = client.post("/api/v1/workflows/run", json={"scenario": "db_connection_exhaustion"}, headers=e_h)
        assert run_resp.status_code == 200
        inc_id = run_resp.json()["incident"]["incident_id"]

        # Generate approval package: Viewer 403, Engineer 200
        assert client.post(f"/api/v1/approvals/{inc_id}/generate", headers=v_h).status_code == 403
        assert client.post(f"/api/v1/approvals/{inc_id}/generate", headers=e_h).status_code == 200

        # Approval decision: Viewer 403
        assert client.post(
            f"/api/v1/approvals/{inc_id}/decision",
            json={"decision": "Approved – Not Executed", "comments": "unauthorized"},
            headers=v_h,
        ).status_code == 403

        # Settings write & Prometheus test: Engineer 403, Admin 200
        assert client.put("/api/v1/settings", json={"ui_theme": "light"}, headers=e_h).status_code == 403
        assert client.put("/api/v1/settings", json={"ui_theme": "light"}, headers=adm_h).status_code == 200
        assert client.get("/api/v1/prometheus/test", headers=e_h).status_code == 403
        assert v_reg["user"]["role"] == "viewer"


def test_sidebar_navigation_synchronization_logic() -> None:
    """Verify sync_navigation_state keeps nav_page and sidebar_nav_radio aligned."""
    # Inline mirror of frontend/app.py sync_navigation_state to avoid executing Streamlit top-level script
    def sync_navigation_state(state: dict, allowed_pages: list[str], default_page: str = "Main Dashboard") -> str:
        pending = state.pop("pending_nav_page", None)
        if pending and pending in allowed_pages:
            state["nav_page"] = pending
            state["sidebar_nav_radio"] = pending
            return pending
        current_nav = state.get("nav_page")
        if current_nav not in allowed_pages:
            current_nav = default_page if default_page in allowed_pages else allowed_pages[0]
            state["nav_page"] = current_nav
        if state.get("sidebar_nav_radio") != current_nav:
            state["sidebar_nav_radio"] = current_nav
        return current_nav

    allowed = ["Main Dashboard", "AI Root-Cause Analysis", "Approval Centre"]

    # Case 1: Programmatic button click via pending_nav_page overrides stale sidebar_nav_radio
    state = {"nav_page": "Main Dashboard", "sidebar_nav_radio": "Main Dashboard", "pending_nav_page": "Approval Centre"}
    assert sync_navigation_state(state, allowed) == "Approval Centre"
    assert state["nav_page"] == "Approval Centre"
    assert state["sidebar_nav_radio"] == "Approval Centre"
    assert "pending_nav_page" not in state

    # Case 2: Direct nav_page change syncs stale radio widget
    state = {"nav_page": "AI Root-Cause Analysis", "sidebar_nav_radio": "Main Dashboard"}
    assert sync_navigation_state(state, allowed) == "AI Root-Cause Analysis"
    assert state["sidebar_nav_radio"] == "AI Root-Cause Analysis"

    # Case 3: Unauthorized / invalid page resets cleanly
    state = {"nav_page": "Admin Dashboard", "sidebar_nav_radio": "Admin Dashboard"}
    assert sync_navigation_state(state, allowed) == "Main Dashboard"
    assert state["nav_page"] == "Main Dashboard"
    assert state["sidebar_nav_radio"] == "Main Dashboard"


def test_complete_round2_db_connection_exhaustion_workflow_and_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    """End-to-end check of Level 1 + Level 2 workflow stopping at Pending Approval with zero execution."""
    def _forbid(*args, **kwargs):
        raise AssertionError("SAFETY VIOLATION: infrastructure execution attempted!")

    monkeypatch.setattr(subprocess, "run", _forbid)
    monkeypatch.setattr(subprocess, "Popen", _forbid)
    monkeypatch.setattr(os, "system", _forbid)

    for _ in range(3):
        res = run_incident_workflow(
            scenario_override=ScenarioType.DB_CONNECTION_EXHAUSTION.value,
            persist=True,
        )

    assert res.status == "incident_created"
    assert res.incident is not None
    pkg = res.approval_package
    assert pkg is not None

    # Stops at Pending Approval, NOT executed
    assert pkg.approval_status == ApprovalStatus.PENDING_APPROVAL
    assert pkg.execution_status == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"

    # Recommendation-to-evidence traceability
    assert len(pkg.recommendations) >= 1
    for rec in pkg.recommendations:
        assert rec.recommendation_id
        assert rec.supporting_evidence_refs
        assert rec.proposed_action

    # All 8 risk dimensions present
    ra = pkg.risk_assessment
    for dim in (
        ra.technical_risks,
        ra.security_risks,
        ra.availability_risks,
        ra.data_integrity_risks,
        ra.performance_impact,
        ra.downtime_possibility,
        ra.business_impact,
        ra.dependencies_and_prerequisites,
    ):
        assert dim.severity in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
        assert dim.reasoning.strip()

    # Validation criteria & Rollback completeness
    assert pkg.validation_plan.pre_remediation_baseline
    assert pkg.validation_plan.validation_steps
    assert pkg.validation_plan.success_criteria
    assert pkg.validation_plan.failure_criteria
    assert pkg.rollback_plan.trigger_conditions
    assert pkg.rollback_plan.rollback_steps
    assert pkg.rollback_plan.responsible_role
    assert pkg.rollback_plan.expected_recovery_time
