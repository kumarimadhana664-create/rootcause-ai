"""Unit tests for Root Cause Agent LLM timeout/retry/error resilience and Evidence Agent partial evaluation."""

from __future__ import annotations

import logging

import httpx
import pytest

from backend.agents.evidence_agent import evidence_agent
from backend.agents.investigation_agent import investigation_agent
from backend.agents.llm_provider import LLMProvider, LLMRequestError
from backend.agents.monitoring_agent import monitoring_agent
from backend.agents.root_cause_agent import root_cause_agent
from backend.config import settings_manager
from backend.detection.anomaly_detector import anomaly_detector
from backend.monitoring.simulator import TelemetrySimulator
from backend.schemas import (
    AnomalyRecord,
    DataSourceType,
    InvestigationFindings,
    LogEntry,
    MetricSample,
    MonitoringSnapshot,
    RootCauseDiagnosis,
    ScenarioType,
    Severity,
    SystemEvent,
    utc_now_iso,
)


def test_default_llm_and_agent_timeouts_support_retries() -> None:
    cfg = settings_manager.get()
    assert cfg.llm_timeout_seconds >= 30.0
    assert cfg.agent_timeout_seconds > cfg.llm_timeout_seconds


def test_post_with_retry_recovers_after_timeout_with_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[float] = []
    sleeps: list[float] = []
    monkeypatch.setattr("backend.agents.llm_provider.time.sleep", lambda s: sleeps.append(s))

    def _fake_post(self, url, headers=None, json=None):
        calls.append(self.timeout.read)
        if len(calls) == 1:
            raise httpx.ReadTimeout("simulated slow LLM")
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", _fake_post)
    resp = LLMProvider._post_with_retry(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": "Bearer secret"},
        json_body={"model": "gpt-4o-mini"},
        timeout=30.0,
        max_retries=2,
        base_backoff_seconds=0.5,
    )
    assert resp.status_code == 200
    assert len(calls) == 2
    assert sleeps == [0.5]


@pytest.mark.parametrize("status_code,expected_category", [(401, "auth_error"), (403, "auth_error"), (400, "bad_request")])
def test_permanent_http_errors_are_never_retried(
    monkeypatch: pytest.MonkeyPatch, status_code: int, expected_category: str
) -> None:
    call_count = 0
    sleeps: list[float] = []
    monkeypatch.setattr("backend.agents.llm_provider.time.sleep", lambda s: sleeps.append(s))

    def _fake_post(self, url, headers=None, json=None):
        nonlocal call_count
        call_count += 1
        return httpx.Response(status_code, json={"error": "permanent"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", _fake_post)
    with pytest.raises(LLMRequestError) as exc_info:
        LLMProvider._post_with_retry(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": "Bearer top-secret-key"},
            json_body={"model": "gpt-4o-mini"},
            timeout=30.0,
            max_retries=2,
            base_backoff_seconds=0.5,
        )
    assert exc_info.value.category == expected_category
    assert call_count == 1
    assert sleeps == []


@pytest.mark.parametrize("status_code", [429, 503])
def test_transient_http_errors_retry_with_exponential_backoff_and_recover(
    monkeypatch: pytest.MonkeyPatch, status_code: int
) -> None:
    call_count = 0
    sleeps: list[float] = []
    monkeypatch.setattr("backend.agents.llm_provider.time.sleep", lambda s: sleeps.append(s))

    def _fake_post(self, url, headers=None, json=None):
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            return httpx.Response(status_code, json={"error": "transient"}, request=httpx.Request("POST", url))
        return httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", _fake_post)
    resp = LLMProvider._post_with_retry(
        "https://api.openai.com/v1/chat/completions",
        json_body={"model": "gpt-4o-mini"},
        timeout=30.0,
        max_retries=2,
        base_backoff_seconds=0.5,
    )
    assert resp.status_code == 200
    assert call_count == 3
    assert sleeps == [0.5, 1.0]


def test_root_cause_agent_handles_llm_timeout_without_crashing_or_leaking_key(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret_key = "sk-do-not-log-this-secret-99999"
    settings_manager.update(
        {
            "llm_provider": "openai",
            "llm_api_key": secret_key,
            "llm_model": "gpt-4o-mini",
            "llm_timeout_seconds": 5.0,
            "llm_max_retries": 2,
        }
    )

    def _always_timeout(*args, **kwargs):
        raise LLMRequestError(
            "LLM request timed out after 5000 ms.",
            category="timeout",
            retry_count=2,
        )

    monkeypatch.setattr(LLMProvider, "_post_with_retry", staticmethod(_always_timeout))

    sim = TelemetrySimulator(seed=21)
    for _ in range(4):
        sample = sim.tick(ScenarioType.DB_CONNECTION_EXHAUSTION)
    history = sim.get_history(60)
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    snapshot, _ = monitoring_agent.run(sample_override=sample, history_override=history)
    findings, _ = investigation_agent.run(
        incident_id="INC-TIMEOUT",
        snapshot=snapshot,
        anomalies=anomalies,
        logs_override=sim.get_logs(20),
        events_override=sim.get_events(20),
    )

    with caplog.at_level(logging.WARNING, logger="backend.agents.llm_provider"):
        diagnosis, record = root_cause_agent.run(snapshot=snapshot, anomalies=anomalies, findings=findings)

    assert diagnosis.reasoning_mode == "deterministic"
    assert record.execution_status == "completed"
    assert record.retry_count == 2
    assert record.model_name == "gpt-4o-mini"
    assert record.data_source == "FALLBACK"
    assert record.failure_reason and "timed out" in record.failure_reason.lower()
    assert record.output["llm_error_category"] == "timeout"
    assert secret_key not in caplog.text
    assert secret_key not in record.findings


def test_evidence_agent_preserves_valid_evidence_and_flags_partial_fallback() -> None:
    now = utc_now_iso()
    sample = MetricSample(
        timestamp=now,
        service="checkout-api",
        data_source=DataSourceType.REAL,
        scenario="live_prometheus",
        api_response_time_ms=1400.0,
    )
    snapshot = MonitoringSnapshot(
        snapshot_id="snap-1",
        timestamp=now,
        data_source=DataSourceType.REAL,
        scenario="live_prometheus",
        metrics=sample,
    )
    anomalies = [
        AnomalyRecord(
            metric_name="api_response_time_ms",
            observed_value=1400.0,
            expected_baseline=120.0,
            unit="ms",
            severity=Severity.HIGH,
            explanation="High API latency",
        ),
        AnomalyRecord(
            metric_name="",  # malformed record must be dropped safely
            observed_value=0.0,
            expected_baseline=0.0,
            unit="",
            severity=Severity.LOW,
            explanation="Malformed",
        ),
    ]
    findings = InvestigationFindings(
        incident_id="INC-PARTIAL",
        data_source=DataSourceType.REAL,
        related_logs=[],  # missing logs -> partial/fallback
        correlated_events=[
            SystemEvent(
                timestamp=now,
                service="checkout-api",
                event_type="latency_alert",
                description="High latency alert fired",
                data_source=DataSourceType.REAL,
            )
        ],
        unavailable_sources=["Application log stream unavailable"],
        summary="Partial findings",
    )
    diagnosis = RootCauseDiagnosis(
        affected_service="checkout-api",
        affected_component="API Pipeline",
        probable_root_cause="API latency degradation",
        symptom_vs_cause="Latency elevated",
        detailed_explanation="Missing logs",
    )

    assessment, report, record = evidence_agent.run(
        incident_id="INC-PARTIAL",
        snapshot=snapshot,
        anomalies=anomalies,
        findings=findings,
        diagnosis=diagnosis,
        prior_executions=[],
    )

    assert assessment.data_source == "FALLBACK"
    assert record.data_source == "FALLBACK"
    assert report.investigation_status == "partial"
    assert any("api_response_time_ms" in item for item in assessment.evidence_collected)
    assert assessment.evidence_evaluated == assessment.evidence_collected
    assert any("Application log stream unavailable" in s for s in assessment.failed_evidence_sources)
    assert any("malformed anomaly" in s.lower() for s in assessment.failed_evidence_sources)
    assert assessment.fallback_reason is not None
    assert assessment.missing_evidence
    assert assessment.confidence_score < 60
    assert len(report.anomalies) == 1  # malformed anomaly excluded


def test_timeout_budget_calculation_and_deadline_enforcement(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = settings_manager.get()
    # Default: 30s * 3 attempts + (0.5 + 1.0)s backoff = 91.5s worst case; deadline capped at 90 * 0.9 = 81.0s
    assert cfg.llm_timeout_seconds == 30.0
    assert cfg.agent_timeout_seconds == 90.0
    assert cfg.worst_case_llm_duration_seconds() == 91.5
    assert cfg.effective_llm_deadline_seconds() == 81.0

    # Verify bounded deadline stops retries early when time budget is exhausted
    monotonic_vals = iter([0.0, 0.0, 0.98, 1.0, 1.0])
    monkeypatch.setattr("backend.agents.llm_provider.time.monotonic", lambda: next(monotonic_vals))
    monkeypatch.setattr("backend.agents.llm_provider.time.sleep", lambda _s: None)

    calls = 0

    def _always_slow(self, url, headers=None, json=None):
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(httpx.Client, "post", _always_slow)
    with pytest.raises(LLMRequestError) as exc_info:
        LLMProvider._post_with_retry(
            "https://api.openai.com/v1/chat/completions",
            json_body={"model": "gpt-4o-mini"},
            timeout=30.0,
            max_retries=2,
            base_backoff_seconds=0.5,
            total_deadline_seconds=1.0,
        )
    assert exc_info.value.category == "deadline_exceeded"
    assert calls == 1


def test_upstream_root_cause_failure_propagates_to_evidence_agent() -> None:
    from backend.schemas import AgentExecutionRecord

    now = utc_now_iso()
    sample = MetricSample(
        timestamp=now,
        service="checkout-api",
        data_source=DataSourceType.SIMULATED,
        scenario="db_connection_exhaustion",
        db_connection_usage_pct=96.0,
        db_latency_ms=420.0,
        api_response_time_ms=1600.0,
    )
    snapshot = MonitoringSnapshot(
        snapshot_id="snap-up",
        timestamp=now,
        data_source=DataSourceType.SIMULATED,
        scenario="db_connection_exhaustion",
        metrics=sample,
    )
    anomalies = [
        AnomalyRecord(
            metric_name="db_connection_usage_pct",
            observed_value=96.0,
            expected_baseline=30.0,
            unit="%",
            severity=Severity.CRITICAL,
            explanation="Pool exhausted",
        )
    ]
    findings = InvestigationFindings(
        incident_id="INC-UPSTREAM",
        data_source=DataSourceType.SIMULATED,
        related_logs=[
            LogEntry(
                timestamp=now,
                service="checkout-api",
                level="ERROR",
                message="HikariPool timeout",
                data_source=DataSourceType.SIMULATED,
            )
        ],
        summary="Collected DB pool logs.",
    )
    diagnosis = RootCauseDiagnosis(
        affected_service="checkout-api",
        affected_component="unknown",
        probable_root_cause="Root Cause Agent timed out after 90.0s.",
        symptom_vs_cause="Unable to distinguish symptom from cause due to timeout.",
        detailed_explanation="Upstream timeout.",
    )
    failed_upstream = AgentExecutionRecord(
        agent_name="Root Cause Diagnosis Agent",
        current_task="Diagnose root cause",
        execution_status="timed_out",
        findings="Root Cause Agent timed out after 90.0s.",
        failure_reason="Agent execution timed out after 90.0s.",
        data_source="FALLBACK",
    )

    assessment, report, record = evidence_agent.run(
        incident_id="INC-UPSTREAM",
        snapshot=snapshot,
        anomalies=anomalies,
        findings=findings,
        diagnosis=diagnosis,
        prior_executions=[failed_upstream],
    )

    # Distinguish agent execution status vs investigation completeness
    assert record.execution_status == "completed"
    assert report.investigation_status == "partial"
    assert assessment.data_source == "FALLBACK"
    assert any("Root Cause Diagnosis Agent" in s and "timed_out" in s for s in assessment.failed_evidence_sources)
    assert assessment.fallback_reason and "timed out" in assessment.fallback_reason.lower()
