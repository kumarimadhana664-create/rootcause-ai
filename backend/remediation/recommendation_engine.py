"""Level 02 Evidence-Driven Remediation Recommendation Engine.

Generates contextual, traceable, non-executing remediation recommendations strictly from
a diagnosed Level 01 IncidentReport.

Core engineering guarantees:
- Never invents service names, database names, infrastructure components, or dependencies.
- Never recommends unsupported technologies (e.g., PgBouncer) unless the incident evidence
  explicitly mentions them.
- Explicitly separates verified facts from AI hypotheses and discloses conflicting or missing
  evidence.
- Falls back to a manual investigation recommendation whenever evidence is insufficient.
- Deterministic backend logic remains the final authority (never executes remediation).
"""

from __future__ import annotations

import uuid

from backend.schemas import IncidentReport, RemediationRecommendation


class RemediationRecommendationEngine:
    """Produces strictly evidence-grounded remediation options with deterministic validation."""

    @staticmethod
    def _incident_context_text(report: IncidentReport) -> str:
        """Concatenate only actual incident evidence text for grounded capability checks."""
        parts = [
            report.affected_service,
            report.affected_component,
            report.detected_abnormal_signal,
            report.observed_metric,
            report.probable_root_cause,
            report.detailed_explanation,
            *report.confirmed_observations,
            *report.supporting_evidence,
            *report.correlated_events,
            *(f"{log.service} {log.message}" for log in report.related_logs),
        ]
        return " ".join(p for p in parts if p).lower()

    @staticmethod
    def _extract_observed_services(report: IncidentReport) -> list[str]:
        """Extract service identifiers ONLY from actual incident report fields and logs."""
        seen: list[str] = []

        def _add(name: str) -> None:
            cleaned = (name or "").strip()
            if cleaned and cleaned.lower() not in {"unknown", "none", "n/a"} and cleaned not in seen:
                seen.append(cleaned)

        for token in report.affected_service.replace("->", "/").split("/"):
            _add(token)
        for log in report.related_logs:
            _add(log.service)
        return seen or [report.affected_service]

    @staticmethod
    def _evidence_refs(report: IncidentReport) -> list[str]:
        refs: list[str] = []
        for a in report.anomalies[:5]:
            refs.append(
                f"Metric {a.metric_name}={a.observed_value}{a.unit} "
                f"(baseline {a.expected_baseline}{a.unit}, severity={a.severity.value})"
            )
        for log in report.related_logs[:4]:
            refs.append(f"Log [{log.level}] {log.service}: {log.message[:140]}")
        for ev in report.correlated_events[:3]:
            refs.append(f"Event: {ev[:140]}")
        return refs or [f"Signal: {report.detected_abnormal_signal}"]

    @staticmethod
    def _verified_facts(report: IncidentReport) -> list[str]:
        facts = list(report.confirmed_observations[:6])
        if not facts:
            facts = [
                f"Observed {a.metric_name}={a.observed_value}{a.unit} vs baseline {a.expected_baseline}{a.unit}"
                for a in report.anomalies[:5]
            ]
        return facts or ["No confirmed anomalous metrics recorded."]

    @staticmethod
    def _hypotheses(report: IncidentReport) -> list[str]:
        hyps = [
            f"Hypothesis ({report.reasoning_mode}, unverified until human review): {report.probable_root_cause}"
        ]
        for alt in report.alternative_possible_causes[:3]:
            hyps.append(f"Alternative hypothesis (unverified): {alt}")
        for conflict in report.conflicting_signals[:2]:
            hyps.append(f"Conflicting signal (requires review): {conflict}")
        return hyps

    @staticmethod
    def _uncertainty_note(report: IncidentReport) -> list[str]:
        notes: list[str] = []
        if report.conflicting_signals:
            notes.append(
                f"Contradictory evidence detected ({len(report.conflicting_signals)} signal(s)); "
                "human review is required before approving any change."
            )
        if report.missing_evidence:
            notes.append(
                f"Missing observability data ({len(report.missing_evidence)} gap(s)): "
                + "; ".join(report.missing_evidence[:2])
            )
        if report.confidence_score < 65:
            notes.append(
                f"Moderate/low heuristic confidence ({report.confidence_score}/100); validate assumptions first."
            )
        return notes

    @staticmethod
    def _has_corroborating_logs_or_events(report: IncidentReport) -> bool:
        return bool(report.related_logs or report.correlated_events or report.confirmed_observations)

    def _manual_investigation_rec(
        self,
        report: IncidentReport,
        version: int,
        refs: list[str],
        facts: list[str],
        hyps: list[str],
        observed_svcs: list[str],
        reason: str,
        *,
        approval_blocked: bool = True,
        blocked_reason: str = "",
    ) -> RemediationRecommendation:
        missing_summary = (
            "; ".join(report.missing_evidence[:3])
            if report.missing_evidence
            else "corroborating logs, events, or deployment diffs"
        )
        effective_block_reason = blocked_reason or reason
        return RemediationRecommendation(
            recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
            version=version,
            priority="P1",
            title=f"Conduct manual telemetry & log investigation on {report.affected_service} before making changes",
            problem_addressed=f"{reason} (confidence={report.confidence_score}/100) for {report.detected_abnormal_signal}",
            proposed_action=(
                "Do not modify infrastructure, pool limits, or deployments yet. Collect missing read-only "
                f"evidence ({missing_summary}) for the incident window and confirm scope with the service owner."
            ),
            technical_explanation=(
                "Available evidence is insufficient or contradictory to safely isolate a single root cause "
                "without risking an inappropriate configuration change. Actionable remediation is BLOCKED "
                "until conflicting or missing evidence is resolved."
            ),
            why_appropriate=(
                "Prevents speculative or unsupported changes when corroborating logs, baselines, or events "
                "are missing or conflicting."
            ),
            expected_outcome="Establishes verified evidence required to author a safe, targeted remediation plan.",
            required_resources=["On-call SRE", "Read-only log, metric, and trace access"],
            dependencies=observed_svcs,
            risk_level="LOW",
            potential_side_effects=["Delays mitigation until manual triage completes"],
            business_impact="Reduces risk of worsening the incident through an incorrect change.",
            operational_impact="Read-only diagnostic triage by on-call engineer; zero infrastructure mutation.",
            preconditions=["Human engineer reviews missing_evidence and conflicting_signals lists"],
            assumptions=[
                "Additional read-only diagnostic sources exist outside the current snapshot",
                *self._uncertainty_note(report),
            ],
            supporting_evidence_refs=refs,
            verified_facts=facts,
            ai_hypotheses=hyps,
            requires_manual_investigation=True,
            approval_blocked=approval_blocked,
            blocked_reason=effective_block_reason if approval_blocked else "",
            confidence_score=report.confidence_score,
            reasoning_mode=report.reasoning_mode,
            llm_provider_used=report.llm_provider_used,
        )

    def generate(
        self,
        report: IncidentReport,
        version: int = 1,
    ) -> list[RemediationRecommendation]:
        context_text = self._incident_context_text(report)
        cause = report.probable_root_cause.lower()
        refs = self._evidence_refs(report)
        facts = self._verified_facts(report)
        hyps = self._hypotheses(report)
        observed_svcs = self._extract_observed_services(report)
        uncertainty_assumptions = self._uncertainty_note(report)
        svc = report.affected_service
        comp = report.affected_component or "affected component"
        mode = report.reasoning_mode
        prov = report.llm_provider_used
        conf = report.confidence_score

        # Guard 1: Contradictory evidence -> BLOCK actionable recommendations; investigation only!
        if report.conflicting_signals:
            conflict_summary = "; ".join(report.conflicting_signals[:3])
            block_msg = (
                f"Actionable remediation blocked due to {len(report.conflicting_signals)} unresolved "
                f"conflicting evidence signal(s): {conflict_summary}"
            )
            return [
                self._manual_investigation_rec(
                    report,
                    version,
                    refs,
                    facts,
                    hyps,
                    observed_svcs,
                    reason="Contradictory evidence detected — manual conflict resolution required",
                    approval_blocked=True,
                    blocked_reason=block_msg,
                )
            ]

        # Guard 2: Insufficient evidence -> ALWAYS manual investigation only (approval blocked)
        if (
            not report.anomalies
            or report.diagnosis_status == "inconclusive"
            or conf < 45
            or (not self._has_corroborating_logs_or_events(report) and conf < 60)
        ):
            return [
                self._manual_investigation_rec(
                    report,
                    version,
                    refs,
                    facts,
                    hyps,
                    observed_svcs,
                    reason="Insufficient verified evidence for safe configuration change",
                    approval_blocked=True,
                    blocked_reason=(
                        f"Actionable remediation blocked: insufficient verified evidence "
                        f"(confidence={conf}/100, diagnosis_status={report.diagnosis_status})."
                    ),
                )
            ]

        # Identify the primary database service ONLY if present in observed services/context
        db_svcs = [s for s in observed_svcs if "db" in s.lower() or "sql" in s.lower() or "postgres" in s.lower()]
        db_target = db_svcs[0] if db_svcs else f"the database backing {svc}"
        has_pgbouncer_evidence = "pgbouncer" in context_text
        has_postgres_evidence = "postgres" in context_text or "pg_stat" in context_text
        has_hikari_evidence = "hikari" in context_text
        has_wal_evidence = "wal" in context_text

        # Pattern 1: Database connection pool exhaustion
        if "connection pool" in cause or "db_connection" in report.observed_metric.lower():
            pool_label = "HikariPool" if has_hikari_evidence else "application database connection pool"
            pooling_note = (
                " and review the existing PgBouncer pooling configuration referenced in incident evidence."
                if has_pgbouncer_evidence
                else "."
            )
            audit_source = (
                "pg_stat_activity and slow-query logs"
                if has_postgres_evidence
                else "database active-session / slow-query diagnostics"
            )
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Tune {svc} {pool_label} ceiling & enforce idle/leak timeouts",
                    problem_addressed=(
                        f"{report.probable_root_cause} on {comp} ({report.observed_metric} vs "
                        f"baseline {report.expected_baseline})"
                    ),
                    proposed_action=(
                        f"Prepare a staged configuration change to adjust the {pool_label} maximum size "
                        f"only within verified {db_target} connection capacity headroom, configure strict "
                        f"idle/acquisition/leak-detection timeouts{pooling_note}"
                    ),
                    technical_explanation=(
                        f"Telemetry links {comp} saturation to elevated database and API latency on {svc}. "
                        "Tuning pool bounds and leak timeouts directly addresses connection queuing without "
                        "speculative compute scaling."
                    ),
                    why_appropriate=(
                        "Grounded directly in observed connection pool anomaly and corroborating evidence "
                        f"for {svc}; avoids unsupported infrastructure additions."
                    ),
                    expected_outcome=(
                        f"Reduces connection acquisition wait timeouts and restores {svc} database and API "
                        "latency toward the pre-incident baseline."
                    ),
                    required_resources=[
                        "Database Owner & Application Owner review",
                        f"Verified connection capacity headroom on {db_target}",
                        f"Versioned configuration pipeline for {svc}",
                    ],
                    dependencies=observed_svcs,
                    risk_level="MEDIUM",
                    potential_side_effects=[
                        f"Additional active connections consume extra memory and CPU on {db_target}",
                        f"Brief connection drain during staged reload/restart of {svc}",
                    ],
                    business_impact=(
                        f"Restores normal responsiveness on {svc} and reduces user-facing timeout errors."
                    ),
                    operational_impact=(
                        f"Requires coordinated, human-approved staged configuration rollout for {svc}."
                    ),
                    preconditions=[
                        f"Verify {db_target} memory/CPU and max_connections headroom before raising pool limits",
                        "Confirm no active migration or lock storm is exhausting connections",
                        "Record current configuration artifact/version for rollback",
                        "Human approval recorded in Approval Centre",
                    ],
                    assumptions=[
                        f"{db_target} has sufficient headroom if pool ceiling is increased",
                        "Pool exhaustion is caused by concurrency or lease duration rather than a DB outage",
                        *uncertainty_assumptions,
                    ],
                    supporting_evidence_refs=refs,
                    verified_facts=facts,
                    ai_hypotheses=hyps,
                    requires_manual_investigation=bool(report.conflicting_signals),
                    confidence_score=conf,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                ),
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P1",
                    title=f"Audit long-running or unclosed database transactions on {svc}",
                    problem_addressed=(
                        "Slow queries or unclosed transaction leases may be occupying connection pool slots."
                    ),
                    proposed_action=(
                        f"Capture a read-only snapshot from {audit_source} for {db_target} and inspect "
                        f"{svc} code paths for missing connection close/context handling or external calls "
                        "held inside database transactions."
                    ),
                    technical_explanation=(
                        "Increasing pool size alone will not prevent re-saturation if application handlers "
                        "hold connections open across slow downstream calls or fail to release leases."
                    ),
                    why_appropriate=(
                        "Addresses root connection hold-time alongside pool tuning using read-only diagnostics."
                    ),
                    expected_outcome="Shortens average connection hold duration and reduces recurrence risk.",
                    required_resources=[f"Read-only {audit_source} access", f"{svc} source code/APM review"],
                    dependencies=observed_svcs,
                    risk_level="LOW",
                    potential_side_effects=[
                        "If stricter query timeouts are later applied, legitimately long batch queries may abort"
                    ],
                    business_impact="Reduces risk of repeated service outages under peak load.",
                    operational_impact="Low overhead read-only diagnostic audit prior to any code patch.",
                    preconditions=["Capture active query digest before changing any timeout policy"],
                    assumptions=[
                        f"{audit_source} is available to the Database Owner",
                        *uncertainty_assumptions,
                    ],
                    supporting_evidence_refs=refs,
                    verified_facts=facts,
                    ai_hypotheses=hyps,
                    requires_manual_investigation=False,
                    confidence_score=conf,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                ),
            ]

        # Pattern 2: Traffic surge / cascading multi-anomaly
        if "traffic surge" in cause or "cascading" in cause:
            edge_svcs = [s for s in observed_svcs if "gateway" in s.lower() or "ingress" in s.lower()]
            edge_label = edge_svcs[0] if edge_svcs else svc
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Apply ingress rate limiting on {edge_label} & verify {svc} scaling headroom",
                    problem_addressed=f"{report.probable_root_cause} affecting {svc}",
                    proposed_action=(
                        f"Evaluate conservative per-client rate limiting / load shedding on non-critical routes "
                        f"at {edge_label} and horizontally scale {svc} only after confirming downstream "
                        "capacity headroom."
                    ),
                    technical_explanation=(
                        "Correlated saturation across multiple observed metrics indicates unthrottled traffic "
                        "or retry amplification across tiers."
                    ),
                    why_appropriate=(
                        f"Protects core {svc} availability while limiting cascading load from {edge_label}."
                    ),
                    expected_outcome="Stabilizes saturated metrics and restores API latency toward baseline.",
                    required_resources=["Edge/gateway rate-limit policy review", "Horizontal scaling capacity check"],
                    dependencies=observed_svcs,
                    risk_level="MEDIUM",
                    potential_side_effects=[
                        "Overly aggressive rate limits may temporarily throttle legitimate burst traffic",
                        "Scaling upstream workers without downstream capacity can worsen DB saturation",
                    ],
                    business_impact=f"Preserves core availability on {svc} during peak load.",
                    operational_impact="Requires policy configuration review and human approval before rollout.",
                    preconditions=[
                        "Confirm traffic source (organic surge vs. bot or retry storm)",
                        "Verify downstream capacity before scaling out",
                        "Human approval recorded in Approval Centre",
                    ],
                    assumptions=[
                        f"{edge_label} supports reversible rate-limit policy changes",
                        *uncertainty_assumptions,
                    ],
                    supporting_evidence_refs=refs,
                    verified_facts=facts,
                    ai_hypotheses=hyps,
                    requires_manual_investigation=bool(report.conflicting_signals),
                    confidence_score=conf,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        # Pattern 3: CPU saturation
        if "cpu" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Scale {svc} compute capacity and capture CPU profile",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        f"Prepare a horizontal replica scale-out or CPU quota adjustment for {svc} while "
                        "capturing a read-only CPU profile to isolate the hot execution path."
                    ),
                    technical_explanation="Observed CPU saturation queues worker threads and elevates response latency.",
                    why_appropriate=f"Directly relieves compute contention verified by CPU anomaly metrics on {svc}.",
                    expected_outcome=f"Reduces CPU utilization into a safe operating range and lowers {svc} latency.",
                    required_resources=["Cluster compute capacity verification", "Read-only CPU profiler access"],
                    dependencies=observed_svcs,
                    risk_level="LOW",
                    potential_side_effects=["Temporary increase in compute cost while scaled out"],
                    business_impact=f"Restores responsive execution for {svc} requests.",
                    operational_impact="Reversible scale-out once approved by human operator.",
                    preconditions=["Confirm node capacity and downstream headroom", "Human approval recorded"],
                    assumptions=[
                        f"{svc} is stateless and safe to scale horizontally (verify before acting)",
                        *uncertainty_assumptions,
                    ],
                    supporting_evidence_refs=refs,
                    verified_facts=facts,
                    ai_hypotheses=hyps,
                    requires_manual_investigation=bool(report.conflicting_signals),
                    confidence_score=conf,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        # Pattern 4: Memory / heap growth
        if "memory" in cause or "heap" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Capture heap diagnostics on {svc} and plan controlled rolling restart",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        f"Capture a read-only heap dump from one affected {svc} instance for leak analysis, "
                        "then plan a staged one-instance-at-a-time rolling restart after human approval."
                    ),
                    technical_explanation="Sustained memory/heap growth increases GC pause pressure and OOM risk.",
                    why_appropriate="Preserves diagnostic evidence before recycling instances to reclaim memory.",
                    expected_outcome=f"Reclaims leaked memory and stabilizes latency on {svc}.",
                    required_resources=["Diagnostic artifact storage", "Staged restart maintenance window"],
                    dependencies=observed_svcs,
                    risk_level="MEDIUM",
                    potential_side_effects=["Temporary cold-cache latency immediately after instance restart"],
                    business_impact="Reduces risk of abrupt OOM termination outages.",
                    operational_impact="Staged rolling recycle preserves partial capacity during recovery.",
                    preconditions=[
                        "Capture heap artifact before restarting",
                        "Verify multiple healthy replicas exist",
                        "Human approval recorded",
                    ],
                    assumptions=[
                        f"{svc} has redundant replicas to avoid downtime during rolling restart",
                        *uncertainty_assumptions,
                    ],
                    supporting_evidence_refs=refs,
                    verified_facts=facts,
                    ai_hypotheses=hyps,
                    requires_manual_investigation=bool(report.conflicting_signals),
                    confidence_score=conf,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        # Pattern 5: Disk / storage anomaly
        if "disk" in cause or "storage" in cause:
            wal_clause = (
                "Check WAL/replication slot retention before any cleanup; never delete unarchived WAL segments. "
                if has_wal_evidence
                else "Inspect log retention and largest directories using read-only checks before any cleanup. "
            )
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Plan storage expansion & safe log archival for {svc}",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        f"{wal_clause}Evaluate rotating stale verbose logs to approved archival storage and "
                        f"expanding the persistent volume attached to {svc} if free space remains low."
                    ),
                    technical_explanation="High disk utilization increases I/O wait and risks write failures.",
                    why_appropriate=f"Addresses verified storage anomaly on {svc} without destructive file deletion.",
                    expected_outcome="Restores safe free disk headroom and reduces storage-related latency.",
                    required_resources=["Verified volume snapshot", "Infrastructure & service owner approval"],
                    dependencies=observed_svcs,
                    risk_level="HIGH",
                    potential_side_effects=[
                        "Deleting active database/log files improperly can break recovery or replication",
                        "Volume expansion is generally NOT safely reversible by shrinking",
                    ],
                    business_impact="Prevents write-halt outages and data unavailability.",
                    operational_impact="Requires verified backup/snapshot prior to any cleanup or resize.",
                    preconditions=[
                        "Confirm verified volume snapshot exists before making changes",
                        "Confirm underlying storage supports online expansion",
                        "Human approval recorded",
                    ],
                    assumptions=[
                        "Volume resize or archival target is verified by infrastructure team",
                        *uncertainty_assumptions,
                    ],
                    supporting_evidence_refs=refs,
                    verified_facts=facts,
                    ai_hypotheses=hyps,
                    requires_manual_investigation=bool(report.conflicting_signals),
                    confidence_score=conf,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        # Pattern 6: Deployment / HTTP 500 regression
        if "regression" in cause or "http 500" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Plan deployment rollback to last verified release for {svc}",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        f"Prepare a controlled deployment rollback of {svc} to the last verified compatible "
                        "release artifact (confirm exact artifact SHA manually prior to change) and review "
                        "exception handling for the failing request path."
                    ),
                    technical_explanation="Error rate spike correlates with application-tier failure signals.",
                    why_appropriate="Targets the correlated release/config change directly.",
                    expected_outcome=f"Restores {svc} HTTP 5xx error rate toward pre-incident baseline.",
                    required_resources=["CI/CD release pipeline access", "Release owner sign-off"],
                    dependencies=observed_svcs,
                    risk_level="MEDIUM",
                    potential_side_effects=["Reverts unrelated non-breaking changes bundled in the same release"],
                    business_impact=f"Reduces customer-facing server errors on {svc}.",
                    operational_impact="Standard deployment rollback workflow after human approval.",
                    preconditions=[
                        "Manually confirm exact previous known-good release artifact ID",
                        "Verify backward compatibility with any active schema changes",
                        "Human approval recorded",
                    ],
                    assumptions=[
                        "Previous release artifact remains available and schema-compatible",
                        *uncertainty_assumptions,
                    ],
                    supporting_evidence_refs=refs,
                    verified_facts=facts,
                    ai_hypotheses=hyps,
                    requires_manual_investigation=bool(report.conflicting_signals),
                    confidence_score=conf,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        # Fallback: targeted configuration / timeout investigation without inventing dependencies
        return [
            RemediationRecommendation(
                recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                version=version,
                priority="P1",
                title=f"Review timeout/retry configuration and downstream health for {svc}",
                problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                proposed_action=(
                    f"Review outbound timeout, retry, and circuit-breaker configuration on {svc} "
                    f"targeting {comp}, and verify downstream health metrics before altering capacity."
                ),
                technical_explanation=report.detailed_explanation,
                why_appropriate="Contains cascading latency without mutating unrelated infrastructure tiers.",
                expected_outcome=f"Stabilizes {svc} latency and prevents retry amplification.",
                required_resources=["Service configuration repository", "On-call SRE review"],
                dependencies=observed_svcs,
                risk_level="MEDIUM",
                potential_side_effects=["Tighter timeouts may temporarily increase fast-fail responses"],
                business_impact="Limits error propagation upstream during downstream slowness.",
                operational_impact="Configuration review and staged human-approved rollout.",
                preconditions=["Confirm baseline telemetry and downstream health", "Human approval recorded"],
                assumptions=[
                    "Callers handle fast-fail timeout responses safely",
                    *uncertainty_assumptions,
                ],
                supporting_evidence_refs=refs,
                verified_facts=facts,
                ai_hypotheses=hyps,
                requires_manual_investigation=bool(report.conflicting_signals),
                confidence_score=conf,
                reasoning_mode=mode,
                llm_provider_used=prov,
            )
        ]


recommendation_engine = RemediationRecommendationEngine()
