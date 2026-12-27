"""Main Dashboard (Overview) — KPIs, Round 2 workflow progress, telemetry charts, and quick runner."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.charts import make_timeseries_chart
from frontend.components.sample_data import seed_sample_diagnoses
from frontend.components.ui import render_agent_pipeline_cards, render_agent_scanner
from frontend.styles.theme import get_theme_tokens


def _fmt_metric(val: float | None, suffix: str = "", digits: int = 1) -> str:
    if val is None:
        return "N/A"
    return f"{val:.{digits}f}{suffix}"


def _navigate(page: str, incident_id: str | None = None) -> None:
    if incident_id:
        st.session_state["selected_incident_id"] = incident_id
    st.session_state["pending_nav_page"] = page
    st.session_state["nav_page"] = page
    st.rerun()


def _build_workflow_stages(latest_inc: dict | None, latest_pkg: dict | None, has_metrics: bool) -> list[dict]:
    """Compute status for each of the 8 Round 2 workflow stages."""
    agent_map = {
        str(ex.get("agent_name", "")): str(ex.get("execution_status", "pending")).lower()
        for ex in (latest_inc.get("agent_executions", []) if latest_inc else [])
    }

    def _status_from_agent(name: str, fallback_done: bool) -> str:
        st_val = agent_map.get(name)
        if st_val in {"failed", "timed_out"}:
            return "FAILED"
        if st_val == "completed" or fallback_done:
            return "COMPLETED"
        return "PENDING"

    has_inc = latest_inc is not None
    has_anom = bool(latest_inc and latest_inc.get("anomalies"))
    has_pkg = latest_pkg is not None
    has_recs = bool(has_pkg and latest_pkg.get("recommendations"))
    has_risk = bool(has_pkg and latest_pkg.get("risk_assessment"))
    has_val = bool(has_pkg and latest_pkg.get("validation_plan", {}).get("validation_steps"))
    has_rb = bool(has_pkg and latest_pkg.get("rollback_plan", {}).get("rollback_steps"))

    return [
        {
            "num": 1,
            "label": "Monitoring",
            "status": _status_from_agent("Monitoring Agent", has_metrics),
            "page": "Live Metrics",
        },
        {
            "num": 2,
            "label": "Anomaly Detection",
            "status": _status_from_agent("Anomaly Detection Agent", has_anom),
            "page": "Anomaly Detection",
        },
        {
            "num": 3,
            "label": "Root Cause Diagnosis",
            "status": _status_from_agent("Root Cause Diagnosis Agent", has_inc),
            "page": "AI Root-Cause Analysis",
        },
        {
            "num": 4,
            "label": "Remediation Recommendation",
            "status": "COMPLETED" if has_recs else "PENDING",
            "page": "Remediation Recommendations",
        },
        {
            "num": 5,
            "label": "Risk Assessment",
            "status": "COMPLETED" if has_risk else "PENDING",
            "page": "Risk Assessment",
        },
        {
            "num": 6,
            "label": "Validation",
            "status": "COMPLETED" if has_val else "PENDING",
            "page": "Validation & Rollback",
        },
        {
            "num": 7,
            "label": "Rollback Planning",
            "status": "COMPLETED" if has_rb else "PENDING",
            "page": "Validation & Rollback",
        },
        {
            "num": 8,
            "label": "Approval Package",
            "status": "COMPLETED" if has_pkg else "PENDING",
            "page": "Approval Centre",
        },
    ]


def render_overview(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    overview = api_client.get_overview()
    if overview.get("error"):
        st.error(f"Backend error loading dashboard: {overview['error']}")
        return

    scenarios_data = api_client.list_scenarios()
    perf = api_client.get_performance()
    user = st.session_state.get("auth_user") or {}
    can_run = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    scenario_ids = [s["id"] for s in scenarios_data.get("scenarios", [])]
    desc_map = {s["id"]: s["description"] for s in scenarios_data.get("scenarios", [])}
    data_source = str(overview.get("data_source", "SIMULATED"))
    latest_inc = overview.get("latest_incident")
    latest_metrics = overview.get("latest_metrics") or {}
    latest_pkg = api_client.get_approval_package(latest_inc["incident_id"]) if latest_inc else None

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Main Dashboard</h1>
            <span class="rc-page-sub">Operational posture, Round 2 workflow progress, and read-only incident diagnosis</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Prominent safety & data-source strip
    src_badge = (
        '<span class="rc-badge rc-badge-low" style="display:inline-flex;align-items:center;gap:5px;"><span class="rc-status-dot is-ok" aria-hidden="true"></span>REAL (Prometheus GET)</span>'
        if data_source == "REAL"
        else '<span class="rc-badge rc-badge-medium" style="display:inline-flex;align-items:center;gap:5px;"><span class="rc-status-dot is-warn" aria-hidden="true"></span>SIMULATED DEMO DATA</span>'
    )
    app_status_text = latest_pkg.get("approval_status", "No Package") if latest_pkg else "No Package Yet"
    app_badge_cls = "rc-badge-medium" if app_status_text == "Pending Approval" else "rc-badge-low"
    st.markdown(
        f"""
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px;">
            <span class="rc-pill rc-pill-readonly"><span class="rc-status-dot is-ok" aria-hidden="true"></span>READ-ONLY MODE — ZERO INFRASTRUCTURE CHANGES</span>
            {src_badge}
            <span class="rc-badge {app_badge_cls}">Approval Gate: {html.escape(str(app_status_text))}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    health = str(overview.get("overall_health", "UNKNOWN"))
    health_color = t["success"] if health == "HEALTHY" else (t["warning"] if health == "DEGRADED" else t["danger"])
    total_inc = overview.get("total_incidents", 0)
    active_inc = overview.get("active_incidents", 0)
    resolved_inc = overview.get("resolved_incidents", 0)
    crit_inc = overview.get("critical_incidents", 0)
    pending_app = overview.get("pending_approvals", 0)
    approved_rec = overview.get("approved_recommendations", 0)
    uptime_s = perf.get("uptime_seconds", 0.0) if not perf.get("error") else 0.0
    db_conn = latest_metrics.get("db_connection_usage_pct")
    db_health_label = (
        "CRITICAL"
        if (db_conn is not None and db_conn >= 90)
        else ("DEGRADED" if (db_conn is not None and db_conn >= 75) else ("HEALTHY" if db_conn is not None else "N/A"))
    )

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
                <div class="rc-kpi-sub">Approved (Not Exec.): {approved_rec}</div>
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

    # Round 2 8-Stage Workflow Progress
    stages = _build_workflow_stages(latest_inc, latest_pkg, bool(latest_metrics))
    latest_execs = latest_inc.get("agent_executions", []) if latest_inc else []
    if latest_execs:
        statuses = {str(ex.get("execution_status", "")).lower() for ex in latest_execs}
        sources = {str(ex.get("data_source", "")).upper() for ex in latest_execs}
        if statuses & {"failed", "timed_out"}:
            ov_state, ov_title, ov_badge = "failed", "Latest investigation recorded agent failure(s)", "FAILED"
        elif "FALLBACK" in sources or (statuses & {"fallback", "partial"}):
            ov_state, ov_title, ov_badge = "fallback", "Latest investigation completed with partial / fallback data", "FALLBACK"
        else:
            ov_state, ov_title, ov_badge = "completed", "5-Agent Command Center Ready — Latest Pipeline Completed", "COMPLETED"
        ov_sub = f"Incident {latest_inc['incident_id']} · {len(latest_execs)} agents reported · Source: {data_source}"
    else:
        ov_state, ov_title, ov_badge = "idle", "5-Agent Command Center Ready", "AWAITING RUN"
        ov_sub = "Run a 5-agent investigation below or load simulated sample data to inspect real outputs."
    render_agent_scanner(state=ov_state, title=ov_title, subtitle=ov_sub, badge_label=ov_badge)
    if latest_execs:
        render_agent_pipeline_cards(latest_execs)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title"><span>Round 2 Workflow Progress</span><span style="font-weight:400;color:' + t["text_muted"] + ';font-size:0.78rem;">Stops at Pending Approval (No Execution)</span></div>', unsafe_allow_html=True)
    step_html_parts = ['<div class="rc-stepper">']
    for s in stages:
        cls = "rc-step-done" if s["status"] == "COMPLETED" else ("rc-step-failed" if s["status"] == "FAILED" else "rc-step-pending")
        color = t["success"] if s["status"] == "COMPLETED" else (t["danger"] if s["status"] == "FAILED" else t["warning"])
        step_html_parts.append(
            f'<div class="rc-step {cls}">'
            f'<div class="rc-step-num">Stage {s["num"]}</div>'
            f'<div class="rc-step-label">{html.escape(s["label"])}</div>'
            f'<div class="rc-step-status" style="color:{color};">{s["status"]}</div>'
            f'</div>'
        )
    step_html_parts.append("</div>")
    st.markdown("".join(step_html_parts), unsafe_allow_html=True)

    link_cols = st.columns(4)
    inc_id_for_link = latest_inc["incident_id"] if latest_inc else None
    for idx_s, s in enumerate(stages):
        with link_cols[idx_s % 4]:
            if st.button(f"{s['num']}. {s['label']}", key=f"ov_stage_btn_{s['num']}", use_container_width=True):
                _navigate(s["page"], inc_id_for_link)
    st.markdown("</div>", unsafe_allow_html=True)

    # Display persisted status message from the previous workflow run (survives st.rerun)
    banner = st.session_state.pop("last_workflow_banner", None)
    if banner:
        level, text = banner
        if level == "success":
            st.success(text)
        elif level == "info":
            st.info(text)
        else:
            st.error(text)

    # Demo scenario & workflow trigger (Engineer/Admin only)
    ctrl_col1, ctrl_col2, ctrl_col3, ctrl_col4 = st.columns([2.0, 0.9, 1.15, 0.95])
    with ctrl_col1:
        current_sc = scenarios_data.get("current", "normal")
        default_idx = scenario_ids.index(current_sc) if current_sc in scenario_ids else 0
        chosen_sc = st.selectbox(
            "Telemetry Scenario (SIMULATED)",
            options=scenario_ids or ["normal"],
            index=default_idx if scenario_ids else 0,
            format_func=lambda s: f"{s} — {desc_map.get(s, '')}",
            key="overview_scenario_select",
            disabled=not can_run or not scenario_ids,
        )
    with ctrl_col2:
        st.write("")
        if st.button("Apply Scenario", use_container_width=True, disabled=not can_run or not scenario_ids):
            try:
                resp = api_client.set_scenario(chosen_sc)
                if resp.get("error"):
                    st.error(str(resp["error"]))
                else:
                    st.session_state["last_workflow_banner"] = ("info", f"Scenario set to '{chosen_sc}' (SIMULATED).")
                    st.rerun()
            except Exception as exc:
                st.error(f"Could not set scenario: {exc}")
    with ctrl_col3:
        st.write("")
        if st.button("Run 5-Agent Investigation", type="primary", use_container_width=True, disabled=not can_run or not scenario_ids):
            try:
                with st.spinner("Executing LangGraph 5-agent workflow…"):
                    res = api_client.run_workflow(scenario=chosen_sc)
                if res.get("error"):
                    st.error(str(res["error"]))
                else:
                    st.session_state["last_workflow_run"] = res
                    if res.get("incident"):
                        inc_obj = res["incident"]
                        st.session_state["selected_incident_id"] = inc_obj["incident_id"]
                        st.session_state["diagnosis"] = inc_obj
                        st.session_state["incident_name"] = inc_obj.get("probable_root_cause") or inc_obj["incident_id"]
                        st.session_state["last_workflow_banner"] = (
                            "success",
                            f"Incident {inc_obj['incident_id']} diagnosed: "
                            f"{inc_obj['probable_root_cause']} "
                            f"(Confidence: {inc_obj['confidence_score']}/100)",
                        )
                    else:
                        st.session_state["last_workflow_banner"] = (
                            "info",
                            res.get("message", "No anomaly detected in current cycle. Select an abnormal scenario (e.g., db_connection_exhaustion)."),
                        )
                    st.rerun()
            except Exception as exc:
                st.error(f"Investigation workflow failed: {exc}")
    with ctrl_col4:
        st.write("")
        if st.button("Load Sample Data", use_container_width=True, disabled=not can_run, key="overview_load_samples"):
            with st.spinner("Loading 3 simulated sample incidents…"):
                created, err = seed_sample_diagnoses(only_if_empty=False)
            if err:
                st.error(err)
            else:
                st.session_state["last_workflow_banner"] = (
                    "success",
                    f"Loaded {created} simulated sample incident(s) into SQLite.",
                )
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
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Latest Incident Summary</div>', unsafe_allow_html=True)
        if latest_inc:
            pkg_status_val = latest_pkg.get("approval_status", "Not Generated") if latest_pkg else "Not Generated"
            st.markdown(
                f"""
                <div class="rc-kv-row"><span class="rc-kv-key">Incident ID</span><span class="rc-kv-val">{html.escape(str(latest_inc['incident_id']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Severity</span><span class="rc-kv-val">{html.escape(str(latest_inc['severity']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Data Source</span><span class="rc-kv-val">{html.escape(str(latest_inc.get('data_source', data_source)))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Affected Service</span><span class="rc-kv-val">{html.escape(str(latest_inc['affected_service']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Probable Root Cause</span><span class="rc-kv-val">{html.escape(str(latest_inc['probable_root_cause']))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Confidence Score</span><span class="rc-kv-val">{int(latest_inc['confidence_score'])}/100</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Approval Status</span><span class="rc-kv-val">{html.escape(str(pkg_status_val))}</span></div>
                """,
                unsafe_allow_html=True,
            )
            st.caption(latest_inc["detailed_explanation"])
            b1, b2 = st.columns(2)
            with b1:
                if st.button("Open Root Cause", key="overview_open_latest", use_container_width=True):
                    _navigate("AI Root-Cause Analysis", latest_inc["incident_id"])
            with b2:
                if st.button("Open Approval Centre", key="overview_open_approval", use_container_width=True):
                    _navigate("Approval Centre", latest_inc["incident_id"])
        else:
            st.info("No incidents recorded yet. Select an abnormal scenario (e.g., `db_connection_exhaustion`) and click 'Run 5-Agent Investigation'.")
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
