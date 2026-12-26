"""Page 5: Root Cause Analysis — primary enterprise investigation workspace."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.charts import make_confidence_breakdown_chart
from frontend.styles.theme import get_theme_tokens


def render_root_cause_analysis(theme_mode: Literal["light", "dark"] = "light") -> None:
    t = get_theme_tokens(theme_mode)

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Root Cause Analysis & Investigation</h1>
            <span class="rc-page-sub">Evidence-grounded causal diagnosis, timeline correlation, and confidence verification</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    user = st.session_state.get("auth_user") or {}
    can_run = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    incidents = api_client.list_incidents()
    if not incidents:
        st.info(
            "No investigated incidents available yet. Run the flagship demonstration or select a scenario from Main Dashboard."
        )
        if can_run:
            if st.button("Run Flagship Demo (Database Connection Pool Exhaustion)", type="primary"):
                with st.spinner("Running multi-agent investigation..."):
                    res = api_client.run_workflow(scenario="db_connection_exhaustion")
                if res.get("error"):
                    st.error(str(res["error"]))
                elif res.get("incident"):
                    st.session_state["selected_incident_id"] = res["incident"]["incident_id"]
                    st.rerun()
        else:
            st.caption("Viewer role has read-only access. Sign in as Engineer or Admin to run investigations.")
        return

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    default_idx = ids.index(selected_id) if selected_id in ids else 0

    sel_col1, sel_col2 = st.columns([3.0, 1.0])
    with sel_col1:
        chosen_id = st.selectbox(
            "Investigated Incident",
            options=ids,
            index=default_idx,
            format_func=lambda iid: next(
                (
                    f"{x['incident_id']} — {x['severity']} — {x['probable_root_cause']} ({x['confidence_score']}%)"
                    for x in incidents
                    if x["incident_id"] == iid
                ),
                iid,
            ),
            key="rca_incident_selector",
        )
        st.session_state["selected_incident_id"] = chosen_id

    inc = api_client.get_incident(chosen_id)
    if not inc:
        st.error(f"Could not load incident {chosen_id}.")
        return

    with sel_col2:
        st.write("")
        pdf_bytes = api_client.get_incident_pdf_bytes(chosen_id)
        if pdf_bytes:
            st.download_button(
                label="Download PDF Report",
                data=pdf_bytes,
                file_name=f"{chosen_id}_diagnostic_report.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

    sev = inc["severity"]
    sev_color = t["danger"] if sev in {"CRITICAL", "HIGH"} else (t["warning"] if sev == "MEDIUM" else t["accent"])
    conf = inc["confidence_score"]
    conf_color = t["success"] if conf >= 75 else (t["warning"] if conf >= 45 else t["danger"])

    # Incident Summary Strip
    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Incident ID</div>
                <div class="rc-kpi-value">{html.escape(str(inc["incident_id"]))}</div>
                <div class="rc-kpi-sub">{html.escape(str(inc["incident_timestamp"][:19]))} UTC</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Severity</div>
                <div class="rc-kpi-value" style="color:{sev_color};">{html.escape(str(sev))}</div>
                <div class="rc-kpi-sub">Status: {html.escape(str(inc["diagnosis_status"]).upper())}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Affected Service</div>
                <div class="rc-kpi-value" style="font-size:1.0rem;">{html.escape(str(inc["affected_service"]))}</div>
                <div class="rc-kpi-sub">{html.escape(str(inc["affected_component"]))}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Confidence Score</div>
                <div class="rc-kpi-value" style="color:{conf_color};">{int(conf)}/100</div>
                <div class="rc-kpi-sub">Mode: {html.escape(str(inc.get("reasoning_mode", "deterministic")))}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Telemetry Source</div>
                <div class="rc-kpi-value" style="font-size:1.0rem;">{html.escape(str(inc["data_source"]))}</div>
                <div class="rc-kpi-sub">READ-ONLY Verified</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Visual Causal Chain: Anomaly -> Investigation -> Evidence -> Root Cause
    anom_summary = ", ".join(
        f"{a['metric_name']} ({a['observed_value']}{a['unit']})" for a in inc.get("anomalies", [])[:3]
    ) or inc.get("detected_abnormal_signal", "Anomaly detected")
    inv_summary = (inc.get("investigation_summary") or "Logs, events, and dependencies correlated.")[:180]
    ev_items = inc.get("confirmed_observations") or inc.get("supporting_evidence", [])
    ev_summary = f"{len(ev_items)} confirmed observation(s)" + (f": {ev_items[0][:120]}" if ev_items else "")
    rc_summary = str(inc.get("probable_root_cause", "Unknown"))

    st.markdown(
        f"""
        <div class="rc-panel">
            <div class="rc-panel-title">Causal Diagnosis Chain (Anomaly &rarr; Investigation &rarr; Evidence &rarr; Root Cause)</div>
            <div class="rc-causal-chain">
                <div class="rc-causal-node">
                    <div class="rc-causal-node-label">1. Anomaly</div>
                    <div class="rc-causal-node-body">{html.escape(anom_summary)}</div>
                </div>
                <div class="rc-causal-arrow">&rarr;</div>
                <div class="rc-causal-node">
                    <div class="rc-causal-node-label">2. Investigation</div>
                    <div class="rc-causal-node-body">{html.escape(inv_summary)}</div>
                </div>
                <div class="rc-causal-arrow">&rarr;</div>
                <div class="rc-causal-node">
                    <div class="rc-causal-node-label">3. Confirmed Evidence</div>
                    <div class="rc-causal-node-body">{html.escape(ev_summary)}</div>
                </div>
                <div class="rc-causal-arrow">&rarr;</div>
                <div class="rc-causal-node" style="border-top-color:{conf_color};">
                    <div class="rc-causal-node-label">4. Root Cause ({int(conf)}/100)</div>
                    <div class="rc-causal-node-body">{html.escape(rc_summary)}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Root Cause Diagnosis & Confidence Breakdown
    col_left, col_right = st.columns([1.35, 1.0])
    with col_left:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Root Cause Diagnosis</div>', unsafe_allow_html=True)
        st.markdown(f"**Detected Issue:** {inc['detected_abnormal_signal']}")
        st.markdown(f"**Probable Root Cause:** {inc['probable_root_cause']}")
        st.write(inc["detailed_explanation"])
        if inc.get("recommendations"):
            st.markdown("**Recommended Read-Only Next Steps:**")
            for rec in inc["recommendations"]:
                st.markdown(f"- {rec}")
        st.caption(
            f"**Read-Only Verification:** {inc['read_only_verification_status']} | "
            f"**Reasoning Provider:** `{inc.get('llm_provider_used', 'deterministic')}`"
        )
        st.markdown("</div>", unsafe_allow_html=True)

        # Anomaly Metrics Table
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Detected Anomaly Metrics</div>', unsafe_allow_html=True)
        if inc.get("anomalies"):
            anom_df = pd.DataFrame(
                [
                    {
                        "Metric": a["metric_name"],
                        "Observed": f"{a['observed_value']}{a['unit']}",
                        "Expected Baseline": f"{a['expected_baseline']}{a['unit']}",
                        "Z-Score": a["deviation_score"],
                        "IF Score": a["isolation_score"],
                        "Severity": a["severity"],
                    }
                    for a in inc["anomalies"]
                ]
            )
            st.dataframe(anom_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No metric anomalies attached.")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_right:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Confidence Validation</div>', unsafe_allow_html=True)
        st.write(inc["confidence_explanation"])
        st.caption(
            "Transparency note: Confidence scores (0–100) are heuristic evidence-weighted totals "
            "(metrics, logs, events, topology, consistency), not calibrated statistical probabilities."
        )
        # Extract breakdown from Evidence agent output if present
        breakdown = {}
        for ex in inc.get("agent_executions", []):
            if ex.get("agent_name") == "Evidence and Confidence Agent":
                breakdown = ex.get("output", {}).get("score_breakdown", {})
                break
        if breakdown:
            st.plotly_chart(make_confidence_breakdown_chart(breakdown, theme_mode), use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)

    # Evidence Classification Tabs: Confirmed vs Probable vs Unverified / Missing
    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "Evidence & Epistemic Classification",
            "Incident Timeline",
            "Supporting Logs & Correlated Events",
            "Agent Investigation Trace",
        ]
    )

    with tab1:
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("##### Confirmed Observations")
            obs = inc.get("confirmed_observations") or inc.get("supporting_evidence", [])
            if obs:
                for item in obs:
                    st.markdown(f"- {item}")
            else:
                st.caption("None recorded.")

        with c2:
            st.markdown("##### Probable Explanations")
            probs = inc.get("probable_explanations", [])
            if probs:
                for item in probs:
                    st.markdown(f"- {item}")
            else:
                st.markdown(f"- {inc['probable_root_cause']}")

            if inc.get("conflicting_signals"):
                st.markdown("##### Conflicting Signals")
                for c in inc["conflicting_signals"]:
                    st.warning(c)

        with c3:
            st.markdown("##### Alternative Possible Causes (Unverified)")
            alts = inc.get("alternative_possible_causes", [])
            if alts:
                for alt in alts:
                    st.markdown(f"- {alt}")
            else:
                st.caption("No alternative causes listed.")

            st.markdown("##### Missing Evidence & Gaps")
            missing = inc.get("missing_evidence", [])
            if missing:
                for m in missing:
                    st.markdown(f"- {m}")
            else:
                st.caption("No missing evidence reported.")

    with tab2:
        tl = inc.get("timeline", [])
        if tl:
            tl_df = pd.DataFrame(
                [
                    {
                        "Timestamp": item["timestamp"][:19],
                        "Source": item["source"],
                        "Severity": item["severity"],
                        "Data Type": item["data_source"],
                        "Event": item["event"],
                    }
                    for item in tl
                ]
            )
            st.dataframe(tl_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No timeline entries recorded.")

    with tab3:
        st.markdown("##### Correlated System Events")
        if inc.get("correlated_events"):
            for ev in inc["correlated_events"]:
                st.markdown(f"- {ev}")
        else:
            st.caption("No correlated system events in this window.")

        st.markdown("##### Supporting Read-Only Logs")
        logs = inc.get("related_logs", [])
        if logs:
            lines = [
                html.escape(f"[{l['timestamp']}] [{l['data_source']}] [{l['level']}] {l['service']}: {l['message']}")
                for l in logs
            ]
            st.markdown(f'<div class="rc-log-box">{"<br>".join(lines)}</div>', unsafe_allow_html=True)
        else:
            st.caption("No log entries retrieved for this incident.")

    with tab4:
        execs = inc.get("agent_executions", [])
        if execs:
            ex_df = pd.DataFrame(
                [
                    {
                        "Agent": ex["agent_name"],
                        "Status": ex["execution_status"].upper(),
                        "Duration (ms)": ex["duration_ms"],
                        "Timestamp": ex["execution_timestamp"][:19],
                        "Findings": ex["findings"],
                    }
                    for ex in execs
                ]
            )
            st.dataframe(ex_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No agent trace attached.")
