"""Level 02 Risk & Impact Assessment Engine."""

from __future__ import annotations

from backend.schemas import (
    IncidentReport,
    RemediationRecommendation,
    RiskAssessment,
    RiskDimension,
)


class RiskAssessmentEngine:
    """Evaluates technical, security, availability, data integrity, and business risks."""

    def assess(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
    ) -> RiskAssessment:
        sev_order = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
        top_rec_risk = (
            max((r.risk_level for r in recommendations), key=lambda x: sev_order[x])
            if recommendations
            else "MEDIUM"
        )
        cause = report.probable_root_cause.lower()
        is_db_or_disk = any(k in cause for k in ("database", "connection pool", "disk", "storage", "wal"))

        tech_sev = "HIGH" if is_db_or_disk else top_rec_risk
        data_sev = "HIGH" if ("disk" in cause or "storage" in cause) else ("MEDIUM" if is_db_or_disk else "LOW")
        avail_sev = "HIGH" if report.severity.value in {"CRITICAL", "HIGH"} else "MEDIUM"
        overall = max(
            [top_rec_risk, tech_sev, avail_sev],
            key=lambda x: sev_order[x],
        )

        deps = ", ".join(recommendations[0].required_resources) if recommendations else "On-call SRE & service owner"
        return RiskAssessment(
            overall_risk_level=overall,  # type: ignore[arg-type]
            technical_risks=RiskDimension(
                category="Technical Risks",
                severity=tech_sev,  # type: ignore[arg-type]
                reasoning=(
                    f"Changes to {report.affected_component} on {report.affected_service} can alter "
                    "concurrency, connection/memory headroom, or request queuing if mis-sized."
                ),
            ),
            security_risks=RiskDimension(
                category="Security Risks",
                severity="LOW",
                reasoning=(
                    "Proposed actions are configuration/capacity/rollback steps within existing RBAC "
                    "and do not relax authentication, TLS, or firewall boundaries."
                ),
            ),
            availability_risks=RiskDimension(
                category="Availability Risks",
                severity=avail_sev,  # type: ignore[arg-type]
                reasoning=(
                    "Rolling restarts or configuration reloads may briefly reduce available worker "
                    "capacity; staged rollout is required to prevent further 5xx impact."
                ),
            ),
            data_integrity_risks=RiskDimension(
                category="Data Integrity Risks",
                severity=data_sev,  # type: ignore[arg-type]
                reasoning=(
                    "In-flight checkout transactions may abort cleanly on timeout if drained improperly; "
                    "storage/DB changes require verified snapshots prior to execution."
                    if is_db_or_disk
                    else "Low data corruption risk; changes target stateless compute or routing layers."
                ),
            ),
            performance_impact=RiskDimension(
                category="Performance Impact",
                severity="MEDIUM",
                reasoning=(
                    "Expected to reduce latency and error rate once applied; cold caches or connection "
                    "pool warm-up may cause brief (<2 min) latency jitter."
                ),
            ),
            downtime_possibility=RiskDimension(
                category="Downtime Possibility",
                severity="MEDIUM" if is_db_or_disk else "LOW",
                reasoning=(
                    "Zero planned downtime if applied via rolling update; partial degradation possible "
                    "if database max_connections or storage IOPS are exhausted during rollout."
                ),
            ),
            business_impact=RiskDimension(
                category="Business Impact",
                severity="HIGH" if report.severity.value in {"CRITICAL", "HIGH"} else "MEDIUM",
                reasoning=(
                    f"Unmitigated {report.severity.value} incident on {report.affected_service} directly "
                    "impacts customer checkout completion, SLA compliance, and revenue."
                ),
            ),
            dependencies_and_prerequisites=RiskDimension(
                category="Dependencies & Prerequisites",
                severity="MEDIUM",
                reasoning=f"Requires: {deps}; plus mandatory human approval before any change window.",
            ),
        )


risk_engine = RiskAssessmentEngine()
