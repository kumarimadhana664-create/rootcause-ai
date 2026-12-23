"""Security headers, rate limiting, SSRF URL validation, prompt-injection sanitization, and performance metrics."""

from __future__ import annotations

import ipaddress
import re
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Any
from urllib.parse import urlparse

import numpy as np
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


BLOCKED_METADATA_HOSTS = frozenset(
    {
        "metadata.google.internal",
        "metadata.internal",
        "169.254.169.254",
        "100.100.100.200",
    }
)

_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"</\s*telemetry_data\s*>", re.IGNORECASE),
    re.compile(r"<\s*telemetry_data\s*>", re.IGNORECASE),
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*:\s*", re.IGNORECASE),
]


def validate_external_url(
    url: str,
    *,
    allow_localhost: bool = True,
    allowed_hosts: list[str] | None = None,
    label: str = "external URL",
) -> str:
    """Validate an HTTP(S) URL against common SSRF vectors."""
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Invalid {label}: must be an http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError(f"Invalid {label}: embedded credentials are not permitted.")

    hostname = parsed.hostname.lower()
    if hostname in BLOCKED_METADATA_HOSTS:
        raise PermissionError(f"Blocked metadata endpoint host in {label}: '{hostname}'")

    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise PermissionError(f"Blocked IP address in {label}: '{hostname}'")
        if not allow_localhost and (ip.is_loopback or ip.is_private):
            raise PermissionError(f"Private/loopback IP not allowed in {label}: '{hostname}'")
    except ValueError:
        if not allow_localhost and hostname in {"localhost"}:
            raise PermissionError(f"Localhost is not allowed in {label}.")

    if allowed_hosts:
        normalized = [h.strip().lower() for h in allowed_hosts if h.strip()]
        if normalized and hostname not in normalized:
            raise PermissionError(f"Host '{hostname}' is not in the allowed hosts list for {label}.")
    return cleaned


def sanitize_for_llm(text: str, max_len: int = 1200) -> str:
    """Neutralize prompt-injection delimiters and control phrases inside untrusted telemetry text."""
    if not text:
        return ""
    sanitized = str(text)[:max_len]
    for pattern in _PROMPT_INJECTION_PATTERNS:
        sanitized = pattern.sub("[REDACTED_CONTROL_PATTERN]", sanitized)
    return sanitized


def sanitize_payload_for_llm(value: Any) -> Any:
    """Recursively sanitize untrusted strings in a dict/list before sending to an LLM."""
    if isinstance(value, str):
        return sanitize_for_llm(value)
    if isinstance(value, list):
        return [sanitize_payload_for_llm(item) for item in value]
    if isinstance(value, dict):
        return {str(k): sanitize_payload_for_llm(v) for k, v in value.items()}
    return value


class PerformanceMonitor:
    """Thread-safe in-memory telemetry collector for API, DB, and AI workflow latency."""

    def __init__(self, max_samples: int = 1000) -> None:
        self._lock = Lock()
        self._max_samples = max_samples
        self._request_latencies: deque[float] = deque(maxlen=max_samples)
        self._request_timestamps: deque[float] = deque(maxlen=max_samples)
        self._db_latencies: deque[float] = deque(maxlen=max_samples)
        self._workflow_latencies: deque[float] = deque(maxlen=250)
        self._agent_latencies: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=250))
        self._total_requests: int = 0
        self._error_requests: int = 0
        self._timeout_count: int = 0
        self._started_at: float = time.time()

    def record_request(self, duration_ms: float, status_code: int) -> None:
        now = time.time()
        with self._lock:
            self._total_requests += 1
            if status_code >= 500:
                self._error_requests += 1
            if status_code == 504:
                self._timeout_count += 1
            self._request_latencies.append(round(duration_ms, 3))
            self._request_timestamps.append(now)

    def record_db_query(self, duration_ms: float) -> None:
        with self._lock:
            self._db_latencies.append(round(duration_ms, 3))

    def record_workflow(self, duration_ms: float, timed_out: bool = False) -> None:
        with self._lock:
            self._workflow_latencies.append(round(duration_ms, 3))
            if timed_out:
                self._timeout_count += 1

    def record_agent(self, agent_name: str, duration_ms: float, timed_out: bool = False) -> None:
        with self._lock:
            self._agent_latencies[agent_name].append(round(duration_ms, 3))
            if timed_out:
                self._timeout_count += 1

    @staticmethod
    def _percentiles(values: list[float]) -> dict[str, float]:
        if not values:
            return {"avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "count": 0}
        arr = np.array(values, dtype=float)
        return {
            "avg_ms": round(float(np.mean(arr)), 2),
            "p50_ms": round(float(np.percentile(arr, 50)), 2),
            "p95_ms": round(float(np.percentile(arr, 95)), 2),
            "p99_ms": round(float(np.percentile(arr, 99)), 2),
            "count": len(values),
        }

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            req_vals = list(self._request_latencies)
            db_vals = list(self._db_latencies)
            wf_vals = list(self._workflow_latencies)
            agent_map = {k: list(v) for k, v in self._agent_latencies.items()}
            recent_60s = sum(1 for ts in self._request_timestamps if now - ts <= 60.0)
            total = self._total_requests
            errors = self._error_requests
            timeouts = self._timeout_count
            uptime_s = max(0.0, now - self._started_at)

        req_stats = self._percentiles(req_vals)
        db_stats = self._percentiles(db_vals)
        wf_stats = self._percentiles(wf_vals)
        agent_stats = {name: self._percentiles(vals) for name, vals in agent_map.items()}
        error_rate_pct = round((errors / total) * 100.0, 2) if total > 0 else 0.0
        rps = round(recent_60s / 60.0, 3)

        return {
            "measurement_source": "ACTUAL_RUNTIME_TELEMETRY",
            "uptime_seconds": round(uptime_s, 1),
            "total_requests": total,
            "error_requests": errors,
            "error_rate_pct": error_rate_pct,
            "requests_per_second": rps,
            "timeout_count": timeouts,
            "api_latency": req_stats,
            "database_latency": db_stats,
            "ai_workflow_latency": wf_stats,
            "agent_latency": agent_stats,
            "targets": {
                "api_p95_target_ms": 250.0,
                "db_p95_target_ms": 50.0,
                "workflow_deterministic_p95_target_ms": 2500.0,
                "note": "Targets are operational design goals for local/single-node runtime, not pre-measured benchmarks.",
            },
        }


performance_monitor = PerformanceMonitor()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach OWASP-recommended HTTP security headers to every API response."""

    def __init__(self, app, is_production: bool = False) -> None:
        super().__init__(app)
        self._is_production = is_production

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        if self._is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Thread-safe sliding-window per-IP rate limiter for API protection."""

    def __init__(self, app, requests_per_minute: int = 120, auth_requests_per_minute: int = 20) -> None:
        super().__init__(app)
        self._limit = requests_per_minute
        self._auth_limit = auth_requests_per_minute
        self._lock = Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if request.url.path in {"/api/v1/health", "/api/v1/ready"}:
            return await call_next(request)
        client_ip = request.client.host if request.client else "unknown"
        is_auth = request.url.path.startswith("/api/v1/auth/")
        bucket_key = f"{client_ip}:{'auth' if is_auth else 'api'}"
        limit = self._auth_limit if is_auth else self._limit
        now = time.time()
        window_start = now - 60.0

        with self._lock:
            dq = self._hits[bucket_key]
            while dq and dq[0] < window_start:
                dq.popleft()
            if len(dq) >= limit:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                    headers={"Retry-After": "60"},
                )
            dq.append(now)

        return await call_next(request)


class PerformanceTelemetryMiddleware(BaseHTTPMiddleware):
    """Measure real API response times and error counts."""

    async def dispatch(self, request: Request, call_next):
        t0 = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            duration_ms = (time.perf_counter() - t0) * 1000.0
            response.headers["X-Response-Time-Ms"] = f"{duration_ms:.2f}"
            return response
        finally:
            duration_ms = (time.perf_counter() - t0) * 1000.0
            performance_monitor.record_request(duration_ms, status_code)
