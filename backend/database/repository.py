"""Repository layer for local SQLite incident, agent run, and metric persistence."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import Lock
from typing import Any

from backend.config import settings_manager
from backend.database.models import get_connection, init_database
from backend.schemas import AgentExecutionRecord, DataSourceType, IncidentReport, MetricSample


class IncidentRepository:
    """Thread-safe SQLite repository for ROOTCAUSE AI local application data."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._explicit_path = str(db_path) if db_path else None
        self._init_lock = Lock()
        self._initialized_paths: set[str] = set()

    @property
    def db_path(self) -> str:
        if self._explicit_path:
            return self._explicit_path
        return settings_manager.get().database_path

    def _ensure_initialized(self) -> str:
        path = self.db_path
        if path not in self._initialized_paths:
            with self._init_lock:
                if path not in self._initialized_paths:
                    init_database(path)
                    self._initialized_paths.add(path)
        return path

    def save_incident(self, report: IncidentReport) -> None:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO incidents (
                    incident_id, incident_timestamp, severity, affected_service,
                    affected_component, data_source, scenario, investigation_status,
                    diagnosis_status, detected_abnormal_signal, probable_root_cause,
                    confidence_score, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.incident_id,
                    report.incident_timestamp,
                    report.severity.value,
                    report.affected_service,
                    report.affected_component,
                    report.data_source.value,
                    report.scenario,
                    report.investigation_status,
                    report.diagnosis_status,
                    report.detected_abnormal_signal,
                    report.probable_root_cause,
                    report.confidence_score,
                    report.model_dump_json(),
                ),
            )

    def list_incidents(self, limit: int = 100) -> list[IncidentReport]:
        path = self._ensure_initialized()
        try:
            with get_connection(path) as conn:
                rows = conn.execute(
                    "SELECT report_json FROM incidents ORDER BY incident_timestamp DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [IncidentReport.model_validate_json(row["report_json"]) for row in rows]
        except sqlite3.Error:
            return []

    def get_incident(self, incident_id: str) -> IncidentReport | None:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            row = conn.execute(
                "SELECT report_json FROM incidents WHERE incident_id = ?",
                (incident_id,),
            ).fetchone()
        if not row:
            return None
        return IncidentReport.model_validate_json(row["report_json"])

    def save_agent_runs(
        self,
        run_id: str,
        executions: list[AgentExecutionRecord],
        incident_id: str | None = None,
    ) -> None:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            for item in executions:
                conn.execute(
                    """
                    INSERT INTO agent_runs (
                        run_id, incident_id, agent_name, current_task,
                        execution_status, findings, execution_timestamp,
                        duration_ms, output_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        incident_id,
                        item.agent_name,
                        item.current_task,
                        item.execution_status,
                        item.findings,
                        item.execution_timestamp,
                        item.duration_ms,
                        json.dumps(item.output),
                    ),
                )

    def list_agent_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            rows = conn.execute(
                """
                SELECT run_id, incident_id, agent_name, current_task, execution_status,
                       findings, execution_timestamp, duration_ms, output_json
                FROM agent_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "run_id": row["run_id"],
                    "incident_id": row["incident_id"],
                    "agent_name": row["agent_name"],
                    "current_task": row["current_task"],
                    "execution_status": row["execution_status"],
                    "findings": row["findings"],
                    "execution_timestamp": row["execution_timestamp"],
                    "duration_ms": row["duration_ms"],
                    "output": json.loads(row["output_json"]),
                }
            )
        return results

    def save_metric_snapshot(self, sample: MetricSample) -> None:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            conn.execute(
                """
                INSERT INTO metric_snapshots (timestamp, service, data_source, scenario, payload_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    sample.timestamp,
                    sample.service,
                    sample.data_source.value,
                    sample.scenario,
                    sample.model_dump_json(),
                ),
            )
            # Keep local table bounded to last 500 samples
            conn.execute(
                """
                DELETE FROM metric_snapshots
                WHERE id NOT IN (
                    SELECT id FROM metric_snapshots ORDER BY id DESC LIMIT 500
                )
                """
            )

    def list_metric_snapshots(
        self,
        limit: int = 120,
        data_source: DataSourceType | None = None,
    ) -> list[MetricSample]:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            if data_source is not None:
                rows = conn.execute(
                    """
                    SELECT payload_json FROM metric_snapshots
                    WHERE data_source = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (data_source.value, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM metric_snapshots ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        samples = [MetricSample.model_validate_json(row["payload_json"]) for row in rows]
        samples.reverse()
        return samples


repository = IncidentRepository()
