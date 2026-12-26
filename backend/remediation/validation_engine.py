"""Level 02 Metric-Aware Dynamic Validation Planning Engine.

Supports four explicit metric improvement directions:
- ``lower_is_better``: API latency, HTTP 5xx rate, DB latency, DB pool saturation, disk usage %
- ``higher_is_better``: Available disk space, successful request rate, cache hit ratio, uptime
- ``target_range``: Balanced operating band (e.g., CPU utilization safe operating range)
- ``boolean_success``: Service health checks, readiness probes, smoke test pass/fail

Safety & correctness guarantees:
- Never invents a baseline when none exists.
- Clearly labels estimated thresholds (``proposed_estimate_requires_human_review``).
- Safely handles ``None``, zero, negative, ``NaN``, and infinite values.
- Explains the exact calculation behind every derived threshold.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from backend.schemas import IncidentReport, RemediationRecommendation, ValidationPlan

MetricDirection = Literal["lower_is_better", "higher_is_better", "target_range", "boolean_success"]


def _is_valid_number(value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        f = float(value)
        return not (math.isnan(f) or math.isinf(f))
    except (TypeError, ValueError):
        return False


def classify_metric_direction(metric_name: str) -> MetricDirection:
    """Determine the evaluation direction for a metric name deterministically."""
    name = (metric_name or "").strip().lower()

    if any(k in name for k in ("health", "ready", "readiness", "alive", "probe", "up", "smoke", "boolean", "status_ok")):
        return "boolean_success"

    if any(
        k in name
        for k in (
            "available",
            "free_disk",
            "disk_free",
            "free_memory",
            "success_rate",
            "successful",
            "hit_rate",
            "cache_hit",
            "uptime",
            "availability",
            "throughput_ok",
        )
    ):
        return "higher_is_better"

    if any(k in name for k in ("cpu_usage", "cpu_utilization", "cpu_pct")):
        return "target_range"

    return "lower_is_better"


def compute_metric_threshold(
    metric_name: str,
    observed: Any,
    baseline: Any,
    unit: str = "",
    slo_target: float | None = None,
) -> dict[str, Any]:
    """Compute a safe, direction-aware validation threshold specification with explanation."""
    direction = classify_metric_direction(metric_name)

    if direction == "boolean_success":
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": "== True (PASS / HTTP 200)",
            "failure_threshold": "== False (FAIL / non-200)",
            "data_source": "boolean_health_check_contract",
            "is_estimated": False,
            "calculation": "Boolean health/readiness probes must report True/PASS consistently.",
        }

    base_ok = _is_valid_number(baseline)
    obs_ok = _is_valid_number(observed)

    if not base_ok:
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": "Within team-configured SLO (estimated; verify)",
            "failure_threshold": "Worse than pre-change snapshot (estimated; verify)",
            "data_source": "proposed_estimate_requires_human_review",
            "is_estimated": True,
            "calculation": (
                f"No valid numeric baseline available for {metric_name}; "
                "cannot derive threshold quantitatively without inventing a baseline."
            ),
        }

    base_val = float(baseline)
    obs_val = float(observed) if obs_ok else base_val
    is_pct = unit.strip() == "%"

    # Handle negative baseline safely (clamp non-negative telemetry expectations at 0)
    if base_val < 0:
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": "Manual baseline verification required",
            "failure_threshold": "Worse than pre-change snapshot",
            "data_source": "proposed_estimate_requires_human_review",
            "is_estimated": True,
            "calculation": (
                f"Baseline value ({base_val}{unit}) is negative and invalid for standard positive telemetry; "
                "manual review required."
            ),
        }

    if direction == "higher_is_better":
        if base_val == 0.0:
            floor = 0.01 if not is_pct else 1.0
            calc = "Zero baseline detected; requires strictly positive improvement (>= minimal floor)."
            is_est = True
            source = "proposed_estimate_requires_human_review"
        else:
            # Must recover to at least 90% of baseline (or SLO if explicitly provided)
            floor = round(slo_target if _is_valid_number(slo_target) else max(0.0, base_val * 0.90), 2)
            calc = (
                f"Higher is better: target >= SLO ({floor}{unit})."
                if _is_valid_number(slo_target)
                else f"Higher is better: 90% of baseline ({base_val}{unit} * 0.90 = {floor}{unit})."
            )
            is_est = False
            source = "service_slo" if _is_valid_number(slo_target) else "derived_from_incident_baseline"
        fail_ceil = round(min(obs_val * 1.05, floor * 0.85), 2) if obs_val > 0 else 0.0
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": f">= {floor}{unit}",
            "failure_threshold": f"<= {fail_ceil}{unit}",
            "success_bound": floor,
            "failure_bound": fail_ceil,
            "data_source": source,
            "is_estimated": is_est,
            "calculation": calc,
        }

    if direction == "target_range":
        # Safe operating band around baseline (e.g., CPU within 5%–75% capped safely)
        low_bound = round(max(0.0, base_val * 0.25 if base_val > 0 else 5.0), 2)
        high_default = max(base_val * 1.25, base_val + (10.0 if is_pct else 5.0))
        high_bound = round(min(100.0 if is_pct else high_default, slo_target if _is_valid_number(slo_target) else high_default), 2)
        fail_high = round(min(100.0 if is_pct else high_bound * 1.25, max(high_bound + (5.0 if is_pct else 5.0), obs_val * 0.95)), 2)
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": f"{low_bound}{unit} .. {high_bound}{unit}",
            "failure_threshold": f"> {fail_high}{unit} or < 0{unit}",
            "low_bound": low_bound,
            "high_bound": high_bound,
            "failure_bound": fail_high,
            "data_source": "service_slo" if _is_valid_number(slo_target) else "derived_from_incident_baseline",
            "is_estimated": base_val == 0.0,
            "calculation": (
                f"Target range: safe operating band around baseline {base_val}{unit} "
                f"({low_bound}{unit} to {high_bound}{unit})."
            ),
        }

    # lower_is_better
    if base_val == 0.0:
        target_max = round(0.5 if is_pct else 5.0, 2)
        fail_min = round(max(obs_val * 0.9, target_max * 2.0), 2)
        source = "proposed_estimate_requires_human_review"
        is_est = True
        calc = f"Zero baseline detected; using conservative cap <= {target_max}{unit} (estimated)."
    elif _is_valid_number(slo_target):
        target_max = round(float(slo_target), 2)
        fail_min = round(max(obs_val * 0.9, target_max * 1.5), 2)
        source = "service_slo"
        is_est = False
        calc = f"Lower is better: explicit service SLO <= {target_max}{unit}."
    else:
        target_max = round(max(base_val * 1.25, base_val + (0.5 if is_pct else 5.0)), 2)
        fail_min = round(max(obs_val * 0.9, target_max * 1.5), 2)
        source = "derived_from_incident_baseline"
        is_est = False
        calc = f"Lower is better: baseline {base_val}{unit} * 1.25 headroom = <= {target_max}{unit}."

    return {
        "metric": metric_name,
        "direction": direction,
        "success_threshold": f"<= {target_max}{unit}",
        "failure_threshold": f">= {fail_min}{unit}",
        "success_bound": target_max,
        "failure_bound": fail_min,
        "data_source": source,
        "is_estimated": is_est,
        "calculation": calc,
    }


def evaluate_validation_result(actual: Any, spec: dict[str, Any]) -> Literal["PASS", "FAIL", "INDETERMINATE"]:
    """Evaluate a measured post-change value against a threshold specification."""
    direction = spec.get("direction", "lower_is_better")

    if direction == "boolean_success":
        if isinstance(actual, bool):
            return "PASS" if actual else "FAIL"
        return "INDETERMINATE"

    if not _is_valid_number(actual) or spec.get("is_estimated"):
        return "INDETERMINATE"

    val = float(actual)
    if direction == "lower_is_better":
        s_bound = spec.get("success_bound")
        f_bound = spec.get("failure_bound")
        if s_bound is not None and val <= float(s_bound):
            return "PASS"
        if f_bound is not None and val >= float(f_bound):
            return "FAIL"
        return "INDETERMINATE"

    if direction == "higher_is_better":
        s_bound = spec.get("success_bound")
        f_bound = spec.get("failure_bound")
        if s_bound is not None and val >= float(s_bound):
            return "PASS"
        if f_bound is not None and val <= float(f_bound):
            return "FAIL"
        return "INDETERMINATE"

    if direction == "target_range":
        lo = spec.get("low_bound")
        hi = spec.get("high_bound")
        f_hi = spec.get("failure_bound")
        if lo is not None and hi is not None and float(lo) <= val <= float(hi):
            return "PASS"
        if f_hi is not None and (val > float(f_hi) or val < 0):
            return "FAIL"
        return "INDETERMINATE"

    return "INDETERMINATE"


class ValidationEngine:
    """Derives metric-aware validation criteria dynamically from incident baselines and SLOs."""

    def build(
        self,
        report: IncidentReport,
        recommendations: list[RemediationRecommendation],
        service_slos: dict[str, float] | None = None,
    ) -> ValidationPlan:
        slos = service_slos or {}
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
            for anom in report.anomalies[:6]:
                spec = compute_metric_threshold(
                    metric_name=anom.metric_name,
                    observed=anom.observed_value,
                    baseline=anom.expected_baseline,
                    unit=anom.unit,
                    slo_target=slos.get(anom.metric_name),
                )
                if spec["is_estimated"]:
                    has_estimated = True
                expected_measurements[anom.metric_name] = (
                    f"{spec['success_threshold']} [{spec['direction']}] "
                    f"(baseline {anom.expected_baseline}{anom.unit})"
                )
                success_criteria.append(
                    f"{anom.metric_name} ({spec['direction']}): {spec['success_threshold']} — {spec['calculation']}"
                )
                failure_criteria.append(
                    f"{anom.metric_name} ({spec['direction']}): {spec['failure_threshold']} "
                    f"(observed peak: {anom.observed_value}{anom.unit})."
                )
                threshold_sources.append(
                    {
                        "metric": anom.metric_name,
                        "direction": spec["direction"],
                        "success_threshold": spec["success_threshold"],
                        "failure_threshold": spec["failure_threshold"],
                        "data_source": spec["data_source"],
                        "calculation": spec["calculation"],
                    }
                )
            metrics_to_monitor = [a.metric_name for a in report.anomalies]
        else:
            has_estimated = True
            metrics_to_monitor = ["api_response_time_ms", "http_error_rate_pct", "service_health"]
            expected_measurements["api_response_time_ms"] = "Within service SLO [lower_is_better] (proposed estimate; verify)"
            expected_measurements["http_error_rate_pct"] = "Within service SLO [lower_is_better] (proposed estimate; verify)"
            expected_measurements["service_health"] = "== True [boolean_success]"
            success_criteria.append(
                "Primary latency and error rates stabilize within team-configured SLO "
                "(proposed estimate — requires human review)."
            )
            failure_criteria.append(
                "Error rate or latency worsens relative to pre-change snapshot "
                "(proposed estimate — requires human review)."
            )
            threshold_sources.append(
                {
                    "metric": "service_slo",
                    "direction": "lower_is_better",
                    "success_threshold": "team_configured_slo",
                    "failure_threshold": "worse_than_pre_change",
                    "data_source": "proposed_estimate_requires_human_review",
                    "calculation": "No quantitative anomaly baseline available; manual SLO confirmation required.",
                }
            )

        # Always include boolean health check verification
        health_spec = compute_metric_threshold("service_health", True, True)
        success_criteria.append(f"service_health ({health_spec['direction']}): {health_spec['success_threshold']}.")
        failure_criteria.append(f"service_health ({health_spec['direction']}): {health_spec['failure_threshold']}.")

        primary_title = recommendations[0].title if recommendations else "approved remediation"
        return ValidationPlan(
            pre_remediation_baseline=baseline,
            expected_measurements=expected_measurements,
            expected_results=[
                f"Anomalous signals ({report.observed_metric}) recover toward baseline ({report.expected_baseline}).",
                f"Zero new ERROR/CRITICAL log bursts on {report.affected_service}.",
                "Service health readiness probes return PASS/HTTP 200.",
            ],
            validation_steps=[
                f"Capture pre-change baseline snapshot for {', '.join(metrics_to_monitor)}.",
                f"Confirm human approval decision and change ticket for: {primary_title}.",
                "Apply approved change to a single canary instance first (manual execution outside RootCause AI).",
                "Observe canary telemetry for 5 minutes across all listed metric directions before full rollout.",
                "Re-run RootCause AI read-only monitoring check to verify anomaly clearance.",
            ],
            metrics_to_monitor=metrics_to_monitor,
            success_criteria=success_criteria,
            failure_criteria=failure_criteria,
            threshold_sources=threshold_sources,
            has_estimated_thresholds=has_estimated,
            post_remediation_verification=[
                f"Confirm synthetic/smoke request to {report.affected_service} completes with HTTP 200.",
                f"Verify {report.affected_service} logs show zero new error spikes.",
                "Record operator verification notes before marking the incident resolved.",
            ],
            observation_period="20 minutes continuous post-change observation",
        )


validation_engine = ValidationEngine()
