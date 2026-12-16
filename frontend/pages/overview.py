"""Page 1: Overview — executive operational health, active incidents, and live signals."""

from __future__ import annotations

from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.charts import make_timeseries_chart
from frontend.styles.theme import get_theme_tokens


def render_overview(theme_mode: Literal["light", "dark"] = "light") -> None:
    t = get_theme_tokens(theme_mode)
    overview = api_client.get_overview()
    scenarios_data = api_client.list_scenarios()
    scenario_ids = [s["id"] for s in scenarios_data["scenarios"]]
    desc_map = {s["id"]: s["description"] for s in scenarios_data["scenarios"]}

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">System Overview</h1>
            <span class="rc-page-sub">Real-time operational posture, anomaly summary, and autonomous diagnosis</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    health = overview["overall_health"]
    health_color = t["success"] if health == "HEALTHY" else (t["warning"] if health == "DEGRADED" else t["danger"])
    latest_inc = overview.get("latest_incident")
    latest_inc_label = (
        f"{latest_inc['incident_id']} ({latest_inc['confidence_score']}%)"
        if latest_inc
        else "None"
    )

    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Overall System Health</div>
                <div class="rc-kpi-value" style="color:{health_color};">{health}</div>
                <div class="rc-kpi-sub">Read-only observation active</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Recorded Incidents</div>
                <div class="rc-kpi-value">{overview["active_incidents"]}</div>
                <div class="rc-kpi-sub">Persisted in local history</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Critical Incidents</div>
                <div class="rc-kpi-value" style="color:{t['danger'] if overview['critical_incidents'] else t['text']};">{overview["critical_incidents"]}</div>
                <div class="rc-kpi-sub">Severity = CRITICAL</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Anomalies Detected</div>
                <div class="rc-kpi-value">{overview["total_anomalies_detected"]}</div>
                <div class="rc-kpi-sub">Across investigated runs</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Services Monitored</div>
                <div class="rc-kpi-value">{len(overview["monitored_services"])}</div>
                <div class="rc-kpi-sub">Latest: {latest_inc_label}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Control bar for demonstration & workflow execution
    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([2.2, 1.0, 1.0])
    with ctrl_col1:
        current_sc = scenarios_data.get("current", "normal")
        default_idx = scenario_ids.index(current_sc) if current_sc in scenario_ids else 0
        chosen_sc = st.selectbox(
            "Telemetry Scenario (SIMULATED)",
            options=scenario_ids,
            index=default_idx,
            format_func=lambda s: f"{s} — {desc_map.get(s, '')}",
            key="overview_scenario_select",
        )
    with ctrl_col2:
        st.write("")
        if st.button("Apply Scenario", use_container_width=True):
            api_client.set_scenario(chosen_sc)
            st.toast(f"Scenario set to {chosen_sc}")
            st.rerun()
    with ctrl_col3:
        st.write("")
        if st.button("Run 5-Agent Investigation", type="primary", use_container_width=True):
            with st.spinner("Executing LangGraph 5-agent workflow..."):
                res = api_client.run_workflow(scenario=chosen_sc)
            st.session_state["last_workflow_run"] = res
            if res.get("incident"):
                st.session_state["selected_incident_id"] = res["incident"]["incident_id"]
                st.success(
                    f"Incident {res['incident']['incident_id']} diagnosed: "
                    f"{res['incident']['probable_root_cause']} "
                    f"(Confidence: {res['incident']['confidence_score']}/100)"
                )
            else:
                st.info(res.get("message", "No anomaly detected in current cycle."))
            st.rerun()

    # Main 2-column content: Live metric graphs + Latest Diagnosis & Monitored Services
    left, right = st.columns([1.45, 1.0])
    history = overview.get("metric_history", [])

    with left:
        fig_compute = make_timeseries_chart(
            history,
            [
                ("cpu_usage", "CPU (%)", t["accent"]),
                ("memory_usage", "Memory (%)", "#0EA5E9"),
                ("db_connection_usage_pct", "DB Pool (%)", t["warning"]),
            ],
            title="Resource & Database Pool Utilization",
            yaxis_title="Percent (%)",
            threshold=85.0,
            theme_mode=theme_mode,
            height=245,
        )
        st.plotly_chart(fig_compute, use_container_width=True)

        fig_latency = make_timeseries_chart(
            history,
            [
                ("api_response_time_ms", "API p95 (ms)", t["danger"]),
                ("db_latency_ms", "DB Latency (ms)", t["accent"]),
            ],
            title="Application & Database Latency",
            yaxis_title="Milliseconds (ms)",
            threshold=380.0,
            theme_mode=theme_mode,
            height=245,
        )
        st.plotly_chart(fig_latency, use_container_width=True)

    with right:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Latest Diagnosis</div>', unsafe_allow_html=True)
        if latest_inc:
            st.markdown(
                f"""
                <div class="rc-kv-row"><span class="rc-kv-key">Incident ID</span><span class="rc-kv-val">{latest_inc["incident_id"]}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Severity</span><span class="rc-kv-val">{latest_inc["severity"]}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Affected Service</span><span class="rc-kv-val">{latest_inc["affected_service"]}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Probable Root Cause</span><span class="rc-kv-val">{latest_inc["probable_root_cause"]}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Confidence Score</span><span class="rc-kv-val">{latest_inc["confidence_score"]}/100</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Data Source</span><span class="rc-kv-val">{latest_inc["data_source"]}</span></div>
                """,
                unsafe_allow_html=True,
            )
            st.caption(latest_inc["detailed_explanation"])
            if st.button("Open Full Investigation", key="overview_open_latest", use_container_width=True):
                st.session_state["selected_incident_id"] = latest_inc["incident_id"]
                st.session_state["nav_page"] = "Root Cause Analysis"
                st.rerun()
        else:
            st.info("No incidents recorded yet. Select an abnormal scenario and click 'Run 5-Agent Investigation'.")
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Monitored Services</div>', unsafe_allow_html=True)
        svc_rows = overview.get("service_health", [])
        if svc_rows:
            svc_df = pd.DataFrame(
                [
                    {
                        "Service": s["service"],
                        "Status": s["status"].upper(),
                        "Source": s["data_source"],
                        "Details": s["details"][:60],
                    }
                    for s in svc_rows
                ]
            )
            st.dataframe(svc_df, use_container_width=True, hide_index=True)
        st.markdown("</div>", unsafe_allow_html=True)

    # Recent incident timeline table
    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Recent Incident History</div>', unsafe_allow_html=True)
    recent = overview.get("recent_incidents", [])
    if recent:
        df_inc = pd.DataFrame(
            [
                {
                    "Incident ID": i["incident_id"],
                    "Timestamp": i["incident_timestamp"][:19],
                    "Severity": i["severity"],
                    "Service": i["affected_service"],
                    "Root Cause": i["probable_root_cause"],
                    "Confidence": f"{i['confidence_score']}/100",
                    "Source": i["data_source"],
                }
                for i in recent
            ]
        )
        st.dataframe(df_inc, use_container_width=True, hide_index=True)
    else:
        st.caption("No incidents recorded in local database.")
    st.markdown("</div>", unsafe_allow_html=True)
