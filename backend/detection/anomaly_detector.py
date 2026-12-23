"""Statistical and Isolation Forest anomaly detection engine for ROOTCAUSE AI."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from sklearn.ensemble import IsolationForest

from backend.schemas import AnomalyRecord, MetricSample, Severity, utc_now_iso


@dataclass(frozen=True)
class MetricSpec:
    field: str
    label: str
    unit: str
    default_baseline: float
    warn_threshold: float
    high_threshold: float
    critical_threshold: float
    min_std: float


METRIC_SPECS: list[MetricSpec] = [
    MetricSpec("cpu_usage", "CPU Usage", "%", 28.0, 68.0, 82.0, 92.0, 4.0),
    MetricSpec("memory_usage", "Memory Usage", "%", 46.0, 72.0, 84.0, 92.0, 3.5),
    MetricSpec("disk_usage", "Disk Usage", "%", 52.0, 80.0, 88.0, 94.0, 2.5),
    MetricSpec("network_traffic_mbps", "Network Traffic", "Mbps", 115.0, 250.0, 360.0, 480.0, 15.0),
    MetricSpec("network_latency_ms", "Network Latency", "ms", 4.5, 25.0, 55.0, 110.0, 2.5),
    MetricSpec("api_response_time_ms", "API Response Time", "ms", 125.0, 380.0, 750.0, 1400.0, 25.0),
    MetricSpec("http_error_rate_pct", "HTTP Error Rate", "%", 0.3, 2.5, 6.0, 15.0, 0.4),
    MetricSpec("db_latency_ms", "Database Latency", "ms", 14.0, 80.0, 180.0, 380.0, 6.0),
    MetricSpec("db_connection_usage_pct", "DB Connection Pool Usage", "%", 32.0, 75.0, 85.0, 93.0, 5.0),
]

SENSITIVITY_MULTIPLIER: dict[str, float] = {
    "low": 1.2,
    "medium": 1.0,
    "high": 0.82,
}

SENSITIVITY_ZSCORE: dict[str, float] = {
    "low": 4.2,
    "medium": 3.4,
    "high": 2.7,
}


class AnomalyDetector:
    """Combines baseline statistics, domain thresholds, and Isolation Forest."""

    def __init__(self) -> None:
        self._feature_fields = [spec.field for spec in METRIC_SPECS]
        self._cached_if_key: tuple[int, str, tuple[float, ...], tuple[float, ...]] | None = None
        self._cached_if_model: IsolationForest | None = None

    def invalidate_cache(self) -> None:
        """Explicitly invalidate the cached IsolationForest model."""
        self._cached_if_key = None
        self._cached_if_model = None

    @staticmethod
    def _safe_float(value: object) -> float | None:
        try:
            f = float(value)  # type: ignore[arg-type]
            if math.isnan(f) or math.isinf(f):
                return None
            return f
        except (TypeError, ValueError):
            return None

    def _select_baseline(self, history: list[MetricSample]) -> list[MetricSample]:
        """Select baseline window avoiding pollution from recent outage samples."""
        if len(history) <= 1:
            return []
        prior = history[:-1]
        normal_like = [s for s in prior if s.scenario == "normal"]
        if len(normal_like) >= 8:
            return normal_like
        if len(prior) >= 16:
            return prior[: max(12, len(prior) // 2)]
        return prior

    def _compute_isolation_score(
        self,
        current: MetricSample,
        history: list[MetricSample],
    ) -> tuple[bool, float]:
        """Run cached scikit-learn IsolationForest on multivariate metric history."""
        train_samples = self._select_baseline(history)
        if len(train_samples) < 12:
            return False, 0.0

        rows = [
            [self._safe_float(getattr(s, f, 0.0)) or 0.0 for f in self._feature_fields]
            for s in train_samples
        ]
        current_row = [self._safe_float(getattr(current, f, 0.0)) or 0.0 for f in self._feature_fields]
        X_train = np.array(rows, dtype=float)
        X_curr = np.array([current_row], dtype=float)
        cache_key = (
            len(train_samples),
            current.data_source.value,
            tuple(round(float(m), 1) for m in X_train.mean(axis=0)),
            tuple(round(float(s), 1) for s in X_train.std(axis=0)),
        )

        try:
            if self._cached_if_model is None or self._cached_if_key != cache_key:
                model = IsolationForest(
                    n_estimators=80,
                    contamination=0.05,
                    random_state=42,
                )
                model.fit(X_train)
                self._cached_if_model = model
                self._cached_if_key = cache_key
            pred = int(self._cached_if_model.predict(X_curr)[0])
            raw_score = float(self._cached_if_model.decision_function(X_curr)[0])
            normalized = round(max(0.0, min(1.0, 0.5 - raw_score)), 4)
            return pred == -1, normalized
        except Exception:
            return False, 0.0

    def detect(
        self,
        current: MetricSample,
        history: list[MetricSample],
        sensitivity: Literal["low", "medium", "high"] = "medium",
    ) -> list[AnomalyRecord]:
        """Evaluate current metrics against historical baselines and return detected anomalies."""
        mult = SENSITIVITY_MULTIPLIER.get(sensitivity, 1.0)
        z_limit = SENSITIVITY_ZSCORE.get(sensitivity, 3.4)

        is_if_outlier, if_score = self._compute_isolation_score(current, history)

        # Build baseline slice avoiding outage pollution
        baseline_samples = self._select_baseline(history)

        anomalies: list[AnomalyRecord] = []
        now_iso = utc_now_iso()

        for spec in METRIC_SPECS:
            observed = self._safe_float(getattr(current, spec.field, None))
            if observed is None:
                continue

            hist_vals = [
                v
                for s in baseline_samples
                if (v := self._safe_float(getattr(s, spec.field, None))) is not None
            ]
            if len(hist_vals) >= 5:
                baseline_mean = float(np.mean(hist_vals))
                baseline_std = max(spec.min_std, float(np.std(hist_vals)))
            else:
                baseline_mean = spec.default_baseline
                baseline_std = spec.min_std

            z_score = (observed - baseline_mean) / baseline_std
            abs_z = abs(z_score)

            warn_t = spec.warn_threshold * mult
            high_t = spec.high_threshold * mult
            crit_t = spec.critical_threshold * mult

            # Require either clear operational threshold breach OR strong statistical+IF signal
            breaches_threshold = observed >= warn_t
            strong_stat_outlier = abs_z >= z_limit and observed > baseline_mean * 1.35 and is_if_outlier
            strong_drop_outlier = (
                spec.field == "network_traffic_mbps"
                and baseline_mean > 10.0
                and observed < baseline_mean * 0.35
                and abs_z >= z_limit
                and is_if_outlier
            )

            if not breaches_threshold and not strong_stat_outlier and not strong_drop_outlier:
                continue

            if observed >= crit_t or abs_z >= 10.0:
                severity = Severity.CRITICAL
            elif observed >= high_t or abs_z >= 7.0:
                severity = Severity.HIGH
            elif observed >= warn_t or abs_z >= 4.5 or strong_drop_outlier:
                severity = Severity.MEDIUM
            elif abs_z >= 3.0:
                severity = Severity.LOW
            else:
                severity = Severity.INFO

            pct_delta = ((observed - baseline_mean) / max(baseline_mean, 0.1)) * 100.0
            direction = "above" if observed >= baseline_mean else "below"
            method = "statistical+isolation_forest" if is_if_outlier else "statistical_threshold"

            explanation = (
                f"{spec.label} observed at {observed:.2f}{spec.unit} vs expected baseline "
                f"{baseline_mean:.2f}{spec.unit} ({abs(pct_delta):.1f}% {direction} baseline, "
                f"z-score={z_score:.2f}, IsolationForest outlier={is_if_outlier})."
            )

            anomalies.append(
                AnomalyRecord(
                    metric_name=spec.field,
                    observed_value=round(observed, 2),
                    expected_baseline=round(baseline_mean, 2),
                    unit=spec.unit,
                    deviation_score=round(abs_z, 2),
                    isolation_score=if_score if abs_z >= 2.0 else 0.0,
                    detection_method=method,
                    detection_timestamp=now_iso,
                    severity=severity,
                    explanation=explanation,
                )
            )

        # Sort most severe / highest deviation first
        sev_rank = {
            Severity.CRITICAL: 5,
            Severity.HIGH: 4,
            Severity.MEDIUM: 3,
            Severity.LOW: 2,
            Severity.INFO: 1,
        }
        anomalies.sort(key=lambda a: (sev_rank[a.severity], a.deviation_score), reverse=True)
        return anomalies


anomaly_detector = AnomalyDetector()
