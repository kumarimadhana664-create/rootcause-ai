"""Agent 3: Investigation Agent — gathers read-only logs, events, health, and dependency context."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from backend.monitoring.simulator import SERVICE_DEPENDENCIES, simulator
from backend.schemas import (
    AgentExecutionRecord,
    AnomalyRecord,
    DataSourceType,
    EvidenceItem,
    InvestigationFindings,
    LogEntry,
    MonitoringSnapshot,
    ServiceHealth,
    SystemEvent,
    TimelineEntry,
    utc_now_iso,
)


def _within_window(ts_str: str, center: datetime, minutes: int = 5) -> bool:
    try:
        ts = datetime.fromisoformat(ts_str)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return abs(ts - center) <= timedelta(minutes=minutes)
    except ValueError:
        return True


class InvestigationAgent:
    """Investigates correlated logs, metrics, events, and service dependencies (READ-ONLY)."""

    name = "Investigation Agent"

    def run(
        self,
        incident_id: str,
        snapshot: MonitoringSnapshot,
        anomalies: list[AnomalyRecord],
        logs_override: list[LogEntry] | None = None,
        events_override: list[SystemEvent] | None = None,
    ) -> tuple[InvestigationFindings, AgentExecutionRecord]:
        t0 = time.perf_counter()
        data_source = snapshot.data_source
        unavailable_sources: list[str] = []

        try:
            snap_dt = datetime.fromisoformat(snapshot.timestamp)
            if snap_dt.tzinfo is None:
                snap_dt = snap_dt.replace(tzinfo=timezone.utc)
        except ValueError:
            snap_dt = datetime.now(timezone.utc)

        if logs_override is not None:
            raw_logs = list(logs_override)
        elif data_source == DataSourceType.SIMULATED:
            raw_logs = [
                l for l in simulator.get_logs(limit=40) if _within_window(l.timestamp, snap_dt, minutes=2)
            ]
        else:
            # In real Prometheus-only mode, do NOT fabricate logs!
            raw_logs = []
            unavailable_sources.append(
                "External application log stream not configured in Prometheus-only mode (no logs fabricated)."
            )

        if events_override is not None:
            raw_events = list(events_override)
        elif data_source == DataSourceType.SIMULATED:
            recent_events = [
                e for e in simulator.get_events(limit=40) if _within_window(e.timestamp, snap_dt, minutes=5)
            ]
            raw_events = recent_events + snapshot.monitoring_events
        else:
            raw_events = list(snapshot.monitoring_events)
            unavailable_sources.append(
                "Deployment changelog / Kubernetes event feed not connected in Prometheus-only mode."
            )

        # Filter logs around error/warn or recent window without fabricating any entries
        relevant_logs = [
            log for log in raw_logs if log.level in {"ERROR", "CRITICAL", "WARN"}
        ][-12:]
        if not relevant_logs and raw_logs:
            relevant_logs = raw_logs[-5:]
        if not raw_logs:
            unavailable_sources.append("Zero log entries retrieved for the incident window.")

        # Separate deployment events vs operational system events
        deployment_history = [e for e in raw_events if e.event_type == "deployment"][-5:]
        correlated_events = [
            e for e in raw_events if e.event_type not in {"baseline_verification", "scenario_selected"}
        ][-10:]

        primary_svc = snapshot.metrics.service
        if data_source == DataSourceType.SIMULATED:
            service_health: list[ServiceHealth] = simulator.get_service_health(snapshot.metrics)
            deps = SERVICE_DEPENDENCIES.get(primary_svc, [])
            dependency_chain = [primary_svc] + deps if deps else [primary_svc]
        else:
            service_health = [
                ServiceHealth(
                    service=primary_svc,
                    status="degraded" if anomalies else "healthy",
                    dependencies=[],
                    data_source=DataSourceType.REAL,
                    details="Derived solely from live Prometheus GET metrics.",
                )
            ]
            dependency_chain = [primary_svc]

        # Build chronological timeline from real/simulated observations
        timeline: list[TimelineEntry] = []
        for ev in correlated_events:
            timeline.append(
                TimelineEntry(
                    timestamp=ev.timestamp,
                    source=f"event:{ev.service}",
                    event=f"{ev.event_type}: {ev.description}",
                    severity="WARN",
                    data_source=ev.data_source,
                )
            )
        for log in relevant_logs:
            timeline.append(
                TimelineEntry(
                    timestamp=log.timestamp,
                    source=f"log:{log.service}",
                    event=f"[{log.level}] {log.message}",
                    severity=log.level,
                    data_source=log.data_source,
                )
            )
        for anom in anomalies:
            timeline.append(
                TimelineEntry(
                    timestamp=anom.detection_timestamp,
                    source=f"metric:{anom.metric_name}",
                    event=(
                        f"Anomaly detected: {anom.metric_name}={anom.observed_value}{anom.unit} "
                        f"(baseline {anom.expected_baseline}{anom.unit})"
                    ),
                    severity=anom.severity.value,
                    data_source=data_source,
                )
            )
        timeline.sort(key=lambda item: item.timestamp)

        # Build structured EvidenceItems
        evidence_items: list[EvidenceItem] = []
        for anom in anomalies:
            evidence_items.append(
                EvidenceItem(
                    source_type="metric",
                    summary=f"{anom.metric_name} abnormal ({anom.observed_value}{anom.unit})",
                    details=anom.explanation,
                    timestamp=anom.detection_timestamp,
                    data_source=data_source,
                    corroborates=True,
                )
            )
        for log in relevant_logs:
            evidence_items.append(
                EvidenceItem(
                    source_type="log",
                    summary=f"{log.service} {log.level} log",
                    details=log.message,
                    timestamp=log.timestamp,
                    data_source=log.data_source,
                    corroborates=log.level in {"WARN", "ERROR", "CRITICAL"},
                )
            )
        for ev in correlated_events:
            evidence_items.append(
                EvidenceItem(
                    source_type="event",
                    summary=f"{ev.service} {ev.event_type}",
                    details=ev.description,
                    timestamp=ev.timestamp,
                    data_source=ev.data_source,
                    corroborates=True,
                )
            )

        related_metrics = {
            "cpu_usage": snapshot.metrics.cpu_usage,
            "memory_usage": snapshot.metrics.memory_usage,
            "disk_usage": snapshot.metrics.disk_usage,
            "network_traffic_mbps": snapshot.metrics.network_traffic_mbps,
            "network_latency_ms": snapshot.metrics.network_latency_ms,
            "api_response_time_ms": snapshot.metrics.api_response_time_ms,
            "http_error_rate_pct": snapshot.metrics.http_error_rate_pct,
            "db_latency_ms": snapshot.metrics.db_latency_ms,
            "db_connection_usage_pct": snapshot.metrics.db_connection_usage_pct,
            "db_active_connections": snapshot.metrics.db_active_connections,
            "db_max_connections": snapshot.metrics.db_max_connections,
        }

        summary = (
            f"[{data_source.value}] Investigated {len(anomalies)} anomaly metric(s), "
            f"{len(relevant_logs)} log entries, {len(correlated_events)} correlated system events, "
            f"and {len(service_health)} service health records along dependency path "
            f"{' -> '.join(dependency_chain)}."
        )
        if unavailable_sources:
            summary += f" Missing sources noted: {len(unavailable_sources)}."

        findings_obj = InvestigationFindings(
            incident_id=incident_id,
            investigation_timestamp=utc_now_iso(),
            data_source=data_source,
            related_logs=relevant_logs,
            related_metrics=related_metrics,
            correlated_events=correlated_events,
            service_health=service_health,
            deployment_history=deployment_history,
            dependency_chain=dependency_chain,
            timeline=timeline,
            evidence_items=evidence_items,
            unavailable_sources=list(dict.fromkeys(unavailable_sources)),
            summary=summary,
        )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        record = AgentExecutionRecord(
            agent_name=self.name,
            current_task="Correlate read-only logs, metrics, events, and service dependencies",
            execution_status="completed",
            findings=summary,
            execution_timestamp=utc_now_iso(),
            duration_ms=duration_ms,
            output={
                "logs_examined": len(relevant_logs),
                "events_correlated": len(correlated_events),
                "dependency_chain": dependency_chain,
                "unavailable_sources": findings_obj.unavailable_sources,
            },
        )
        return findings_obj, record


investigation_agent = InvestigationAgent()
