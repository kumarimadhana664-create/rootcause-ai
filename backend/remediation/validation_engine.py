"""Level 02 Validation Planning Engine."""

from __future__ import annotations

from backend.schemas import IncidentReport, RemediationRecommendation, ValidationPlan


class ValidationEngine:
    """Generates pre-change baselines, validation checklists, and success/failure criteria."""

    def build(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
    ) -> ValidationPlan:
        baseline = {
            "incident_id": report.incident_id,
            "data_source": report.data_source.value,
            "observed_metrics": report.observed_metric,
            "expected_baseline": report.expected_baseline,
            "severity": report.severity.value,
        }
        metrics_to_monitor = [a.metric_name for a in report.anomalies] or ["api_response_time_ms", "http_error_rate_pct"]
        if "api_response_time_ms" not in metrics_to_monitor:
            metrics_to_monitor.append("api_response_time_ms")
        if "http_error_rate_pct" not in metrics_to_monitor:
            metrics_to_monitor.append("http_error_rate_pct")

        primary_title = recommendations[0].title if recommendations else "approved remediation"
        return ValidationPlan(
            pre_remediation_baseline=baseline,
            expected_results=[
                f"Anomalous signals ({report.observed_metric}) return within baseline ({report.expected_baseline}).",
                f"No new ERROR/CRITICAL log bursts on {report.affected_service}.",
                "Zero cascading saturation on upstream/downstream dependencies.",
            ],
            validation_steps=[
                f"1. Record pre-change snapshot of {', '.join(metrics_to_monitor)} and active incident logs.",
                f"2. Confirm human approval decision and change ticket for: {primary_title}.",
                "3. Apply change to a single canary instance / subset first (manual operator execution outside RootCause AI).",
                "4. Observe canary telemetry for 5 minutes before proceeding to remaining instances.",
                "5. Re-run RootCause AI read-only monitoring check to verify anomaly clearance.",
            ],
            metrics_to_monitor=metrics_to_monitor,
            success_criteria=[
                "API p95 response time stabilizes below 380 ms for at least 15 minutes.",
                "HTTP 5xx error rate remains below 1.0% across all checkout endpoints.",
                "Primary anomaly metric returns within 20% of historical baseline.",
            ],
            failure_criteria=[
                "HTTP 5xx error rate exceeds 3.0% or increases above pre-change baseline.",
                "New resource saturation (CPU > 85%, memory > 85%, or DB pool > 90%) appears.",
                "Database or downstream dependency health degrades to CRITICAL.",
            ],
            post_remediation_verification=[
                "Confirm synthetic/smoke checkout request completes with HTTP 200.",
                "Verify application logs show zero new DatabaseTimeoutException or unhandled 500 traces.",
                "Mark incident lifecycle as 'resolved' in RootCause AI with operator notes.",
            ],
            observation_period="20 minutes continuous post-change observation",
        )


validation_engine = ValidationEngine()
