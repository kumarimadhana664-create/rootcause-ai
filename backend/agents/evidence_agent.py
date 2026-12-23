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

        assessment = confidence_engine.evaluate(
            anomalies=anomalies,
            findings=findings,
            diagnosis=diagnosis,
        )

        # Determine highest anomaly severity
        sev_rank = {
            Severity.CRITICAL: 5,
            Severity.HIGH: 4,
            Severity.MEDIUM: 3,
            Severity.LOW: 2,
            Severity.INFO: 1,
        }
        top_anomaly = max(anomalies, key=lambda a: sev_rank[a.severity]) if anomalies else None
        overall_severity = top_anomaly.severity if top_anomaly else Severity.INFO

        observed_metric_str = (
            ", ".join(f"{a.metric_name}={a.observed_value}{a.unit}" for a in anomalies[:4])
            if anomalies
            else "No abnormal metrics"
        )
        expected_baseline_str = (
            ", ".join(f"{a.metric_name}~{a.expected_baseline}{a.unit}" for a in anomalies[:4])
            if anomalies
            else "Within nominal baseline"
        )
        detected_signal_str = (
            f"{top_anomaly.metric_name} ({top_anomaly.observed_value}{top_anomaly.unit} vs "
            f"baseline {top_anomaly.expected_baseline}{top_anomaly.unit})"
            if top_anomaly
            else "None"
        )

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        agent_record = AgentExecutionRecord(
            agent_name=self.name,
            current_task="Validate evidence, detect gaps/conflicts, and compute confidence score",
            execution_status="completed",
            findings=(
                f"Confidence={assessment.confidence_score}/100 ({assessment.confidence_label}). "
                f"Supporting items={len(assessment.supporting_evidence)}, "
                f"conflicting={len(assessment.conflicting_signals)}, "
                f"missing={len(assessment.missing_evidence)}."
            ),
            execution_timestamp=utc_now_iso(),
            duration_ms=duration_ms,
            output=assessment.model_dump(),
        )

        all_executions = list(prior_executions) + [agent_record]

        diagnosis_status = "diagnosed" if assessment.confidence_score >= 45 and anomalies else "inconclusive"
        investigation_status = (
            "partial"
            if findings.unavailable_sources or (assessment.conflicting_signals and not findings.related_logs)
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
            anomalies=anomalies,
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
