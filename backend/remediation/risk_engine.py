"""Level 02 Complete 8-Dimension Recommendation-Specific Risk Assessment Engine.

Evaluates all eight risk dimensions separately for every recommendation and aggregates them
deterministically into an overall score (0–100) and severity label.

Documented Aggregation Formula:
- Each dimension maps to a discrete severity score: LOW=1, MEDIUM=2, HIGH=3, CRITICAL=4.
- Weighted dimension sum (weights total 1.00):
    technical_risks                 0.14
    security_risks                  0.18
    availability_risks              0.16
    data_integrity_risks            0.16
    performance_impact              0.08
    downtime_possibility            0.10
    business_impact                 0.12
    dependencies_and_prerequisites  0.06
- overall_risk_score = round((weighted_sum / 4.0) * 100.0, 1)   # range 25.0–100.0
- Score bands: <37.5 LOW, <62.5 MEDIUM, <82.5 HIGH, >=82.5 CRITICAL.
- CRITICAL-FLOOR RULE: overall_risk_level = max(score_band, max_single_dimension_severity).
  A CRITICAL security risk (or any single CRITICAL dimension) can NEVER be masked as LOW.
- Aggregate RiskAssessment across multiple recommendations takes the WORST-CASE severity
  for EACH of the 8 dimensions independently.
"""

from __future__ import annotations

from backend.schemas import (
    IncidentReport,
    RecommendationRiskAssessment,
    RemediationRecommendation,
    RiskAssessment,
    RiskDimension,
)


SEV_TO_SCORE: dict[str, int] = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
SCORE_TO_SEV: dict[int, str] = {1: "LOW", 2: "MEDIUM", 3: "HIGH", 4: "CRITICAL"}

DIMENSION_WEIGHTS: dict[str, float] = {
    "technical_risks": 0.14,
    "security_risks": 0.18,
    "availability_risks": 0.16,
    "data_integrity_risks": 0.16,
    "performance_impact": 0.08,
    "downtime_possibility": 0.10,
    "business_impact": 0.12,
    "dependencies_and_prerequisites": 0.06,
}

AGGREGATION_FORMULA_TEXT = (
    "weighted_score = round((sum(weight_i * sev_score_i) / 4.0) * 100, 1) with "
    "LOW=1, MEDIUM=2, HIGH=3, CRITICAL=4; weights: security=0.18, availability=0.16, "
    "data_integrity=0.16, technical=0.14, business=0.12, downtime=0.10, performance=0.08, "
    "dependencies=0.06. Critical-floor rule: overall_risk_level = max(score_band, max(all_8_dimensions))."
)


def _score_to_band(score: float) -> str:
    if score >= 82.5:
        return "CRITICAL"
    if score >= 62.5:
        return "HIGH"
    if score >= 37.5:
        return "MEDIUM"
    return "LOW"


def _compute_overall(dims: dict[str, RiskDimension]) -> tuple[str, float]:
    """Deterministically compute (overall_risk_level, overall_risk_score) across all 8 dimensions."""
    weighted = 0.0
    max_sev = 1
    for key, weight in DIMENSION_WEIGHTS.items():
        sev_num = SEV_TO_SCORE.get(dims[key].severity, 2)
        weighted += weight * sev_num
        if sev_num > max_sev:
            max_sev = sev_num
    score = round((weighted / 4.0) * 100.0, 1)
    band = _score_to_band(score)
    final_sev_num = max(SEV_TO_SCORE[band], max_sev)
    return SCORE_TO_SEV[final_sev_num], score


class RiskAssessmentEngine:
    """Evaluates all 8 risk dimensions per recommendation and aggregates worst-case per dimension."""

    @staticmethod
    def _evaluate_security_risk(text: str, rec: RemediationRecommendation, uncertain: bool) -> RiskDimension:
        """Evaluate security risk from actual proposed action and evidence — never blindly LOW."""
        if any(
            k in text
            for k in (
                "disable auth",
                "bypass auth",
                "disable tls",
                "public access",
                "0.0.0.0/0",
                "allow all",
                "grant all",
                "admin privileges",
                "secret",
                "credential",
                "firewall open",
            )
        ):
            return RiskDimension(
                category="Security Risks",
                severity="CRITICAL",
                reasoning=(
                    "Proposed action touches authentication, TLS, credentials, privilege, or broad network "
                    "exposure controls; mandatory security review required."
                ),
            )
        if any(k in text for k in ("rate limit", "waf", "ingress", "rbac", "firewall", "token", "certificate", "ssl")):
            return RiskDimension(
                category="Security Risks",
                severity="HIGH",
                reasoning=(
                    "Action modifies ingress, rate-limiting, TLS, or access-control behavior; misconfiguration "
                    "could weaken boundary protections or expose endpoints."
                ),
            )
        if any(k in text for k in ("database", "db", "connection pool", "query", "snapshot", "wal", "storage")):
            return RiskDimension(
                category="Security Risks",
                severity="MEDIUM",
                reasoning=(
                    "Action accesses database or storage configuration; requires least-privilege credentials, "
                    "encrypted snapshots, and audited operator access."
                ),
            )
        if uncertain:
            return RiskDimension(
                category="Security Risks",
                severity="MEDIUM",
                reasoning=(
                    "Insufficient incident evidence prevents confirming zero security impact; "
                    "manual security verification recommended."
                ),
            )
        if rec.requires_manual_investigation:
            return RiskDimension(
                category="Security Risks",
                severity="LOW",
                reasoning=(
                    "Read-only diagnostic investigation only; does not alter authentication, authorization, "
                    "or network exposure."
                ),
            )
        return RiskDimension(
            category="Security Risks",
            severity="LOW",
            reasoning=(
                "No authentication, RBAC, TLS, or ingress exposure changes detected in the proposed action "
                "or supporting evidence."
            ),
        )

    @staticmethod
    def _assess_single(
        report: IncidentReport,
        rec: RemediationRecommendation,
    ) -> RecommendationRiskAssessment:
        text = f"{report.probable_root_cause} {rec.title} {rec.proposed_action}".lower()
        uncertain = (
            rec.requires_manual_investigation
            or report.confidence_score < 45
            or len(report.missing_evidence) >= 3
            or bool(report.conflicting_signals)
        )
        reasons: list[str] = []
        if report.confidence_score < 45:
            reasons.append(f"low confidence ({report.confidence_score}/100)")
        if len(report.missing_evidence) >= 3:
            reasons.append(f"{len(report.missing_evidence)} missing evidence items")
        if report.conflicting_signals:
            reasons.append(f"{len(report.conflicting_signals)} conflicting signals")
        uncertainty_reason = (
            f"Evidence uncertainty ({', '.join(reasons)}); manual SRE verification required."
            if reasons
            else ""
        )

        involves_storage = any(k in text for k in ("disk", "volume", "wal", "storage"))
        involves_db = any(k in text for k in ("pool", "database", "db", "sql", "transaction", "query"))
        involves_restart = any(k in text for k in ("restart", "rollback", "recycle", "reload"))
        involves_scale = any(k in text for k in ("scale", "replica", "rate limit"))
        is_manual_only = rec.requires_manual_investigation and "do not modify" in rec.proposed_action.lower()

        # 1. Technical Risk
        if is_manual_only:
            tech_sev = "LOW"
            tech_reason = "Read-only investigation does not alter runtime configuration."
        elif involves_storage or rec.risk_level in {"HIGH", "CRITICAL"}:
            tech_sev = "HIGH" if rec.risk_level != "CRITICAL" else "CRITICAL"
            tech_reason = f"Storage/high-complexity change on {report.affected_component} carries miscalibration risk."
        elif involves_db or involves_restart:
            tech_sev = "MEDIUM"
            tech_reason = f"Modifying {report.affected_component} affects concurrency, pooling, or reload behavior."
        else:
            tech_sev = rec.risk_level
            tech_reason = f"Targeted change on {report.affected_service} ({report.affected_component})."

        # 2. Security Risk
        sec_dim = RiskAssessmentEngine._evaluate_security_risk(text, rec, uncertain)

        # 3. Availability Risk
        if is_manual_only:
            avail_sev = "LOW"
            avail_reason = "Read-only triage does not impact active serving capacity."
        elif report.severity.value in {"CRITICAL", "HIGH"} and (involves_restart or involves_storage):
            avail_sev = "HIGH"
            avail_reason = "Restart/rollback/storage action during a high-severity incident reduces capacity temporarily."
        elif involves_db or involves_scale:
            avail_sev = "MEDIUM"
            avail_reason = "Configuration or capacity change may briefly disrupt in-flight requests if not staged."
        else:
            avail_sev = "LOW"
            avail_reason = "Minimal availability impact expected under staged rollout."

        # 4. Data Integrity Risk
        if is_manual_only:
            data_sev = "LOW"
            data_reason = "Read-only diagnostics do not write or modify persistent state."
        elif involves_storage:
            data_sev = "HIGH"
            data_reason = "Storage/log/WAL operations risk data loss or broken recovery if snapshots are missing."
        elif involves_db:
            data_sev = "MEDIUM"
            data_reason = "Database connection/timeout changes require clean transaction drain to protect consistency."
        else:
            data_sev = "LOW"
            data_reason = "Targets stateless compute or read-only checks with low data mutation risk."

        # 5. Performance Impact
        perf_sev = "LOW" if is_manual_only else ("MEDIUM" if (involves_restart or involves_db or involves_scale) else "LOW")
        perf_reason = (
            "Read-only checks have negligible performance overhead."
            if is_manual_only
            else f"Expected outcome: {rec.expected_outcome} Brief warm-up jitter possible during rollout."
        )

        # 6. Downtime Possibility
        down_sev = "LOW" if is_manual_only else ("MEDIUM" if (involves_storage or involves_restart) else "LOW")
        down_reason = (
            "Zero planned downtime; no service changes performed."
            if is_manual_only
            else "Zero planned downtime under staged rollout; partial degradation possible if headroom is exhausted."
        )

        # 7. Business Impact
        if is_manual_only:
            biz_sev = "LOW"
            biz_reason = rec.business_impact
        elif report.severity.value == "CRITICAL":
            biz_sev = "HIGH"
            biz_reason = rec.business_impact
        elif report.severity.value == "HIGH":
            biz_sev = "MEDIUM"
            biz_reason = rec.business_impact
        else:
            biz_sev = "LOW"
            biz_reason = rec.business_impact

        # 8. Dependencies & Prerequisites
        dep_count = len(rec.dependencies) + len(rec.preconditions)
        dep_sev = "HIGH" if dep_count >= 6 else ("MEDIUM" if dep_count >= 3 else "LOW")
        deps_text = ", ".join(rec.required_resources) if rec.required_resources else "On-call SRE & service owner"
        dep_reason = f"Requires: {deps_text}; Preconditions: {'; '.join(rec.preconditions[:3]) or 'None listed'}"

        dims = {
            "technical_risks": RiskDimension(category="Technical Risks", severity=tech_sev, reasoning=tech_reason),  # type: ignore[arg-type]
            "security_risks": sec_dim,
            "availability_risks": RiskDimension(category="Availability Risks", severity=avail_sev, reasoning=avail_reason),  # type: ignore[arg-type]
            "data_integrity_risks": RiskDimension(category="Data Integrity Risks", severity=data_sev, reasoning=data_reason),  # type: ignore[arg-type]
            "performance_impact": RiskDimension(category="Performance Impact", severity=perf_sev, reasoning=perf_reason),  # type: ignore[arg-type]
            "downtime_possibility": RiskDimension(category="Downtime Possibility", severity=down_sev, reasoning=down_reason),  # type: ignore[arg-type]
            "business_impact": RiskDimension(category="Business Impact", severity=biz_sev, reasoning=biz_reason),  # type: ignore[arg-type]
            "dependencies_and_prerequisites": RiskDimension(category="Dependencies & Prerequisites", severity=dep_sev, reasoning=dep_reason),  # type: ignore[arg-type]
        }

        overall_level, overall_score = _compute_overall(dims)

        blast_radius = (
            f"Observed services: {', '.join(rec.dependencies) or report.affected_service}; "
            f"Component: {report.affected_component}"
        )
        mitigations = [
            "Stage change on a single canary instance before broader rollout.",
            "Confirm pre-change configuration/artifact identifier for manual rollback.",
            *(["Confirm database capacity headroom before raising connection limits."] if involves_db and not is_manual_only else []),
            *(["Take verified storage snapshot before any cleanup or resize."] if involves_storage and not is_manual_only else []),
            *(["Require security owner sign-off before modifying access/exposure controls."] if sec_dim.severity in {"HIGH", "CRITICAL"} else []),
        ]

        return RecommendationRiskAssessment(
            recommendation_id=rec.recommendation_id,
            recommendation_title=rec.title,
            overall_risk_level=overall_level,  # type: ignore[arg-type]
            overall_risk_score=overall_score,
            aggregation_formula=AGGREGATION_FORMULA_TEXT,
            uncertain=uncertain,
            uncertainty_reason=uncertainty_reason,
            blast_radius=blast_radius,
            mitigation_suggestions=mitigations,
            **dims,
        )

    @staticmethod
    def _worst_dimension(per_rec: list[RecommendationRiskAssessment], attr: str) -> RiskDimension:
        """Aggregate a single dimension across all recommendations by taking the highest severity."""
        worst = max(
            (getattr(item, attr) for item in per_rec),
            key=lambda d: SEV_TO_SCORE.get(d.severity, 1),
        )
        return worst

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
                proposed_action="Do not modify infrastructure; gather additional telemetry",
                technical_explanation="No recommendations generated.",
                expected_outcome="Clarify root cause",
                business_impact="Prevent unverified changes",
                operational_impact="Read-only triage",
                requires_manual_investigation=True,
            )
            per_rec = [self._assess_single(report, dummy)]

        agg_dims = {key: self._worst_dimension(per_rec, key) for key in DIMENSION_WEIGHTS}
        overall_level, overall_score = _compute_overall(agg_dims)
        any_uncertain = any(x.uncertain for x in per_rec)
        uncert_reasons = [x.uncertainty_reason for x in per_rec if x.uncertainty_reason]

        all_services = list(
            dict.fromkeys(
                s.strip()
                for item in per_rec
                for s in item.blast_radius.replace("Observed services:", "").split(";")[0].split(",")
                if s.strip()
            )
        )
        blast_radius = (
            f"Observed services: {', '.join(all_services) or report.affected_service}; "
            f"Component: {report.affected_component}"
        )

        return RiskAssessment(
            overall_risk_level=overall_level,  # type: ignore[arg-type]
            overall_risk_score=overall_score,
            aggregation_formula=AGGREGATION_FORMULA_TEXT,
            uncertain=any_uncertain,
            uncertainty_reason=" | ".join(dict.fromkeys(uncert_reasons)),
            blast_radius=blast_radius,
            mitigation_suggestions=list(dict.fromkeys(m for x in per_rec for m in x.mitigation_suggestions)),
            per_recommendation_risks=per_rec,
            **agg_dims,
        )


risk_engine = RiskAssessmentEngine()
