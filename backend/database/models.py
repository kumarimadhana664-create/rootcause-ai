"""SQLite schema, migrations, WAL configuration, and connection management.

Security boundary: This database stores ONLY ROOTCAUSE AI's own application
state (incidents, agent execution history, metric snapshots, users, sessions,
login attempts, and audit logs). It is completely isolated from monitored
infrastructure databases.
"""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Iterator


CURRENT_SCHEMA_VERSION = 4
_DB_INIT_LOCK = Lock()
_INITIALIZED_DBS: set[str] = set()

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY,
    incident_timestamp TEXT NOT NULL,
    severity TEXT NOT NULL,
    affected_service TEXT NOT NULL,
    affected_component TEXT NOT NULL,
    data_source TEXT NOT NULL,
    scenario TEXT NOT NULL,
    lifecycle_status TEXT NOT NULL DEFAULT 'active',
    owner_id TEXT,
    resolved_at TEXT,
    resolution_notes TEXT NOT NULL DEFAULT '',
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
"""

SCHEMA_V2_AUTH_AUDIT = """
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'engineer', 'viewer')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    family_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    access_token_hash TEXT UNIQUE NOT NULL,
    refresh_token_hash TEXT UNIQUE NOT NULL,
    access_expires_at TEXT NOT NULL,
    refresh_expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    ip_address TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS login_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL,
    ip_address TEXT NOT NULL,
    success INTEGER NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    attempted_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor_id TEXT,
    actor_email TEXT,
    actor_role TEXT,
    action TEXT NOT NULL,
    resource TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'success',
    ip_address TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_incidents_timestamp ON incidents(incident_timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_incidents_severity ON incidents(severity);
CREATE INDEX IF NOT EXISTS idx_incidents_lifecycle ON incidents(lifecycle_status);
CREATE INDEX IF NOT EXISTS idx_agent_runs_timestamp ON agent_runs(execution_timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_agent_runs_incident ON agent_runs(incident_id);
CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metric_snapshots(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_source ON metric_snapshots(data_source);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_family ON sessions(family_id);
CREATE INDEX IF NOT EXISTS idx_login_attempts_lookup ON login_attempts(email, ip_address, attempted_at);
CREATE INDEX IF NOT EXISTS idx_audit_logs_ts ON audit_logs(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_event ON audit_logs(event_type);

CREATE TABLE IF NOT EXISTS performance_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL,
    metric_kind TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    duration_ms REAL NOT NULL,
    status_code INTEGER NOT NULL DEFAULT 200,
    timed_out INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_perf_samples_kind_ts ON performance_samples(metric_kind, recorded_at DESC);

CREATE TABLE IF NOT EXISTS approval_packages (
    package_id TEXT PRIMARY KEY,
    incident_id TEXT UNIQUE NOT NULL,
    approval_status TEXT NOT NULL,
    recommendation_version INTEGER NOT NULL DEFAULT 1,
    data_source TEXT NOT NULL,
    package_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approval_decisions (
    decision_id TEXT PRIMARY KEY,
    package_id TEXT NOT NULL,
    incident_id TEXT NOT NULL,
    recommendation_version INTEGER NOT NULL,
    previous_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    approver_id TEXT NOT NULL,
    approver_name TEXT NOT NULL,
    approver_role TEXT NOT NULL,
    comments TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL,
    FOREIGN KEY (package_id) REFERENCES approval_packages(package_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_approval_packages_status ON approval_packages(approval_status);
CREATE INDEX IF NOT EXISTS idx_approval_packages_incident ON approval_packages(incident_id);
CREATE INDEX IF NOT EXISTS idx_approval_decisions_incident ON approval_decisions(incident_id, decided_at DESC);
"""


def _ensure_incident_columns(conn: sqlite3.Connection) -> None:
    """Safely migrate legacy incidents tables missing v2 lifecycle columns."""
    existing = {
        row[1] for row in conn.execute("PRAGMA table_info(incidents)").fetchall()
    }
    migrations = [
        ("lifecycle_status", "ALTER TABLE incidents ADD COLUMN lifecycle_status TEXT NOT NULL DEFAULT 'active'"),
        ("owner_id", "ALTER TABLE incidents ADD COLUMN owner_id TEXT"),
        ("resolved_at", "ALTER TABLE incidents ADD COLUMN resolved_at TEXT"),
        ("resolution_notes", "ALTER TABLE incidents ADD COLUMN resolution_notes TEXT NOT NULL DEFAULT ''"),
    ]
    for col_name, alter_sql in migrations:
        if col_name not in existing:
            conn.execute(alter_sql)


def init_database(db_path: str | Path) -> None:
    """Create and migrate local SQLite tables with WAL durability and foreign keys."""
    resolved = str(Path(db_path).resolve())
    if resolved in _INITIALIZED_DBS and Path(db_path).exists():
        return
    with _DB_INIT_LOCK:
        if resolved in _INITIALIZED_DBS and Path(db_path).exists():
            return
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(path), timeout=15.0) as conn:
            conn.execute("PRAGMA busy_timeout=10000;")
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.executescript(SCHEMA_V1)
            _ensure_incident_columns(conn)
            conn.executescript(SCHEMA_V2_AUTH_AUDIT)
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
                (CURRENT_SCHEMA_VERSION,),
            )
            conn.commit()
        _INITIALIZED_DBS.add(resolved)


def check_database_ready(db_path: str | Path) -> tuple[bool, str]:
    """Verify SQLite database is reachable and responsive."""
    try:
        t0 = time.perf_counter()
        with get_connection(db_path) as conn:
            conn.execute("SELECT 1").fetchone()
        ms = (time.perf_counter() - t0) * 1000.0
        return True, f"SQLite ready ({ms:.2f}ms)"
    except Exception as exc:
        return False, f"SQLite unavailable: {exc}"


@contextmanager
def get_connection(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with WAL mode, foreign keys, and connect/query latency tracking."""
    from backend.security.middleware import performance_monitor

    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    t_conn0 = time.perf_counter()
    conn = sqlite3.connect(str(path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=10000;")
    connect_ms = (time.perf_counter() - t_conn0) * 1000.0
    performance_monitor.record_db_connect(connect_ms)

    t_query0 = time.perf_counter()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
        performance_monitor.record_db_query((time.perf_counter() - t_query0) * 1000.0)


@contextmanager
def get_immediate_connection(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection inside an immediate write-locked transaction."""
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
