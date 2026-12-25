"""Level 02 Remediation Recommendation Engine.

Generates evidence-linked, non-executing remediation recommendations from a diagnosed
Level 01 IncidentReport. Never executes commands or mutates infrastructure.
"""

from __future__ import annotations

import uuid

from backend.schemas import IncidentReport, RemediationRecommendation


class RemediationRecommendationEngine:
    """Produces contextual, evidence-grounded remediation options with deterministic fallback."""

    @staticmethod
    def _evidence_refs(report: IncidentReport) -> list[str]:
        refs: list[str] = []
        for a in report.anomalies[:4]:
            refs.append(
                f"Metric {a.metric_name}={a.observed_value}{a.unit} "
                f"(baseline {a.expected_baseline}{a.unit}, severity={a.severity.value})"
            )
        for log in report.related_logs[:3]:
            refs.append(f"Log [{log.level}] {log.service}: {log.message[:140]}")
        for ev in report.correlated_events[:2]:
            refs.append(f"Event: {ev[:140]}")
        return refs or [report.detected_abnormal_signal]

    def generate(
        self,
        report: IncidentReport,
        version: int = 1,
    ) -> list[RemediationRecommendation]:
        cause = report.probable_root_cause.lower()
        refs = self._evidence_refs(report)
        svc = report.affected_service
        comp = report.affected_component
        mode = report.reasoning_mode
        prov = report.llm_provider_used

        if "connection pool" in cause or "db_connection" in report.observed_metric:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Increase {svc} DB connection pool ceiling & enforce idle lease timeout",
                    problem_addressed=(
                        f"{report.probable_root_cause} on {comp} ({report.observed_metric} vs "
                        f"baseline {report.expected_baseline})"
                    ),
                    proposed_action=(
                        "Prepare a staged configuration change to raise the application connection pool "
                        "maximum size (e.g., +25–50% within orders-db max_connections headroom), set "
                        "a strict maxLifetime/leakDetectionThreshold, and route traffic through PgBouncer "
                        "transaction pooling if sustained concurrency exceeds direct backend limits."
                    ),
                    technical_explanation=(
                        f"Telemetry confirms {comp} saturation while compute remained normal, causing "
                        f"{svc} worker threads to block on connection acquisition and driving API p95 "
                        f"latency and 5xx errors upward."
                    ),
                    expected_outcome=(
                        "Eliminates pool acquisition timeouts, restores DB query wait latency toward "
                        "baseline (~14ms), and normalizes checkout-api p95 response time."
                    ),
                    required_resources=[
                        "Database SRE & Application Owner review",
                        "orders-db max_connections capacity headroom check",
                        "Deployment pipeline for checkout-api config",
                    ],
                    risk_level="MEDIUM",
                    potential_side_effects=[
                        "Higher memory consumption on orders-db per additional active backend process",
                        "Brief connection drain during rolling pod/service restart",
                    ],
                    business_impact=(
                        "Restores checkout flow availability and prevents abandoned customer carts "
                        "and payment timeout revenue loss."
                    ),
                    operational_impact=(
                        "Requires coordinated rolling restart of checkout-api instances after human approval."
                    ),
                    preconditions=[
                        "Verify orders-db memory and CPU headroom before increasing pool size",
                        "Confirm no active long-running migration or lock storm is holding connections",
                        "Human approval recorded in Approval Centre",
                    ],
                    supporting_evidence_refs=refs,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                ),
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P1",
                    title="Audit and terminate/optimize slow or leaked database transactions",
                    problem_addressed=(
                        "Long-running queries or unclosed transaction leases keeping pool slots occupied."
                    ),
                    proposed_action=(
                        "Review slow query logs and statement_timeout settings on orders-db, and audit "
                        "recent checkout-api code paths for missing connection/session context managers."
                    ),
                    technical_explanation=(
                        "Even a larger pool will re-saturate if application handlers leak connections "
                        "or hold locks across external payment-gateway calls."
                    ),
                    expected_outcome="Reduces average connection hold duration and prevents recurrence.",
                    required_resources=["Read-only pg_stat_activity snapshot", "APM/SQL query plan review"],
                    risk_level="LOW",
                    potential_side_effects=["Enforcing strict statement_timeout may abort legitimately slow batch queries"],
                    business_impact="Prevents repeat checkout outages during peak traffic.",
                    operational_impact="Low operational overhead; code/config patch can follow standard CI/CD.",
                    preconditions=["Capture current slow-query digest before modifying timeouts"],
                    supporting_evidence_refs=refs,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                ),
            ]

        if "traffic surge" in cause or "cascading" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title="Enable ingress rate limiting & scale compute workers behind api-gateway",
                    problem_addressed=f"{report.probable_root_cause} affecting {svc}",
                    proposed_action=(
                        "Apply conservative per-client rate limiting / shedding on non-critical endpoints "
                        "at api-gateway and scale checkout-api replicas horizontally after verifying DB pool capacity."
                    ),
                    technical_explanation=(
                        "Multi-tier saturation across network ingress, CPU, and DB pool indicates unthrottled "
                        "traffic or retry amplification."
                    ),
                    expected_outcome="Stabilizes CPU and DB pool utilization and restores API latency.",
                    required_resources=["API Gateway WAF/rate-limit policy", "Horizontal autoscaler capacity"],
                    risk_level="MEDIUM",
                    potential_side_effects=["Aggressive rate limits may temporarily throttle legitimate burst users"],
                    business_impact="Protects core checkout availability for authenticated shoppers.",
                    operational_impact="Requires gateway policy update and replica scale-out.",
                    preconditions=["Verify traffic source (organic vs bot/retry storm)", "Human approval recorded"],
                    supporting_evidence_refs=refs,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        if "cpu" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Scale {svc} compute replicas and profile hot worker threads",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        "Increase container CPU limits / replica count for horizontal relief while capturing "
                        "a read-only CPU flamegraph to isolate the hot code path."
                    ),
                    technical_explanation="CPU quota throttling is queuing worker threads and elevating API p95 latency.",
                    expected_outcome="Relieves scheduler contention and lowers API latency.",
                    required_resources=["Cluster compute capacity", "Profiler / APM access"],
                    risk_level="LOW",
                    potential_side_effects=["Temporary increase in cloud compute cost"],
                    business_impact="Restores responsive API execution and prevents request timeouts.",
                    operational_impact="Non-destructive horizontal scale-out once approved.",
                    preconditions=["Confirm cluster node capacity", "Human approval recorded"],
                    supporting_evidence_refs=refs,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        if "memory" in cause or "heap" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Perform controlled rolling restart of {svc} after heap capture and bound caches",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        "Capture a heap dump from one affected instance for leak analysis, then execute a "
                        "staged rolling recycle and enforce TTL/max-size bounds on in-memory caches."
                    ),
                    technical_explanation="Tenured heap growth is causing stop-the-world GC pauses.",
                    expected_outcome="Reclaims leaked heap memory and eliminates GC-induced latency spikes.",
                    required_resources=["Heap dump storage", "Rolling deployment window"],
                    risk_level="MEDIUM",
                    potential_side_effects=["Cold-cache latency spike immediately after instance recycle"],
                    business_impact="Prevents sudden OOMKill outages.",
                    operational_impact="Staged one-instance-at-a-time recycle preserves capacity.",
                    preconditions=["Capture heap artifact before restarting", "Human approval recorded"],
                    supporting_evidence_refs=refs,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        if "disk" in cause or "storage" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Expand {svc} storage volume and archive/rotate stale WAL or debug logs",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        "Verify WAL/replication slot retention, rotate verbose debug logs to cold object storage, "
                        "and expand the persistent volume if headroom remains below 20%."
                    ),
                    technical_explanation="Storage saturation causes I/O wait amplification and database latency.",
                    expected_outcome="Restores free disk headroom (>25%) and normalizes DB I/O latency.",
                    required_resources=["Storage volume snapshot", "DBA & Infrastructure approval"],
                    risk_level="HIGH",
                    potential_side_effects=["Deleting active WAL segments manually can break replication/recovery"],
                    business_impact="Prevents database write-halt and data unavailability.",
                    operational_impact="Requires snapshot prior to any cleanup or volume resize.",
                    preconditions=["Take verified volume snapshot first", "Never delete unarchived WAL files"],
                    supporting_evidence_refs=refs,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        if "regression" in cause or "http 500" in cause:
            return [
                RemediationRecommendation(
                    recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                    version=version,
                    priority="P0",
                    title=f"Roll back recent release/config rollout on {svc} and patch exception handler",
                    problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                    proposed_action=(
                        "Promote the last known-good release artifact / feature-flag state in CI/CD, "
                        "and add schema-validation guards for missing fields (e.g., tax_region_code)."
                    ),
                    technical_explanation="Unhandled application exceptions spiked immediately after deployment while compute/DB remained healthy.",
                    expected_outcome="Drops HTTP 5xx error rate back to baseline (<0.5%).",
                    required_resources=["CI/CD release pipeline", "Release manager approval"],
                    risk_level="MEDIUM",
                    potential_side_effects=["Reverts other non-breaking features included in the same release"],
                    business_impact="Stops customer-facing 500 errors on checkout requests.",
                    operational_impact="Standard deployment rollback workflow after human sign-off.",
                    preconditions=["Verify target rollback version compatibility with DB schema"],
                    supporting_evidence_refs=refs,
                    reasoning_mode=mode,
                    llm_provider_used=prov,
                )
            ]

        # Generic evidence-linked remediation for network, downstream, or novel anomalies
        return [
            RemediationRecommendation(
                recommendation_id=f"REC-{uuid.uuid4().hex[:8].upper()}",
                version=version,
                priority="P1",
                title=f"Apply targeted mitigation & circuit-breaker tuning for {svc} ({comp})",
                problem_addressed=f"{report.probable_root_cause} ({report.observed_metric})",
                proposed_action=(
                    f"Tune outbound timeouts, retries, and circuit breakers on {svc} toward {comp}, "
                    "and validate network/downstream health before altering capacity."
                ),
                technical_explanation=report.detailed_explanation,
                expected_outcome=f"Stabilizes {svc} latency and isolates downstream degradation.",
                required_resources=["Service configuration repository", "On-call SRE review"],
                risk_level="MEDIUM",
                potential_side_effects=["Tighter timeouts may increase fast-fail responses during downstream spikes"],
                business_impact="Prevents thread-pool exhaustion from propagating upstream.",
                operational_impact="Requires configuration review and human approval.",
                preconditions=["Confirm baseline telemetry and downstream status", "Human approval recorded"],
                supporting_evidence_refs=refs,
                reasoning_mode=mode,
                llm_provider_used=prov,
            )
        ]


recommendation_engine = RemediationRecommendationEngine()
