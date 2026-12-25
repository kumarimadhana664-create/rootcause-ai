"""Level 02 Rollback Planning Engine."""

from __future__ import annotations

from backend.schemas import IncidentReport, RemediationRecommendation, RollbackPlan


class RollbackEngine:
    """Generates explicit rollback triggers, steps, prerequisites, and non-guarantee disclaimers."""

    def build(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
    ) -> RollbackPlan:
        cause = report.probable_root_cause.lower()
        is_db_or_disk = any(k in cause for k in ("database", "connection pool", "disk", "storage"))
        primary_action = recommendations[0].title if recommendations else "applied change"

        return RollbackPlan(
            trigger_conditions=[
                "HTTP 5xx error rate rises above pre-change level or exceeds 3.0% for >2 minutes.",
                "API p95 latency worsens by >25% after applying the change.",
                f"Secondary saturation observed on {report.affected_service} or downstream dependencies.",
                "Any unexpected data-consistency or connection-storm alert fires during observation.",
            ],
            rollback_steps=[
                f"1. Halt any ongoing staged rollout for '{primary_action}' immediately.",
                "2. Restore the previous versioned configuration / release artifact in CI/CD.",
                "3. Perform a controlled rolling restart of affected service instances to pick up prior settings.",
                "4. Verify connection pools, caches, or storage mounts return to pre-change state.",
                "5. Re-run read-only monitoring in RootCause AI and escalate to incident commander if degraded.",
            ],
            recovery_prerequisites=[
                "Previous configuration/release SHA tagged and accessible in version control.",
                "On-call engineer with deployment rollback permissions available throughout window.",
            ],
            backup_requirements=[
                "Pre-change configuration snapshot / Git commit SHA recorded.",
                *(
                    ["Verified database/volume snapshot prior to modifying DB or storage settings."]
                    if is_db_or_disk
                    else []
                ),
            ],
            expected_recovery_time="5–15 minutes (estimate; depends on rolling restart drain time)",
            rollback_validation=[
                "Confirm service health endpoints return HTTP 200 across all replicas.",
                "Verify error rate and latency stabilize to at least pre-change levels.",
            ],
            rollback_risks=[
                "Rolling back configuration does not automatically clear queued backlogs or leaked DB locks.",
                "In-flight transactions during restart may fail and require client retry.",
            ],
            guarantee_disclaimer=(
                "Rollback is NOT guaranteed; state mutations, persistent data writes, or external "
                "dependency side effects may require manual operator intervention during recovery."
            ),
        )


rollback_engine = RollbackEngine()
