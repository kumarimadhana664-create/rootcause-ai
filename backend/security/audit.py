"""Structured security and administrative audit logging with secret redaction."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.config import settings_manager
from backend.database.models import get_connection, init_database
from backend.schemas import utc_now_iso


_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "new_password",
        "current_password",
        "password_hash",
        "access_token",
        "refresh_token",
        "token",
        "secret",
        "api_key",
        "llm_api_key",
        "authorization",
    }
)


def redact_sensitive(obj: Any) -> Any:
    """Recursively redact sensitive fields before writing audit records."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            if str(k).lower() in _SENSITIVE_KEYS:
                cleaned[str(k)] = "[REDACTED]"
            else:
                cleaned[str(k)] = redact_sensitive(v)
        return cleaned
    if isinstance(obj, list):
        return [redact_sensitive(i) for i in obj]
    return obj


class AuditLogger:
    """Persists security, auth, RBAC, and system-change events to local SQLite."""

    @staticmethod
    def _db_path() -> str:
        return settings_manager.get().database_path

    def log(
        self,
        *,
        event_type: str,
        action: str,
        status: str = "success",
        actor_id: str | None = None,
        actor_email: str | None = None,
        actor_role: str | None = None,
        resource: str = "",
        ip_address: str = "",
        details: dict[str, Any] | None = None,
        db_path: str | None = None,
    ) -> None:
        target_db = db_path or self._db_path()
        try:
            init_database(target_db)
            safe_details = json.dumps(redact_sensitive(details or {}))
            with get_connection(target_db) as conn:
                conn.execute(
                    """
                    INSERT INTO audit_logs (
                        timestamp, event_type, actor_id, actor_email, actor_role,
                        action, resource, status, ip_address, details_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        utc_now_iso(),
                        event_type,
                        actor_id,
                        actor_email,
                        actor_role,
                        action,
                        resource,
                        status,
                        ip_address,
                        safe_details,
                    ),
                )
        except sqlite3.Error:
            # Never break the request path solely because audit write failed
            pass

    def list_logs(
        self,
        limit: int = 100,
        event_type: str | None = None,
        db_path: str | None = None,
    ) -> list[dict[str, Any]]:
        target_db = db_path or self._db_path()
        init_database(target_db)
        with get_connection(target_db) as conn:
            if event_type:
                rows = conn.execute(
                    """
                    SELECT id, timestamp, event_type, actor_id, actor_email, actor_role,
                           action, resource, status, ip_address, details_json
                    FROM audit_logs
                    WHERE event_type = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (event_type, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, timestamp, event_type, actor_id, actor_email, actor_role,
                           action, resource, status, ip_address, details_json
                    FROM audit_logs
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [
            {
                "id": row["id"],
                "timestamp": row["timestamp"],
                "event_type": row["event_type"],
                "actor_id": row["actor_id"],
                "actor_email": row["actor_email"],
                "actor_role": row["actor_role"],
                "action": row["action"],
                "resource": row["resource"],
                "status": row["status"],
                "ip_address": row["ip_address"],
                "details": json.loads(row["details_json"] or "{}"),
            }
            for row in rows
        ]


audit_logger = AuditLogger()
