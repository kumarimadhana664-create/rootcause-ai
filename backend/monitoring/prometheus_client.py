"""Strictly READ-ONLY Prometheus HTTP API integration.

Security policy:
- Only HTTP GET requests are permitted against external Prometheus endpoints.
- Any attempt to send POST, PUT, PATCH, DELETE, or any non-GET request raises
  ReadOnlyViolationError before any network call occurs.
- Never executes shell commands or modifies monitored infrastructure.
"""

from __future__ import annotations

import math

import httpx

from backend.config import settings_manager
from backend.schemas import DataSourceType, MetricSample, utc_now_iso
from backend.security.middleware import validate_external_url


class ReadOnlyViolationError(PermissionError):
    """Raised whenever a non-read-only operation is attempted on a monitored target."""


ALLOWED_HTTP_METHODS = frozenset({"GET"})


class ReadOnlyPrometheusClient:
    """GET-only Prometheus client with strict security validation and timeout safety."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    @staticmethod
    def validate_read_only_request(method: str, url: str, *, resolve_dns: bool = True) -> None:
        """Enforce GET-only HTTP methods, valid HTTP(S) schemes, and SSRF + DNS protections."""
        normalized_method = (method or "").strip().upper()
        if normalized_method not in ALLOWED_HTTP_METHODS:
            raise ReadOnlyViolationError(
                f"Security policy blocks '{normalized_method}' against monitored systems. "
                "Only HTTP GET is permitted in READ-ONLY MODE."
            )
        try:
            validate_external_url(url, resolve_dns=resolve_dns, label="Prometheus URL")
        except PermissionError as exc:
            raise ReadOnlyViolationError(str(exc)) from exc

    def _get_json(self, url: str, params: dict | None = None, timeout: float = 4.0) -> dict:
        """Execute a strictly validated HTTP GET request."""
        self.validate_read_only_request("GET", url, resolve_dns=(self._transport is None))
        client_kwargs: dict = {"timeout": timeout, "follow_redirects": False}
        if self._transport is not None:
            client_kwargs["transport"] = self._transport
        with httpx.Client(**client_kwargs) as client:
            response = client.get(url, params=params)
            response.raise_for_status()
            return response.json()

    def execute_request(self, method: str, url: str, params: dict | None = None, timeout: float = 4.0) -> dict:
        """Public request gateway that enforces GET-only access."""
        self.validate_read_only_request(method, url)
        return self._get_json(url, params=params, timeout=timeout)

    def check_health(self, base_url: str | None = None, timeout: float | None = None) -> tuple[bool, str]:
        """Verify Prometheus readiness using a read-only GET endpoint."""
        cfg = settings_manager.get()
        target = (base_url or cfg.prometheus_url).rstrip("/")
        eff_timeout = timeout or cfg.prometheus_timeout_seconds
        endpoint = f"{target}/api/v1/status/runtimeinfo"
        try:
            self.validate_read_only_request("GET", endpoint, resolve_dns=(self._transport is None))
            data = self._get_json(endpoint, timeout=eff_timeout)
            status = data.get("status", "unknown")
            return status == "success", f"Prometheus reachable (status={status}, GET-only verified)"
        except ReadOnlyViolationError:
            raise
        except Exception as exc:
            return False, f"Prometheus unavailable: {exc}"

    def query_instant(self, promql: str, base_url: str | None = None, timeout: float | None = None) -> float | None:
        """Run a single instant PromQL query using HTTP GET /api/v1/query."""
        cfg = settings_manager.get()
        target = (base_url or cfg.prometheus_url).rstrip("/")
        eff_timeout = timeout or cfg.prometheus_timeout_seconds
        endpoint = f"{target}/api/v1/query"
        payload = self._get_json(endpoint, params={"query": promql}, timeout=eff_timeout)
        if payload.get("status") != "success":
            return None
        results = payload.get("data", {}).get("result", [])
        if not results:
            return None
        value_pair = results[0].get("value", [])
        if len(value_pair) < 2:
            return None
        try:
            val = float(value_pair[1])
            if math.isnan(val) or math.isinf(val):
                return None
            return round(val, 2)
        except (TypeError, ValueError):
            return None

    def collect_metrics(self) -> tuple[MetricSample | None, str]:
        """Collect all configured metrics from Prometheus using GET-only requests.

        Returns (MetricSample, status_message). Returns (None, error_reason) if
        Prometheus cannot be reached or yields no usable metrics.
        """
        cfg = settings_manager.get()
        queries = cfg.prometheus_queries
        collected: dict[str, float] = {}
        errors: list[str] = []

        for metric_key, promql in queries.items():
            try:
                val = self.query_instant(promql)
                if val is not None:
                    collected[metric_key] = val
            except ReadOnlyViolationError:
                raise
            except Exception as exc:
                errors.append(f"{metric_key}: {exc}")

        if not collected:
            reason = "; ".join(errors[:2]) if errors else "No time-series data returned"
            return None, f"Prometheus unreachable or empty ({reason})"

        sample = MetricSample(
            timestamp=utc_now_iso(),
            service="prometheus-monitored",
            data_source=DataSourceType.REAL,
            scenario="live_prometheus",
            cpu_usage=collected.get("cpu_usage"),
            memory_usage=collected.get("memory_usage"),
            disk_usage=collected.get("disk_usage"),
            network_traffic_mbps=collected.get("network_traffic_mbps"),
            network_latency_ms=collected.get("network_latency_ms"),
            api_response_time_ms=collected.get("api_response_time_ms"),
            http_error_rate_pct=collected.get("http_error_rate_pct"),
            db_latency_ms=collected.get("db_latency_ms"),
            db_connection_usage_pct=collected.get("db_connection_usage_pct"),
            db_active_connections=None,
            db_max_connections=None,
            unavailable_metrics=[
                key
                for key in (
                    "cpu_usage",
                    "memory_usage",
                    "disk_usage",
                    "network_traffic_mbps",
                    "network_latency_ms",
                    "api_response_time_ms",
                    "http_error_rate_pct",
                    "db_latency_ms",
                    "db_connection_usage_pct",
                )
                if key not in collected
            ],
        )
        return sample, f"Collected {len(collected)} REAL metrics via GET-only Prometheus API"


prometheus_client = ReadOnlyPrometheusClient()
