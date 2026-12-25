"""Level 02 Recommendation-Specific Risk & Impact Assessment Engine."""

from __future__ import annotations

from backend.schemas import (
    IncidentReport,
    RecommendationRiskAssessment,
    RemediationRecommendation,
    RiskAssessment,
    RiskDimension,
)


class RiskAssessmentEngine:
    """Evaluates all risk dimensions individually for every recommendation plus an aggregate summary."""

    @staticmethod
    def _assess_single(
        report: IncidentReport,
        rec: RemediationRecommendation,
    ) -> RecommendationRiskAssessment:
        sev_order = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
        cause = f"{report.probable_root_cause} {rec.title} {rec.proposed_action}".lower()
        uncertain = (
            rec.requires_manual_investigation
            or report.confidence_score < 45
            or len(report.missing_evidence) >= 3
        )
        uncertainty_reason = (
            f"Evidence is incomplete (confidence={report.confidence_score}/100, "
            f"missing_evidence={len(report.missing_evidence)}); manual SRE verification required."
            if uncertain
            else ""
        )

        involves_storage = "disk" in cause or "volume" in cause or "wal" in cause
        involves_db = "pool" in cause or "orders-db" in cause or "database" in cause
        involves_restart = "restart" in cause or "rollback" in cause or "recycle" in cause

        tech_sev = "HIGH" if (involves_storage or rec.risk_level in {"HIGH", "CRITICAL"}) else rec.risk_level
        data_sev = "HIGH" if involves_storage else ("MEDIUM" if involves_db else "LOW")
        avail_sev = "HIGH" if report.severity.value in {"CRITICAL", "HIGH"} and involves_restart else "MEDIUM"
        downtime_sev = "MEDIUM" if (involves_storage or involves_restart) else "LOW"
        overall = max([rec.risk_level, tech_sev, avail_sev, data_sev], key=lambda x: sev_order[x])

        blast_radius = (
            f"Services: {', '.join(rec.dependencies) or report.affected_service}; "
            f"Component: {report.affected_component}"
        )
        mitigations = [
            "Stage change on a single canary instance/subset before full rollout.",
            "Verify pre-change snapshot/config SHA is recorded for rapid rollback.",
            *(["Confirm orders-db memory headroom before raising max pool size."] if involves_db else []),
            *(["Take verified storage snapshot before any volume cleanup or resize."] if involves_storage else []),
        ]
        deps = ", ".join(rec.required_resources) if rec.required_resources else "On-call SRE & service owner"

        return RecommendationRiskAssessment(
            recommendation_id=rec.recommendation_id,
            recommendation_title=rec.title,
            overall_risk_level=overall,  # type: ignore[arg-type]
            uncertain=uncertain,
            uncertainty_reason=uncertainty_reason,
            blast_radius=blast_radius,
            mitigation_suggestions=mitigations,
            technical_risks=RiskDimension(
                category="Technical Risks",
                severity=tech_sev,  # type: ignore[arg-type]
                reasoning=(
                    f"Modifying {report.affected_component} via '{rec.title}' affects concurrency, "
                    "resource ceilings, or request queuing if mis-calibrated."
                ),
            ),
            security_risks=RiskDimension(
                category="Security Risks",
                severity="LOW",
                reasoning=(
                    "Action operates within existing RBAC/TLS boundaries and does not relax authentication, "
                    "authorization, or network ingress controls."
                ),
            ),
            availability_risks=RiskDimension(
                category="Availability Risks",
                severity=avail_sev,  # type: ignore[arg-type]
                reasoning=(
                    "Rolling restarts or config reloads temporarily reduce active worker capacity; "
                    "un-staged application could amplify 5xx errors."
                    if involves_restart or involves_db
                    else "Minimal availability impact; read-only triage or additive horizontal scaling."
                ),
            ),
            data_integrity_risks=RiskDimension(
                category="Data Integrity Risks",
                severity=data_sev,  # type: ignore[arg-type]
                reasoning=(
                    "Storage/WAL or DB connection changes require verified backups and clean transaction drain."
                    if (involves_storage or involves_db)
                    else "Low data corruption risk; action targets stateless compute or read-only diagnostics."
                ),
            ),
            performance_impact=RiskDimension(
                category="Performance Impact",
                severity="MEDIUM",
                reasoning=(
                    f"Expected outcome: {rec.expected_outcome} Brief warm-up jitter (<2 min) possible."
                ),
            ),
            downtime_possibility=RiskDimension(
                category="Downtime Possibility",
                severity=downtime_sev,  # type: ignore[arg-type]
                reasoning=(
                    "Zero planned downtime under staged rolling rollout; partial degradation possible if "
                    "capacity headroom is exhausted mid-rollout."
                ),
            ),
            business_impact=RiskDimension(
                category="Business Impact",
                severity="HIGH" if report.severity.value in {"CRITICAL", "HIGH"} else "MEDIUM",
                reasoning=rec.business_impact,
            ),
            dependencies_and_prerequisites=RiskDimension(
                category="Dependencies & Prerequisites",
                severity="MEDIUM",
                reasoning=f"Requires: {deps}; Preconditions: {'; '.join(rec.preconditions[:2])}",
            ),
        )

    def assess(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
    ) -> RiskAssessment:
        per_rec = [self._assess_single(report, r) for r in recommendations]
        if not per_rec:
            dummy = RemediationRecommendation(
                recommendation_id="REC-MANUAL",
                title="Manual Investigation",
                problem_addressed=report.detected_abnormal_signal,
                proposed_action="Gather additional telemetry",
                technical_explanation="No recommendations generated.",
                expected_outcome="Clarify root cause",
                business_impact="Prevent unverified changes",
                operational_impact="Read-only triage",
                requires_manual_investigation=True,
            )
            per_rec = [self._assess_single(report, dummy)]

        sev_order = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
        lead = max(per_rec, key=lambda x: sev_order[x.overall_risk_level])
        return RiskAssessment(
            overall_risk_level=lead.overall_risk_level,
            uncertain=any(x.uncertain for x in per_rec),
            uncertainty_reason=lead.uncertainty_reason,
            blast_radius=lead.blast_radius,
            mitigation_suggestions=list(dict.fromkeys(m for x in per_rec for m in x.mitigation_suggestions)),
            technical_risks=lead.technical_risks,
            security_risks=lead.security_risks,
            availability_risks=lead.availability_risks,
            data_integrity_risks=lead.data_integrity_risks,
            performance_impact=lead.performance_impact,
            downtime_possibility=lead.downtime_possibility,
            business_impact=lead.business_impact,
            dependencies_and_prerequisites=lead.dependencies_and_prerequisites,
            per_recommendation_risks=per_rec,
        )


risk_engine = RiskAssessmentEngine()
