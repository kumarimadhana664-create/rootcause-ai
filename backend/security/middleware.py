"""Security headers, CSRF, Redis/local rate limiting, SSRF+DNS validation, prompt sanitization, and persistent telemetry."""

from __future__ import annotations

import ipaddress
import logging
import re
import secrets
import socket
import sqlite3
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Any
from urllib.parse import urlparse

import numpy as np
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import settings_manager
from backend.schemas import utc_now_iso


logger = logging.getLogger(__name__)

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


def _validate_resolved_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address, *, allow_private: bool, label: str) -> None:
    if ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        raise PermissionError(f"Blocked non-routable/metadata IP address in {label}: '{ip}'")
    if not allow_private and (ip.is_loopback or ip.is_private):
        raise PermissionError(f"Private/loopback IP not allowed in production for {label}: '{ip}'")


def validate_external_url(
    url: str,
    *,
    allow_localhost: bool | None = None,
    allowed_hosts: list[str] | None = None,
    resolve_dns: bool = True,
    label: str = "external URL",
) -> str:
    """Validate an HTTP(S) URL against SSRF, metadata endpoints, and DNS rebinding."""
    cfg = settings_manager.get()
    if allow_localhost is None:
        allow_localhost = cfg.allow_private_integrations and cfg.environment.lower() != "production"

    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Invalid {label}: must be an http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError(f"Invalid {label}: embedded credentials are not permitted.")

    hostname = parsed.hostname.lower()
    if hostname in BLOCKED_METADATA_HOSTS:
        raise PermissionError(f"Blocked metadata endpoint host in {label}: '{hostname}'")

    eff_allowed = allowed_hosts if allowed_hosts is not None else cfg.prometheus_allowed_hosts
    normalized_allowed = [h.strip().lower() for h in eff_allowed if h.strip()]
    if normalized_allowed and hostname not in normalized_allowed:
        raise PermissionError(f"Host '{hostname}' is not in the allowed hosts list for {label}.")

    if not allow_localhost and hostname in {"localhost", "localhost.localdomain"}:
        raise PermissionError(f"Localhost is not allowed in {label}.")

    try:
        ip_literal = ipaddress.ip_address(hostname)
        _validate_resolved_ip(ip_literal, allow_private=allow_localhost, label=label)
        return cleaned
    except ValueError:
        pass  # Hostname is a DNS name

    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError(f"Could not resolve hostname '{hostname}' for {label}.") from exc
        if not addr_infos:
            raise ValueError(f"No DNS records resolved for '{hostname}' in {label}.")
        for info in addr_infos:
            raw_ip = info[4][0].split("%")[0]
            try:
                resolved_ip = ipaddress.ip_address(raw_ip)
            except ValueError:
                continue
            _validate_resolved_ip(resolved_ip, allow_private=allow_localhost, label=label)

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
    """Thread-safe + SQLite-persistent telemetry collector for API, DB, and AI workflow latency."""

    def __init__(self, max_samples: int = 1000) -> None:
        self._lock = Lock()
        self._request_latencies: deque[float] = deque(maxlen=max_samples)
        self._request_timestamps: deque[float] = deque(maxlen=max_samples)
        self._db_connect_latencies: deque[float] = deque(maxlen=max_samples)
        self._db_query_latencies: deque[float] = deque(maxlen=max_samples)
        self._workflow_latencies: deque[float] = deque(maxlen=250)
        self._agent_latencies: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=250))
        self._total_requests: int = 0
        self._error_requests: int = 0
        self._timeout_count: int = 0
        self._started_at: float = time.time()

    @staticmethod
    def _persist_sample(
        metric_kind: str,
        duration_ms: float,
        name: str = "",
        status_code: int = 200,
        timed_out: bool = False,
    ) -> None:
        db_path = settings_manager.get().database_path
        try:
            conn = sqlite3.connect(str(db_path), timeout=2.0)
            try:
                conn.execute("PRAGMA busy_timeout=2000;")
                conn.execute(
                    """
                    INSERT INTO performance_samples (recorded_at, metric_kind, name, duration_ms, status_code, timed_out)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (utc_now_iso(), metric_kind, name, round(duration_ms, 3), status_code, 1 if timed_out else 0),
                )
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error:
            pass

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
        self._persist_sample("api", duration_ms, status_code=status_code, timed_out=(status_code == 504))

    def record_db_connect(self, duration_ms: float) -> None:
        with self._lock:
            self._db_connect_latencies.append(round(duration_ms, 3))

    def record_db_query(self, duration_ms: float) -> None:
        with self._lock:
            self._db_query_latencies.append(round(duration_ms, 3))

    def record_workflow(self, duration_ms: float, timed_out: bool = False) -> None:
        with self._lock:
            self._workflow_latencies.append(round(duration_ms, 3))
            if timed_out:
                self._timeout_count += 1
        self._persist_sample("workflow", duration_ms, timed_out=timed_out)

    def record_agent(self, agent_name: str, duration_ms: float, timed_out: bool = False) -> None:
        with self._lock:
            self._agent_latencies[agent_name].append(round(duration_ms, 3))
            if timed_out:
                self._timeout_count += 1
        self._persist_sample("agent", duration_ms, name=agent_name, timed_out=timed_out)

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

    @staticmethod
    def _load_persisted_samples() -> dict[str, Any] | None:
        db_path = settings_manager.get().database_path
        try:
            conn = sqlite3.connect(str(db_path), timeout=2.0)
            conn.row_factory = sqlite3.Row
            try:
                rows = conn.execute(
                    """
                    SELECT metric_kind, name, duration_ms, status_code, timed_out
                    FROM performance_samples
                    ORDER BY id DESC
                    LIMIT 1000
                    """
                ).fetchall()
            finally:
                conn.close()
        except sqlite3.Error:
            return None
        if not rows:
            return None
        api_vals: list[float] = []
        wf_vals: list[float] = []
        agent_vals: dict[str, list[float]] = defaultdict(list)
        err_cnt = 0
        timeout_cnt = 0
        for r in rows:
            kind = r["metric_kind"]
            dur = float(r["duration_ms"])
            if r["timed_out"]:
                timeout_cnt += 1
            if kind == "api":
                api_vals.append(dur)
                if int(r["status_code"]) >= 500:
                    err_cnt += 1
            elif kind == "workflow":
                wf_vals.append(dur)
            elif kind == "agent" and r["name"]:
                agent_vals[r["name"]].append(dur)
        return {
            "api_vals": api_vals,
            "wf_vals": wf_vals,
            "agent_vals": dict(agent_vals),
            "api_total": len(api_vals),
            "api_errors": err_cnt,
            "timeouts": timeout_cnt,
        }

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            req_vals = list(self._request_latencies)
            db_conn_vals = list(self._db_connect_latencies)
            db_query_vals = list(self._db_query_latencies)
            wf_vals = list(self._workflow_latencies)
            agent_map = {k: list(v) for k, v in self._agent_latencies.items()}
            recent_60s = sum(1 for ts in self._request_timestamps if now - ts <= 60.0)
            total = self._total_requests
            errors = self._error_requests
            timeouts = self._timeout_count
            uptime_s = max(0.0, now - self._started_at)

        persisted = self._load_persisted_samples()
        if persisted is not None:
            if persisted["api_vals"]:
                req_vals = persisted["api_vals"]
                total = max(total, persisted["api_total"])
                errors = max(errors, persisted["api_errors"])
            if persisted["wf_vals"]:
                wf_vals = persisted["wf_vals"]
            if persisted["agent_vals"]:
                agent_map = persisted["agent_vals"]
            timeouts = max(timeouts, persisted["timeouts"])

        req_stats = self._percentiles(req_vals)
        db_conn_stats = self._percentiles(db_conn_vals)
        db_query_stats = self._percentiles(db_query_vals)
        wf_stats = self._percentiles(wf_vals)
        agent_stats = {name: self._percentiles(vals) for name, vals in agent_map.items()}
        error_rate_pct = round((errors / total) * 100.0, 2) if total > 0 else 0.0
        rps = round(recent_60s / 60.0, 3)

        return {
            "measurement_source": "ACTUAL_RUNTIME_TELEMETRY",
            "persistence_backend": "sqlite+memory",
            "uptime_seconds": round(uptime_s, 1),
            "total_requests": total,
            "error_requests": errors,
            "error_rate_pct": error_rate_pct,
            "requests_per_second": rps,
            "timeout_count": timeouts,
            "api_latency": req_stats,
            "database_connect_latency": db_conn_stats,
            "database_latency": db_query_stats,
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


class CSRFMiddleware(BaseHTTPMiddleware):
    """Enforce double-submit CSRF validation for cookie-authenticated state-changing requests."""

    _SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
    _EXEMPT_PATHS = frozenset({"/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/refresh"})

    async def dispatch(self, request: Request, call_next):
        if request.method in self._SAFE_METHODS or request.url.path in self._EXEMPT_PATHS:
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            return await call_next(request)

        # If browser relies on rc_access_token cookie, require matching X-CSRF-Token header
        if request.cookies.get("rc_access_token"):
            csrf_cookie = request.cookies.get("rc_csrf_token", "")
            csrf_header = request.headers.get("X-CSRF-Token", "")
            if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "CSRF validation failed."},
                )

        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Multi-worker Redis-capable sliding-window rate limiter with safe local fallback."""

    _instances: list["RateLimitMiddleware"] = []

    def __init__(
        self,
        app,
        requests_per_minute: int = 120,
        auth_requests_per_minute: int = 20,
        workflow_requests_per_minute: int = 30,
    ) -> None:
        super().__init__(app)
        self._limit = requests_per_minute
        self._auth_limit = auth_requests_per_minute
        self._workflow_limit = workflow_requests_per_minute
        self._lock = Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client: Any = None
        self._redis_init_attempted = False
        RateLimitMiddleware._instances.append(self)

    @classmethod
    def clear_all_local(cls) -> None:
        """Clear in-memory rate-limit windows (used by test fixtures)."""
        for inst in cls._instances:
            with inst._lock:
                inst._hits.clear()

    def _get_redis(self) -> Any | None:
        redis_url = (settings_manager.get().redis_url or "").strip()
        if not redis_url:
            return None
        if not self._redis_init_attempted:
            self._redis_init_attempted = True
            try:
                import redis  # type: ignore

                self._redis_client = redis.from_url(redis_url, socket_timeout=1.0, socket_connect_timeout=1.0)
            except Exception as exc:
                logger.warning("Redis rate-limiter unavailable (%s); using local limiter.", type(exc).__name__)
                self._redis_client = None
        return self._redis_client

    def _check_redis(self, bucket_key: str, limit: int) -> bool | None:
        client = self._get_redis()
        if client is None:
            return None
        try:
            window_id = int(time.time() // 60)
            r_key = f"rc:rl:{bucket_key}:{window_id}"
            count = int(client.incr(r_key))
            if count == 1:
                client.expire(r_key, 65)
            return count <= limit
        except Exception as exc:
            logger.warning("Redis rate-limit check failed (%s); falling back to local limiter.", type(exc).__name__)
            return None

    def _check_local(self, bucket_key: str, limit: int) -> bool:
        now = time.time()
        window_start = now - 60.0
        with self._lock:
            dq = self._hits[bucket_key]
            while dq and dq[0] < window_start:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in {"/api/v1/health", "/api/v1/ready"}:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        if path.startswith("/api/v1/auth/"):
            scope, limit = "auth", self._auth_limit
        elif path == "/api/v1/workflows/run":
            scope, limit = "workflow", self._workflow_limit
        else:
            scope, limit = "api", self._limit

        bucket_key = f"{client_ip}:{scope}"
        allowed = self._check_redis(bucket_key, limit)
        if allowed is None:
            allowed = self._check_local(bucket_key, limit)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": f"Rate limit exceeded for {scope} endpoints. Please retry shortly."},
                headers={"Retry-After": "60"},
            )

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
