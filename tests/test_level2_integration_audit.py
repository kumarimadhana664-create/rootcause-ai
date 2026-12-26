"""Final Level 2 Integration Audit tests covering target-range wiring, ID matching, and E2E API safety."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.approval.approval_service import approval_service
from backend.database.repository import repository
from backend.main import app
from backend.remediation.rollback_engine import rollback_engine
from backend.remediation.validation_engine import (
    compute_metric_threshold,
    evaluate_validation_result,
    validation_engine,
)
from backend.schemas import (
    AnomalyRecord,
    ApprovalStatus,
    DataSourceType,
    IncidentReport,
    LogEntry,
    RemediationRecommendation,
    ScenarioType,
    Severity,
    utc_now_iso,
)
from backend.workflows.incident_workflow import run_incident_workflow

STRONG_PW = "RootCause#2026!"


def _make_incident(
    incident_id: str,
    *,
    metric_name: str = "cpu_usage",
    observed: float = 92.0,
    baseline: float = 30.0,
    unit: str = "%",
    cause: str = "CPU quota throttling",
    confidence: int = 85,
    diagnosis_status: str = "diagnosed",
    conflicting_signals: list[str] | None = None,
    anomalies: list[AnomalyRecord] | None = None,
    logs: list[LogEntry] | None = None,
) -> IncidentReport:
    return IncidentReport(
        incident_id=incident_id,
        incident_timestamp=utc_now_iso(),
        severity=Severity.HIGH,
        affected_service="checkout-api",
        affected_component="compute-worker",
        data_source=DataSourceType.SIMULATED,
        diagnosis_status=diagnosis_status,  # type: ignore[arg-type]
        detected_abnormal_signal=f"{metric_name}={observed}{unit}",
        observed_metric=f"{metric_name}={observed}{unit}",
        expected_baseline=f"{baseline}{unit}",
        anomalies=anomalies
        if anomalies is not None
        else [
            AnomalyRecord(
                metric_name=metric_name,
                observed_value=observed,
                expected_baseline=baseline,
                unit=unit,
                deviation_score=5.2,
                isolation_score=-0.15,
                severity=Severity.HIGH,
                explanation="Elevated telemetry",
            )
        ],
        investigation_summary="Integration audit incident.",
        probable_root_cause=cause,
        detailed_explanation="Detailed integration audit explanation.",
        confidence_score=confidence,
        confidence_explanation=f"Heuristic score {confidence}/100.",
        related_logs=logs
        if logs is not None
        else [
            LogEntry(
                timestamp=utc_now_iso(),
                service="checkout-api",
                level="ERROR",
                message=f"[SIMULATED] {cause} observed",
                data_source=DataSourceType.SIMULATED,
            )
        ],
        conflicting_signals=conflicting_signals or [],
    )


def _register_and_login_admin(client: TestClient, email: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": STRONG_PW, "full_name": "Audit Admin"},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": STRONG_PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['tokens']['access_token']}"}


def test_target_range_wired_into_validation_engine_and_approval_service() -> None:
    report = _make_incident("INC-TR-VALID", metric_name="cpu_usage", observed=92.0, baseline=30.0, unit="%")

    # 1. Valid target range flows through ApprovalService -> ValidationEngine.build -> compute_metric_threshold
    valid_pkg = approval_service.build_package(
        report,
        persist=False,
        target_ranges={"cpu_usage": (20.0, 65.0)},
    )
    vp_valid = valid_pkg.validation_plan
    assert vp_valid.has_estimated_thresholds is False
    cpu_src = next(s for s in vp_valid.threshold_sources if s["metric"] == "cpu_usage")
    assert cpu_src["direction"] == "target_range"
    assert cpu_src["success_threshold"] == "20.0% .. 65.0%"
    assert cpu_src["data_source"] == "service_slo"
    assert "validation_error" not in cpu_src

    # 2. Invalid target ranges (low >= high, pct > 100, negative bound) MUST be rejected and marked estimated
    for bad_range in ((70.0, 40.0), (50.0, 50.0), (10.0, 120.0), (-5.0, 50.0)):
        bad_pkg = approval_service.build_package(
            report,
            persist=False,
            target_ranges={"cpu_usage": bad_range},
        )
        vp_bad = bad_pkg.validation_plan
        assert vp_bad.has_estimated_thresholds is True
        bad_src = next(s for s in vp_bad.threshold_sources if s["metric"] == "cpu_usage")
        assert bad_src["data_source"] == "invalid_target_range_rejected"
        assert bad_src.get("validation_error")

        spec = compute_metric_threshold("cpu_usage", 92.0, 30.0, unit="%", target_range=bad_range)
        assert evaluate_validation_result(40.0, spec) == "INDETERMINATE"


def test_unknown_metric_and_invalid_slo_through_build_package() -> None:
    # Unknown metric never defaults to lower_is_better
    unknown_rep = _make_incident(
        "INC-UNK",
        metric_name="custom_widget_gauge",
        observed=80.0,
        baseline=20.0,
        unit="units",
    )
    unknown_pkg = approval_service.build_package(unknown_rep, persist=False)
    assert unknown_pkg.validation_plan.has_estimated_thresholds is True
    unk_src = next(s for s in unknown_pkg.validation_plan.threshold_sources if s["metric"] == "custom_widget_gauge")
    assert unk_src["direction"] == "unknown"
    assert unk_src["data_source"] == "unknown_metric_requires_manual_validation"

    # Invalid SLO (negative and >100%)
    pct_rep = _make_incident("INC-SLO-BAD", metric_name="cpu_usage", observed=90.0, baseline=30.0, unit="%")
    neg_pkg = approval_service.build_package(pct_rep, persist=False, service_slos={"cpu_usage": -10.0})
    assert neg_pkg.validation_plan.has_estimated_thresholds is True
    neg_src = next(s for s in neg_pkg.validation_plan.threshold_sources if s["metric"] == "cpu_usage")
    assert neg_src["data_source"] == "invalid_slo_rejected"
    assert neg_src.get("validation_error")

    over_pkg = approval_service.build_package(pct_rep, persist=False, service_slos={"cpu_usage": 150.0})
    assert over_pkg.validation_plan.has_estimated_thresholds is True
    over_src = next(s for s in over_pkg.validation_plan.threshold_sources if s["metric"] == "cpu_usage")
    assert over_src["data_source"] == "invalid_slo_rejected"
    assert over_src.get("validation_error")


def test_api_blocks_approval_for_conflicted_and_insufficient_packages() -> None:
    with TestClient(app) as client:
        headers = _register_and_login_admin(client, "audit_api@rootcause.local")

        # 1. Conflicting evidence incident -> saved & package built
        conflict_rep = _make_incident(
            "INC-API-CONF",
            conflicting_signals=["App reports pool exhausted while DB reports 10% usage"],
        )
        repository.save_incident(conflict_rep)
        pkg_conf = approval_service.build_package(conflict_rep, persist=True)
        assert pkg_conf.approval_blocked is True

        # Attempt to approve through FastAPI route MUST return 409 Conflict
        resp_block = client.post(
            f"/api/v1/approvals/{conflict_rep.incident_id}/decision",
            json={"decision": "Approved – Not Executed", "comments": "Bypass attempt via API"},
            headers=headers,
        )
        assert resp_block.status_code == 409
        assert "evidence safety policy" in resp_block.json()["detail"].lower()

        # Verify Changes Requested IS permitted via API
        resp_chg = client.post(
            f"/api/v1/approvals/{conflict_rep.incident_id}/decision",
            json={"decision": "Changes Requested", "comments": "Resolve conflicting signals first."},
            headers=headers,
        )
        assert resp_chg.status_code == 200
        assert resp_chg.json()["approval_status"] == "Changes Requested"
        assert resp_chg.json()["execution_status"] == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"

        # 2. Insufficient evidence incident -> also blocked server-side via API
        weak_rep = _make_incident(
            "INC-API-WEAK",
            confidence=20,
            diagnosis_status="inconclusive",
            anomalies=[],
            logs=[],
        )
        repository.save_incident(weak_rep)
        pkg_weak = approval_service.build_package(weak_rep, persist=True)
        assert pkg_weak.approval_blocked is True

        resp_weak_block = client.post(
            f"/api/v1/approvals/{weak_rep.incident_id}/decision",
            json={"decision": "Approved – Not Executed", "comments": "Try approving weak evidence"},
            headers=headers,
        )
        assert resp_weak_block.status_code == 409


def test_normal_incident_matching_rollback_ids_and_valid_approval_no_exec() -> None:
    with TestClient(app) as client:
        headers = _register_and_login_admin(client, "audit_ok@rootcause.local")

        # Level 1 + Level 2 full workflow regression on db_connection_exhaustion
        for _ in range(3):
            res = run_incident_workflow(
                scenario_override=ScenarioType.DB_CONNECTION_EXHAUSTION.value,
                persist=True,
            )
        assert res.status == "incident_created"
        assert res.incident is not None
        assert res.approval_package is not None

        pkg = res.approval_package
        assert pkg.approval_blocked is False
        assert pkg.approval_status == ApprovalStatus.PENDING_APPROVAL
        assert pkg.execution_status == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"

        # Every recommendation has its own matching rollback assessment keyed by recommendation_id
        rec_ids = [r.recommendation_id for r in pkg.recommendations]
        rb_ids = [rb.recommendation_id for rb in pkg.per_recommendation_rollbacks]
        assert rec_ids == rb_ids
        assert len(rec_ids) >= 2

        # Valid human approval succeeds via API while keeping execution strictly disabled
        ok_resp = client.post(
            f"/api/v1/approvals/{res.incident.incident_id}/decision",
            json={"decision": "Approved – Not Executed", "comments": "Verified evidence and rollback plan."},
            headers=headers,
        )
        assert ok_resp.status_code == 200
        body = ok_resp.json()
        assert body["approval_status"] == "Approved – Not Executed"
        assert body["execution_status"] == "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"


def test_multiple_recommendations_independent_rollback_matching() -> None:
    report = _make_incident("INC-MULTI-RB")
    recs = [
        RemediationRecommendation(
            recommendation_id="REC-DEPLOY",
            title="Roll back deployment",
            problem_addressed="5xx regression",
            proposed_action="Roll back to previous release artifact",
            technical_explanation="Revert release",
            expected_outcome="5xx drops",
            business_impact="Restore UX",
            operational_impact="CI/CD rollout",
        ),
        RemediationRecommendation(
            recommendation_id="REC-STORAGE",
            title="Expand storage volume",
            problem_addressed="Disk full",
            proposed_action="Expand persistent volume attached to checkout-api",
            technical_explanation="Resize volume",
            expected_outcome="Free space restored",
            business_impact="Prevent write halt",
            operational_impact="Infra change",
        ),
        RemediationRecommendation(
            recommendation_id="REC-INVESTIGATE",
            title="Manual investigation only",
            problem_addressed="Unresolved signal",
            proposed_action="Do not modify infrastructure; collect logs",
            technical_explanation="Read-only",
            expected_outcome="Verified evidence",
            business_impact="Safe",
            operational_impact="Read-only",
            requires_manual_investigation=True,
        ),
    ]
    rbs = rollback_engine.build_all(report, recs)
    rb_map = {rb.recommendation_id: rb for rb in rbs}
    assert set(rb_map.keys()) == {"REC-DEPLOY", "REC-STORAGE", "REC-INVESTIGATE"}
    assert rb_map["REC-DEPLOY"].rollback_type == "deployment_rollback"
    assert rb_map["REC-DEPLOY"].rollback_applicable is True
    assert rb_map["REC-STORAGE"].rollback_type == "storage_expansion"
    assert rb_map["REC-STORAGE"].rollback_applicable is False
    assert rb_map["REC-INVESTIGATE"].rollback_type == "investigation_only"
    assert rb_map["REC-INVESTIGATE"].rollback_applicable is False
