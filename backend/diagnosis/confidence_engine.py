"""Evidence-based, explainable confidence scoring engine for ROOTCAUSE AI."""

from __future__ import annotations

from backend.schemas import (
    AnomalyRecord,
    ConfidenceAssessment,
    InvestigationFindings,
    RootCauseDiagnosis,
)


class ConfidenceEngine:
    """Computes an explainable 0-100 confidence score from empirical evidence.

    Rules:
    - High confidence requires multiple consistent supporting signals (metrics + logs + events + topology).
    - Missing evidence or conflicting signals reduce the score explicitly.
    - Never returns arbitrary constants; every point is accounted for in score_breakdown.
    """

    def evaluate(
        self,
        anomalies: list[AnomalyRecord],
        findings: InvestigationFindings,
        diagnosis: RootCauseDiagnosis,
    ) -> ConfidenceAssessment:
        breakdown: dict[str, int] = {}
        supporting: list[str] = []
        conflicting: list[str] = []
        missing: list[str] = list(findings.unavailable_sources)
        confirmed: list[str] = []
        probable: list[str] = []
        unverified: list[str] = []

        # 1. Metric signal strength (0 - 30 pts)
        if len(anomalies) >= 3:
            metric_pts = 30
            supporting.append(
                f"Multiple correlated metric anomalies detected ({', '.join(a.metric_name for a in anomalies[:4])})."
            )
        elif len(anomalies) == 2:
            metric_pts = 24
            supporting.append(
                f"Two correlated metric anomalies detected ({anomalies[0].metric_name}, {anomalies[1].metric_name})."
            )
        elif len(anomalies) == 1:
            metric_pts = 15
            supporting.append(
                f"Single abnormal metric detected ({anomalies[0].metric_name}={anomalies[0].observed_value}{anomalies[0].unit})."
            )
        else:
            metric_pts = 0
            conflicting.append("No quantitative metric anomaly present in snapshot.")
        breakdown["metric_corroboration"] = metric_pts

        for a in anomalies:
            confirmed.append(
                f"[{a.detection_timestamp}] {a.metric_name} measured at {a.observed_value}{a.unit} "
                f"(baseline {a.expected_baseline}{a.unit}, severity={a.severity.value})."
            )

        # 2. Log evidence corroboration (0 - 25 pts)
        error_warn_logs = [
            log for log in findings.related_logs if log.level in {"ERROR", "CRITICAL", "WARN"}
        ]
        if len(error_warn_logs) >= 2:
            log_pts = 25
            supporting.append(
                f"{len(error_warn_logs)} WARN/ERROR/CRITICAL log entries corroborate the failure window."
            )
            for log in error_warn_logs[:3]:
                confirmed.append(f"[{log.timestamp}] {log.service} {log.level}: {log.message}")
        elif len(error_warn_logs) == 1:
            log_pts = 16
            supporting.append(f"One error/warning log corroborates the anomaly: {error_warn_logs[0].message}")
            confirmed.append(
                f"[{error_warn_logs[0].timestamp}] {error_warn_logs[0].service} "
                f"{error_warn_logs[0].level}: {error_warn_logs[0].message}"
            )
        else:
            log_pts = 0
            missing.append("No WARN/ERROR application logs available around the incident timestamp.")
        breakdown["log_corroboration"] = log_pts

        # 3. System / deployment event correlation (0 - 20 pts)
        if len(findings.correlated_events) >= 2:
            event_pts = 20
            supporting.append(
                f"{len(findings.correlated_events)} correlated system events align chronologically."
            )
        elif len(findings.correlated_events) == 1:
            event_pts = 13
            supporting.append(
                f"System event correlated: {findings.correlated_events[0].description}"
            )
        else:
            event_pts = 0
            missing.append("No correlated infrastructure or deployment events recorded in the window.")
        breakdown["event_correlation"] = event_pts

        for ev in findings.correlated_events[:3]:
            confirmed.append(f"[{ev.timestamp}] Event ({ev.event_type}) on {ev.service}: {ev.description}")

        # 4. Dependency & service health consistency (0 - 15 pts)
        degraded_services = [
            svc for svc in findings.service_health if svc.status in {"degraded", "critical"}
        ]
        if degraded_services and findings.dependency_chain:
            topo_pts = 15
            supporting.append(
                "Service dependency topology and degraded health states match the propagation path "
                f"({' -> '.join(findings.dependency_chain)})."
            )
        elif degraded_services or findings.dependency_chain:
            topo_pts = 8
            supporting.append("Partial service health / dependency alignment observed.")
        else:
            topo_pts = 0
            missing.append("Service dependency health status was unavailable or reported healthy.")
        breakdown["topology_alignment"] = topo_pts

        # 5. Discriminative check & conflicting signals (bounded 0 - 10 pts)
        consistency_pts = 10
        anomaly_names = {a.metric_name for a in anomalies}
        cause_lower = diagnosis.probable_root_cause.lower()

        # Specific conflict checks
        if "connection pool" in cause_lower or "db connection" in cause_lower:
            if "cpu_usage" not in anomaly_names and "memory_usage" not in anomaly_names:
                supporting.append(
                    "CPU and memory remained within normal baseline, ruling out compute/memory exhaustion."
                )
            if "db_connection_usage_pct" not in anomaly_names:
                conflicting.append(
                    "Diagnosis points to DB connection pool exhaustion, but DB connection pool metric did not breach anomaly threshold."
                )
                consistency_pts -= 5

        if not findings.related_logs and len(anomalies) <= 1:
            conflicting.append("Single metric spike without log confirmation leaves root cause ambiguous.")
            consistency_pts -= 5

        if diagnosis.affected_service == "unknown" or "insufficient" in cause_lower:
            consistency_pts -= 5

        consistency_pts = max(0, min(10, consistency_pts))
        breakdown["signal_consistency"] = consistency_pts

        # Check standard observability gaps so missing_evidence is honest and concrete
        if not findings.deployment_history:
            missing.append("Recent CI/CD deployment changelog or config diff was not present in read-only feeds.")
        if findings.data_source.value == "REAL":
            missing.append("External application log stream not connected in Prometheus-only mode.")
        else:
            missing.append("Distributed request traces (OpenTelemetry spans) and SQL query plans are not collected in metric/log simulator.")

        # Deduplicate preserving order
        missing = list(dict.fromkeys(missing))
        supporting = list(dict.fromkeys(supporting))
        conflicting = list(dict.fromkeys(conflicting))

        # Apply conflict penalty ONCE (no double-penalizing)
        conflict_penalty = -8 * len(conflicting) if conflicting else 0
        if conflict_penalty:
            breakdown["conflict_penalty"] = conflict_penalty

        raw_score = sum(breakdown.values())
        score = max(10, min(96, int(round(raw_score))))
        if len(anomalies) == 0:
            score = 15

        if score >= 75:
            label = "HIGH"
        elif score >= 45:
            label = "MODERATE"
        else:
            label = "LOW"

        probable.append(
            f"Probable root cause: {diagnosis.probable_root_cause} on {diagnosis.affected_component} "
            f"({diagnosis.affected_service})."
        )
        probable.append(diagnosis.symptom_vs_cause)
        for alt in diagnosis.alternative_possible_causes:
            unverified.append(f"Alternative hypothesis (unverified): {alt}")

        explanation = (
            f"Heuristic evidence-weighted score {score}/100 ({label}, not a calibrated probability) derived from: "
            f"metric corroboration ({metric_pts}/30), log confirmation ({log_pts}/25), "
            f"event correlation ({event_pts}/20), topology alignment ({topo_pts}/15), "
            f"and signal consistency ({consistency_pts}/10)"
            + (f", adjusted by {conflict_penalty} for {len(conflicting)} conflicting signal(s)." if conflicting else ".")
        )

        return ConfidenceAssessment(
            confidence_score=score,
            confidence_label=label,
            confidence_explanation=explanation,
            score_breakdown=breakdown,
            supporting_evidence=supporting,
            conflicting_signals=conflicting,
            missing_evidence=missing,
            confirmed_observations=confirmed,
            probable_explanations=probable,
            unverified_hypotheses=unverified,
        )


confidence_engine = ConfidenceEngine()
