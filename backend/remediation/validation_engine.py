"""Level 02 Metric-Aware Dynamic Validation Planning Engine.

Supports five explicit metric improvement directions:
- ``lower_is_better``: API latency, HTTP 5xx rate, DB latency, DB pool saturation, disk/memory usage %
- ``higher_is_better``: Available disk space, successful request rate, cache hit ratio, uptime
- ``target_range``: Balanced operating band (e.g., CPU utilization safe operating range)
- ``boolean_success``: Service health checks, readiness probes, smoke test pass/fail
- ``unknown``: Unrecognized metrics — NEVER defaults to ``lower_is_better``; requires manual validation

Strict validation guarantees:
- Never invents a baseline or threshold for unknown/invalid metrics.
- Rejects negative SLOs, percentage SLOs outside [0, 100], and target ranges with low >= high.
- Unknown or estimated thresholds always evaluate to ``INDETERMINATE`` (never automatic ``PASS``).
- Safely handles ``None``, zero, negative, ``NaN``, and infinite values.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from backend.schemas import IncidentReport, RemediationRecommendation, ValidationPlan

MetricDirection = Literal[
    "lower_is_better",
    "higher_is_better",
    "target_range",
    "boolean_success",
    "unknown",
]


def _is_valid_number(value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        f = float(value)
        return not (math.isnan(f) or math.isinf(f))
    except (TypeError, ValueError):
        return False


def classify_metric_direction(metric_name: str) -> MetricDirection:
    """Determine the evaluation direction deterministically; NEVER defaults unknown metrics."""
    name = (metric_name or "").strip().lower()
    if not name:
        return "unknown"

    if any(k in name for k in ("health", "ready", "readiness", "alive", "probe", "smoke", "boolean", "status_ok")) or name == "up":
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
        )
    ):
        return "higher_is_better"

    if any(k in name for k in ("cpu_usage", "cpu_utilization", "cpu_pct")):
        return "target_range"

    if any(
        k in name
        for k in (
            "latency",
            "response_time",
            "duration",
            "error_rate",
            "http_error",
            "5xx",
            "4xx",
            "timeout",
            "connection_usage",
            "pool_usage",
            "disk_usage",
            "memory_usage",
            "queue_depth",
            "lag",
            "saturation",
            "throttle",
            "packet_loss",
        )
    ):
        return "lower_is_better"

    return "unknown"


def _validate_slo_value(slo_target: Any, unit: str, direction: MetricDirection) -> tuple[bool, str]:
    """Strictly validate an explicit SLO value against metric direction and unit."""
    if slo_target is None:
        return True, ""
    if not _is_valid_number(slo_target):
        return False, f"Invalid SLO value '{slo_target}': must be a finite numeric value."
    val = float(slo_target)
    if val < 0:
        return False, f"Invalid negative SLO value ({val}{unit}) for direction '{direction}'."
    if unit.strip() == "%" and (val < 0.0 or val > 100.0):
        return False, f"Invalid percentage SLO value ({val}%): must be within 0%..100%."
    return True, ""


def _validate_target_range(
    low_bound: Any, high_bound: Any, unit: str
) -> tuple[bool, str]:
    """Strictly validate target-range boundaries."""
    if not _is_valid_number(low_bound) or not _is_valid_number(high_bound):
        return False, "Target range bounds must be finite numeric values."
    lo, hi = float(low_bound), float(high_bound)
    if lo >= hi:
        return False, f"Invalid target range [{lo}{unit}, {hi}{unit}]: lower bound must be strictly less than upper bound."
    if lo < 0:
        return False, f"Invalid target range lower bound ({lo}{unit}): negative values are not allowed."
    if unit.strip() == "%" and (hi > 100.0 or lo > 100.0):
        return False, f"Invalid percentage target range [{lo}%, {hi}%]: values must be within 0%..100%."
    return True, ""


def compute_metric_threshold(
    metric_name: str,
    observed: Any,
    baseline: Any,
    unit: str = "",
    slo_target: float | None = None,
    target_range: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Compute a safe, direction-aware validation threshold specification with strict validation."""
    direction = classify_metric_direction(metric_name)

    # Strict rule: unknown metric direction NEVER defaults to lower_is_better or invented thresholds
    if direction == "unknown":
        return {
            "metric": metric_name,
            "direction": "unknown",
            "success_threshold": "Manual validation required (unknown metric direction)",
            "failure_threshold": "Manual validation required (unknown metric direction)",
            "data_source": "unknown_metric_requires_manual_validation",
            "is_estimated": True,
            "validation_error": "",
            "calculation": (
                f"Metric '{metric_name}' has an unrecognized improvement direction; "
                "refusing to invent thresholds or assume lower_is_better."
            ),
        }

    if direction == "boolean_success":
        return {
            "metric": metric_name,
            "direction": "boolean_success",
            "success_threshold": "== True (PASS / HTTP 200)",
            "failure_threshold": "== False (FAIL / non-200)",
            "data_source": "boolean_health_check_contract",
            "is_estimated": False,
            "validation_error": "",
            "calculation": "Boolean health/readiness probes must report True/PASS consistently.",
        }

    # Validate explicit SLO if provided
    slo_ok, slo_err = _validate_slo_value(slo_target, unit, direction)
    if not slo_ok:
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": "Invalid SLO rejected — manual validation required",
            "failure_threshold": "Invalid SLO rejected — manual validation required",
            "data_source": "invalid_slo_rejected",
            "is_estimated": True,
            "validation_error": slo_err,
            "calculation": slo_err,
        }

    # Validate explicit target_range if provided
    if target_range is not None:
        tr_ok, tr_err = _validate_target_range(target_range[0], target_range[1], unit)
        if not tr_ok:
            return {
                "metric": metric_name,
                "direction": direction,
                "success_threshold": "Invalid target range rejected — manual validation required",
                "failure_threshold": "Invalid target range rejected — manual validation required",
                "data_source": "invalid_target_range_rejected",
                "is_estimated": True,
                "validation_error": tr_err,
                "calculation": tr_err,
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
            "validation_error": "",
            "calculation": (
                f"No valid numeric baseline available for {metric_name}; "
                "cannot derive threshold quantitatively without inventing a baseline."
            ),
        }

    base_val = float(baseline)
    obs_val = float(observed) if obs_ok else base_val
    is_pct = unit.strip() == "%"

    if base_val < 0:
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": "Manual baseline verification required",
            "failure_threshold": "Worse than pre-change snapshot",
            "data_source": "proposed_estimate_requires_human_review",
            "is_estimated": True,
            "validation_error": "",
            "calculation": (
                f"Baseline value ({base_val}{unit}) is negative and invalid for standard positive telemetry; "
                "manual review required."
            ),
        }

    if is_pct and base_val > 100.0:
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": "Manual baseline verification required",
            "failure_threshold": "Worse than pre-change snapshot",
            "data_source": "proposed_estimate_requires_human_review",
            "is_estimated": True,
            "validation_error": f"Baseline percentage ({base_val}%) exceeds 100%.",
            "calculation": f"Baseline percentage ({base_val}%) exceeds valid 0%..100% range; manual review required.",
        }

    if direction == "higher_is_better":
        if base_val == 0.0 and slo_target is None:
            floor = 0.01 if not is_pct else 1.0
            calc = "Zero baseline detected; requires strictly positive improvement (>= minimal floor, estimated)."
            is_est = True
            source = "proposed_estimate_requires_human_review"
        else:
            floor = round(float(slo_target) if slo_target is not None else max(0.0, base_val * 0.90), 2)
            calc = (
                f"Higher is better: explicit service SLO >= {floor}{unit}."
                if slo_target is not None
                else f"Higher is better: 90% of baseline ({base_val}{unit} * 0.90 = {floor}{unit})."
            )
            is_est = False
            source = "service_slo" if slo_target is not None else "derived_from_incident_baseline"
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
            "validation_error": "",
            "calculation": calc,
        }

    if direction == "target_range":
        if target_range is not None:
            low_bound, high_bound = round(float(target_range[0]), 2), round(float(target_range[1]), 2)
            source = "service_slo"
            is_est = False
            calc = f"Target range: explicit validated band {low_bound}{unit} .. {high_bound}{unit}."
        else:
            low_bound = round(max(0.0, base_val * 0.25 if base_val > 0 else 5.0), 2)
            high_default = max(base_val * 1.25, base_val + (10.0 if is_pct else 5.0))
            high_bound = round(
                min(100.0 if is_pct else high_default, float(slo_target) if slo_target is not None else high_default),
                2,
            )
            if low_bound >= high_bound:
                return {
                    "metric": metric_name,
                    "direction": direction,
                    "success_threshold": "Invalid derived target range — manual validation required",
                    "failure_threshold": "Invalid derived target range — manual validation required",
                    "data_source": "invalid_target_range_rejected",
                    "is_estimated": True,
                    "validation_error": f"Derived range [{low_bound}{unit}, {high_bound}{unit}] invalid (low >= high).",
                    "calculation": f"Derived range [{low_bound}{unit}, {high_bound}{unit}] is invalid; manual review required.",
                }
            source = "service_slo" if slo_target is not None else "derived_from_incident_baseline"
            is_est = base_val == 0.0 and slo_target is None
            calc = (
                f"Target range: safe operating band around baseline {base_val}{unit} "
                f"({low_bound}{unit} to {high_bound}{unit})."
            )
        fail_high = round(min(100.0 if is_pct else high_bound * 1.25, max(high_bound + (5.0 if is_pct else 5.0), obs_val * 0.95)), 2)
        return {
            "metric": metric_name,
            "direction": direction,
            "success_threshold": f"{low_bound}{unit} .. {high_bound}{unit}",
            "failure_threshold": f"> {fail_high}{unit} or < 0{unit}",
            "low_bound": low_bound,
            "high_bound": high_bound,
            "failure_bound": fail_high,
            "data_source": source,
            "is_estimated": is_est,
            "validation_error": "",
            "calculation": calc,
        }

    # lower_is_better
    if base_val == 0.0 and slo_target is None:
        target_max = round(0.5 if is_pct else 5.0, 2)
        fail_min = round(max(obs_val * 0.9, target_max * 2.0), 2)
        source = "proposed_estimate_requires_human_review"
        is_est = True
        calc = f"Zero baseline detected; using conservative cap <= {target_max}{unit} (estimated)."
    elif slo_target is not None:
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
        "validation_error": "",
        "calculation": calc,
    }


def evaluate_validation_result(actual: Any, spec: dict[str, Any]) -> Literal["PASS", "FAIL", "INDETERMINATE"]:
    """Evaluate a measured post-change value against a threshold specification.

    Unknown, estimated, or rejected specs ALWAYS return ``INDETERMINATE`` (never automatic PASS).
    """
    direction = spec.get("direction", "unknown")

    if direction == "unknown" or spec.get("is_estimated") or spec.get("validation_error"):
        return "INDETERMINATE"

    if direction == "boolean_success":
        if isinstance(actual, bool):
            return "PASS" if actual else "FAIL"
        return "INDETERMINATE"

    if not _is_valid_number(actual):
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
        if lo is None or hi is None or float(lo) >= float(hi):
            return "INDETERMINATE"
        if float(lo) <= val <= float(hi):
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
        target_ranges: dict[str, tuple[float, float]] | None = None,
    ) -> ValidationPlan:
        slos = service_slos or {}
        ranges = target_ranges or {}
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
                    target_range=ranges.get(anom.metric_name),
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
                src_entry = {
                    "metric": anom.metric_name,
                    "direction": spec["direction"],
                    "success_threshold": spec["success_threshold"],
                    "failure_threshold": spec["failure_threshold"],
                    "data_source": spec["data_source"],
                    "calculation": spec["calculation"],
                }
                if spec.get("validation_error"):
                    src_entry["validation_error"] = spec["validation_error"]
                threshold_sources.append(src_entry)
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
