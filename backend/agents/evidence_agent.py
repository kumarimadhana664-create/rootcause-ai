"""Agent 5: Evidence and Confidence Agent — validates diagnosis and generates final incident report."""

from __future__ import annotations

import time

from backend.diagnosis.confidence_engine import confidence_engine
from backend.schemas import (
    AgentExecutionRecord,
    AnomalyRecord,
    ConfidenceAssessment,
    IncidentReport,
    InvestigationFindings,
    MonitoringSnapshot,
    RootCauseDiagnosis,
    Severity,
    utc_now_iso,
)


class EvidenceConfidenceAgent:
    """Validates diagnosis against evidence, scores confidence, and compiles IncidentReport."""

    name = "Evidence and Confidence Agent"

    @staticmethod
    def _validate_evidence(
        anomalies: list[AnomalyRecord],
        findings: InvestigationFindings,
    ) -> tuple[list[AnomalyRecord], list[str], list[str], list[str], str | None]:
        """Validate and sanitize evidence before scoring; never invent missing evidence."""
        collected: list[str] = []
        evaluated: list[str] = []
        failed_sources: list[str] = list(findings.unavailable_sources)
        valid_anomalies: list[AnomalyRecord] = []

        for a in anomalies or []:
            if not getattr(a, "metric_name", "").strip():
                failed_sources.append("Dropped malformed anomaly record (missing metric_name).")
                continue
            valid_anomalies.append(a)
            item = f"metric:{a.metric_name}={a.observed_value}{a.unit}"
            collected.append(item)
            evaluated.append(item)

        for log in findings.related_logs or []:
            msg = (getattr(log, "message", "") or "").strip()
            if not msg:
                failed_sources.append("Dropped malformed log entry (empty message).")
                continue
            item = f"log:{log.service}:{log.level}"
            collected.append(item)
            evaluated.append(item)

        for ev in findings.correlated_events or []:
            desc = (getattr(ev, "description", "") or "").strip()
            if not desc:
                failed_sources.append("Dropped malformed system event (empty description).")
                continue
            item = f"event:{ev.service}:{ev.event_type}"
            collected.append(item)
            evaluated.append(item)

        if findings.service_health:
            collected.append(f"service_health:{len(findings.service_health)}_services")
            evaluated.append(f"service_health:{len(findings.service_health)}_services")
        if findings.dependency_chain:
            collected.append(f"dependency_chain:{len(findings.dependency_chain)}_hops")
            evaluated.append(f"dependency_chain:{len(findings.dependency_chain)}_hops")

        fallback_reasons: list[str] = []
        if failed_sources:
            fallback_reasons.append(f"{len(failed_sources)} unavailable or malformed evidence source(s)")
        if not valid_anomalies:
            fallback_reasons.append("No valid anomaly metrics available for evaluation")
        if not findings.related_logs:
            fallback_reasons.append("No application logs collected")

        fallback_reason = "; ".join(fallback_reasons) if fallback_reasons else None
        return (
            valid_anomalies,
            list(dict.fromkeys(collected)),
            list(dict.fromkeys(evaluated)),
            list(dict.fromkeys(failed_sources)),
            fallback_reason,
        )

    def run(
        self,
        incident_id: str,
        snapshot: MonitoringSnapshot,
        anomalies: list[AnomalyRecord],
        findings: InvestigationFindings,
        diagnosis: RootCauseDiagnosis,
        prior_executions: list[AgentExecutionRecord],
    ) -> tuple[ConfidenceAssessment, IncidentReport, AgentExecutionRecord]:
        t0 = time.perf_counter()

        (
            valid_anomalies,
            evidence_collected,
            evidence_evaluated,
            failed_sources,
            fallback_reason,
        ) = self._validate_evidence(anomalies, findings)

        # Trace upstream agent failures / fallbacks explicitly so Evidence Agent reports partial honestly
        upstream_failures: list[str] = []
        for ex in prior_executions or []:
            if ex.execution_status in {"failed", "timed_out"}:
                detail = ex.failure_reason or ex.findings or ex.execution_status
                upstream_failures.append(f"Upstream {ex.agent_name} ({ex.execution_status}): {detail}")
            elif ex.failure_reason and ex.data_source == "FALLBACK":
                upstream_failures.append(f"Upstream {ex.agent_name} fallback: {ex.failure_reason}")
        if upstream_failures:
            failed_sources = list(dict.fromkeys(failed_sources + upstream_failures))
            combined_parts = ([fallback_reason] if fallback_reason else []) + upstream_failures
            fallback_reason = "; ".join(dict.fromkeys(combined_parts))

        assessment = confidence_engine.evaluate(
            anomalies=valid_anomalies,
            findings=findings,
            diagnosis=diagnosis,
        )

        # Clearly distinguish REAL / SIMULATED / FALLBACK evidence
        evidence_source_label = (
            "FALLBACK"
            if (upstream_failures or (failed_sources and (not valid_anomalies or not findings.related_logs)))
            else snapshot.data_source.value
        )
        assessment = assessment.model_copy(
            update={
                "evidence_collected": evidence_collected,
                "evidence_evaluated": evidence_evaluated,
                "failed_evidence_sources": failed_sources,
                "fallback_reason": fallback_reason,
                "data_source": evidence_source_label,
            }
        )

        # Determine highest anomaly severity
        sev_rank = {
            Severity.CRITICAL: 5,
            Severity.HIGH: 4,
            Severity.MEDIUM: 3,
            Severity.LOW: 2,
            Severity.INFO: 1,
        }
        top_anomaly = max(valid_anomalies, key=lambda a: sev_rank[a.severity]) if valid_anomalies else None
        overall_severity = top_anomaly.severity if top_anomaly else Severity.INFO

        observed_metric_str = (
            ", ".join(f"{a.metric_name}={a.observed_value}{a.unit}" for a in valid_anomalies[:4])
            if valid_anomalies
            else "No abnormal metrics"
        )
        expected_baseline_str = (
            ", ".join(f"{a.metric_name}~{a.expected_baseline}{a.unit}" for a in valid_anomalies[:4])
            if valid_anomalies
            else "Within nominal baseline"
        )
        detected_signal_str = (
            f"{top_anomaly.metric_name} ({top_anomaly.observed_value}{top_anomaly.unit} vs "
            f"baseline {top_anomaly.expected_baseline}{top_anomaly.unit})"
            if top_anomaly
            else "None"
        )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        partial_note = f" Partial evidence: {fallback_reason}." if fallback_reason else ""
        agent_record = AgentExecutionRecord(
            agent_name=self.name,
            current_task="Validate evidence, detect gaps/conflicts, and compute confidence score",
            execution_status="completed",
            findings=(
                f"Confidence={assessment.confidence_score}/100 ({assessment.confidence_label}). "
                f"Source={evidence_source_label}. "
                f"Collected={len(evidence_collected)}, evaluated={len(evidence_evaluated)}, "
                f"supporting={len(assessment.supporting_evidence)}, "
                f"conflicting={len(assessment.conflicting_signals)}, "
                f"missing={len(assessment.missing_evidence)}, "
                f"failed_sources={len(failed_sources)}."
                f"{partial_note}"
            ),
            execution_timestamp=utc_now_iso(),
            duration_ms=duration_ms,
            failure_reason=fallback_reason if failed_sources else None,
            data_source=evidence_source_label,
            output=assessment.model_dump(),
        )

        all_executions = list(prior_executions) + [agent_record]

        diagnosis_status = "diagnosed" if assessment.confidence_score >= 45 and valid_anomalies else "inconclusive"
        investigation_status = (
            "partial"
            if failed_sources or (assessment.conflicting_signals and not findings.related_logs)
            else "completed"
        )

        report = IncidentReport(
            incident_id=incident_id,
            incident_timestamp=snapshot.timestamp,
            severity=overall_severity,
            affected_service=diagnosis.affected_service,
            affected_component=diagnosis.affected_component,
            data_source=snapshot.data_source,
            scenario=snapshot.scenario,
            investigation_status=investigation_status,
            diagnosis_status=diagnosis_status,
            reasoning_mode=diagnosis.reasoning_mode,
            llm_provider_used=diagnosis.llm_provider_used,
            detected_abnormal_signal=detected_signal_str,
            observed_metric=observed_metric_str,
            expected_baseline=expected_baseline_str,
            anomalies=valid_anomalies,
            investigation_summary=findings.summary,
            probable_root_cause=diagnosis.probable_root_cause,
            detailed_explanation=f"{diagnosis.symptom_vs_cause} {diagnosis.detailed_explanation}".strip(),
            recommendations=diagnosis.recommendations,
            supporting_evidence=assessment.supporting_evidence,
            correlated_events=[
                f"[{ev.timestamp}] {ev.service} ({ev.event_type}): {ev.description}"
                for ev in findings.correlated_events
            ],
            alternative_possible_causes=diagnosis.alternative_possible_causes,
            confidence_score=assessment.confidence_score,
            confidence_explanation=assessment.confidence_explanation,
            missing_evidence=assessment.missing_evidence,
            conflicting_signals=assessment.conflicting_signals,
            confirmed_observations=assessment.confirmed_observations,
            probable_explanations=assessment.probable_explanations,
            unverified_hypotheses=assessment.unverified_hypotheses,
            timeline=findings.timeline,
            related_logs=findings.related_logs,
            agent_executions=all_executions,
            read_only_verification_status=(
                "VERIFIED READ-ONLY: External GET-only queries; zero infrastructure mutations or remediation executed."
            ),
        )

        return assessment, report, agent_record


evidence_agent = EvidenceConfidenceAgent()
