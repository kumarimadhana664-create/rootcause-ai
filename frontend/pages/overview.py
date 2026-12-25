"""Main Dashboard (Overview) — KPIs, system health, live telemetry charts, and quick workflow runner."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.charts import make_timeseries_chart
from frontend.styles.theme import get_theme_tokens


def _fmt_metric(val: float | None, suffix: str = "", digits: int = 1) -> str:
    if val is None:
        return "N/A"
    return f"{val:.{digits}f}{suffix}"


def render_overview(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    overview = api_client.get_overview()
    scenarios_data = api_client.list_scenarios()
    perf = api_client.get_performance()
    user = st.session_state.get("auth_user") or {}
    can_run = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    scenario_ids = [s["id"] for s in scenarios_data["scenarios"]]
    desc_map = {s["id"]: s["description"] for s in scenarios_data["scenarios"]}
    data_source = str(overview.get("data_source", "SIMULATED"))

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Main Dashboard</h1>
            <span class="rc-page-sub">Operational posture, live telemetry health, and autonomous root-cause diagnosis</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if data_source == "SIMULATED":
        st.caption("Clearly labeled **SIMULATED** demonstration telemetry is active. Connect Prometheus in System Settings for live metrics.")

    health = str(overview["overall_health"])
    health_color = t["success"] if health == "HEALTHY" else (t["warning"] if health == "DEGRADED" else t["danger"])
    latest_inc = overview.get("latest_incident")
    latest_metrics = overview.get("latest_metrics") or {}
    total_inc = overview.get("total_incidents", overview.get("active_incidents", 0))
    active_inc = overview.get("active_incidents", 0)
    resolved_inc = overview.get("resolved_incidents", 0)
    crit_inc = overview.get("critical_incidents", 0)
    pending_app = overview.get("pending_approvals", 0)
    approved_rec = overview.get("approved_recommendations", 0)
    uptime_s = perf.get("uptime_seconds", 0.0)
    ai_status = "DIAGNOSED" if latest_inc else "STANDBY"
    db_conn = latest_metrics.get("db_connection_usage_pct")
    db_health_label = "CRITICAL" if (db_conn is not None and db_conn >= 90) else ("DEGRADED" if (db_conn is not None and db_conn >= 75) else ("HEALTHY" if db_conn is not None else "N/A"))

    # Row 1 KPIs: Incident & Approval posture
    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">System Health</div>
                <div class="rc-kpi-value" style="color:{health_color};">{html.escape(health)}</div>
                <div class="rc-kpi-sub">Uptime: {uptime_s:.0f}s (runtime)</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Total / Active</div>
                <div class="rc-kpi-value">{total_inc} / {active_inc}</div>
                <div class="rc-kpi-sub">Resolved: {resolved_inc}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Critical Incidents</div>
                <div class="rc-kpi-value" style="color:{t['danger'] if crit_inc else t['text']};">{crit_inc}</div>
                <div class="rc-kpi-sub">Anomalies: {overview.get("total_anomalies_detected", 0)}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Pending Approvals</div>
                <div class="rc-kpi-value" style="color:{t['warning'] if pending_app else t['text']};">{pending_app}</div>
                <div class="rc-kpi-sub">Human gate active</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Approved (Not Exec.)</div>
                <div class="rc-kpi-value">{approved_rec}</div>
                <div class="rc-kpi-sub">AI: {ai_status} ({html.escape(data_source)})</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Row 2 KPIs: Infrastructure & Application signals
    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">CPU Usage</div>
                <div class="rc-kpi-value">{_fmt_metric(latest_metrics.get('cpu_usage'), '%')}</div>
                <div class="rc-kpi-sub">Memory: {_fmt_metric(latest_metrics.get('memory_usage'), '%')}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Network Latency</div>
                <div class="rc-kpi-value">{_fmt_metric(latest_metrics.get('network_latency_ms'), ' ms')}</div>
                <div class="rc-kpi-sub">Throughput: {_fmt_metric(latest_metrics.get('network_traffic_mbps'), ' Mbps')}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">API Response Time</div>
                <div class="rc-kpi-value">{_fmt_metric(latest_metrics.get('api_response_time_ms'), ' ms', 0)}</div>
                <div class="rc-kpi-sub">p95 latency</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Error Rate (5xx)</div>
                <div class="rc-kpi-value">{_fmt_metric(latest_metrics.get('http_error_rate_pct'), '%', 2)}</div>
                <div class="rc-kpi-sub">HTTP server errors</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Database Health</div>
                <div class="rc-kpi-value" style="font-size:1.05rem;">{db_health_label}</div>
                <div class="rc-kpi-sub">Pool: {_fmt_metric(db_conn, '%')} | Lat: {_fmt_metric(latest_metrics.get('db_latency_ms'), ' ms')}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Demo scenario & workflow trigger (Engineer/Admin only)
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
            disabled=not can_run,
        )
    with ctrl_col2:
        st.write("")
        if st.button("Apply Scenario", use_container_width=True, disabled=not can_run):
            api_client.set_scenario(chosen_sc)
            st.toast(f"Scenario set to {chosen_sc}")
            st.rerun()
    with ctrl_col3:
        st.write("")
        if st.button("Run 5-Agent Investigation", type="primary", use_container_width=True, disabled=not can_run):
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

    if not can_run:
        st.caption("Viewer role has read-only dashboard access. Sign in as Engineer or Admin to trigger investigations.")

    left, right = st.columns([1.45, 1.0])
    history = overview.get("metric_history", [])

    with left:
        st.plotly_chart(
            make_timeseries_chart(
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
            ),
            use_container_width=True,
        )
        st.plotly_chart(
            make_timeseries_chart(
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
            ),
            use_container_width=True,
        )

    with right:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Latest Diagnosis</div>', unsafe_allow_html=True)
        if latest_inc:
            st.markdown(
                f"""
                <div class="rc-kv-row"><span class="rc-kv-key">Incident ID</span><span class="rc-kv-val">{html.escape(str(latest_inc['incident_id']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Severity</span><span class="rc-kv-val">{html.escape(str(latest_inc['severity']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Status</span><span class="rc-kv-val">{html.escape(str(latest_inc.get('lifecycle_status', 'active')).upper())}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Affected Service</span><span class="rc-kv-val">{html.escape(str(latest_inc['affected_service']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Probable Root Cause</span><span class="rc-kv-val">{html.escape(str(latest_inc['probable_root_cause']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Confidence Score</span><span class="rc-kv-val">{int(latest_inc['confidence_score'])}/100</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Reasoning Mode</span><span class="rc-kv-val">{html.escape(str(latest_inc.get('reasoning_mode', 'deterministic')))}</span></div>
                """,
                unsafe_allow_html=True,
            )
            st.caption(latest_inc["detailed_explanation"])
            if st.button("Open Full Investigation", key="overview_open_latest", use_container_width=True):
                st.session_state["selected_incident_id"] = latest_inc["incident_id"]
                st.session_state["nav_page"] = "AI Root-Cause Analysis"
                st.rerun()
        else:
            st.info("No incidents recorded yet. Select an abnormal scenario and click 'Run 5-Agent Investigation'.")
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Monitored Services</div>', unsafe_allow_html=True)
        svc_rows = overview.get("service_health", [])
        if svc_rows:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Service": s["service"],
                            "Status": s["status"].upper(),
                            "Source": s["data_source"],
                            "Details": s["details"][:60],
                        }
                        for s in svc_rows
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Recent Incident History</div>', unsafe_allow_html=True)
    recent = overview.get("recent_incidents", [])
    if recent:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Incident ID": i["incident_id"],
                        "Timestamp": i["incident_timestamp"][:19],
                        "Severity": i["severity"],
                        "Lifecycle": str(i.get("lifecycle_status", "active")).upper(),
                        "Service": i["affected_service"],
                        "Root Cause": i["probable_root_cause"],
                        "Confidence": f"{i['confidence_score']}/100",
                        "Source": i["data_source"],
                    }
                    for i in recent
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No incidents recorded in local database.")
    st.markdown("</div>", unsafe_allow_html=True)
