"""Agent 2: Anomaly Detection Agent — evaluates telemetry against baselines and Isolation Forest."""

from __future__ import annotations

import time

from backend.config import settings_manager
from backend.detection.anomaly_detector import anomaly_detector
from backend.schemas import (
    AgentExecutionRecord,
    AnomalyRecord,
    MonitoringSnapshot,
    utc_now_iso,
)


class AnomalyDetectionAgent:
    """Analyses incoming monitoring snapshots for abnormal patterns and assigns severities."""

    name = "Anomaly Detection Agent"

    def run(
        self,
        snapshot: MonitoringSnapshot,
    ) -> tuple[list[AnomalyRecord], AgentExecutionRecord]:
        t0 = time.perf_counter()
        cfg = settings_manager.get()

        anomalies = anomaly_detector.detect(
            current=snapshot.metrics,
            history=snapshot.history,
            sensitivity=cfg.anomaly_sensitivity,
        )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if anomalies:
            top = anomalies[0]
            findings = (
                f"Detected {len(anomalies)} anomaly signal(s) (sensitivity={cfg.anomaly_sensitivity}). "
                f"Primary: {top.metric_name}={top.observed_value}{top.unit} vs baseline "
                f"{top.expected_baseline}{top.unit} [{top.severity.value}]."
            )
        else:
            findings = (
                f"All metrics within expected baseline (sensitivity={cfg.anomaly_sensitivity}). "
                "No incident warranted."
            )

        record = AgentExecutionRecord(
            agent_name=self.name,
            current_task="Evaluate statistical baselines and Isolation Forest outliers",
            execution_status="completed",
            findings=findings,
            execution_timestamp=utc_now_iso(),
            duration_ms=duration_ms,
            output={
                "anomaly_count": len(anomalies),
                "sensitivity": cfg.anomaly_sensitivity,
                "anomalies": [a.model_dump() for a in anomalies],
            },
        )
        return anomalies, record


anomaly_agent = AnomalyDetectionAgent()
