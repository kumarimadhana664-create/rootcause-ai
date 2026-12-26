"""Level 02 Recommendation-Specific Rollback Planning Engine.

Produces tailored rollback plans based on the actual proposed remediation type:
- ``investigation_only``: rollback not applicable (read-only triage only)
- ``deployment_rollback``: restore verified previous release artifact
- ``database_configuration``: restore prior DB/pool settings and verify connectivity
- ``storage_expansion``: explicitly explains why shrinking/reversal is unsafe or unsupported
- ``infrastructure_scaling``: supported scale-back procedure & load prerequisites
- ``configuration_change``: restore verified prior configuration artifact

Never invents previous release IDs, config versions, or backup names. Explicitly states
when manual confirmation is required.
"""

from __future__ import annotations

from typing import Literal

from backend.schemas import IncidentReport, RemediationRecommendation, RollbackPlan

RollbackType = Literal[
    "investigation_only",
    "deployment_rollback",
    "database_configuration",
    "storage_expansion",
    "infrastructure_scaling",
    "configuration_change",
]


def classify_rollback_type(rec: RemediationRecommendation | None) -> RollbackType:
    """Classify the rollback category from the actual recommendation content."""
    if rec is None:
        return "configuration_change"

    text = f"{rec.title} {rec.proposed_action}".lower()

    if rec.requires_manual_investigation and ("do not modify" in text or "manual telemetry" in text or "manual investigation" in text):
        return "investigation_only"
    if any(k in text for k in ("expand", "resize", "volume", "storage")):
        return "storage_expansion"
    if any(k in text for k in ("deployment rollback", "release artifact", "roll back", "promote the last")):
        return "deployment_rollback"
    if any(k in text for k in ("connection pool", "hikaripool", "database", "statement_timeout", "pgbouncer")):
        return "database_configuration"
    if any(k in text for k in ("scale-out", "scale out", "replica", "horizontal", "cpu quota", "scale ")):
        return "infrastructure_scaling"
    return "configuration_change"


class RollbackEngine:
    """Generates recommendation-specific, honest rollback plans with zero fabricated artifacts."""

    @staticmethod
    def _extract_deployment_event(report: IncidentReport) -> str | None:
        for ev in report.correlated_events:
            lower = ev.lower()
            if any(k in lower for k in ("deployment", "release", "rollout")):
                return ev
        return None

    def build_for_recommendation(
        self,
        report: IncidentReport,
        rec: RemediationRecommendation | None,
    ) -> RollbackPlan:
        """Build an individual rollback assessment tailored to a single recommendation."""
        rb_type = classify_rollback_type(rec)
        rec_id = rec.recommendation_id if rec else ""
        svc = report.affected_service
        primary_title = rec.title if rec else "approved remediation"
        deploy_event = self._extract_deployment_event(report)

        if rb_type == "investigation_only":
            return RollbackPlan(
                recommendation_id=rec_id,
                rollback_applicable=False,
                rollback_type="investigation_only",
                applicability_reason=(
                    "Rollback is NOT applicable because the primary recommendation is read-only manual "
                    "investigation with zero infrastructure, configuration, or deployment changes."
                ),
                trigger_conditions=["Not applicable — no change is performed during read-only investigation."],
                artifact_to_restore="None (no artifact modified).",
                rollback_steps=[
                    "No rollback action required for read-only telemetry/log inspection.",
                    "If a separate change is proposed after investigation concludes, regenerate the approval package.",
                ],
                recovery_prerequisites=["None for read-only triage."],
                backup_requirements=["No backup required for read-only inspection."],
                responsible_role="On-Call SRE",
                expected_recovery_time="0 minutes (no change applied; read-only triage)",
                rollback_validation=["Confirm no configuration or deployment changes occurred during triage."],
                rollback_risks=["No rollback risk; risk is limited to delayed mitigation while gathering evidence."],
                manual_recovery_requirements=["Continue manual diagnosis until evidence supports a safe change."],
                guarantee_disclaimer=(
                    "No infrastructure change is proposed in this investigation-only plan; "
                    "rollback does not apply."
                ),
            )

        if rb_type == "storage_expansion":
            return RollbackPlan(
                recommendation_id=rec_id,
                rollback_applicable=False,
                rollback_type="storage_expansion",
                applicability_reason=(
                    "Direct reversal (shrinking an expanded volume) is typically NOT supported online and "
                    "carries significant risk of data corruption. Treat storage expansion as effectively "
                    "one-way unless a verified pre-change snapshot restore procedure is approved."
                ),
                trigger_conditions=[
                    "Unexpected I/O degradation, mount errors, or replication alerts after resize/cleanup.",
                    "Any metric in ValidationPlan breaches failure criteria for >2 consecutive minutes.",
                ],
                artifact_to_restore=(
                    f"No safe in-place shrink for {svc} volume — manual confirmation of verified "
                    "pre-change volume snapshot ID required if full restore is ever needed."
                ),
                rollback_steps=[
                    f"Halt further resize or cleanup operations on {svc} immediately.",
                    "Do NOT attempt to shrink the mounted volume in place.",
                    "Verify filesystem health and replication status using read-only checks.",
                    "If severe corruption occurs, escalate to Infrastructure/DBA Lead to evaluate restoring from the manually confirmed pre-change snapshot.",
                    "Re-run read-only monitoring in RootCause AI and verify recovery.",
                ],
                recovery_prerequisites=[
                    "Manual confirmation of a verified pre-change volume snapshot (do not assume one exists).",
                    "Infrastructure Lead and Database/Service Owner available during the change window.",
                ],
                backup_requirements=[
                    "Verified pre-change volume snapshot (snapshot ID must be manually confirmed before change).",
                    "Documented pre-change disk layout and mount configuration.",
                ],
                responsible_role="Infrastructure Lead & Database/Service Owner",
                expected_recovery_time="30–120+ minutes if snapshot restore is required (estimate; unverified)",
                rollback_validation=[
                    "Verify volume mount health and zero filesystem/I/O errors.",
                    "Confirm data consistency and replication lag remain healthy.",
                ],
                rollback_risks=[
                    "Storage expansion is generally irreversible without downtime and snapshot restore.",
                    "Restoring an older snapshot may lose writes committed after the snapshot timestamp.",
                ],
                manual_recovery_requirements=[
                    "Manual DBA/Infrastructure sign-off required before any snapshot restore or data reconciliation."
                ],
                guarantee_disclaimer=(
                    "Rollback is NOT guaranteed and volume shrinking is generally unsafe. "
                    "Verify snapshot existence and recovery objectives manually before approving."
                ),
            )

        if rb_type == "deployment_rollback":
            artifact = (
                f"Revert change associated with event '{deploy_event}' (manually confirm exact previous release artifact ID)"
                if deploy_event
                else f"Restore last verified release artifact for {svc} (exact artifact ID/SHA must be manually confirmed; not invented)"
            )
            return RollbackPlan(
                recommendation_id=rec_id,
                rollback_applicable=True,
                rollback_type="deployment_rollback",
                applicability_reason=(
                    f"Applicable if the previous release artifact for {svc} is verified compatible with "
                    "current database schemas and external contracts."
                ),
                trigger_conditions=[
                    "HTTP 5xx rate or latency breaches ValidationPlan failure criteria for >2 consecutive minutes.",
                    "Health/readiness probes fail on canary or production replicas.",
                ],
                artifact_to_restore=artifact,
                rollback_steps=[
                    f"Halt the ongoing rollout for '{primary_title}' immediately.",
                    f"Manually confirm the previous known-good release artifact ID for {svc} in CI/CD.",
                    f"Redeploy the verified previous release artifact to {svc} in a staged rolling manner.",
                    "Verify service health endpoints return HTTP 200 across all replicas.",
                    "Re-run RootCause AI read-only monitoring check to confirm error rate recovery.",
                ],
                recovery_prerequisites=[
                    "Verified previous release artifact retained in registry/CI/CD (confirm manually).",
                    "Confirmed schema backward compatibility between current DB and previous release.",
                ],
                backup_requirements=[
                    "Record current release ID and configuration state prior to rollback.",
                    "Confirm database migration backup if any schema change accompanied the release.",
                ],
                responsible_role="Release Manager & On-Call SRE",
                expected_recovery_time="5–15 minutes (estimate; depends on deployment rollout speed)",
                rollback_validation=[
                    f"Confirm {svc} readiness probes return HTTP 200.",
                    "Verify HTTP 5xx error rate returns toward pre-change baseline.",
                ],
                rollback_risks=[
                    "Rollback reverts non-breaking features bundled in the same release.",
                    "Incompatible database migrations may block clean application rollback.",
                ],
                manual_recovery_requirements=[
                    "Manual verification of any database migrations or async queue message formats."
                ],
                guarantee_disclaimer=(
                    "Rollback is NOT guaranteed; irreversible schema migrations or external side effects "
                    "may require manual operator intervention."
                ),
            )

        if rb_type == "database_configuration":
            return RollbackPlan(
                recommendation_id=rec_id,
                rollback_applicable=True,
                rollback_type="database_configuration",
                applicability_reason=(
                    "Applicable to reversible connection-pool and timeout configuration settings once "
                    "previous values are manually confirmed."
                ),
                trigger_conditions=[
                    "Database CPU/memory saturation spikes after pool changes.",
                    "Any metric in ValidationPlan breaches failure criteria for >2 consecutive minutes.",
                    "New connection-storm, deadlock, or transaction error alerts fire.",
                ],
                artifact_to_restore=(
                    f"Restore verified prior database/connection-pool settings for {svc} "
                    "(exact prior config commit/version must be manually confirmed before change)."
                ),
                rollback_steps=[
                    f"Halt staged configuration rollout for '{primary_title}' immediately.",
                    f"Restore the manually confirmed prior connection-pool/timeout settings for {svc}.",
                    f"Perform a controlled rolling reload/restart of {svc} to drain active connections cleanly.",
                    "Verify database connectivity, active connection counts, and absence of lock spikes.",
                    "Re-run RootCause AI read-only monitoring check and escalate if latency remains elevated.",
                ],
                recovery_prerequisites=[
                    "Exact previous pool/timeout configuration values recorded and verified before change.",
                    "Database Owner and On-Call SRE available throughout the change window.",
                ],
                backup_requirements=[
                    "Exported pre-change configuration snapshot (manual confirmation required).",
                    "Verified database backup/snapshot if server-level DB parameters are modified.",
                ],
                responsible_role="On-Call SRE & Database Owner",
                expected_recovery_time="5–20 minutes (estimate; depends on connection drain and restart time)",
                rollback_validation=[
                    f"Verify {svc} connects cleanly to the database with zero timeout bursts.",
                    "Confirm active DB connections and query latency return to pre-change levels or better.",
                ],
                rollback_risks=[
                    "Restoring smaller pool limits does not automatically clear existing request backlogs or DB locks.",
                    "In-flight transactions interrupted during restart may require client retry.",
                ],
                manual_recovery_requirements=[
                    "Manual inspection of long-running transactions/locks if connection saturation persists."
                ],
                guarantee_disclaimer=(
                    "Rollback is NOT guaranteed; active transactions, queued backlogs, or server-side "
                    "DB state may require manual intervention."
                ),
            )

        if rb_type == "infrastructure_scaling":
            return RollbackPlan(
                recommendation_id=rec_id,
                rollback_applicable=True,
                rollback_type="infrastructure_scaling",
                applicability_reason=(
                    f"Supported by scaling {svc} back to its manually confirmed prior replica count or "
                    "compute limit once load permits."
                ),
                trigger_conditions=[
                    "Unexpected downstream saturation (e.g., DB pool exhaustion) caused by additional replicas.",
                    "Any metric in ValidationPlan breaches failure criteria for >2 consecutive minutes.",
                ],
                artifact_to_restore=(
                    f"Restore manually confirmed pre-change replica count / compute quota for {svc} "
                    "(verify exact baseline count before scaling)."
                ),
                rollback_steps=[
                    f"Confirm current traffic level on {svc} can be handled by the prior replica count.",
                    f"Step down {svc} replicas/quotas gradually back to the verified pre-change setting.",
                    "Monitor CPU, latency, and error rate for at least 5 minutes after each step-down.",
                    "Re-run RootCause AI read-only monitoring check to confirm stability.",
                ],
                recovery_prerequisites=[
                    "Exact pre-change replica count and resource limits recorded manually.",
                    "Confirm autoscaler policies will not immediately re-scale during manual rollback.",
                ],
                backup_requirements=[
                    "Pre-change deployment/autoscaler manifest snapshot (manual confirmation required)."
                ],
                responsible_role="On-Call SRE & Service Owner",
                expected_recovery_time="3–10 minutes (estimate; depends on graceful pod termination)",
                rollback_validation=[
                    f"Confirm {svc} replicas are Healthy/Ready at the prior count.",
                    "Verify latency and error rate remain within safe thresholds.",
                ],
                rollback_risks=[
                    "Scaling back while traffic remains elevated may immediately re-trigger saturation."
                ],
                manual_recovery_requirements=[
                    "Manual confirmation of traffic normalization before scaling back."
                ],
                guarantee_disclaimer=(
                    "Rollback is NOT guaranteed; scaling down under sustained load can cause immediate saturation."
                ),
            )

        # Default: configuration_change
        return RollbackPlan(
            recommendation_id=rec_id,
            rollback_applicable=True,
            rollback_type="configuration_change",
            applicability_reason=(
                f"Applicable to reversible configuration changes on {svc} once the exact prior "
                "configuration version is manually confirmed."
            ),
            trigger_conditions=[
                "Any metric in ValidationPlan breaches failure criteria for >2 consecutive minutes.",
                f"Secondary saturation observed on {svc} or observed dependencies.",
            ],
            artifact_to_restore=(
                f"Restore prior versioned configuration for {svc} "
                "(exact commit SHA/version must be manually confirmed before change)."
            ),
            rollback_steps=[
                f"Halt any ongoing staged rollout for '{primary_title}' immediately.",
                f"Apply the manually confirmed prior configuration artifact for {svc}.",
                f"Perform a controlled reload/rolling restart of {svc} if required.",
                "Verify health endpoints return HTTP 200 and error rates stabilize.",
                "Re-run RootCause AI read-only monitoring check and escalate if degraded.",
            ],
            recovery_prerequisites=[
                "Prior configuration artifact manually verified in version control.",
                "On-Call SRE & Service Owner available throughout the change window.",
            ],
            backup_requirements=[
                "Snapshot of current configuration values recorded prior to change (manual confirmation required)."
            ],
            responsible_role="On-Call SRE & Service Owner",
            expected_recovery_time="5–15 minutes (estimate; depends on reload/restart duration)",
            rollback_validation=[
                f"Confirm {svc} health checks return HTTP 200 across all replicas.",
                "Verify error rate and latency stabilize to pre-change levels or better.",
            ],
            rollback_risks=[
                "In-flight requests during config reload may fail transiently.",
                "Restoring configuration does not automatically undo external downstream state changes.",
            ],
            manual_recovery_requirements=[
                "Manual verification of downstream dependencies if errors persist after config restore."
            ],
            guarantee_disclaimer=(
                "Rollback is NOT guaranteed; external dependency side effects or in-flight state "
                "changes may require manual operator verification."
            ),
        )

    def build_all(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
    ) -> list[RollbackPlan]:
        """Generate an independent rollback assessment for EVERY recommendation."""
        if not recommendations:
            return [self.build_for_recommendation(report, None)]
        return [self.build_for_recommendation(report, rec) for rec in recommendations]

    def build(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
    ) -> RollbackPlan:
        """Backward-compatible single rollback summary (first recommendation's assessment)."""
        return self.build_all(report, recommendations)[0]


rollback_engine = RollbackEngine()
