"""Level 02 Human Approval Gate Service.

Enforces the mandatory human-in-the-loop stop gate and strict state transitions:
Incident -> Root Cause -> Recommendations -> Risk -> Validation -> Rollback -> Approval Package -> STOP.
Even after 'Approved – Not Executed' is recorded, zero infrastructure changes are executed.
"""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status

from backend.config import settings_manager
from backend.database.models import get_immediate_connection, init_database
from backend.database.repository import repository
from backend.remediation.recommendation_engine import recommendation_engine
from backend.remediation.risk_engine import risk_engine
from backend.remediation.rollback_engine import rollback_engine
from backend.remediation.validation_engine import validation_engine
from backend.schemas import (
    ApprovalDecisionRecord,
    ApprovalPackage,
    ApprovalStatus,
    IncidentReport,
    utc_now_iso,
)
from backend.security.audit import audit_logger
from backend.security.auth import AuthenticatedUser, ROLE_PERMISSIONS


ALLOWED_TRANSITIONS: dict[ApprovalStatus, frozenset[ApprovalStatus]] = {
    ApprovalStatus.PENDING_APPROVAL: frozenset(
        {
            ApprovalStatus.APPROVED_NOT_EXECUTED,
            ApprovalStatus.REJECTED,
            ApprovalStatus.CHANGES_REQUESTED,
        }
    ),
    # Terminal/reviewed states for a given version cannot silently transition without regenerating a new version
    ApprovalStatus.APPROVED_NOT_EXECUTED: frozenset(),
    ApprovalStatus.REJECTED: frozenset(),
    ApprovalStatus.CHANGES_REQUESTED: frozenset(),
}

PERMANENT_GATE_NOTICE = (
    "Human approval required. This platform does not execute remediation. "
    "No infrastructure changes have been applied."
)


class ApprovalService:
    """Builds approval packages and enforces atomic, non-executing human approval state transitions."""

    def build_package(
        self,
        report: IncidentReport,
        *,
        persist: bool = True,
        actor_email: str = "system-workflow",
        ip_address: str = "",
        service_slos: dict[str, float] | None = None,
        target_ranges: dict[str, tuple[float, float]] | None = None,
    ) -> ApprovalPackage:
        existing = repository.get_approval_package(report.incident_id)
        version = (existing.recommendation_version + 1) if existing else 1
        prior_history = list(existing.decision_history) if existing else []
        package_id = existing.package_id if existing else f"PKG-{uuid.uuid4().hex[:8].upper()}"

        cfg = settings_manager.get()
        eff_slos = cfg.service_slos if service_slos is None else service_slos
        eff_ranges = cfg.target_ranges if target_ranges is None else target_ranges

        recommendations = recommendation_engine.generate(report, version=version)
        risk_assessment = risk_engine.assess(report, recommendations)
        validation_plan = validation_engine.build(
            report,
            recommendations,
            service_slos=eff_slos,
            target_ranges=eff_ranges,
        )
        per_rec_rollbacks = rollback_engine.build_all(report, recommendations)
        rollback_plan = per_rec_rollbacks[0] if per_rec_rollbacks else rollback_engine.build(report, recommendations)

        blocked_recs = [r for r in recommendations if r.approval_blocked]
        pkg_approval_blocked = bool(blocked_recs) or bool(report.conflicting_signals)
        if blocked_recs:
            block_reason = " | ".join(dict.fromkeys(r.blocked_reason for r in blocked_recs if r.blocked_reason))
        elif report.conflicting_signals:
            block_reason = (
                f"Unresolved conflicting evidence ({len(report.conflicting_signals)} signal(s)): "
                + "; ".join(report.conflicting_signals[:2])
            )
        else:
            block_reason = ""

        affected_services = [
            s.strip() for s in report.affected_service.replace("->", "/").split("/") if s.strip()
        ]
        dependencies = sorted(
            {dep for rec in recommendations for dep in rec.required_resources}
        )
        now_iso = utc_now_iso()

        package = ApprovalPackage(
            package_id=package_id,
            incident_id=report.incident_id,
            created_at=existing.created_at if existing else now_iso,
            updated_at=now_iso,
            data_source=report.data_source,
            incident_summary=(
                f"[{report.severity.value}] {report.detected_abnormal_signal} on {report.affected_service} "
                f"(status: {report.lifecycle_status})"
            ),
            detection_info={
                "incident_timestamp": report.incident_timestamp,
                "severity": report.severity.value,
                "detected_abnormal_signal": report.detected_abnormal_signal,
                "observed_metric": report.observed_metric,
                "expected_baseline": report.expected_baseline,
                "data_source": report.data_source.value,
                "scenario": report.scenario,
            },
            affected_services=affected_services or [report.affected_service],
            root_cause_diagnosis=f"{report.probable_root_cause} — {report.detailed_explanation}",
            supporting_evidence=report.confirmed_observations or report.supporting_evidence,
            confidence_score=report.confidence_score,
            confidence_explanation=report.confidence_explanation,
            recommendations=recommendations,
            risk_assessment=risk_assessment,
            business_impact_summary=risk_assessment.business_impact.reasoning,
            technical_impact_summary=risk_assessment.technical_risks.reasoning,
            validation_plan=validation_plan,
            rollback_plan=rollback_plan,
            per_recommendation_rollbacks=per_rec_rollbacks,
            dependencies=dependencies,
            approval_status=ApprovalStatus.PENDING_APPROVAL,
            approval_blocked=pkg_approval_blocked,
            approval_block_reason=block_reason,
            recommendation_version=version,
            decision_history=prior_history,
            audit_trail_summary=(
                f"Package {package_id} v{version} generated at {now_iso}. "
                "Human approval required; zero automated remediation executed."
            ),
            execution_status="NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE",
            human_approval_banner=PERMANENT_GATE_NOTICE,
        )

        if persist:
            repository.save_approval_package(package)
            audit_logger.log(
                event_type="approval.package_generated",
                action="generate_approval_package",
                actor_email=actor_email,
                resource=f"approval:{package.package_id}",
                ip_address=ip_address,
                details={
                    "incident_id": report.incident_id,
                    "version": version,
                    "overall_risk": risk_assessment.overall_risk_level,
                    "execution_status": package.execution_status,
                },
            )
        return package

    def record_decision(
        self,
        *,
        incident_id: str,
        decision: str,
        approver: AuthenticatedUser,
        comments: str = "",
        ip_address: str = "",
    ) -> ApprovalPackage:
        if "approvals:decide" not in ROLE_PERMISSIONS[approver.role]:
            audit_logger.log(
                event_type="rbac.denied",
                action="approval_decision",
                status="denied",
                actor_id=approver.user_id,
                actor_email=approver.email,
                actor_role=approver.role.value,
                resource=f"approval:{incident_id}",
                ip_address=ip_address,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Engineer or Admin roles may submit approval decisions.",
            )

        new_status = ApprovalStatus(decision)
        if new_status in {ApprovalStatus.REJECTED, ApprovalStatus.CHANGES_REQUESTED} and not comments.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Comments are required when rejecting or requesting changes.",
            )

        db_path = settings_manager.get().database_path
        init_database(db_path)

        conflict_detail: str | None = None
        not_found = False
        updated_package: ApprovalPackage | None = None
        record: ApprovalDecisionRecord | None = None

        # Atomic BEGIN IMMEDIATE transaction prevents concurrent/duplicate decision races
        with get_immediate_connection(db_path) as conn:
            row = conn.execute(
                "SELECT package_json FROM approval_packages WHERE incident_id = ?",
                (incident_id,),
            ).fetchone()
            if not row:
                not_found = True
            else:
                package = ApprovalPackage.model_validate_json(row["package_json"])
                allowed = ALLOWED_TRANSITIONS.get(package.approval_status, frozenset())
                # Server-side safety guard: NEVER allow approval when unresolved evidence conflicts block remediation
                is_evidence_blocked = package.approval_blocked or any(
                    r.approval_blocked for r in package.recommendations
                )
                if new_status == ApprovalStatus.APPROVED_NOT_EXECUTED and is_evidence_blocked:
                    reason = package.approval_block_reason or next(
                        (r.blocked_reason for r in package.recommendations if r.blocked_reason),
                        "Unresolved contradictory or insufficient evidence requires manual investigation.",
                    )
                    conflict_detail = (
                        f"Approval blocked by server-side evidence safety policy: {reason} "
                        "Use 'Changes Requested' or 'Rejected' with review comments, then resolve "
                        "evidence conflicts before regenerating the package."
                    )
                elif new_status not in allowed:
                    conflict_detail = (
                        f"Invalid state transition: '{package.approval_status.value}' cannot transition to "
                        f"'{new_status.value}' on v{package.recommendation_version}. "
                        "Regenerate the recommendation package for a new version before re-reviewing."
                    )
                else:
                    now_iso = utc_now_iso()
                    record = ApprovalDecisionRecord(
                        decision_id=f"DEC-{uuid.uuid4().hex[:8].upper()}",
                        recommendation_version=package.recommendation_version,
                        previous_status=package.approval_status,
                        new_status=new_status,
                        approver_id=approver.user_id,
                        approver_name=approver.full_name,
                        approver_role=approver.role.value,
                        comments=comments.strip(),
                        timestamp=now_iso,
                    )
                    updated_history = list(package.decision_history) + [record]
                    updated_package = package.model_copy(
                        update={
                            "approval_status": new_status,
                            "updated_at": now_iso,
                            "decision_history": updated_history,
                            "execution_status": "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE",
                            "human_approval_banner": PERMANENT_GATE_NOTICE,
                            "audit_trail_summary": (
                                f"Latest decision: {new_status.value} by {approver.full_name} ({approver.role.value}) "
                                f"at {now_iso} on v{package.recommendation_version}. No execution performed."
                            ),
                        }
                    )
                    conn.execute(
                        """
                        UPDATE approval_packages
                        SET approval_status = ?, package_json = ?, updated_at = ?
                        WHERE incident_id = ?
                        """,
                        (
                            updated_package.approval_status.value,
                            updated_package.model_dump_json(),
                            now_iso,
                            incident_id,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO approval_decisions (
                            decision_id, package_id, incident_id, recommendation_version,
                            previous_status, new_status, approver_id, approver_name,
                            approver_role, comments, decided_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            record.decision_id,
                            updated_package.package_id,
                            incident_id,
                            record.recommendation_version,
                            record.previous_status.value,
                            record.new_status.value,
                            record.approver_id,
                            record.approver_name,
                            record.approver_role,
                            record.comments,
                            record.timestamp,
                        ),
                    )

        if not_found:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Approval package for incident '{incident_id}' not found.",
            )
        if conflict_detail is not None:
            audit_logger.log(
                event_type="approval.transition_blocked",
                action="invalid_state_transition",
                status="denied",
                actor_id=approver.user_id,
                actor_email=approver.email,
                actor_role=approver.role.value,
                resource=f"approval:{incident_id}",
                ip_address=ip_address,
                details={"detail": conflict_detail},
            )
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict_detail)

        assert updated_package is not None and record is not None
        audit_logger.log(
            event_type="approval.decision",
            action=f"decision:{new_status.value}",
            actor_id=approver.user_id,
            actor_email=approver.email,
            actor_role=approver.role.value,
            resource=f"approval:{updated_package.package_id}",
            ip_address=ip_address,
            details={
                "incident_id": incident_id,
                "decision_id": record.decision_id,
                "version": updated_package.recommendation_version,
                "new_status": new_status.value,
                "execution_status": updated_package.execution_status,
            },
        )
        return updated_package


approval_service = ApprovalService()
