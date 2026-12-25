"""Level 02 Dynamic Validation Planning Engine."""

from __future__ import annotations

from backend.schemas import IncidentReport, RemediationRecommendation, ValidationPlan


class ValidationEngine:
    """Derives validation criteria dynamically from incident baselines and observed metrics."""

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

        expected_measurements: dict[str, str] = {}
        success_criteria: list[str] = []
        failure_criteria: list[str] = []
        threshold_sources: list[dict[str, str]] = []
        has_estimated = False

        if report.anomalies:
            for anom in report.anomalies[:5]:
                base = anom.expected_baseline
                obs = anom.observed_value
                unit = anom.unit
                # Derive recovery band from actual pre-incident baseline (within +25% of baseline)
                target_max = round(max(base * 1.25, base + (0.5 if unit == "%" else 5.0)), 2)
                fail_min = round(max(obs * 0.9, target_max * 1.5), 2)
                expected_measurements[anom.metric_name] = f"<= {target_max}{unit} (baseline {base}{unit})"
                success_criteria.append(
                    f"{anom.metric_name} recovers to <= {target_max}{unit} "
                    f"(derived from pre-incident baseline {base}{unit})."
                )
                failure_criteria.append(
                    f"{anom.metric_name} remains >= {fail_min}{unit} or exceeds incident peak ({obs}{unit})."
                )
                threshold_sources.append(
                    {
                        "metric": anom.metric_name,
                        "success_threshold": f"<= {target_max}{unit}",
                        "failure_threshold": f">= {fail_min}{unit}",
                        "data_source": "derived_from_incident_baseline",
                    }
                )
            metrics_to_monitor = [a.metric_name for a in report.anomalies]
        else:
            # No quantitative anomaly baselines available -> label thresholds explicitly as estimates
            has_estimated = True
            metrics_to_monitor = ["api_response_time_ms", "http_error_rate_pct"]
            expected_measurements["api_response_time_ms"] = "Within service SLO (proposed estimate; verify)"
            success_criteria.append(
                "Primary service latency and error rates stabilize within team-configured SLO "
                "(proposed estimate — requires human review)."
            )
            failure_criteria.append(
                "Error rate or latency worsens relative to pre-change snapshot (proposed estimate — requires human review)."
            )
            threshold_sources.append(
                {
                    "metric": "service_slo",
                    "success_threshold": "team_configured_slo",
                    "failure_threshold": "worse_than_pre_change",
                    "data_source": "proposed_estimate_requires_human_review",
                }
            )

        primary_title = recommendations[0].title if recommendations else "approved remediation"
        return ValidationPlan(
            pre_remediation_baseline=baseline,
            expected_measurements=expected_measurements,
            expected_results=[
                f"Anomalous signals ({report.observed_metric}) recover toward baseline ({report.expected_baseline}).",
                f"Zero new ERROR/CRITICAL log bursts on {report.affected_service}.",
                "Zero cascading saturation on upstream/downstream dependencies.",
            ],
            validation_steps=[
                f"1. Capture pre-change baseline snapshot for {', '.join(metrics_to_monitor)}.",
                f"2. Confirm human approval decision and change ticket for: {primary_title}.",
                "3. Apply change to a single canary instance first (manual execution outside RootCause AI).",
                "4. Observe canary telemetry for 5 minutes before rolling out to remaining instances.",
                "5. Re-run RootCause AI read-only monitoring check to verify anomaly clearance.",
            ],
            metrics_to_monitor=metrics_to_monitor,
            success_criteria=success_criteria,
            failure_criteria=failure_criteria,
            threshold_sources=threshold_sources,
            has_estimated_thresholds=has_estimated,
            post_remediation_verification=[
                "Confirm synthetic/smoke checkout request completes with HTTP 200.",
                f"Verify {report.affected_service} logs show zero new error spikes.",
                "Record operator verification notes and update incident lifecycle to 'resolved'.",
            ],
            observation_period="20 minutes continuous post-change observation",
        )


validation_engine = ValidationEngine()
