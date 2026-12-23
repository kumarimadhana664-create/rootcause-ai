"""Anomaly Detection page — Statistical Z-score + Isolation Forest inspection."""

from __future__ import annotations

from typing import Literal

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import api_client
from frontend.styles.theme import get_theme_tokens


def render_anomaly_detection(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    incidents = api_client.list_incidents()

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Anomaly Detection</h1>
            <span class="rc-page-sub">Statistical Z-score baselines paired with multivariate Isolation Forest outlier detection</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    all_anomalies: list[dict] = []
    for inc in incidents:
        for anom in inc.get("anomalies", []):
            all_anomalies.append(
                {
                    "Incident ID": inc["incident_id"],
                    "Timestamp": anom["detection_timestamp"][:19],
                    "Metric": anom["metric_name"],
                    "Observed": anom["observed_value"],
                    "Baseline": anom["expected_baseline"],
                    "Unit": anom["unit"],
                    "Z-Score": anom["deviation_score"],
                    "IF Score": anom["isolation_score"],
                    "Severity": anom["severity"],
                    "Method": anom["detection_method"],
                    "Source": inc["data_source"],
                    "Explanation": anom["explanation"],
                }
            )

    if not all_anomalies:
        st.info(
            "No anomalies recorded yet. Execute a 5-agent investigation from the **Main Dashboard** "
            "using an abnormal scenario (e.g., `db_connection_exhaustion`)."
        )
        return

    df = pd.DataFrame(all_anomalies)
    c1, c2 = st.columns(2)
    with c1:
        sev_counts = df["Severity"].value_counts().reset_index()
        sev_counts.columns = ["Severity", "Count"]
        fig_sev = px.bar(
            sev_counts,
            x="Severity",
            y="Count",
            color="Severity",
            title="Detected Anomalies by Severity",
            template=t["plotly_template"],
            height=260,
        )
        st.plotly_chart(fig_sev, use_container_width=True)
    with c2:
        metric_counts = df["Metric"].value_counts().reset_index()
        metric_counts.columns = ["Metric", "Count"]
        fig_met = px.bar(
            metric_counts,
            x="Metric",
            y="Count",
            title="Anomalies by Telemetry Signal",
            template=t["plotly_template"],
            height=260,
        )
        st.plotly_chart(fig_met, use_container_width=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Detected Anomaly Records</div>', unsafe_allow_html=True)
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.markdown("</div>", unsafe_allow_html=True)
