"""Level 02 Human Approval Gate Service.

Enforces the mandatory human-in-the-loop stop gate:
Incident -> Root Cause -> Recommendations -> Risk -> Validation -> Rollback -> Approval Package -> STOP.
Even after 'Approved – Not Executed' is recorded, zero infrastructure changes are executed.
"""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status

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


class ApprovalService:
    """Builds approval packages and records human approval decisions without ever executing changes."""

    def build_package(
        self,
        report: IncidentReport,
        *,
        persist: bool = True,
        actor_email: str = "system-workflow",
        ip_address: str = "",
    ) -> ApprovalPackage:
        existing = repository.get_approval_package(report.incident_id)
        version = (existing.recommendation_version + 1) if existing else 1
        prior_history = list(existing.decision_history) if existing else []
        package_id = existing.package_id if existing else f"PKG-{uuid.uuid4().hex[:8].upper()}"

        recommendations = recommendation_engine.generate(report, version=version)
        risk_assessment = risk_engine.assess(report, recommendations)
        validation_plan = validation_engine.build(report, recommendations)
        rollback_plan = rollback_engine.build(report, recommendations)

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
            dependencies=dependencies,
            approval_status=ApprovalStatus.PENDING_APPROVAL,
            recommendation_version=version,
            decision_history=prior_history,
            audit_trail_summary=(
                f"Package {package_id} v{version} generated at {now_iso}. "
                "Human approval required; zero automated remediation executed."
            ),
            execution_status="NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE",
            human_approval_banner="HUMAN APPROVAL REQUIRED – NO CHANGES HAVE BEEN APPLIED.",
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

        package = repository.get_approval_package(incident_id)
        if package is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Approval package for incident '{incident_id}' not found.",
            )

        new_status = ApprovalStatus(decision)
        if new_status in {ApprovalStatus.REJECTED, ApprovalStatus.CHANGES_REQUESTED} and not comments.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Comments are required when rejecting or requesting changes.",
            )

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
        banner = (
            "APPROVED – NOT EXECUTED (Human decision recorded; apply manually outside RootCause AI)."
            if new_status == ApprovalStatus.APPROVED_NOT_EXECUTED
            else "HUMAN APPROVAL REQUIRED – NO CHANGES HAVE BEEN APPLIED."
        )
        updated_package = package.model_copy(
            update={
                "approval_status": new_status,
                "updated_at": now_iso,
                "decision_history": updated_history,
                "execution_status": "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE",
                "human_approval_banner": banner,
                "audit_trail_summary": (
                    f"Latest decision: {new_status.value} by {approver.full_name} ({approver.role.value}) "
                    f"at {now_iso} on v{package.recommendation_version}. No execution performed."
                ),
            }
        )

        repository.save_approval_package(updated_package)
        repository.save_approval_decision(updated_package.package_id, incident_id, record)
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
                "version": package.recommendation_version,
                "new_status": new_status.value,
                "execution_status": updated_package.execution_status,
            },
        )
        return updated_package


approval_service = ApprovalService()
