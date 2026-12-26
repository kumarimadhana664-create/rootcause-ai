"""Performance Monitoring page — actual runtime latency percentiles, RPS, error rate, and AI timing."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import api_client
from frontend.components.ui import render_empty_state, render_kpi_strip, render_page_header
from frontend.styles.theme import get_theme_tokens


def render_performance(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    perf = api_client.get_performance()
    api_lat = perf.get("api_latency", {})
    db_conn_lat = perf.get("database_connect_latency", {})
    db_lat = perf.get("database_latency", {})
    wf_lat = perf.get("ai_workflow_latency", {})
    agent_map = perf.get("agent_latency", {})

    render_page_header(
        "Performance Monitoring",
        "Actual runtime telemetry — API P50/P95/P99 latency, DB query latency, and AI workflow timing",
    )

    st.caption(
        f"Source: **{html.escape(str(perf.get('measurement_source', 'ACTUAL_RUNTIME_TELEMETRY')))}** | "
        f"Uptime: `{perf.get('uptime_seconds', 0)}s` | "
        f"Targets are operational design goals, not synthetic benchmark claims."
    )

    render_kpi_strip(
        [
            {"label": "API Avg / P50", "value": f"{api_lat.get('avg_ms', 0):.1f} / {api_lat.get('p50_ms', 0):.1f} ms", "sub": f"Requests: {perf.get('total_requests', 0)}"},
            {"label": "API P95 / P99", "value": f"{api_lat.get('p95_ms', 0):.1f} / {api_lat.get('p99_ms', 0):.1f} ms", "sub": f"RPS (60s avg): {perf.get('requests_per_second', 0)}"},
            {"label": "Error Rate", "value": f"{perf.get('error_rate_pct', 0):.2f}%", "sub": f"5xx errors: {perf.get('error_requests', 0)}"},
            {"label": "DB Query Avg / P95", "value": f"{db_lat.get('avg_ms', 0):.1f} / {db_lat.get('p95_ms', 0):.1f} ms", "sub": f"Connect avg: {db_conn_lat.get('avg_ms', 0):.2f} ms ({db_lat.get('count', 0)} queries)"},
            {"label": "AI Workflow / Timeouts", "value": f"{wf_lat.get('avg_ms', 0):.1f} ms", "sub": f"Timeouts: {perf.get('timeout_count', 0)}"},
        ]
    )

    if agent_map:
        rows = [
            {
                "Agent": name,
                "Avg (ms)": stats["avg_ms"],
                "P50 (ms)": stats["p50_ms"],
                "P95 (ms)": stats["p95_ms"],
                "P99 (ms)": stats["p99_ms"],
                "Executions": stats["count"],
            }
            for name, stats in agent_map.items()
        ]
        df_agents = pd.DataFrame(rows)
        fig = px.bar(
            df_agents,
            x="Agent",
            y="Avg (ms)",
            title="Individual AI Agent Average Execution Time (ms)",
            template=t["plotly_template"],
            height=280,
        )
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(df_agents, use_container_width=True, hide_index=True)
    else:
        st.info("No AI workflow executions measured yet in this process. Run an investigation to populate agent latency telemetry.")

    targets = perf.get("targets", {})
    with st.expander("Operational Performance Targets"):
        st.json(targets)
