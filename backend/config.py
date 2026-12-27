"""Application configuration with read-only security enforcement and secret masking."""

from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class AppSettings(BaseSettings):
    """Runtime settings for ROOTCAUSE AI."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ROOTCAUSE AI"
    environment: str = "development"
    read_only_mode: bool = True
    demo_mode: bool = True

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:8501",
            "http://127.0.0.1:8501",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    database_path: str = str(BASE_DIR / "data" / "rootcause_incidents.db")
    metric_retention_rows: int = Field(default=500, ge=100, le=50000)

    # Authentication & session security
    allow_public_registration: bool = True
    allow_private_integrations: bool = True
    session_access_ttl_minutes: int = Field(default=30, ge=5, le=240)
    session_refresh_ttl_days: int = Field(default=7, ge=1, le=30)
    max_failed_login_attempts: int = Field(default=5, ge=3, le=20)
    login_lockout_minutes: int = Field(default=15, ge=1, le=120)
    cookie_secure: bool = False  # Enforced True automatically when environment == "production"
    redis_url: str = ""
    rate_limit_per_minute: int = Field(default=120, ge=20, le=2000)
    auth_rate_limit_per_minute: int = Field(default=20, ge=5, le=200)
    workflow_rate_limit_per_minute: int = Field(default=30, ge=5, le=500)

    # Optional environment-based initial admin bootstrap (never hardcoded!)
    bootstrap_admin_email: str = ""
    bootstrap_admin_password: str = ""
    bootstrap_admin_name: str = "System Administrator"

    monitoring_mode: Literal["simulated", "prometheus"] = "simulated"
    monitoring_interval_seconds: int = Field(default=5, ge=1, le=300)

    prometheus_url: str = "http://localhost:9090"
    prometheus_timeout_seconds: float = Field(default=4.0, ge=0.5, le=30.0)
    prometheus_allowed_hosts: list[str] = Field(default_factory=list)
    prometheus_queries: dict[str, str] = Field(
        default_factory=lambda: {
            "cpu_usage": '100 - (avg by (instance) (irate(node_cpu_seconds_total{mode="idle"}[2m])) * 100)',
            "memory_usage": "(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100",
            "disk_usage": '100 - ((node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"}) * 100)',
            "network_traffic_mbps": "rate(node_network_receive_bytes_total[2m]) * 8 / 1000000",
            "api_response_time_ms": "histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[2m])) by (le)) * 1000",
            "http_error_rate_pct": 'sum(rate(http_requests_total{status=~"5.."}[2m])) / sum(rate(http_requests_total[2m])) * 100',
            "db_latency_ms": "avg(pg_stat_activity_max_tx_duration) * 1000",
            "db_connection_usage_pct": "(sum(pg_stat_activity_count) / sum(pg_settings_max_connections)) * 100",
        }
    )

    anomaly_sensitivity: Literal["low", "medium", "high"] = "medium"

    # Optional explicit validation thresholds (empty by default; never invented)
    service_slos: dict[str, float] = Field(default_factory=dict)
    target_ranges: dict[str, tuple[float, float]] = Field(default_factory=dict)

    llm_provider: Literal["deterministic", "ollama", "openai", "gemini", "anthropic"] = "deterministic"
    llm_model: str = "llama3.1"
    llm_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    llm_max_retries: int = Field(default=2, ge=0, le=4)
    llm_retry_backoff_seconds: float = Field(default=0.5, ge=0.05, le=10.0)

    agent_timeout_seconds: float = Field(default=90.0, ge=1.0, le=300.0)
    ui_theme: Literal["light", "dark"] = "dark"

    def worst_case_llm_duration_seconds(self) -> float:
        """Compute worst-case total LLM duration across all attempts plus exponential backoff."""
        attempts = self.llm_max_retries + 1
        backoff_total = sum(self.llm_retry_backoff_seconds * (2**i) for i in range(self.llm_max_retries))
        return round(attempts * self.llm_timeout_seconds + backoff_total, 2)

    def effective_llm_deadline_seconds(self) -> float:
        """Bound total LLM execution strictly within the agent timeout budget (10% safety margin)."""
        return round(max(1.0, min(self.agent_timeout_seconds * 0.9, self.worst_case_llm_duration_seconds())), 2)

    @model_validator(mode="after")
    def validate_timeout_budget(self) -> "AppSettings":
        """Warn if configured agent timeout is smaller than worst-case LLM retry budget."""
        import logging

        worst_case = self.worst_case_llm_duration_seconds()
        if self.agent_timeout_seconds < worst_case:
            logging.getLogger(__name__).warning(
                "Timeout budget warning: agent_timeout_seconds (%.1fs) < worst-case LLM retry duration (%.1fs). "
                "LLM retries will be capped at %.1fs.",
                self.agent_timeout_seconds,
                worst_case,
                self.effective_llm_deadline_seconds(),
            )
        return self

    @field_validator("read_only_mode")
    @classmethod
    def enforce_read_only(cls, value: bool) -> bool:
        """Read-only mode is mandatory and cannot be disabled."""
        return True

    def masked_dict(self) -> dict:
        """Return settings safe for frontend display (never expose secrets)."""
        data = self.model_dump()
        has_key = bool(self.llm_api_key and self.llm_api_key.strip())
        data["llm_api_key"] = "********" if has_key else ""
        data["has_api_key"] = has_key
        data["redis_url"] = "********" if (self.redis_url and self.redis_url.strip()) else ""
        data.pop("bootstrap_admin_password", None)
        data.pop("bootstrap_admin_email", None)
        return data


class SettingsManager:
    """Thread-safe runtime settings holder."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._settings = AppSettings()

    def get(self) -> AppSettings:
        with self._lock:
            return self._settings.model_copy(deep=True)

    def update(self, patch: dict) -> AppSettings:
        with self._lock:
            current = self._settings.model_dump()
            # Never allow disabling read-only mode or overwriting bootstrap secrets via API
            patch.pop("read_only_mode", None)
            patch.pop("bootstrap_admin_password", None)
            patch.pop("bootstrap_admin_email", None)
            # Keep existing key if masked placeholder or omitted
            if "llm_api_key" in patch and patch["llm_api_key"] in ("********", None):
                patch.pop("llm_api_key")
            for k, v in patch.items():
                if k in current and v is not None:
                    current[k] = v
            self._settings = AppSettings(**current)
            return self._settings.model_copy(deep=True)


settings_manager = SettingsManager()
