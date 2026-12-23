"""Page 2: Live Monitoring — real-time infrastructure and application telemetry charts."""

from __future__ import annotations

import html
import time
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.charts import make_timeseries_chart
from frontend.styles.theme import get_theme_tokens


def render_live_monitoring(theme_mode: Literal["light", "dark"] = "light") -> None:
    t = get_theme_tokens(theme_mode)

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Live Monitoring</h1>
            <span class="rc-page-sub">Continuous read-only telemetry across compute, network, API, and database tiers</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_ctrl1, col_ctrl2, col_ctrl3, col_ctrl4 = st.columns([2.0, 1.0, 1.0, 1.0])
    scenarios = api_client.list_scenarios()
    scenario_ids = [s["id"] for s in scenarios["scenarios"]]

    with col_ctrl1:
        curr_sc = scenarios.get("current", "normal")
        idx = scenario_ids.index(curr_sc) if curr_sc in scenario_ids else 0
        sel_sc = st.selectbox("Active Simulator Scenario", scenario_ids, index=idx, key="live_mon_sc")
    with col_ctrl2:
        st.write("")
        if st.button("Switch Scenario", use_container_width=True):
            api_client.set_scenario(sel_sc)
            st.rerun()
    with col_ctrl3:
        st.write("")
        auto_stream = st.toggle("Auto-stream (3s)", value=False, key="live_auto_stream")
    with col_ctrl4:
        st.write("")
        if st.button("Collect Sample Now", type="primary", use_container_width=True):
            st.session_state["live_advance_once"] = True
            st.rerun()

    advance = st.session_state.pop("live_advance_once", False) or auto_stream
    live = api_client.get_live_metrics(advance=advance)
    latest = live["latest"]
    history = live["history"]

    st.caption(
        f"Data Source: **{live['data_source']}** | Prometheus: `{live.get('prometheus_status', 'disabled')}` | "
        f"Last Sample: `{latest['timestamp']}`"
    )

    def _fmt(v, suffix: str = "", digits: int = 1) -> str:
        return "N/A" if v is None else html.escape(f"{float(v):.{digits}f}{suffix}")

    active_conn = html.escape(str(latest.get("db_active_connections")))
    max_conn = html.escape(str(latest.get("db_max_connections")))

    # Compact summary metrics
    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">CPU Usage</div>
                <div class="rc-kpi-value">{_fmt(latest.get('cpu_usage'), '%')}</div>
                <div class="rc-kpi-sub">Memory: {_fmt(latest.get('memory_usage'), '%')}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Disk Utilization</div>
                <div class="rc-kpi-value">{_fmt(latest.get('disk_usage'), '%')}</div>
                <div class="rc-kpi-sub">Volume /var/lib/pg</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">API Response Time</div>
                <div class="rc-kpi-value">{_fmt(latest.get('api_response_time_ms'), ' ms', 0)}</div>
                <div class="rc-kpi-sub">HTTP 5xx: {_fmt(latest.get('http_error_rate_pct'), '%', 2)}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Database Latency</div>
                <div class="rc-kpi-value">{_fmt(latest.get('db_latency_ms'), ' ms')}</div>
                <div class="rc-kpi-sub">Pool: {_fmt(latest.get('db_connection_usage_pct'), '%')} ({active_conn}/{max_conn})</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Network</div>
                <div class="rc-kpi-value">{_fmt(latest.get('network_traffic_mbps'), ' Mbps')}</div>
                <div class="rc-kpi-sub">RTT: {_fmt(latest.get('network_latency_ms'), ' ms')}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 4 rows x 2 charts covering all 8 required metrics
    r1c1, r1c2 = st.columns(2)
    with r1c1:
        st.plotly_chart(
            make_timeseries_chart(history, [("cpu_usage", "CPU Usage (%)", t["accent"])], "CPU Usage", "%", 80.0, theme_mode),
            use_container_width=True,
        )
    with r1c2:
        st.plotly_chart(
            make_timeseries_chart(history, [("memory_usage", "Memory Usage (%)", "#0EA5E9")], "Memory Usage", "%", 84.0, theme_mode),
            use_container_width=True,
        )

    r2c1, r2c2 = st.columns(2)
    with r2c1:
        st.plotly_chart(
            make_timeseries_chart(history, [("disk_usage", "Disk Utilization (%)", "#6366F1")], "Disk Utilization", "%", 88.0, theme_mode),
            use_container_width=True,
        )
    with r2c2:
        st.plotly_chart(
            make_timeseries_chart(
                history,
                [("network_traffic_mbps", "Throughput (Mbps)", t["accent"]), ("network_latency_ms", "Network RTT (ms)", t["warning"])],
                "Network Traffic & Latency",
                "Mbps / ms",
                None,
                theme_mode,
            ),
            use_container_width=True,
        )

    r3c1, r3c2 = st.columns(2)
    with r3c1:
        st.plotly_chart(
            make_timeseries_chart(history, [("api_response_time_ms", "API p95 Latency (ms)", t["danger"])], "API Latency", "ms", 380.0, theme_mode),
            use_container_width=True,
        )
    with r3c2:
        st.plotly_chart(
            make_timeseries_chart(history, [("http_error_rate_pct", "HTTP 5xx Rate (%)", t["danger"])], "HTTP Error Rate", "%", 2.5, theme_mode),
            use_container_width=True,
        )

    r4c1, r4c2 = st.columns(2)
    with r4c1:
        st.plotly_chart(
            make_timeseries_chart(history, [("db_latency_ms", "DB Query Latency (ms)", t["warning"])], "Database Latency", "ms", 80.0, theme_mode),
            use_container_width=True,
        )
    with r4c2:
        st.plotly_chart(
            make_timeseries_chart(history, [("db_connection_usage_pct", "DB Pool Usage (%)", t["accent"])], "Database Connection Pool Usage", "%", 85.0, theme_mode),
            use_container_width=True,
        )

    # Recent read-only logs
    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Recent Read-Only Telemetry Logs</div>', unsafe_allow_html=True)
    logs = live.get("logs", [])
    if logs:
        df_logs = pd.DataFrame(
            [
                {
                    "Timestamp": l["timestamp"][:19],
                    "Service": l["service"],
                    "Level": l["level"],
                    "Source": l["data_source"],
                    "Message": l["message"],
                }
                for l in reversed(logs[-12:])
            ]
        )
        st.dataframe(df_logs, use_container_width=True, hide_index=True)
    else:
        st.caption("No log entries available from current data source.")
    st.markdown("</div>", unsafe_allow_html=True)

    if auto_stream:
        time.sleep(3)
        st.rerun()
