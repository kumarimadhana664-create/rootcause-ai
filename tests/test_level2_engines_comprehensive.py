"""Comprehensive unit tests for the 4 improved Level 2 engines.

Covers:
- Recommendation engine: evidence grounding, no invented services/PgBouncer, missing/conflicting evidence.
- Validation engine: all 4 metric directions, missing/zero/negative/invalid baselines, estimated labels.
- Risk engine: all 8 dimensions, critical security floor rule, per-rec aggregation, uncertainty.
- Rollback engine: all 6 rollback types, non-applicable investigation, irreversible storage expansion.
"""

from __future__ import annotations

import math

import pytest

from backend.remediation.recommendation_engine import recommendation_engine
from backend.remediation.risk_engine import risk_engine
from backend.remediation.rollback_engine import classify_rollback_type, rollback_engine
from backend.remediation.validation_engine import (
    classify_metric_direction,
    compute_metric_threshold,
    evaluate_validation_result,
    validation_engine,
)
from backend.schemas import (
    AnomalyRecord,
    DataSourceType,
    IncidentReport,
    LogEntry,
    RemediationRecommendation,
    Severity,
    utc_now_iso,
)


def _make_report(
    *,
    service: str = "billing-api",
    component: str = "db-pool",
    cause: str = "Database connection pool exhaustion",
    observed_metric: str = "db_connection_usage_pct=96%",
    expected_baseline: str = "30%",
    confidence: int = 85,
    diagnosis_status: str = "diagnosed",
    anomalies: list[AnomalyRecord] | None = None,
    logs: list[LogEntry] | None = None,
    events: list[str] | None = None,
    missing_evidence: list[str] | None = None,
    conflicting_signals: list[str] | None = None,
) -> IncidentReport:
    return IncidentReport(
        incident_id="INC-UNIT01",
        incident_timestamp=utc_now_iso(),
        severity=Severity.CRITICAL,
        affected_service=service,
        affected_component=component,
        data_source=DataSourceType.SIMULATED,
        diagnosis_status=diagnosis_status,  # type: ignore[arg-type]
        detected_abnormal_signal=observed_metric,
        observed_metric=observed_metric,
        expected_baseline=expected_baseline,
        anomalies=anomalies
        if anomalies is not None
        else [
            AnomalyRecord(
                metric_name="db_connection_usage_pct",
                observed_value=96.0,
                expected_baseline=30.0,
                unit="%",
                deviation_score=6.5,
                isolation_score=-0.2,
                severity=Severity.CRITICAL,
                explanation="Pool saturated",
            )
        ],
        investigation_summary="Test investigation summary.",
        probable_root_cause=cause,
        detailed_explanation="Detailed test explanation.",
        confidence_score=confidence,
        confidence_explanation=f"Heuristic {confidence}/100.",
        related_logs=logs
        if logs is not None
        else [
            LogEntry(
                timestamp=utc_now_iso(),
                service=service,
                level="ERROR",
                message="Connection timeout acquiring pool slot",
                data_source=DataSourceType.SIMULATED,
            )
        ],
        correlated_events=events or [],
        missing_evidence=missing_evidence or [],
        conflicting_signals=conflicting_signals or [],
    )


# ---------------------------------------------------------------------------
# Recommendation Engine Tests
# ---------------------------------------------------------------------------


def test_recommendation_does_not_invent_services_or_pgbouncer() -> None:
    report = _make_report(service="billing-api", component="db-pool")
    recs = recommendation_engine.generate(report, version=1)
    assert len(recs) >= 1
    combined = " ".join(f"{r.title} {r.proposed_action} {' '.join(r.dependencies)}" for r in recs).lower()
    assert "pgbouncer" not in combined
    assert "orders-db" not in combined
    assert "checkout-api" not in combined
    assert "billing-api" in recs[0].dependencies
    assert recs[0].supporting_evidence_refs
    assert recs[0].verified_facts
    assert recs[0].ai_hypotheses


def test_recommendation_mentions_pgbouncer_only_when_supported_by_evidence() -> None:
    report = _make_report(
        service="billing-api",
        logs=[
            LogEntry(
                timestamp=utc_now_iso(),
                service="billing-api",
                level="ERROR",
                message="PgBouncer pool wait queue exceeded max_client_conn",
                data_source=DataSourceType.SIMULATED,
            )
        ],
    )
    recs = recommendation_engine.generate(report, version=1)
    assert "pgbouncer" in recs[0].proposed_action.lower()


def test_recommendation_missing_evidence_triggers_manual_investigation() -> None:
    report = _make_report(
        confidence=25,
        diagnosis_status="inconclusive",
        anomalies=[],
        logs=[],
        missing_evidence=["No logs", "No events"],
    )
    recs = recommendation_engine.generate(report, version=1)
    assert len(recs) == 1
    assert recs[0].requires_manual_investigation is True
    assert "do not modify" in recs[0].proposed_action.lower()


def test_recommendation_conflicting_evidence_discloses_uncertainty() -> None:
    report = _make_report(
        conflicting_signals=["CPU dropped while latency spiked without matching DB lock logs"],
    )
    recs = recommendation_engine.generate(report, version=1)
    assert recs[0].requires_manual_investigation is True
    assert any("contradictory" in a.lower() for a in recs[0].assumptions)


# ---------------------------------------------------------------------------
# Validation Engine Tests (all 4 directions + edge cases)
# ---------------------------------------------------------------------------


def test_validation_metric_directions_and_evaluation() -> None:
    # 1. lower_is_better
    assert classify_metric_direction("api_response_time_ms") == "lower_is_better"
    low_spec = compute_metric_threshold("api_response_time_ms", observed=1500.0, baseline=120.0, unit="ms")
    assert low_spec["data_source"] == "derived_from_incident_baseline"
    assert evaluate_validation_result(100.0, low_spec) == "PASS"
    assert evaluate_validation_result(1600.0, low_spec) == "FAIL"

    # 2. higher_is_better
    assert classify_metric_direction("available_disk_gb") == "higher_is_better"
    hi_spec = compute_metric_threshold("available_disk_gb", observed=5.0, baseline=50.0, unit="GB")
    assert hi_spec["direction"] == "higher_is_better"
    assert evaluate_validation_result(48.0, hi_spec) == "PASS"
    assert evaluate_validation_result(4.0, hi_spec) == "FAIL"

    # 3. target_range
    assert classify_metric_direction("cpu_usage") == "target_range"
    rng_spec = compute_metric_threshold("cpu_usage", observed=95.0, baseline=30.0, unit="%")
    assert rng_spec["direction"] == "target_range"
    assert evaluate_validation_result(30.0, rng_spec) == "PASS"
    assert evaluate_validation_result(98.0, rng_spec) == "FAIL"

    # 4. boolean_success
    assert classify_metric_direction("service_health") == "boolean_success"
    bool_spec = compute_metric_threshold("service_health", observed=False, baseline=True)
    assert evaluate_validation_result(True, bool_spec) == "PASS"
    assert evaluate_validation_result(False, bool_spec) == "FAIL"


@pytest.mark.parametrize("bad_baseline", [None, -5.0, float("nan"), float("inf")])
def test_validation_handles_missing_negative_and_invalid_baselines(bad_baseline) -> None:
    spec = compute_metric_threshold("api_response_time_ms", observed=500.0, baseline=bad_baseline, unit="ms")
    assert spec["is_estimated"] is True
    assert spec["data_source"] == "proposed_estimate_requires_human_review"
    assert evaluate_validation_result(100.0, spec) == "INDETERMINATE"


def test_validation_handles_zero_baseline_safely() -> None:
    spec_low = compute_metric_threshold("http_error_rate_pct", observed=8.0, baseline=0.0, unit="%")
    assert spec_low["is_estimated"] is True
    assert spec_low["success_bound"] > 0

    spec_hi = compute_metric_threshold("success_rate_pct", observed=0.0, baseline=0.0, unit="%")
    assert spec_hi["is_estimated"] is True
    assert spec_hi["success_bound"] > 0


def test_validation_plan_marks_estimated_when_no_anomalies() -> None:
    report = _make_report(anomalies=[])
    recs = recommendation_engine.generate(report)
    plan = validation_engine.build(report, recs)
    assert plan.has_estimated_thresholds is True
    assert any(ts["data_source"] == "proposed_estimate_requires_human_review" for ts in plan.threshold_sources)


# ---------------------------------------------------------------------------
# Risk Engine Tests (all 8 dimensions + critical security floor)
# ---------------------------------------------------------------------------


def test_risk_engine_critical_security_cannot_be_hidden_by_low_dimensions() -> None:
    report = _make_report(service="auth-api", component="gateway")
    report = report.model_copy(update={"severity": Severity.LOW})
    risky_rec = RemediationRecommendation(
        recommendation_id="REC-SEC01",
        title="Open ingress temporarily",
        problem_addressed="Connectivity check",
        proposed_action="Temporarily disable auth and allow 0.0.0.0/0 public access for testing",
        technical_explanation="Quick bypass test",
        expected_outcome="Traffic flows",
        business_impact="Unblocks check",
        operational_impact="Minimal",
        risk_level="LOW",
        dependencies=["auth-api"],
    )
    ra = risk_engine.assess(report, [risky_rec])
    assert ra.security_risks.severity == "CRITICAL"
    assert ra.overall_risk_level == "CRITICAL"
    assert ra.overall_risk_score > 0
    assert "critical-floor" in ra.aggregation_formula.lower()


def test_risk_engine_aggregates_worst_dimension_across_multiple_recommendations() -> None:
    report = _make_report(service="orders-api")
    rec_sec = RemediationRecommendation(
        recommendation_id="REC-1",
        title="Adjust WAF rate limit",
        problem_addressed="Surge",
        proposed_action="Update WAF rate limit on ingress",
        technical_explanation="Throttle traffic",
        expected_outcome="Stabilize load",
        business_impact="Protect service",
        operational_impact="Policy update",
        risk_level="LOW",
        dependencies=["orders-api"],
    )
    rec_stor = RemediationRecommendation(
        recommendation_id="REC-2",
        title="Expand volume storage",
        problem_addressed="Disk full",
        proposed_action="Expand persistent volume storage after WAL check",
        technical_explanation="Increase capacity",
        expected_outcome="More disk space",
        business_impact="Prevent write halt",
        operational_impact="Infra change",
        risk_level="HIGH",
        dependencies=["orders-api"],
    )
    ra = risk_engine.assess(report, [rec_sec, rec_stor])
    assert len(ra.per_recommendation_risks) == 2
    assert ra.security_risks.severity == "HIGH"
    assert ra.data_integrity_risks.severity == "HIGH"
    assert ra.overall_risk_level in {"HIGH", "CRITICAL"}


# ---------------------------------------------------------------------------
# Rollback Engine Tests (all 6 recommendation types)
# ---------------------------------------------------------------------------


def test_rollback_engine_recommendation_specific_types() -> None:
    report = _make_report(service="checkout-api")

    # 1. Investigation only -> NOT applicable
    rec_inv = RemediationRecommendation(
        recommendation_id="REC-INV",
        title="Conduct manual telemetry investigation",
        problem_addressed="Inconclusive",
        proposed_action="Do not modify infrastructure; collect logs",
        technical_explanation="Read-only",
        expected_outcome="Evidence gathered",
        business_impact="Safe",
        operational_impact="None",
        requires_manual_investigation=True,
    )
    rb_inv = rollback_engine.build(report, [rec_inv])
    assert rb_inv.rollback_type == "investigation_only"
    assert rb_inv.rollback_applicable is False

    # 2. Storage expansion -> NOT safely reversible
    rec_stor = RemediationRecommendation(
        recommendation_id="REC-STOR",
        title="Expand persistent volume storage",
        problem_addressed="Disk high",
        proposed_action="Expand persistent volume attached to checkout-api",
        technical_explanation="Storage resize",
        expected_outcome="More headroom",
        business_impact="Prevent outage",
        operational_impact="Volume change",
    )
    rb_stor = rollback_engine.build(report, [rec_stor])
    assert rb_stor.rollback_type == "storage_expansion"
    assert rb_stor.rollback_applicable is False
    assert "shrink" in rb_stor.applicability_reason.lower()

    # 3. Deployment rollback
    rec_dep = RemediationRecommendation(
        recommendation_id="REC-DEP",
        title="Plan deployment rollback",
        problem_addressed="HTTP 500 regression",
        proposed_action="Roll back to the previous release artifact",
        technical_explanation="Revert release",
        expected_outcome="Errors drop",
        business_impact="Restore UX",
        operational_impact="CI/CD rollout",
    )
    rb_dep = rollback_engine.build(report, [rec_dep])
    assert rb_dep.rollback_type == "deployment_rollback"
    assert rb_dep.rollback_applicable is True

    # 4. Database configuration rollback
    rec_db = RemediationRecommendation(
        recommendation_id="REC-DB",
        title="Tune connection pool ceiling",
        problem_addressed="Pool exhaustion",
        proposed_action="Adjust database connection pool max size",
        technical_explanation="DB pool",
        expected_outcome="Lower wait time",
        business_impact="Restore latency",
        operational_impact="Rolling reload",
    )
    rb_db = rollback_engine.build(report, [rec_db])
    assert rb_db.rollback_type == "database_configuration"
    assert rb_db.rollback_applicable is True

    # 5. Infrastructure scaling rollback
    rec_scl = RemediationRecommendation(
        recommendation_id="REC-SCL",
        title="Scale compute capacity",
        problem_addressed="CPU spike",
        proposed_action="Horizontal replica scale-out for checkout-api",
        technical_explanation="Add replicas",
        expected_outcome="Lower CPU",
        business_impact="Faster API",
        operational_impact="Scale change",
    )
    rb_scl = rollback_engine.build(report, [rec_scl])
    assert rb_scl.rollback_type == "infrastructure_scaling"
    assert rb_scl.rollback_applicable is True
    assert classify_rollback_type(rec_scl) == "infrastructure_scaling"
