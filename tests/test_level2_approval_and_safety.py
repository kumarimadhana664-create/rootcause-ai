"""Level 02 Tests: Remediation, Risk, Validation, Rollback, Approval Gate, PDF & Safety."""

from __future__ import annotations

import os
import subprocess

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.reports.report_generator import generate_approval_package_pdf
from backend.schemas import ApprovalStatus, ScenarioType
from backend.workflows.incident_workflow import run_incident_workflow


STRONG_PW = "RootCause#2026!"


def _register_and_login(client: TestClient, email: str, full_name: str) -> tuple[dict, dict]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": STRONG_PW, "full_name": full_name},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW})
    assert login.status_code == 200, login.text
    data = login.json()
    return data, {"Authorization": f"Bearer {data['tokens']['access_token']}"}


def test_level2_full_pipeline_stops_at_human_approval_gate() -> None:
    for _ in range(3):
        res = run_incident_workflow(
            scenario_override=ScenarioType.DB_CONNECTION_EXHAUSTION.value,
            persist=True,
        )
    assert res.status == "incident_created"
    assert res.incident is not None
    pkg = res.approval_package
    assert pkg is not None

    # Mandatory Human Approval Gate assertions
    assert pkg.approval_status == ApprovalStatus.PENDING_APPROVAL
    assert pkg.execution_status == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"
    assert "human approval required" in pkg.human_approval_banner.lower()
    assert "no infrastructure changes have been applied" in pkg.human_approval_banner.lower()

    # Recommendations linked to evidence & facts/hypotheses separated
    assert len(pkg.recommendations) >= 1
    assert any("connection pool" in r.title.lower() or "connection pool" in r.problem_addressed.lower() for r in pkg.recommendations)
    assert pkg.recommendations[0].supporting_evidence_refs
    assert pkg.recommendations[0].verified_facts
    assert pkg.recommendations[0].why_appropriate

    # Per-recommendation risk assessments populated (all 8 dimensions)
    ra = pkg.risk_assessment
    assert len(ra.per_recommendation_risks) == len(pkg.recommendations)
    assert ra.blast_radius
    assert ra.mitigation_suggestions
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

    # Dynamic Validation & Rollback plans complete
    assert pkg.validation_plan.pre_remediation_baseline
    assert pkg.validation_plan.expected_measurements
    assert any(ts["data_source"] == "derived_from_incident_baseline" for ts in pkg.validation_plan.threshold_sources)
    assert len(pkg.validation_plan.validation_steps) >= 3
    assert len(pkg.validation_plan.success_criteria) >= 2
    assert len(pkg.validation_plan.failure_criteria) >= 2
    assert pkg.rollback_plan.artifact_to_restore
    assert pkg.rollback_plan.responsible_role
    assert len(pkg.rollback_plan.trigger_conditions) >= 2
    assert len(pkg.rollback_plan.rollback_steps) >= 3
    assert "not guaranteed" in pkg.rollback_plan.guarantee_disclaimer.lower()

    # PDF generation
    pdf_bytes = generate_approval_package_pdf(pkg)
    assert pdf_bytes.startswith(b"%PDF-")


def test_approval_state_transitions_rbac_audit_and_no_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    # CRITICAL SAFETY GUARD: Fail immediately if any subprocess/shell execution is attempted
    def _forbid_exec(*args, **kwargs):
        raise AssertionError("CRITICAL SAFETY VIOLATION: Execution pathway invoked!")

    monkeypatch.setattr(subprocess, "run", _forbid_exec)
    monkeypatch.setattr(subprocess, "Popen", _forbid_exec)
    monkeypatch.setattr(os, "system", _forbid_exec)

    with TestClient(app) as client:
        # Unauthenticated approval requests must be rejected before login
        assert client.get("/api/v1/approvals").status_code == 401
        assert (
            client.post(
                "/api/v1/approvals/INC-FAKE/decision",
                json={"decision": "Approved – Not Executed"},
            ).status_code
            == 401
        )

        # Bootstrap admin + least-privilege viewer
        _, admin_headers = _register_and_login(client, "l2admin@rootcause.local", "L2 Admin")
        _, viewer_headers = _register_and_login(client, "l2viewer@rootcause.local", "L2 Viewer")

        # Trigger flagship DB connection exhaustion incident
        for _ in range(3):
            run_resp = client.post(
                "/api/v1/workflows/run",
                json={"scenario": "db_connection_exhaustion"},
                headers=admin_headers,
            )
        assert run_resp.status_code == 200
        payload = run_resp.json()
        inc_id = payload["incident"]["incident_id"]
        assert payload["approval_package"]["approval_status"] == "Pending Approval"

        # Viewer can read approval package & export PDF, but CANNOT decide
        assert client.get(f"/api/v1/approvals/{inc_id}", headers=viewer_headers).status_code == 200
        assert (
            client.post(
                f"/api/v1/approvals/{inc_id}/decision",
                json={"decision": "Approved – Not Executed", "comments": "Trying to escalate"},
                headers=viewer_headers,
            ).status_code
            == 403
        )

        # Rejecting without comments must fail validation (400)
        no_comment = client.post(
            f"/api/v1/approvals/{inc_id}/decision",
            json={"decision": "Rejected", "comments": ""},
            headers=admin_headers,
        )
        assert no_comment.status_code == 400

        # Request Changes -> Approved – Not Executed
        chg = client.post(
            f"/api/v1/approvals/{inc_id}/decision",
            json={"decision": "Changes Requested", "comments": "Confirm PgBouncer headroom first."},
            headers=admin_headers,
        )
        assert chg.status_code == 200
        assert chg.json()["approval_status"] == "Changes Requested"

        # Regenerate bumps version & resets to Pending Approval
        regen = client.post(f"/api/v1/approvals/{inc_id}/generate", headers=admin_headers)
        assert regen.status_code == 200
        assert regen.json()["recommendation_version"] == 2
        assert regen.json()["approval_status"] == "Pending Approval"

        # Approve -> records decision ONLY; execution_status stays locked
        app_resp = client.post(
            f"/api/v1/approvals/{inc_id}/decision",
            json={"decision": "Approved – Not Executed", "comments": "Reviewed for maintenance window."},
            headers=admin_headers,
        )
        assert app_resp.status_code == 200
        pkg_json = app_resp.json()
        assert pkg_json["approval_status"] == "Approved – Not Executed"
        assert pkg_json["execution_status"] == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"
        assert len(pkg_json["decision_history"]) == 2
        assert pkg_json["decision_history"][-1]["approver_name"] == "L2 Admin"

        # Overview reflects approved recommendation count
        ov = client.get("/api/v1/overview", headers=admin_headers)
        assert ov.status_code == 200
        assert ov.json()["approved_recommendations"] >= 1

        # Approval package PDF endpoint
        pdf_resp = client.get(f"/api/v1/approvals/{inc_id}/package.pdf", headers=admin_headers)
        assert pdf_resp.status_code == 200
        assert pdf_resp.content.startswith(b"%PDF-")

        # Audit trail contains package generation, decision, and PDF export
        audit = client.get("/api/v1/audit/logs", headers=admin_headers)
        assert audit.status_code == 200
        events = {e["event_type"] for e in audit.json()}
        assert "approval.package_generated" in events
        assert "approval.decision" in events
        assert "approval.package_pdf_exported" in events

        # Invalid & duplicate state transitions MUST return 409 Conflict
        dup = client.post(
            f"/api/v1/approvals/{inc_id}/decision",
            json={"decision": "Approved – Not Executed", "comments": "Duplicate"},
            headers=admin_headers,
        )
        assert dup.status_code == 409

        contradictory = client.post(
            f"/api/v1/approvals/{inc_id}/decision",
            json={"decision": "Rejected", "comments": "Contradictory transition"},
            headers=admin_headers,
        )
        assert contradictory.status_code == 409


def test_concurrent_approval_decisions_and_insufficient_evidence_guard() -> None:
    from concurrent.futures import ThreadPoolExecutor
    from backend.approval.approval_service import approval_service
    from backend.schemas import DataSourceType, IncidentReport, Severity, utc_now_iso

    # 1. Insufficient evidence must trigger manual investigation + uncertain risk + estimated thresholds
    weak_report = IncidentReport(
        incident_id="INC-WEAK01",
        incident_timestamp=utc_now_iso(),
        severity=Severity.LOW,
        affected_service="checkout-api",
        affected_component="unknown",
        data_source=DataSourceType.REAL,
        diagnosis_status="inconclusive",
        detected_abnormal_signal="None",
        observed_metric="No abnormal metrics",
        expected_baseline="Within nominal baseline",
        anomalies=[],
        investigation_summary="Insufficient logs and metrics.",
        probable_root_cause="Insufficient abnormal signals to determine a root cause",
        detailed_explanation="Missing telemetry.",
        confidence_score=20,
        confidence_explanation="Heuristic score 20/100.",
    )
    weak_pkg = approval_service.build_package(weak_report, persist=False)
    assert weak_pkg.recommendations[0].requires_manual_investigation is True
    assert weak_pkg.risk_assessment.uncertain is True
    assert weak_pkg.validation_plan.has_estimated_thresholds is True

    # 2. Concurrent approval decision race: only 1 succeeds (200), the other gets 409
    with TestClient(app) as client:
        _, admin_headers = _register_and_login(client, "conc_l2@rootcause.local", "Conc Admin")
        for _ in range(3):
            run_resp = client.post(
                "/api/v1/workflows/run",
                json={"scenario": "db_connection_exhaustion"},
                headers=admin_headers,
            )
        inc_id = run_resp.json()["incident"]["incident_id"]

        def _decide(idx: int) -> int:
            r = client.post(
                f"/api/v1/approvals/{inc_id}/decision",
                json={"decision": "Approved – Not Executed", "comments": f"Thread {idx}"},
                headers=admin_headers,
            )
            return r.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(_decide, range(2)))
        assert codes == [200, 409]

