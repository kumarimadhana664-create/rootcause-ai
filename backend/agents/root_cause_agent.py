"""Agent 4: Root Cause Diagnosis Agent — synthesizes evidence into causal explanations."""

from __future__ import annotations

import time
from typing import Any

from backend.agents.llm_provider import llm_provider
from backend.schemas import (
    AgentExecutionRecord,
    AnomalyRecord,
    InvestigationFindings,
    MonitoringSnapshot,
    RootCauseDiagnosis,
    utc_now_iso,
)


class RootCauseDiagnosisAgent:
    """Distinguishes symptoms from root causes using metrics, logs, events, and topology."""

    name = "Root Cause Diagnosis Agent"

    def run(
        self,
        snapshot: MonitoringSnapshot,
        anomalies: list[AnomalyRecord],
        findings: InvestigationFindings,
    ) -> tuple[RootCauseDiagnosis, AgentExecutionRecord]:
        t0 = time.perf_counter()

        deterministic = self._derive_from_evidence(snapshot, anomalies, findings)

        # Optional LLM-assisted refinement (falls back automatically if disabled/unavailable)
        context_payload: dict[str, Any] = {
            "data_source": snapshot.data_source.value,
            "service": snapshot.metrics.service,
            "anomalies": [a.model_dump() for a in anomalies],
            "metrics": findings.related_metrics,
            "logs": [log.model_dump() for log in findings.related_logs[-6:]],
            "events": [ev.model_dump() for ev in findings.correlated_events[-6:]],
            "dependency_chain": findings.dependency_chain,
            "unavailable_sources": findings.unavailable_sources,
        }
        llm_meta = llm_provider.generate_diagnosis_with_meta(context_payload)
        llm_result, provider_used = llm_meta.parsed, llm_meta.provider_label
        if llm_result and isinstance(llm_result.get("probable_root_cause"), str) and llm_result["probable_root_cause"].strip():
            raw_alts = llm_result.get("alternative_possible_causes")
            alt_causes = (
                [str(item) for item in raw_alts if str(item).strip()][:5]
                if isinstance(raw_alts, list)
                else deterministic.alternative_possible_causes
            )
            raw_recs = llm_result.get("recommendations")
            recs = (
                [str(item) for item in raw_recs if str(item).strip()][:6]
                if isinstance(raw_recs, list)
                else deterministic.recommendations
            )
            diagnosis = RootCauseDiagnosis(
                affected_service=deterministic.affected_service,
                affected_component=str(llm_result.get("affected_component") or deterministic.affected_component),
                probable_root_cause=llm_result["probable_root_cause"].strip(),
                symptom_vs_cause=str(llm_result.get("symptom_vs_cause") or deterministic.symptom_vs_cause),
                detailed_explanation=str(llm_result.get("detailed_explanation") or deterministic.detailed_explanation),
                causal_chain=deterministic.causal_chain,
                alternative_possible_causes=alt_causes,
                recommendations=recs,
                reasoning_mode="llm_assisted",
                llm_provider_used=provider_used,
            )
        else:
            if not deterministic.recommendations:
                deterministic = deterministic.model_copy(
                    update={"recommendations": self._default_recommendations(deterministic.probable_root_cause)}
                )
            diagnosis = deterministic

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        fallback_note = (
            f" LLM fallback ({llm_meta.error_category}: {llm_meta.failure_reason}, retries={llm_meta.retry_count})."
            if llm_meta.failure_reason
            else ""
        )
        effective_source = (
            "FALLBACK" if llm_meta.failure_reason else snapshot.data_source.value
        )
        record = AgentExecutionRecord(
            agent_name=self.name,
            current_task="Correlate metrics, logs, and dependencies to diagnose root cause",
            execution_status="completed",
            findings=(
                f"Probable root cause: {diagnosis.probable_root_cause} "
                f"(component={diagnosis.affected_component}, mode={diagnosis.reasoning_mode})."
                f"{fallback_note}"
            ),
            execution_timestamp=utc_now_iso(),
            duration_ms=duration_ms,
            retry_count=llm_meta.retry_count,
            model_name=llm_meta.model_name,
            failure_reason=llm_meta.failure_reason,
            data_source=effective_source,
            output={
                **diagnosis.model_dump(),
                "llm_retry_count": llm_meta.retry_count,
                "llm_error_category": llm_meta.error_category,
                "llm_failure_reason": llm_meta.failure_reason,
                "llm_duration_ms": llm_meta.duration_ms,
            },
        )
        return diagnosis, record

    @staticmethod
    def _derive_from_evidence(
        snapshot: MonitoringSnapshot,
        anomalies: list[AnomalyRecord],
        findings: InvestigationFindings,
    ) -> RootCauseDiagnosis:
        anom_map = {a.metric_name: a for a in anomalies}
        metrics = findings.related_metrics
        log_blob = " ".join(f"{l.level} {l.message}" for l in findings.related_logs).lower()
        event_blob = " ".join(f"{e.event_type} {e.description}" for e in findings.correlated_events).lower()
        has_logs = len(findings.related_logs) > 0

        def _num(key: str) -> float:
            val = metrics.get(key)
            return float(val) if val is not None else 0.0

        cpu_val = _num("cpu_usage")
        mem_val = _num("memory_usage")
        db_conn_val = _num("db_connection_usage_pct")
        db_lat_val = _num("db_latency_ms")
        api_lat_val = _num("api_response_time_ms")
        err_val = _num("http_error_rate_pct")
        disk_val = _num("disk_usage")
        net_lat_val = _num("network_latency_ms")

        # 1. Cascading multi-anomaly under traffic surge
        if (
            len(anom_map) >= 4
            and "cpu_usage" in anom_map
            and "db_connection_usage_pct" in anom_map
            and "network_traffic_mbps" in anom_map
        ):
            return RootCauseDiagnosis(
                affected_service="api-gateway -> checkout-api -> orders-db",
                affected_component="Ingress & Downstream Compute/DB Tier",
                probable_root_cause="Unthrottled traffic surge causing cascading compute and database saturation",
                symptom_vs_cause=(
                    "Elevated API response times and HTTP 5xx errors are downstream symptoms of simultaneous "
                    "ingress traffic surge, worker CPU saturation, and DB connection pool contention."
                ),
                detailed_explanation=(
                    f"Network ingress rose to {metrics.get('network_traffic_mbps')} Mbps, driving CPU to {cpu_val}% "
                    f"and DB connection pool utilization to {db_conn_val}%, which pushed API p95 latency to "
                    f"{api_lat_val}ms and error rate to {err_val}%."
                ),
                causal_chain=[
                    f"Traffic surge ({metrics.get('network_traffic_mbps')} Mbps) arrived at api-gateway",
                    f"checkout-api compute saturated (CPU {cpu_val}%, Memory {mem_val}%)",
                    f"orders-db connection pool saturated ({db_conn_val}%, DB latency {db_lat_val}ms)",
                    f"End-user API latency spiked to {api_lat_val}ms with {err_val}% HTTP 5xx errors",
                ],
                alternative_possible_causes=[
                    "DDoS or uncached automated scraper traffic bypassing rate limits",
                    "Retry storm from upstream clients amplifying load on checkout-api",
                ],
            )

        # 2. Database connection pool exhaustion (derived purely from metrics + logs + normal CPU/mem)
        if "db_connection_usage_pct" in anom_map or (
            db_conn_val >= 80.0 and ("db_latency_ms" in anom_map or "api_response_time_ms" in anom_map)
        ):
            db_logs_present = any(
                kw in log_blob for kw in ("connection", "pool", "databasetimeout", "max_connections", "hikaripool")
            )
            cpu_normal = "cpu_usage" not in anom_map and cpu_val < 65.0
            mem_normal = "memory_usage" not in anom_map and mem_val < 70.0
            qualifier = "" if (has_logs and db_logs_present) else " (inferred from metrics; log confirmation incomplete)"

            active_c = metrics.get("db_active_connections")
            max_c = metrics.get("db_max_connections")
            conn_detail = f" ({active_c}/{max_c} connections)" if (active_c is not None and max_c is not None) else ""
            return RootCauseDiagnosis(
                affected_service="checkout-api / orders-db",
                affected_component="Database Connection Pool (orders-db)",
                probable_root_cause=f"Database connection pool exhaustion{qualifier}",
                symptom_vs_cause=(
                    f"Increased API response time ({api_lat_val}ms) and elevated HTTP errors ({err_val}%) "
                    "are symptoms caused by application threads blocking while waiting to acquire database "
                    f"connections ({db_conn_val}% pool utilization, {db_lat_val}ms DB latency). "
                    + (
                        f"Normal CPU ({cpu_val}%) and memory ({mem_val}%) rule out compute or heap exhaustion."
                        if (cpu_normal and mem_normal)
                        else ""
                    )
                ),
                detailed_explanation=(
                    f"Telemetry shows database connection usage reached {db_conn_val}%{conn_detail} "
                    f"alongside a database latency increase to {db_lat_val}ms. "
                    + (
                        "Correlated application logs record connection pool acquisition delays and "
                        "DatabaseTimeoutException errors during the same time window. "
                        if db_logs_present
                        else "No database timeout log messages were available in the log stream to confirm thread starvation directly. "
                    )
                    + f"Consequently, checkout-api request latency climbed to {api_lat_val}ms."
                ),
                causal_chain=[
                    f"orders-db active connections approached pool ceiling ({db_conn_val}%)",
                    f"Query/wait latency on orders-db degraded to {db_lat_val}ms",
                    "checkout-api request handlers stalled waiting for pool leases",
                    f"API response time rose to {api_lat_val}ms",
                ],
                alternative_possible_causes=[
                    "Long-running or unindexed SQL queries holding connections open longer than normal",
                    "Connection leak in a recent checkout-api code path failing to close transactions",
                    "Sudden concurrency burst exceeding configured max_connections without an external pooler",
                ],
            )

        # 3. CPU Spike (do not shadow clear memory/heap exhaustion when CPU is below saturation)
        if "cpu_usage" in anom_map and not ("memory_usage" in anom_map and mem_val >= 75.0 and cpu_val < 65.0):
            return RootCauseDiagnosis(
                affected_service=snapshot.metrics.service,
                affected_component="Application Compute / Worker Threads",
                probable_root_cause="Application CPU saturation and worker thread contention",
                symptom_vs_cause=(
                    f"API latency elevation ({api_lat_val}ms) is a symptom of CPU exhaustion ({cpu_val}%) "
                    "causing scheduler queuing and container CPU throttling."
                ),
                detailed_explanation=(
                    f"CPU utilization spiked to {cpu_val}% while DB connection usage ({db_conn_val}%) and disk "
                    f"({disk_val}%) remained normal. "
                    + ("System events indicate CPU quota throttling." if "throttling" in event_blob else "")
                ),
                causal_chain=[
                    f"CPU usage surged to {cpu_val}% on {snapshot.metrics.service}",
                    "Worker threads experienced CPU scheduling delays",
                    f"API p95 response time rose to {api_lat_val}ms",
                ],
                alternative_possible_causes=[
                    "Infinite loop, expensive serialization, or catastrophic regex backtracking in request handler",
                    "Sudden batch/cron workload sharing the same compute host",
                ],
            )

        # 4. Memory Increase
        if "memory_usage" in anom_map:
            return RootCauseDiagnosis(
                affected_service=snapshot.metrics.service,
                affected_component="Application Heap / Memory Allocator",
                probable_root_cause="Sustained memory pressure / probable heap memory leak",
                symptom_vs_cause=(
                    f"Gradual API latency increase ({api_lat_val}ms) is a secondary effect of frequent "
                    f"garbage collection pauses triggered by {mem_val}% memory utilization."
                ),
                detailed_explanation=(
                    f"Memory utilization reached {mem_val}% with minimal CPU spike ({cpu_val}%). "
                    + (
                        "Logs report repeated major GC cycles failing to reclaim tenured heap objects."
                        if "gc" in log_blob or "heap" in log_blob
                        else "Heap allocation profile is unavailable to pinpoint the exact retaining object."
                    )
                ),
                causal_chain=[
                    f"Memory utilization climbed to {mem_val}%",
                    "Garbage collection overhead increased stop-the-world pauses",
                    f"API response latency drifted upward to {api_lat_val}ms",
                ],
                alternative_possible_causes=[
                    "Unbounded in-memory cache without TTL/eviction policy",
                    "Large payload buffering during upstream retry backlog",
                ],
            )

        # 5. Disk Anomaly
        if "disk_usage" in anom_map:
            return RootCauseDiagnosis(
                affected_service="orders-db" if "orders-db" in log_blob else snapshot.metrics.service,
                affected_component="Persistent Storage Volume (/var/lib/postgresql)",
                probable_root_cause="Storage volume capacity exhaustion / unrotated WAL or log growth",
                symptom_vs_cause=(
                    f"Database latency increase ({db_lat_val}ms) is a symptom of disk I/O contention and "
                    f"storage space saturation at {disk_val}%."
                ),
                detailed_explanation=(
                    f"Disk utilization reached {disk_val}%, significantly above baseline. "
                    + (
                        "Storage logs point to unrotated WAL/debug segments."
                        if "wal" in log_blob or "disk" in log_blob or "volume" in log_blob
                        else "Exact directory-level inode breakdown is not collected."
                    )
                ),
                causal_chain=[
                    f"Disk usage reached {disk_val}% on storage volume",
                    "Write amplification / I/O queue contention degraded storage throughput",
                    f"Database latency increased to {db_lat_val}ms",
                ],
                alternative_possible_causes=[
                    "Debug logging accidentally enabled at verbose level in production",
                    "Stalled replication slot preventing PostgreSQL WAL segment recycling",
                ],
            )

        # 6. HTTP 500 Error Spike
        if "http_error_rate_pct" in anom_map:
            deploy_correlated = "deployment" in event_blob or "release" in event_blob
            return RootCauseDiagnosis(
                affected_service=snapshot.metrics.service,
                affected_component="Application Request Handler / Serialization Layer",
                probable_root_cause=(
                    "Application regression following recent configuration/release rollout"
                    if deploy_correlated
                    else "Unhandled application exceptions causing HTTP 500 error spike"
                ),
                symptom_vs_cause=(
                    f"HTTP 5xx rate spiked to {err_val}% despite healthy CPU ({cpu_val}%), memory ({mem_val}%), "
                    f"and DB pool ({db_conn_val}%), pointing to an application logic or config fault rather than resource exhaustion."
                ),
                detailed_explanation=(
                    f"Error rate rose to {err_val}%. "
                    + (
                        "A deployment event occurred shortly before the error spike and logs show unhandled application exceptions."
                        if deploy_correlated
                        else "Logs indicate application-level exceptions; deployment history should be audited."
                    )
                ),
                causal_chain=[
                    "Recent configuration/code change or malformed payload reached checkout-api"
                    if deploy_correlated
                    else "Application handler threw unhandled runtime exceptions",
                    f"HTTP 500 error rate surged to {err_val}%",
                ],
                alternative_possible_causes=[
                    "Malformed upstream request schema missing required fields",
                    "Feature flag toggle or stale cached schema in Redis",
                ],
            )

        # 7. Network Latency Increase (do not shadow downstream PSP/API latency when RTT is mild and logs point downstream)
        downstream_hint = "payment-gateway" in log_blob or "psp" in log_blob or "downstream" in log_blob
        if "network_latency_ms" in anom_map and not (
            "api_response_time_ms" in anom_map and downstream_hint and net_lat_val < 80.0
        ):
            return RootCauseDiagnosis(
                affected_service="api-gateway -> checkout-api",
                affected_component="Inter-Service Network / Cross-AZ Link",
                probable_root_cause="Network path congestion and elevated packet RTT",
                symptom_vs_cause=(
                    f"Elevated API latency ({api_lat_val}ms) is a symptom of underlying network RTT degradation ({net_lat_val}ms)."
                ),
                detailed_explanation=(
                    f"Network latency spiked to {net_lat_val}ms alongside {metrics.get('network_traffic_mbps')} Mbps traffic. "
                    "Compute and DB utilization remained within normal limits."
                ),
                causal_chain=[
                    f"Cross-AZ/link RTT degraded to {net_lat_val}ms",
                    "RPC calls between api-gateway and checkout-api experienced TCP retransmissions",
                    f"End-to-end API latency increased to {api_lat_val}ms",
                ],
                alternative_possible_causes=[
                    "Cloud provider availability-zone network degradation",
                    "MTU mismatch or noisy neighbor saturating host NIC bandwidth",
                ],
            )

        # 8. API Latency Increase without DB/CPU/Memory/Network anomaly
        if "api_response_time_ms" in anom_map:
            downstream_hint = "payment-gateway" in log_blob or "psp" in log_blob or "downstream" in log_blob
            return RootCauseDiagnosis(
                affected_service="payment-gateway" if downstream_hint else snapshot.metrics.service,
                affected_component="Downstream Dependency / External Payment Gateway" if downstream_hint else "API Request Pipeline",
                probable_root_cause=(
                    "Downstream external dependency latency degradation (payment-gateway)"
                    if downstream_hint
                    else "API response time degradation with insufficient downstream trace evidence"
                ),
                symptom_vs_cause=(
                    f"checkout-api p95 latency ({api_lat_val}ms) is elevated while CPU ({cpu_val}%), "
                    f"memory ({mem_val}%), and DB pool ({db_conn_val}%) are normal, indicating blocking on an external/downstream call."
                ),
                detailed_explanation=(
                    f"API response time reached {api_lat_val}ms without local resource or DB pool saturation. "
                    + (
                        "Correlated logs point to elevated downstream payment-gateway/PSP response latency."
                        if downstream_hint
                        else "Without distributed traces or downstream logs, the exact slow hop cannot be confirmed with certainty."
                    )
                ),
                causal_chain=[
                    "Downstream dependency response time slowed",
                    f"{snapshot.metrics.service} threads waited synchronously on external I/O",
                    f"API p95 response time rose to {api_lat_val}ms",
                ],
                alternative_possible_causes=[
                    "Third-party API rate limiting or TLS handshake delays",
                    "DNS resolution latency or thread-pool starvation in HTTP client",
                ],
            )

        # 9. Generic fallback when an unexpected single metric anomaly occurs
        if anomalies:
            top = anomalies[0]
            return RootCauseDiagnosis(
                affected_service=snapshot.metrics.service,
                affected_component=top.metric_name,
                probable_root_cause=(
                    f"Abnormal {top.metric_name} deviation ({top.observed_value}{top.unit} vs "
                    f"{top.expected_baseline}{top.unit}); root cause requires additional telemetry"
                ),
                symptom_vs_cause=(
                    f"{top.metric_name} deviated significantly from baseline, but corroborating signals "
                    "are insufficient to isolate a single definitive cause."
                ),
                detailed_explanation=top.explanation,
                causal_chain=[f"{top.metric_name} breached baseline ({top.observed_value}{top.unit})"],
                alternative_possible_causes=[
                    "Transient workload burst",
                    "Upstream dependency behavior change not visible in current metric set",
                ],
            )

        return RootCauseDiagnosis(
            affected_service=snapshot.metrics.service,
            affected_component="unknown",
            probable_root_cause="Insufficient abnormal signals to determine a root cause",
            symptom_vs_cause="No clear anomaly pattern detected.",
            detailed_explanation="Metrics remain close to baseline.",
            causal_chain=[],
            alternative_possible_causes=["Baseline noise"],
        )

    @staticmethod
    def _default_recommendations(root_cause: str) -> list[str]:
        cause = root_cause.lower()
        if "connection pool" in cause:
            return [
                "Inspect active DB sessions and long-running queries in pg_stat_activity (read-only).",
                "Review application connection pool sizing, acquisition timeout, and lease release paths.",
                "Verify whether an external connection pooler (e.g., PgBouncer) is needed under peak load.",
                "Check recent deployments for unclosed transactions or missing SQL indexes.",
            ]
        if "traffic surge" in cause:
            return [
                "Inspect ingress rate limiting and WAF logs for bot or retry-storm traffic.",
                "Compare current request volume against autoscaling thresholds for compute and DB tiers.",
                "Review upstream client retry backoff policies to prevent cascading amplification.",
            ]
        if "cpu saturation" in cause:
            return [
                "Capture CPU profiling flamegraph on affected workers during elevated load.",
                "Audit hot request handlers for expensive serialization, regex backtracking, or tight loops.",
                "Check container CPU quota limits and recent batch/cron job overlaps.",
            ]
        if "memory" in cause or "heap" in cause:
            return [
                "Compare heap dump snapshots to identify growing object retainers.",
                "Audit in-memory caches for missing TTL or unbounded eviction policies.",
                "Review GC pause metrics and adjust heap sizing only after root leak confirmation.",
            ]
        if "storage" in cause or "disk" in cause:
            return [
                "Inspect directory-level disk usage and PostgreSQL WAL retention / replication slots.",
                "Verify log rotation policies and check whether verbose debug logging is enabled.",
            ]
        if "regression" in cause or "http 500" in cause:
            return [
                "Review diff and config changes from the most recent deployment rollout.",
                "Inspect structured exception stack traces for missing keys or schema mismatches.",
                "Evaluate canary rollback procedures if error rate remains elevated.",
            ]
        if "network" in cause:
            return [
                "Verify cross-AZ network health and cloud provider status page.",
                "Inspect TCP retransmission counters, MTU settings, and host NIC saturation.",
            ]
        if "payment-gateway" in cause or "downstream" in cause:
            return [
                "Check downstream PSP status page and correlate outbound HTTP timeouts.",
                "Review circuit-breaker and client timeout settings to avoid thread starvation.",
            ]
        return [
            "Collect additional logs, distributed traces, and deployment events for the incident window.",
            "Continue monitoring metric trends before taking any infrastructure action.",
        ]


root_cause_agent = RootCauseDiagnosisAgent()
