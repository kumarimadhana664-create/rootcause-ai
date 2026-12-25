"""Level 02 Page: Approval Centre — Human Approval Gate, 18-section package, PDF export & decision history."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.styles.theme import get_theme_tokens


def render_approval_centre(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    user = st.session_state.get("auth_user") or {}
    can_decide = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Approval Centre</h1>
            <span class="rc-page-sub">Mandatory Human Approval Gate — review complete package, export PDF, and record decision</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        st.info("No incidents or approval packages available yet. Run an investigation from **Main Dashboard** first.")
        return

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    idx = ids.index(selected_id) if selected_id in ids else 0

    col_sel, col_pdf = st.columns([3.0, 1.0])
    with col_sel:
        chosen_id = st.selectbox("Select Incident Approval Package", ids, index=idx, key="app_inc_select")
        st.session_state["selected_incident_id"] = chosen_id

    pkg = api_client.get_approval_package(chosen_id)
    if not pkg:
        st.warning("Approval package not generated yet for this incident.")
        if can_decide and st.button("Generate Approval Package", type="primary"):
            api_client.generate_approval_package(chosen_id)
            st.rerun()
        return

    with col_pdf:
        st.write("")
        pdf_bytes = api_client.get_approval_package_pdf_bytes(chosen_id)
        if pdf_bytes:
            st.download_button(
                label="Download Approval PDF",
                data=pdf_bytes,
                file_name=f"{chosen_id}_approval_package.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

    # Highly visible mandatory human approval gate banner
    st.error(
        "**Human approval required. This platform does not execute remediation. "
        "No infrastructure changes have been applied.** "
        f"(`{pkg.get('execution_status', 'NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE')}`)"
    )

    status_val = pkg["approval_status"]
    st_color = (
        t["success"]
        if "Approved" in status_val
        else (t["danger"] if status_val == "Rejected" else t["warning"])
    )

    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Package ID</div>
                <div class="rc-kpi-value">{html.escape(pkg['package_id'])}</div>
                <div class="rc-kpi-sub">Version: v{int(pkg['recommendation_version'])}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Approval Status</div>
                <div class="rc-kpi-value" style="color:{st_color};font-size:1.0rem;">{html.escape(status_val)}</div>
                <div class="rc-kpi-sub">Human gate active</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Overall Risk</div>
                <div class="rc-kpi-value">{html.escape(pkg['risk_assessment']['overall_risk_level'])}</div>
                <div class="rc-kpi-sub">Confidence: {int(pkg['confidence_score'])}/100</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Affected Services</div>
                <div class="rc-kpi-value" style="font-size:1.0rem;">{html.escape(', '.join(pkg.get('affected_services', [])))}</div>
                <div class="rc-kpi-sub">Source: {html.escape(pkg['data_source'])}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Execution State</div>
                <div class="rc-kpi-value" style="font-size:0.9rem;">NO EXECUTION</div>
                <div class="rc-kpi-sub">Advisory only</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Human decision controls (RBAC-enforced)
    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Submit Human Approval Decision</div>', unsafe_allow_html=True)
    if not can_decide:
        st.caption("Viewer role has read-only access. Sign in as an Engineer or Admin to submit approval decisions.")
    else:
        with st.form("rc_approval_decision_form"):
            decision_choice = st.radio(
                "Decision",
                options=["Approved – Not Executed", "Changes Requested", "Rejected"],
                horizontal=True,
            )
            comments = st.text_area(
                "Approver Comments (required when rejecting or requesting changes)",
                placeholder="Document technical review notes, change window conditions, or reasons...",
            )
            submitted = st.form_submit_button("Record Decision (Does Not Execute)", type="primary")
            if submitted:
                ok, res = api_client.submit_approval_decision(chosen_id, decision_choice, comments)
                if ok:
                    st.success(f"Recorded decision: {decision_choice}. Zero infrastructure changes were executed.")
                    st.rerun()
                else:
                    st.error(str(res))
    st.markdown("</div>", unsafe_allow_html=True)

    # Complete Package Details
    tab_sum, tab_rec, tab_vr, tab_hist = st.tabs(
        ["Package Summary & Diagnosis", "Recommendations & Risk", "Validation & Rollback", "Approval History & Audit"]
    )
    with tab_sum:
        st.markdown(f"**Incident Summary:** {pkg['incident_summary']}")
        st.markdown(f"**Root Cause Diagnosis:** {pkg['root_cause_diagnosis']}")
        st.markdown(f"**Confidence:** {pkg['confidence_score']}/100 — {pkg['confidence_explanation']}")
        st.markdown("**Supporting Evidence:**")
        for ev in pkg.get("supporting_evidence", []):
            st.markdown(f"- {ev}")
        st.markdown("**Dependencies:**")
        for dep in pkg.get("dependencies", []):
            st.markdown(f"- {dep}")

    with tab_rec:
        for r in pkg.get("recommendations", []):
            st.markdown(f"#### [{r['priority']}] {r['title']} (Risk: {r['risk_level']})")
            st.write(r["proposed_action"])
            st.caption(f"Expected Outcome: {r['expected_outcome']}")
        st.markdown(f"**Business Impact:** {pkg.get('business_impact_summary', '')}")
        st.markdown(f"**Technical Impact:** {pkg.get('technical_impact_summary', '')}")

    with tab_vr:
        st.markdown("**Validation Steps:**")
        for s in pkg.get("validation_plan", {}).get("validation_steps", []):
            st.markdown(f"- {s}")
        st.markdown("**Rollback Steps:**")
        for s in pkg.get("rollback_plan", {}).get("rollback_steps", []):
            st.markdown(f"- {s}")
        st.warning(pkg.get("rollback_plan", {}).get("guarantee_disclaimer", ""))

    with tab_hist:
        st.caption(pkg.get("audit_trail_summary", ""))
        history = pkg.get("decision_history", [])
        if history:
            df_hist = pd.DataFrame(
                [
                    {
                        "Decision ID": d["decision_id"],
                        "Timestamp": d["timestamp"][:19],
                        "Version": f"v{d['recommendation_version']}",
                        "Previous": d["previous_status"],
                        "Decision": d["new_status"],
                        "Approver": f"{d['approver_name']} ({d['approver_role']})",
                        "Comments": d["comments"],
                        "Execution Notice": d["execution_blocked_notice"],
                    }
                    for d in reversed(history)
                ]
            )
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
        else:
            st.info("No human approval decisions recorded yet for this package.")
