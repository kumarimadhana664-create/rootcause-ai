"""Agent 1: Monitoring Agent — collects live or simulated telemetry and detects behavior shifts."""

from __future__ import annotations

import time
import uuid

from backend.config import settings_manager
from backend.database.repository import repository
from backend.monitoring.prometheus_client import prometheus_client
from backend.monitoring.simulator import simulator
from backend.schemas import (
    AgentExecutionRecord,
    DataSourceType,
    MetricSample,
    MonitoringSnapshot,
    SystemEvent,
    utc_now_iso,
)


class MonitoringAgent:
    """Continuously collects system metrics from simulated or GET-only Prometheus sources."""

    name = "Monitoring Agent"

    def run(
        self,
        scenario_override: str | None = None,
        sample_override: MetricSample | None = None,
        history_override: list[MetricSample] | None = None,
    ) -> tuple[MonitoringSnapshot, AgentExecutionRecord]:
        t0 = time.perf_counter()
        cfg = settings_manager.get()
        prom_status = "disabled (SIMULATED mode)"
        events: list[SystemEvent] = []

        if sample_override is not None:
            latest = sample_override
            history = list(history_override) if history_override is not None else []
            if not history or history[-1].timestamp != latest.timestamp:
                history.append(latest)
            data_source = latest.data_source
            prom_status = "injected_test_snapshot"
        elif cfg.monitoring_mode == "prometheus":
            prom_sample, prom_msg = prometheus_client.collect_metrics()
            if prom_sample is not None:
                latest = prom_sample
                real_history = repository.list_metric_snapshots(limit=60, data_source=DataSourceType.REAL)
                history = real_history + [latest]
                data_source = DataSourceType.REAL
                prom_status = prom_msg
            else:
                # Required graceful fallback to simulator if Prometheus is unavailable
                latest = simulator.tick(scenario_override=scenario_override)
                history = simulator.get_history(60)
                data_source = DataSourceType.SIMULATED
                prom_status = f"{prom_msg} -> fallback to SIMULATED"
                events.append(
                    SystemEvent(
                        timestamp=utc_now_iso(),
                        service="monitoring-agent",
                        event_type="prometheus_fallback",
                        description=prom_status,
                        data_source=DataSourceType.SIMULATED,
                    )
                )
        else:
            latest = simulator.tick(scenario_override=scenario_override)
            history = simulator.get_history(60)
            data_source = DataSourceType.SIMULATED

        behavior_changes = self._detect_behavior_changes(latest, history[:-1])
        for msg in behavior_changes:
            events.append(
                SystemEvent(
                    timestamp=latest.timestamp,
                    service=latest.service,
                    event_type="behavior_shift",
                    description=msg,
                    data_source=data_source,
                )
            )

        snapshot = MonitoringSnapshot(
            snapshot_id=f"snap-{uuid.uuid4().hex[:8]}",
            timestamp=latest.timestamp,
            data_source=data_source,
            scenario=latest.scenario,
            metrics=latest,
            history=history,
            behavior_changes=behavior_changes,
            monitoring_events=events,
            prometheus_status=prom_status,
        )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        findings = (
            f"Collected {data_source.value} telemetry for {latest.service}: "
            f"CPU={latest.cpu_usage}%, Mem={latest.memory_usage}%, "
            f"API p95={latest.api_response_time_ms}ms, DB conn={latest.db_connection_usage_pct}%, "
            f"DB latency={latest.db_latency_ms}ms, 5xx={latest.http_error_rate_pct}%."
        )
        if behavior_changes:
            findings += f" Detected {len(behavior_changes)} behavior shift(s)."

        record = AgentExecutionRecord(
            agent_name=self.name,
            current_task="Collect metrics and detect behavioral shifts",
            execution_status="completed",
            findings=findings,
            execution_timestamp=utc_now_iso(),
            duration_ms=duration_ms,
            output={
                "snapshot_id": snapshot.snapshot_id,
                "data_source": data_source.value,
                "service": latest.service,
                "scenario": latest.scenario,
                "prometheus_status": prom_status,
                "behavior_changes": behavior_changes,
            },
        )
        return snapshot, record

    @staticmethod
    def _detect_behavior_changes(current: MetricSample, prior: list[MetricSample]) -> list[str]:
        if len(prior) < 3:
            return []
        recent = prior[-5:]
        changes: list[str] = []
        checks = [
            ("cpu_usage", "%", 18.0),
            ("memory_usage", "%", 12.0),
            ("disk_usage", "%", 10.0),
            ("api_response_time_ms", "ms", 180.0),
            ("db_latency_ms", "ms", 50.0),
            ("db_connection_usage_pct", "%", 25.0),
            ("http_error_rate_pct", "%", 2.0),
            ("network_latency_ms", "ms", 15.0),
        ]
        for field, unit, min_jump in checks:
            prev_vals = [v for p in recent if (v := getattr(p, field)) is not None]
            curr_val = getattr(current, field)
            if not prev_vals or curr_val is None:
                continue
            avg_prev = sum(prev_vals) / len(prev_vals)
            if curr_val - avg_prev >= min_jump:
                changes.append(
                    f"[{current.data_source.value}] {field} shifted +{curr_val - avg_prev:.1f}{unit} "
                    f"(from {avg_prev:.1f}{unit} to {curr_val:.1f}{unit})"
                )
        return changes


monitoring_agent = MonitoringAgent()
