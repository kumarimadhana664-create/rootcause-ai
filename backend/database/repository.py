"""Repository layer for local SQLite incident, agent run, and metric persistence."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import Lock
from typing import Any

from backend.config import settings_manager
from backend.database.models import get_connection, init_database
from backend.schemas import (
    AgentExecutionRecord,
    ApprovalDecisionRecord,
    ApprovalPackage,
    DataSourceType,
    IncidentReport,
    MetricSample,
    utc_now_iso,
)


class IncidentRepository:
    """Thread-safe SQLite repository for ROOTCAUSE AI local application data."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._explicit_path = str(db_path) if db_path else None
        self._init_lock = Lock()
        self._initialized_paths: set[str] = set()
        self._metric_write_counter: int = 0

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
                    affected_component, data_source, scenario, lifecycle_status,
                    owner_id, resolved_at, resolution_notes,
                    investigation_status, diagnosis_status, detected_abnormal_signal,
                    probable_root_cause, confidence_score, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.incident_id,
                    report.incident_timestamp,
                    report.severity.value,
                    report.affected_service,
                    report.affected_component,
                    report.data_source.value,
                    report.scenario,
                    report.lifecycle_status,
                    report.owner_id,
                    report.resolved_at,
                    report.resolution_notes,
                    report.investigation_status,
                    report.diagnosis_status,
                    report.detected_abnormal_signal,
                    report.probable_root_cause,
                    report.confidence_score,
                    report.model_dump_json(),
                ),
            )

    def update_incident_lifecycle(
        self,
        incident_id: str,
        lifecycle_status: str,
        resolution_notes: str = "",
        owner_id: str | None = None,
    ) -> IncidentReport | None:
        path = self._ensure_initialized()
        report = self.get_incident(incident_id)
        if report is None:
            return None
        resolved_at = utc_now_iso() if lifecycle_status == "resolved" else None
        updated = report.model_copy(
            update={
                "lifecycle_status": lifecycle_status,
                "resolution_notes": resolution_notes or report.resolution_notes,
                "resolved_at": resolved_at,
                "owner_id": owner_id or report.owner_id,
            }
        )
        self.save_incident(updated)
        return updated

    def list_incidents(
        self,
        limit: int = 100,
        offset: int = 0,
        severity: str | None = None,
        lifecycle_status: str | None = None,
        data_source: str | None = None,
    ) -> list[IncidentReport]:
        path = self._ensure_initialized()
        clauses: list[str] = []
        params: list[Any] = []
        if severity:
            clauses.append("severity = ?")
            params.append(severity.upper())
        if lifecycle_status:
            clauses.append("lifecycle_status = ?")
            params.append(lifecycle_status.lower())
        if data_source:
            clauses.append("data_source = ?")
            params.append(data_source.upper())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([limit, offset])
        try:
            with get_connection(path) as conn:
                rows = conn.execute(
                    f"SELECT report_json FROM incidents {where_sql} ORDER BY incident_timestamp DESC LIMIT ? OFFSET ?",
                    tuple(params),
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
            conn.executemany(
                """
                INSERT INTO agent_runs (
                    run_id, incident_id, agent_name, current_task,
                    execution_status, findings, execution_timestamp,
                    duration_ms, output_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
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
                    )
                    for item in executions
                ],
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
        return [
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
            for row in rows
        ]

    def save_metric_snapshot(self, sample: MetricSample) -> None:
        path = self._ensure_initialized()
        retention = settings_manager.get().metric_retention_rows
        self._metric_write_counter += 1
        should_prune = (self._metric_write_counter % 50) == 0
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
            if should_prune:
                conn.execute(
                    """
                    DELETE FROM metric_snapshots
                    WHERE id NOT IN (
                        SELECT id FROM metric_snapshots ORDER BY id DESC LIMIT ?
                    )
                    """,
                    (retention,),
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

    # ------------------------------------------------------------------
    # Level 02: Approval Packages & Human Decision History
    # ------------------------------------------------------------------

    def save_approval_package(self, package: ApprovalPackage) -> None:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO approval_packages (
                    package_id, incident_id, approval_status, recommendation_version,
                    data_source, package_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    package.package_id,
                    package.incident_id,
                    package.approval_status.value,
                    package.recommendation_version,
                    package.data_source.value,
                    package.model_dump_json(),
                    package.created_at,
                    package.updated_at,
                ),
            )

    def get_approval_package(self, incident_id: str) -> ApprovalPackage | None:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            row = conn.execute(
                "SELECT package_json FROM approval_packages WHERE incident_id = ?",
                (incident_id,),
            ).fetchone()
        if not row:
            return None
        return ApprovalPackage.model_validate_json(row["package_json"])

    def list_approval_packages(
        self,
        limit: int = 100,
        approval_status: str | None = None,
    ) -> list[ApprovalPackage]:
        path = self._ensure_initialized()
        try:
            with get_connection(path) as conn:
                if approval_status:
                    rows = conn.execute(
                        """
                        SELECT package_json FROM approval_packages
                        WHERE approval_status = ?
                        ORDER BY updated_at DESC LIMIT ?
                        """,
                        (approval_status, limit),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT package_json FROM approval_packages ORDER BY updated_at DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
            return [ApprovalPackage.model_validate_json(r["package_json"]) for r in rows]
        except sqlite3.Error:
            return []

    def save_approval_decision(self, package_id: str, incident_id: str, decision: ApprovalDecisionRecord) -> None:
        path = self._ensure_initialized()
        with get_connection(path) as conn:
            conn.execute(
                """
                INSERT INTO approval_decisions (
                    decision_id, package_id, incident_id, recommendation_version,
                    previous_status, new_status, approver_id, approver_name,
                    approver_role, comments, decided_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.decision_id,
                    package_id,
                    incident_id,
                    decision.recommendation_version,
                    decision.previous_status.value,
                    decision.new_status.value,
                    decision.approver_id,
                    decision.approver_name,
                    decision.approver_role,
                    decision.comments,
                    decision.timestamp,
                ),
            )


repository = IncidentRepository()
