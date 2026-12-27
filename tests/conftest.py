"""Shared pytest fixtures isolating test SQLite DB and simulator state."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.config import settings_manager
from backend.database.repository import repository
from backend.monitoring.simulator import simulator
from backend.schemas import ScenarioType
from backend.security.middleware import RateLimitMiddleware


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Point repository and settings to a clean temporary SQLite database per test."""
    test_db = tmp_path / "test_rootcause.db"
    RateLimitMiddleware.clear_all_local()
    settings_manager.update(
        {
            "environment": "development",
            "allow_public_registration": True,
            "allow_private_integrations": True,
            "auth_rate_limit_per_minute": 20,
            "monitoring_mode": "simulated",
            "anomaly_sensitivity": "medium",
            "service_slos": {},
            "target_ranges": {},
            "llm_provider": "deterministic",
            "llm_api_key": "",
            "llm_timeout_seconds": 30.0,
            "llm_max_retries": 2,
            "llm_retry_backoff_seconds": 0.5,
            "agent_timeout_seconds": 90.0,
        }
    )
    monkeypatch.setattr(settings_manager._settings, "database_path", str(test_db))
    monkeypatch.setattr(repository, "_explicit_path", str(test_db))
    simulator.reset(ScenarioType.NORMAL)
    yield
    simulator.reset(ScenarioType.NORMAL)
