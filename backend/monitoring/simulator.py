"""Realistic live telemetry simulator for ROOTCAUSE AI.

All data emitted by this module is explicitly tagged DataSourceType.SIMULATED.
Supports normal baseline telemetry and 8 abnormal incident scenarios, including
the flagship database connection pool exhaustion scenario.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any

import numpy as np

from backend.schemas import (
    DataSourceType,
    LogEntry,
    MetricSample,
    ScenarioType,
    ServiceHealth,
    SystemEvent,
)


SERVICE_DEPENDENCIES: dict[str, list[str]] = {
    "api-gateway": ["checkout-api", "auth-service"],
    "checkout-api": ["orders-db", "redis-cache", "payment-gateway", "auth-service"],
    "auth-service": ["users-db", "redis-cache"],
    "payment-gateway": ["external-psp"],
    "orders-db": [],
    "users-db": [],
    "redis-cache": [],
}

SCENARIO_DESCRIPTIONS: dict[str, str] = {
    ScenarioType.NORMAL.value: "Normal baseline operation across all services",
    ScenarioType.CPU_SPIKE.value: "CPU usage spike on checkout-api compute workers",
    ScenarioType.MEMORY_INCREASE.value: "Sustained memory leak growth in checkout-api JVM/worker heap",
    ScenarioType.DB_CONNECTION_EXHAUSTION.value: (
        "Database connection pool exhaustion: normal CPU/memory, rising DB connections, DB latency, and API latency"
    ),
    ScenarioType.API_LATENCY_INCREASE.value: "API response time degradation from downstream payment gateway slowness",
    ScenarioType.HTTP_500_SPIKE.value: "HTTP 500 internal server error burst following configuration change",
    ScenarioType.DISK_ANOMALY.value: "Rapid disk utilization surge on orders-db volume",
    ScenarioType.NETWORK_LATENCY_INCREASE.value: "Cross-AZ network latency increase impacting service RPC calls",
    ScenarioType.CORRELATED_MULTI_ANOMALY.value: "Multiple correlated anomalies under heavy traffic surge",
}


class TelemetrySimulator:
    """Stateful continuous telemetry simulator producing metrics, logs, and events."""

    def __init__(self, seed: int = 42) -> None:
        self._lock = Lock()
        self._rng = np.random.default_rng(seed)
        self._scenario: ScenarioType = ScenarioType.NORMAL
        self._step: int = 0
        self._history: list[MetricSample] = []
        self._logs: list[LogEntry] = []
        self._events: list[SystemEvent] = []
        self._seed_baseline_history(count=30)

    def _seed_baseline_history(self, count: int = 30) -> None:
        """Populate realistic historical normal baseline points."""
        now = datetime.now(timezone.utc)
        self._history.clear()
        self._logs.clear()
        self._events.clear()
        for idx in range(count):
            ts = (now - timedelta(seconds=(count - idx) * 5)).isoformat()
            sample = self._generate_sample(ScenarioType.NORMAL, step=idx, timestamp=ts)
            self._history.append(sample)
        self._logs.append(
            LogEntry(
                timestamp=(now - timedelta(seconds=60)).isoformat(),
                service="checkout-api",
                level="INFO",
                message="[SIMULATED] Health check passed; connection pool utilization nominal (28/100)",
                data_source=DataSourceType.SIMULATED,
            )
        )
        self._events.append(
            SystemEvent(
                timestamp=(now - timedelta(minutes=25)).isoformat(),
                service="checkout-api",
                event_type="baseline_verification",
                description="[SIMULATED] Scheduled synthetic baseline verification completed without errors",
                data_source=DataSourceType.SIMULATED,
            )
        )

    def reset(self, scenario: ScenarioType | str = ScenarioType.NORMAL) -> None:
        with self._lock:
            self._scenario = ScenarioType(scenario)
            self._step = 0
            self._seed_baseline_history(count=30)

    def set_scenario(self, scenario: ScenarioType | str) -> ScenarioType:
        with self._lock:
            target = ScenarioType(scenario)
            if target != self._scenario:
                self._scenario = target
                self._step = 0
                now_iso = datetime.now(timezone.utc).isoformat()
                self._events.append(
                    SystemEvent(
                        timestamp=now_iso,
                        service="simulator-control",
                        event_type="scenario_selected",
                        description=f"[SIMULATED] Active demonstration scenario set to '{target.value}'",
                        data_source=DataSourceType.SIMULATED,
                    )
                )
            return self._scenario

    def get_scenario(self) -> ScenarioType:
        with self._lock:
            return self._scenario

    def _noise(self, scale: float) -> float:
        return float(self._rng.normal(0.0, scale))

    def _generate_sample(
        self,
        scenario: ScenarioType,
        step: int,
        timestamp: str | None = None,
    ) -> MetricSample:
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        ramp = min(1.0, (step + 1) / 4.0)

        # Normal baseline values
        cpu = max(5.0, min(99.0, 28.0 + self._noise(2.2)))
        memory = max(10.0, min(99.0, 46.0 + self._noise(1.8)))
        disk = max(10.0, min(99.0, 52.0 + self._noise(0.5)))
        network_traffic = max(5.0, 115.0 + self._noise(8.0))
        network_latency = max(1.0, 4.5 + self._noise(0.6))
        api_latency = max(20.0, 125.0 + self._noise(12.0))
        http_err = max(0.0, 0.25 + abs(self._noise(0.12)))
        db_latency = max(2.0, 14.0 + self._noise(2.5))
        db_conn_pct = max(5.0, min(100.0, 32.0 + self._noise(3.0)))
        service = "checkout-api"

        if scenario == ScenarioType.CPU_SPIKE:
            cpu = min(99.5, 72.0 + 24.0 * ramp + self._noise(1.5))
            api_latency = 260.0 + 180.0 * ramp + self._noise(15.0)
        elif scenario == ScenarioType.MEMORY_INCREASE:
            memory = min(98.5, 68.0 + 25.0 * ramp + self._noise(1.0))
            cpu = 36.0 + 8.0 * ramp + self._noise(2.0)
            api_latency = 190.0 + 110.0 * ramp + self._noise(10.0)
        elif scenario == ScenarioType.DB_CONNECTION_EXHAUSTION:
            # Flagship scenario: CPU and memory remain normal while DB pool saturates
            cpu = max(15.0, min(42.0, 29.5 + self._noise(2.0)))
            memory = max(35.0, min(56.0, 47.0 + self._noise(1.5)))
            db_conn_pct = min(100.0, 84.0 + 15.0 * ramp + abs(self._noise(0.8)))
            db_latency = 210.0 + 420.0 * ramp + abs(self._noise(18.0))
            api_latency = 920.0 + 1350.0 * ramp + abs(self._noise(45.0))
            http_err = 2.8 + 4.5 * ramp + abs(self._noise(0.4))
            service = "checkout-api"
        elif scenario == ScenarioType.API_LATENCY_INCREASE:
            api_latency = 780.0 + 920.0 * ramp + abs(self._noise(30.0))
            network_latency = 18.0 + 20.0 * ramp + abs(self._noise(2.0))
            service = "checkout-api"
        elif scenario == ScenarioType.HTTP_500_SPIKE:
            http_err = min(45.0, 9.5 + 18.0 * ramp + abs(self._noise(1.5)))
            api_latency = 310.0 + 140.0 * ramp + abs(self._noise(20.0))
            service = "checkout-api"
        elif scenario == ScenarioType.DISK_ANOMALY:
            disk = min(98.8, 86.0 + 10.5 * ramp + abs(self._noise(0.4)))
            db_latency = 55.0 + 75.0 * ramp + abs(self._noise(5.0))
            service = "orders-db"
        elif scenario == ScenarioType.NETWORK_LATENCY_INCREASE:
            network_latency = 65.0 + 115.0 * ramp + abs(self._noise(6.0))
            network_traffic = 285.0 + 140.0 * ramp + abs(self._noise(12.0))
            api_latency = 420.0 + 380.0 * ramp + abs(self._noise(25.0))
            service = "api-gateway"
        elif scenario == ScenarioType.CORRELATED_MULTI_ANOMALY:
            cpu = min(97.0, 74.0 + 19.0 * ramp + abs(self._noise(1.5)))
            memory = min(92.0, 72.0 + 16.0 * ramp + abs(self._noise(1.2)))
            db_conn_pct = min(99.0, 82.0 + 15.0 * ramp + abs(self._noise(1.0)))
            db_latency = 190.0 + 280.0 * ramp + abs(self._noise(15.0))
            api_latency = 850.0 + 950.0 * ramp + abs(self._noise(35.0))
            http_err = 5.5 + 7.5 * ramp + abs(self._noise(0.8))
            network_traffic = 340.0 + 180.0 * ramp + abs(self._noise(14.0))

        db_max = 100
        db_active = int(round((db_conn_pct / 100.0) * db_max))
        return MetricSample(
            timestamp=ts,
            service=service,
            data_source=DataSourceType.SIMULATED,
            scenario=scenario.value,
            cpu_usage=round(cpu, 2),
            memory_usage=round(memory, 2),
            disk_usage=round(disk, 2),
            network_traffic_mbps=round(network_traffic, 2),
            network_latency_ms=round(network_latency, 2),
            api_response_time_ms=round(api_latency, 2),
            http_error_rate_pct=round(http_err, 2),
            db_latency_ms=round(db_latency, 2),
            db_connection_usage_pct=round(db_conn_pct, 2),
            db_active_connections=db_active,
            db_max_connections=db_max,
        )

    def _emit_scenario_artifacts(self, sample: MetricSample) -> tuple[list[LogEntry], list[SystemEvent]]:
        """Generate realistic correlated logs and system events for a scenario tick."""
        now = datetime.fromisoformat(sample.timestamp)
        t_minus_20s = (now - timedelta(seconds=20)).isoformat()
        t_minus_10s = (now - timedelta(seconds=10)).isoformat()
        t_now = sample.timestamp
        sc = ScenarioType(sample.scenario)

        logs: list[LogEntry] = []
        events: list[SystemEvent] = []

        if sc == ScenarioType.NORMAL:
            logs.append(
                LogEntry(
                    timestamp=t_now,
                    service=sample.service,
                    level="INFO",
                    message=(
                        f"[SIMULATED] Request latency nominal ({sample.api_response_time_ms}ms), "
                        f"DB connections {sample.db_active_connections}/{sample.db_max_connections}"
                    ),
                    data_source=DataSourceType.SIMULATED,
                )
            )
        elif sc == ScenarioType.DB_CONNECTION_EXHAUSTION:
            logs.extend(
                [
                    LogEntry(
                        timestamp=t_minus_20s,
                        service="checkout-api",
                        level="WARN",
                        message=(
                            f"[SIMULATED] HikariPool-1 connection acquisition slow; "
                            f"active={sample.db_active_connections}/{sample.db_max_connections} "
                            f"({sample.db_connection_usage_pct}%)"
                        ),
                        data_source=DataSourceType.SIMULATED,
                    ),
                    LogEntry(
                        timestamp=t_minus_10s,
                        service="orders-db",
                        level="WARN",
                        message=(
                            f"[SIMULATED] High active backend count near max_connections=100; "
                            f"query wait latency={sample.db_latency_ms}ms"
                        ),
                        data_source=DataSourceType.SIMULATED,
                    ),
                    LogEntry(
                        timestamp=t_now,
                        service="checkout-api",
                        level="ERROR",
                        message=(
                            f"[SIMULATED] DatabaseTimeoutException: Timeout waiting for connection from pool "
                            f"after 1500ms; API p95={sample.api_response_time_ms}ms"
                        ),
                        data_source=DataSourceType.SIMULATED,
                    ),
                ]
            )
            events.extend(
                [
                    SystemEvent(
                        timestamp=t_minus_20s,
                        service="orders-db",
                        event_type="connection_pool_saturation",
                        description=(
                            f"[SIMULATED] Database connection pool reached {sample.db_connection_usage_pct}% "
                            f"of configured limit ({sample.db_max_connections})"
                        ),
                        data_source=DataSourceType.SIMULATED,
                    ),
                    SystemEvent(
                        timestamp=t_minus_10s,
                        service="checkout-api",
                        event_type="request_queue_buildup",
                        description="[SIMULATED] Worker threads waiting on database connection acquisition",
                        data_source=DataSourceType.SIMULATED,
                    ),
                ]
            )
        elif sc == ScenarioType.CPU_SPIKE:
            logs.append(
                LogEntry(
                    timestamp=t_now,
                    service="checkout-api",
                    level="ERROR",
                    message=(
                        f"[SIMULATED] Event-loop/worker thread saturation detected; "
                        f"CPU={sample.cpu_usage}%, GC pause overhead rising"
                    ),
                    data_source=DataSourceType.SIMULATED,
                )
            )
            events.append(
                SystemEvent(
                    timestamp=t_minus_10s,
                    service="checkout-api",
                    event_type="cpu_throttling",
                    description=f"[SIMULATED] Container CPU quota throttling triggered at {sample.cpu_usage}%",
                    data_source=DataSourceType.SIMULATED,
                )
            )
        elif sc == ScenarioType.MEMORY_INCREASE:
            logs.append(
                LogEntry(
                    timestamp=t_now,
                    service="checkout-api",
                    level="WARN",
                    message=(
                        f"[SIMULATED] Heap utilization climbed to {sample.memory_usage}%; "
                        "repeated major GC cycles failing to reclaim tenured objects"
                    ),
                    data_source=DataSourceType.SIMULATED,
                )
            )
            events.append(
                SystemEvent(
                    timestamp=t_minus_10s,
                    service="checkout-api",
                    event_type="memory_pressure",
                    description=f"[SIMULATED] Memory pressure threshold crossed ({sample.memory_usage}%)",
                    data_source=DataSourceType.SIMULATED,
                )
            )
        elif sc == ScenarioType.API_LATENCY_INCREASE:
            logs.append(
                LogEntry(
                    timestamp=t_now,
                    service="payment-gateway",
                    level="WARN",
                    message=(
                        f"[SIMULATED] Downstream PSP response latency elevated; "
                        f"checkout-api p95={sample.api_response_time_ms}ms"
                    ),
                    data_source=DataSourceType.SIMULATED,
                )
            )
            events.append(
                SystemEvent(
                    timestamp=t_minus_10s,
                    service="payment-gateway",
                    event_type="upstream_slowdown",
                    description="[SIMULATED] External payment processor latency degraded",
                    data_source=DataSourceType.SIMULATED,
                )
            )
        elif sc == ScenarioType.HTTP_500_SPIKE:
            logs.append(
                LogEntry(
                    timestamp=t_now,
                    service="checkout-api",
                    level="CRITICAL",
                    message=(
                        f"[SIMULATED] HTTP 500 Internal Server Error burst ({sample.http_error_rate_pct}%): "
                        "KeyError 'tax_region_code' in pricing serializer"
                    ),
                    data_source=DataSourceType.SIMULATED,
                )
            )
            events.append(
                SystemEvent(
                    timestamp=(now - timedelta(minutes=3)).isoformat(),
                    service="checkout-api",
                    event_type="deployment",
                    description="[SIMULATED] Release v2.18.4 config rollout applied to checkout-api",
                    data_source=DataSourceType.SIMULATED,
                )
            )
        elif sc == ScenarioType.DISK_ANOMALY:
            logs.append(
                LogEntry(
                    timestamp=t_now,
                    service="orders-db",
                    level="ERROR",
                    message=(
                        f"[SIMULATED] Volume /var/lib/postgresql utilization at {sample.disk_usage}%; "
                        "unrotated WAL/debug segments consuming disk IOPS"
                    ),
                    data_source=DataSourceType.SIMULATED,
                )
            )
            events.append(
                SystemEvent(
                    timestamp=t_minus_10s,
                    service="orders-db",
                    event_type="disk_high_watermark",
                    description=f"[SIMULATED] Storage high watermark exceeded ({sample.disk_usage}%)",
                    data_source=DataSourceType.SIMULATED,
                )
            )
        elif sc == ScenarioType.NETWORK_LATENCY_INCREASE:
            logs.append(
                LogEntry(
                    timestamp=t_now,
                    service="api-gateway",
                    level="WARN",
                    message=(
                        f"[SIMULATED] TCP retransmissions and RTT spike ({sample.network_latency_ms}ms) "
                        "between api-gateway and checkout-api"
                    ),
                    data_source=DataSourceType.SIMULATED,
                )
            )
            events.append(
                SystemEvent(
                    timestamp=t_minus_10s,
                    service="api-gateway",
                    event_type="network_congestion",
                    description=f"[SIMULATED] Cross-AZ link congestion detected (RTT={sample.network_latency_ms}ms)",
                    data_source=DataSourceType.SIMULATED,
                )
            )
        elif sc == ScenarioType.CORRELATED_MULTI_ANOMALY:
            logs.extend(
                [
                    LogEntry(
                        timestamp=t_minus_10s,
                        service="api-gateway",
                        level="WARN",
                        message=(
                            f"[SIMULATED] Traffic surge {sample.network_traffic_mbps} Mbps saturating ingress"
                        ),
                        data_source=DataSourceType.SIMULATED,
                    ),
                    LogEntry(
                        timestamp=t_now,
                        service="checkout-api",
                        level="ERROR",
                        message=(
                            f"[SIMULATED] Cascading saturation: CPU={sample.cpu_usage}%, "
                            f"DB pool={sample.db_connection_usage_pct}%, HTTP 5xx={sample.http_error_rate_pct}%"
                        ),
                        data_source=DataSourceType.SIMULATED,
                    ),
                ]
            )
            events.append(
                SystemEvent(
                    timestamp=t_minus_20s,
                    service="api-gateway",
                    event_type="traffic_spike",
                    description="[SIMULATED] Sudden 3.2x ingress traffic surge detected",
                    data_source=DataSourceType.SIMULATED,
                )
            )

        return logs, events

    def tick(self, scenario_override: ScenarioType | str | None = None) -> MetricSample:
        """Advance simulator by one step and return latest simulated sample."""
        with self._lock:
            if scenario_override is not None:
                target = ScenarioType(scenario_override)
                if target != self._scenario:
                    self._scenario = target
                    self._step = 0
            sample = self._generate_sample(self._scenario, self._step)
            self._step += 1
            self._history.append(sample)
            if len(self._history) > 240:
                self._history = self._history[-240:]

            new_logs, new_events = self._emit_scenario_artifacts(sample)
            self._logs.extend(new_logs)
            self._events.extend(new_events)
            self._logs = self._logs[-200:]
            self._events = self._events[-200:]
            return sample

    def get_history(self, limit: int = 120) -> list[MetricSample]:
        with self._lock:
            return list(self._history[-limit:])

    def get_logs(self, limit: int = 50) -> list[LogEntry]:
        with self._lock:
            return list(self._logs[-limit:])

    def get_events(self, limit: int = 50) -> list[SystemEvent]:
        with self._lock:
            return list(self._events[-limit:])

    def get_service_health(self, latest: MetricSample) -> list[ServiceHealth]:
        """Compute current service health map from latest simulated metrics."""
        sc = ScenarioType(latest.scenario)
        health: list[ServiceHealth] = []
        for svc, deps in SERVICE_DEPENDENCIES.items():
            status: Any = "healthy"
            details = "[SIMULATED] Operating within baseline thresholds"
            if svc == "orders-db" and (
                latest.db_connection_usage_pct >= 80 or latest.disk_usage >= 85 or latest.db_latency_ms >= 150
            ):
                status = "critical" if latest.db_connection_usage_pct >= 90 or latest.disk_usage >= 90 else "degraded"
                details = (
                    f"[SIMULATED] DB connections {latest.db_connection_usage_pct}%, "
                    f"DB latency {latest.db_latency_ms}ms, disk {latest.disk_usage}%"
                )
            elif svc == "checkout-api" and (
                latest.api_response_time_ms >= 450
                or latest.http_error_rate_pct >= 3.0
                or latest.cpu_usage >= 80
                or latest.memory_usage >= 80
            ):
                status = "critical" if latest.api_response_time_ms >= 1000 or latest.http_error_rate_pct >= 5.0 else "degraded"
                details = (
                    f"[SIMULATED] API latency {latest.api_response_time_ms}ms, "
                    f"CPU {latest.cpu_usage}%, Mem {latest.memory_usage}%, 5xx {latest.http_error_rate_pct}%"
                )
            elif svc == "api-gateway" and (
                sc == ScenarioType.NETWORK_LATENCY_INCREASE or latest.network_latency_ms >= 35
            ):
                status = "degraded"
                details = f"[SIMULATED] Network RTT elevated at {latest.network_latency_ms}ms"
            elif svc == "payment-gateway" and sc == ScenarioType.API_LATENCY_INCREASE:
                status = "degraded"
                details = "[SIMULATED] Downstream PSP latency spike"

            health.append(
                ServiceHealth(
                    service=svc,
                    status=status,
                    dependencies=deps,
                    data_source=DataSourceType.SIMULATED,
                    details=details,
                )
            )
        return health


simulator = TelemetrySimulator()
