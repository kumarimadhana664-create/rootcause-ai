"""SQLite schema and connection management for ROOTCAUSE AI local storage.

Security boundary: This database stores ONLY ROOTCAUSE AI's own application
state (incidents, agent execution history, metric snapshots). It is completely
isolated from monitored infrastructure databases.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY,
    incident_timestamp TEXT NOT NULL,
    severity TEXT NOT NULL,
    affected_service TEXT NOT NULL,
    affected_component TEXT NOT NULL,
    data_source TEXT NOT NULL,
    scenario TEXT NOT NULL,
    investigation_status TEXT NOT NULL,
    diagnosis_status TEXT NOT NULL,
    detected_abnormal_signal TEXT NOT NULL,
    probable_root_cause TEXT NOT NULL,
    confidence_score INTEGER NOT NULL,
    report_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    incident_id TEXT,
    agent_name TEXT NOT NULL,
    current_task TEXT NOT NULL,
    execution_status TEXT NOT NULL,
    findings TEXT NOT NULL,
    execution_timestamp TEXT NOT NULL,
    duration_ms REAL NOT NULL,
    output_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metric_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    service TEXT NOT NULL,
    data_source TEXT NOT NULL,
    scenario TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_incidents_timestamp ON incidents(incident_timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_agent_runs_timestamp ON agent_runs(execution_timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metric_snapshots(timestamp DESC);
"""


def init_database(db_path: str | Path) -> None:
    """Create local SQLite tables if they do not exist."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(path)) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()


@contextmanager
def get_connection(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection configured with row factory."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
