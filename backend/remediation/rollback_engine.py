"""Level 02 Specific Rollback Planning Engine."""

from __future__ import annotations

from backend.schemas import IncidentReport, RemediationRecommendation, RollbackPlan


class RollbackEngine:
    """Generates actionable rollback triggers, artifacts, roles, steps, and non-guarantee disclaimers."""

    @staticmethod
    def _extract_artifact(report: IncidentReport) -> str:
        for ev in report.correlated_events:
            lower = ev.lower()
            if "deployment" in lower or "release" in lower or "rollout" in lower:
                return f"Revert deployment referenced in event: {ev}"
        return f"Restore prior versioned config / release SHA for {report.affected_service} (verify before change)"

    def build(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
    ) -> RollbackPlan:
        cause = report.probable_root_cause.lower()
        is_db_or_disk = any(k in cause for k in ("database", "connection pool", "disk", "storage"))
        primary_action = recommendations[0].title if recommendations else "applied change"
        artifact = self._extract_artifact(report)
        responsible = "On-Call SRE & Database Owner" if is_db_or_disk else "On-Call SRE & Service Owner"

        return RollbackPlan(
            trigger_conditions=[
                "Any metric in ValidationPlan breaches its failure_criteria for >2 consecutive minutes.",
                f"Secondary saturation observed on {report.affected_service} or downstream dependencies.",
                "Any unexpected data-consistency or connection-storm alert fires during observation.",
            ],
            artifact_to_restore=artifact,
            rollback_steps=[
                f"1. Halt any ongoing staged rollout for '{primary_action}' immediately.",
                f"2. Execute artifact/config restore: {artifact}.",
                f"3. Perform a controlled rolling restart of {report.affected_service} instances.",
                "4. Verify connection pools, caches, or storage mounts return to pre-change state.",
                "5. Re-run read-only monitoring in RootCause AI and escalate if metrics remain degraded.",
            ],
            recovery_prerequisites=[
                "Previous configuration/release SHA tagged and accessible in version control.",
                f"{responsible} available throughout the change window.",
            ],
            backup_requirements=[
                "Pre-change configuration snapshot / Git commit SHA recorded.",
                *(
                    ["Verified database/volume snapshot prior to modifying DB or storage settings."]
                    if is_db_or_disk
                    else []
                ),
            ],
            responsible_role=responsible,
            expected_recovery_time="5–15 minutes (estimate; depends on rolling restart drain time)",
            rollback_validation=[
                "Confirm service health endpoints return HTTP 200 across all replicas.",
                "Verify error rate and latency stabilize to at least pre-change levels.",
            ],
            rollback_risks=[
                "Rolling back configuration does not automatically clear queued backlogs or leaked DB locks.",
                "In-flight transactions during restart may fail and require client retry.",
            ],
            manual_recovery_requirements=[
                "Manual inspection of long-running DB locks or stuck replication slots if backlog persists.",
                "Manual verification of partial/idempotent checkout payments if restart interrupted active requests.",
            ],
            guarantee_disclaimer=(
                "Rollback is NOT guaranteed; state mutations, persistent data writes, or external "
                "dependency side effects may require manual operator intervention during recovery."
            ),
        )


rollback_engine = RollbackEngine()
