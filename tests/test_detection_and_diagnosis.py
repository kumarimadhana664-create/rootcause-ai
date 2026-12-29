"""Unit and integration tests for anomaly detection, log correlation, diagnosis, and confidence."""

from __future__ import annotations

from backend.agents.evidence_agent import evidence_agent
from backend.agents.investigation_agent import investigation_agent
from backend.agents.monitoring_agent import monitoring_agent
from backend.agents.root_cause_agent import root_cause_agent
from backend.detection.anomaly_detector import anomaly_detector
from backend.monitoring.simulator import TelemetrySimulator
from backend.schemas import DataSourceType, LogEntry, MetricSample, ScenarioType


def test_normal_metrics_produce_no_anomalies() -> None:
    sim = TelemetrySimulator(seed=10)
    sample = sim.tick(ScenarioType.NORMAL)
    history = sim.get_history(60)
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    assert anomalies == []


def test_cpu_anomaly_detection() -> None:
    sim = TelemetrySimulator(seed=11)
    for _ in range(3):
        sample = sim.tick(ScenarioType.CPU_SPIKE)
    anomalies = anomaly_detector.detect(sample, sim.get_history(60), sensitivity="medium")
    names = {a.metric_name for a in anomalies}
    assert "cpu_usage" in names
    cpu_anom = next(a for a in anomalies if a.metric_name == "cpu_usage")
    assert cpu_anom.observed_value >= 80.0
    assert cpu_anom.severity.value in {"HIGH", "CRITICAL"}


def test_memory_anomaly_detection() -> None:
    sim = TelemetrySimulator(seed=12)
    for _ in range(4):
        sample = sim.tick(ScenarioType.MEMORY_INCREASE)
    anomalies = anomaly_detector.detect(sample, sim.get_history(60), sensitivity="medium")
    names = {a.metric_name for a in anomalies}
    assert "memory_usage" in names


def test_database_anomaly_detection_and_root_cause() -> None:
    sim = TelemetrySimulator(seed=13)
    for _ in range(4):
        sample = sim.tick(ScenarioType.DB_CONNECTION_EXHAUSTION)
    history = sim.get_history(60)
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    names = {a.metric_name for a in anomalies}
    assert "db_connection_usage_pct" in names
    assert "db_latency_ms" in names
    assert "api_response_time_ms" in names
    # Verify CPU and Memory remain normal in flagship scenario
    assert "cpu_usage" not in names
    assert "memory_usage" not in names

    snapshot, _ = monitoring_agent.run(sample_override=sample, history_override=history)
    findings, _ = investigation_agent.run(
        incident_id="INC-TESTDB",
        snapshot=snapshot,
        anomalies=anomalies,
        logs_override=sim.get_logs(20),
        events_override=sim.get_events(20),
    )
    diagnosis, _ = root_cause_agent.run(snapshot=snapshot, anomalies=anomalies, findings=findings)
    assert "connection pool exhaustion" in diagnosis.probable_root_cause.lower()
    assert "orders-db" in diagnosis.affected_service.lower() or "orders-db" in diagnosis.affected_component.lower()

    assessment, report, _ = evidence_agent.run(
        incident_id="INC-TESTDB",
        snapshot=snapshot,
        anomalies=anomalies,
        findings=findings,
        diagnosis=diagnosis,
        prior_executions=[],
    )
    assert assessment.confidence_score >= 75
    assert report.confirmed_observations
    assert report.alternative_possible_causes


def test_log_correlation_and_missing_evidence_lowers_confidence() -> None:
    sim = TelemetrySimulator(seed=14)
    sample = MetricSample(
        service="checkout-api",
        data_source=DataSourceType.REAL,
        scenario="live_prometheus",
        cpu_usage=29.0,
        memory_usage=46.0,
        disk_usage=51.0,
        network_traffic_mbps=110.0,
        network_latency_ms=4.0,
        api_response_time_ms=1450.0,
        http_error_rate_pct=0.4,
        db_latency_ms=15.0,
        db_connection_usage_pct=34.0,
    )
    history = sim.get_history(40) + [sample]
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    assert any(a.metric_name == "api_response_time_ms" for a in anomalies)

    snapshot, _ = monitoring_agent.run(sample_override=sample, history_override=history)
    # REAL mode with no logs/events: must NOT fabricate logs and must lower confidence
    findings, _ = investigation_agent.run(
        incident_id="INC-MISSING",
        snapshot=snapshot,
        anomalies=anomalies,
    )
    assert findings.related_logs == []
    assert any("no logs fabricated" in m.lower() or "zero log" in m.lower() for m in findings.unavailable_sources)

    diagnosis, _ = root_cause_agent.run(snapshot=snapshot, anomalies=anomalies, findings=findings)
    assessment, _report, _ = evidence_agent.run(
        incident_id="INC-MISSING",
        snapshot=snapshot,
        anomalies=anomalies,
        findings=findings,
        diagnosis=diagnosis,
        prior_executions=[],
    )
    assert assessment.confidence_score < 60
    assert len(assessment.missing_evidence) >= 2


def test_log_correlation_with_explicit_logs() -> None:
    sim = TelemetrySimulator(seed=15)
    sample = sim.tick(ScenarioType.DB_CONNECTION_EXHAUSTION)
    history = sim.get_history(40)
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    snapshot, _ = monitoring_agent.run(sample_override=sample, history_override=history)

    logs = [
        LogEntry(
            timestamp=sample.timestamp,
            service="checkout-api",
            level="ERROR",
            message="[SIMULATED] HikariPool-1 connection timeout after 1500ms",
            data_source=DataSourceType.SIMULATED,
        )
    ]
    findings, _ = investigation_agent.run(
        incident_id="INC-LOGS",
        snapshot=snapshot,
        anomalies=anomalies,
        logs_override=logs,
        events_override=[],
    )
    assert len(findings.related_logs) == 1
    assert "HikariPool-1" in findings.related_logs[0].message


def test_llm_invalid_incomplete_and_remediation_outputs_fall_back_safely(monkeypatch) -> None:
    from backend.agents.llm_provider import LLMProvider
    from backend.config import settings_manager
    import httpx

    provider = LLMProvider()
    assert provider._extract_json("not json at all") is None
    assert provider._extract_json('{"probable_root_cause": "abc"}') is None  # too short (<5)
    assert (
        provider._extract_json(
            '{"probable_root_cause": "DB pool exhaustion", "recommendations": ["Run systemctl restart postgres"]}'
        )
        is None
    )

    # Simulate an external LLM returning invalid JSON -> RootCauseDiagnosisAgent must fall back to deterministic
    settings_manager.update({"llm_provider": "openai", "llm_api_key": "sk-test-fake"})

    def _bad_post(*args, **kwargs):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Here is some invalid non-JSON text"}}]},
            request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
        )

    monkeypatch.setattr(LLMProvider, "_post_with_retry", staticmethod(_bad_post))
    sim = TelemetrySimulator(seed=16)
    for _ in range(4):
        sample = sim.tick(ScenarioType.DB_CONNECTION_EXHAUSTION)
    history = sim.get_history(60)
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    snapshot, _ = monitoring_agent.run(sample_override=sample, history_override=history)
    findings, _ = investigation_agent.run(
        incident_id="INC-LLMFALLBACK",
        snapshot=snapshot,
        anomalies=anomalies,
        logs_override=sim.get_logs(20),
        events_override=sim.get_events(20),
    )
    diagnosis, _ = root_cause_agent.run(snapshot=snapshot, anomalies=anomalies, findings=findings)
    assert diagnosis.reasoning_mode == "deterministic"
    assert diagnosis.llm_provider_used == "deterministic"
    assert "connection pool exhaustion" in diagnosis.probable_root_cause.lower()


def test_memory_increase_not_shadowed_by_mild_cpu_shift() -> None:
    """Regression: memory_increase must diagnose memory/heap pressure, not CPU saturation."""
    sim = TelemetrySimulator(seed=42)
    sim.set_scenario(ScenarioType.MEMORY_INCREASE)
    for _ in range(8):
        sample = sim.tick()
    history = sim.get_history(60)
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    snapshot, _ = monitoring_agent.run(sample_override=sample, history_override=history)
    findings, _ = investigation_agent.run(
        incident_id="INC-MEMREG",
        snapshot=snapshot,
        anomalies=anomalies,
        logs_override=sim.get_logs(20),
        events_override=sim.get_events(20),
    )
    diagnosis, _ = root_cause_agent.run(snapshot=snapshot, anomalies=anomalies, findings=findings)
    assert "memory" in diagnosis.probable_root_cause.lower() or "heap" in diagnosis.probable_root_cause.lower()


def test_api_latency_downstream_not_shadowed_by_mild_network_rtt() -> None:
    """Regression: api_latency_increase with downstream PSP logs must diagnose payment-gateway latency."""
    sim = TelemetrySimulator(seed=42)
    sim.set_scenario(ScenarioType.API_LATENCY_INCREASE)
    for _ in range(8):
        sample = sim.tick()
    history = sim.get_history(60)
    anomalies = anomaly_detector.detect(sample, history, sensitivity="medium")
    snapshot, _ = monitoring_agent.run(sample_override=sample, history_override=history)
    findings, _ = investigation_agent.run(
        incident_id="INC-APIREG",
        snapshot=snapshot,
        anomalies=anomalies,
        logs_override=sim.get_logs(20),
        events_override=sim.get_events(20),
    )
    diagnosis, _ = root_cause_agent.run(snapshot=snapshot, anomalies=anomalies, findings=findings)
    assert "downstream" in diagnosis.probable_root_cause.lower() or "payment-gateway" in diagnosis.probable_root_cause.lower()

