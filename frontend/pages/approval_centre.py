"""Level 02 Page: Approval Centre — Mandatory Human Approval Gate & complete A–K package view."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.styles.theme import get_theme_tokens


RISK_DIMENSION_KEYS = [
    ("technical_risks", "1. Technical Risk"),
    ("security_risks", "2. Security Risk"),
    ("availability_risks", "3. Availability Risk"),
    ("data_integrity_risks", "4. Data Integrity Risk"),
    ("performance_impact", "5. Performance Impact"),
    ("downtime_possibility", "6. Downtime Possibility"),
    ("business_impact", "7. Business Impact"),
    ("dependencies_and_prerequisites", "8. Dependencies & Prerequisites"),
]


def render_approval_centre(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    user = st.session_state.get("auth_user") or {}
    can_decide = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Approval Centre</h1>
            <span class="rc-page-sub">Mandatory Human Approval Gate — complete Round 2 package review, PDF export, and audit history</span>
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
        if can_decide:
            if st.button("Generate Approval Package", type="primary"):
                generated = api_client.generate_approval_package(chosen_id)
                if generated is None:
                    st.error(api_client.last_error or "Failed to generate approval package.")
                else:
                    st.rerun()
        else:
            st.caption("Viewer role has read-only access. Sign in as Engineer or Admin to generate approval packages.")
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

    # Prominent Mandatory Safety Notice (exact wording required)
    exec_state = str(pkg.get("execution_status", "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE"))
    st.markdown(
        f"""
        <div class="rc-safety-banner">
            <div class="rc-safety-banner-title">HUMAN APPROVAL REQUIRED — READ-ONLY SAFETY GATE</div>
            <div class="rc-safety-banner-meta">
                <strong>Human approval is required. RootCause AI does not execute remediation. No infrastructure changes have been applied.</strong><br>
                Execution Status: <code>{html.escape(exec_state)}</code>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    status_val = str(pkg["approval_status"])
    st_color = (
        t["success"]
        if "Approved" in status_val
        else (t["danger"] if status_val == "Rejected" else t["warning"])
    )
    ra = pkg.get("risk_assessment", {})
    overall_risk = str(ra.get("overall_risk_level", "UNKNOWN"))

    # K. Current Approval Status & Package Summary Strip
    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Package ID</div>
                <div class="rc-kpi-value">{html.escape(pkg['package_id'])}</div>
                <div class="rc-kpi-sub">Version: v{int(pkg['recommendation_version'])}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Current Status (K)</div>
                <div class="rc-kpi-value" style="color:{st_color};font-size:1.0rem;">{html.escape(status_val)}</div>
                <div class="rc-kpi-sub">Workflow stops here</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Overall Risk</div>
                <div class="rc-kpi-value">{html.escape(overall_risk)}</div>
                <div class="rc-kpi-sub">Confidence: {int(pkg['confidence_score'])}/100</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Affected Services</div>
                <div class="rc-kpi-value" style="font-size:0.95rem;">{html.escape(', '.join(pkg.get('affected_services', [])))}</div>
                <div class="rc-kpi-sub">Source: {html.escape(pkg['data_source'])}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Execution State</div>
                <div class="rc-kpi-value" style="color:{t['danger']};font-size:0.95rem;">NOT EXECUTED</div>
                <div class="rc-kpi-sub">Advisory only</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Human Approval Decision Gate (RBAC-enforced + server-side evidence safety block)
    pkg_blocked = bool(pkg.get("approval_blocked")) or any(
        bool(r.get("approval_blocked")) for r in pkg.get("recommendations", [])
    )
    block_reason = pkg.get("approval_block_reason") or next(
        (r.get("blocked_reason") for r in pkg.get("recommendations", []) if r.get("blocked_reason")),
        "Unresolved contradictory or insufficient evidence requires manual investigation.",
    )
    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Submit Human Approval Decision (Does Not Execute Infrastructure Changes)</div>', unsafe_allow_html=True)
    if pkg_blocked:
        st.error(
            f"**APPROVAL BLOCKED (Evidence Safety Policy):** {block_reason}\n\n"
            "Only **Changes Requested** or **Rejected** decisions may be recorded until evidence conflicts are resolved."
        )
    if not can_decide:
        st.caption("Viewer role has read-only access. Sign in as an Engineer or Admin to submit approval decisions.")
    elif status_val != "Pending Approval":
        st.info(
            f"Package v{int(pkg['recommendation_version'])} is finalized as **{status_val}** (`NOT EXECUTED`). "
            "Regenerate the package to create a new version if further review is needed."
        )
    else:
        allowed_decisions = (
            ["Changes Requested", "Rejected"]
            if pkg_blocked
            else ["Approved – Not Executed", "Changes Requested", "Rejected"]
        )
        with st.form("rc_approval_decision_form"):
            decision_choice = st.radio(
                "Decision",
                options=allowed_decisions,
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

    # Complete A–K Approval Package View (structured, all visible together)
    st.markdown('<div class="rc-panel"><div class="rc-panel-title">A. Incident Summary</div>', unsafe_allow_html=True)
    st.markdown(f"**Summary:** {pkg.get('incident_summary', '')}")
    det = pkg.get("detection_info", {})
    if det:
        st.caption(
            f"Detected: `{det.get('incident_timestamp', '')[:19]}` | "
            f"Severity: **{det.get('severity', '')}** | "
            f"Observed: `{det.get('observed_metric', '')}` | "
            f"Baseline: `{det.get('expected_baseline', '')}` | "
            f"Data Source: **{det.get('data_source', pkg.get('data_source', ''))}**"
        )
    st.markdown("</div>", unsafe_allow_html=True)

    col_bc1, col_bc2 = st.columns(2)
    with col_bc1:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">B. Root Cause Diagnosis</div>', unsafe_allow_html=True)
        st.write(pkg.get("root_cause_diagnosis", ""))
        st.markdown(f"**Confidence:** {int(pkg.get('confidence_score', 0))}/100")
        st.caption(pkg.get("confidence_explanation", ""))
        st.markdown("</div>", unsafe_allow_html=True)
    with col_bc2:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">C. Supporting Evidence</div>', unsafe_allow_html=True)
        evs = pkg.get("supporting_evidence", [])
        if evs:
            for ev in evs:
                st.markdown(f"- {ev}")
        else:
            st.caption("No supporting evidence attached.")
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">D. Remediation Recommendations (NOT EXECUTED)</div>', unsafe_allow_html=True)
    recs = pkg.get("recommendations", [])
    rec_by_id = {r.get("recommendation_id"): r for r in recs if r.get("recommendation_id")}
    risk_by_rec = {
        item.get("recommendation_id"): item
        for item in (ra.get("per_recommendation_risks") or [])
        if item.get("recommendation_id")
    }
    rb_by_rec = {
        rb.get("recommendation_id"): rb
        for rb in (pkg.get("per_recommendation_rollbacks") or [])
        if rb.get("recommendation_id")
    }
    vp_summary = pkg.get("validation_plan", {})
    val_metrics_str = ", ".join(vp_summary.get("metrics_to_monitor", [])) or "Manual validation required"
    if recs:
        for r in recs:
            rid = r.get("recommendation_id", "")
            matched_risk = risk_by_rec.get(rid)
            matched_rb = rb_by_rec.get(rid)
            rec_status = "BLOCKED — Manual Review Required" if r.get("approval_blocked") else status_val
            risk_label = (
                f"{matched_risk.get('overall_risk_level')} ({matched_risk.get('overall_risk_score', 'N/A')}/100)"
                if matched_risk
                else f"{r.get('risk_level', 'UNKNOWN')}"
            )
            rb_label = (
                f"`{matched_rb.get('rollback_type')}` ({'APPLICABLE' if matched_rb.get('rollback_applicable', True) else 'NOT APPLICABLE / ONE-WAY'})"
                if matched_rb
                else "No matched rollback assessment"
            )
            st.markdown(
                f"**`{rid}` [{r.get('priority', '')}] {r.get('title', '')}** "
                f"(Risk: `{risk_label}` — Status: **{rec_status}** — *NOT EXECUTED*)"
            )
            if r.get("approval_blocked") and r.get("blocked_reason"):
                st.error(f"**Blocked Reason:** {r['blocked_reason']}")
            st.markdown(f"- **Proposed Action:** {r.get('proposed_action', '')}")
            st.markdown(f"- **Expected Outcome:** {r.get('expected_outcome', '')}")
            st.markdown(f"- **Validation Criteria:** `{val_metrics_str}` ({'contains estimated/manual thresholds' if vp_summary.get('has_estimated_thresholds') else 'baseline/SLO derived'})")
            st.markdown(f"- **Matched Rollback Assessment:** {rb_label}")
            if r.get("supporting_evidence_refs"):
                st.caption(f"Evidence: {', '.join(r['supporting_evidence_refs'])}")
    else:
        st.caption("No recommendations available.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">E. Technical and Business Impact</div>', unsafe_allow_html=True)
    st.markdown(f"**Technical Impact:** {pkg.get('technical_impact_summary', '')}")
    st.markdown(f"**Business Impact:** {pkg.get('business_impact_summary', '')}")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">F. Full Eight-Dimensional Risk Assessment</div>', unsafe_allow_html=True)
    risk_score = ra.get("overall_risk_score")
    if risk_score is not None:
        st.caption(f"**Overall Risk Score:** `{risk_score}/100` (**{overall_risk}**) — {ra.get('aggregation_formula', '')}")
    risk_rows = [
        {
            "Dimension": label,
            "Severity": ra[key]["severity"],
            "Reasoning": ra[key]["reasoning"],
        }
        for key, label in RISK_DIMENSION_KEYS
        if ra.get(key)
    ]
    if risk_rows:
        st.dataframe(pd.DataFrame(risk_rows), use_container_width=True, hide_index=True)
    if ra.get("blast_radius"):
        st.caption(f"**Blast Radius:** {ra['blast_radius']}")
    st.markdown("</div>", unsafe_allow_html=True)

    col_gh1, col_gh2 = st.columns(2)
    with col_gh1:
        vp = pkg.get("validation_plan", {})
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">G. Validation Approach</div>', unsafe_allow_html=True)
        for i, s in enumerate(vp.get("validation_steps", []), start=1):
            st.markdown(f"{i}. {s}")
        st.caption(f"Observation Period: {vp.get('observation_period', '15–30 minutes')}")
        if vp.get("success_criteria"):
            st.markdown("**Success Criteria:**")
            for sc in vp["success_criteria"]:
                st.markdown(f"- {sc}")
        if vp.get("failure_criteria"):
            st.markdown("**Failure Criteria:**")
            for fc in vp["failure_criteria"]:
                st.markdown(f"- {fc}")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_gh2:
        per_rbs = pkg.get("per_recommendation_rollbacks") or []
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">H. Individual Rollback Assessments</div>', unsafe_allow_html=True)
        if not per_rbs:
            st.caption("No individual rollback assessments attached to this package.")
        for rb in per_rbs:
            rb_id = rb.get("recommendation_id") or "unlinked"
            matched_rec = rec_by_id.get(rb_id)
            rec_title = f" — {matched_rec.get('title', '')}" if matched_rec else ""
            rb_app_label = "APPLICABLE" if rb.get("rollback_applicable", True) else "NOT APPLICABLE / ONE-WAY"
            st.markdown(f"**`{rb_id}`{rec_title}** — `{rb.get('rollback_type', 'configuration_change')}` (**{rb_app_label}**)")
            st.caption(
                f"Responsible Role: **{rb.get('responsible_role', 'On-Call SRE')}** | "
                f"Recovery Time: **{rb.get('expected_recovery_time', '5–15 min')}**"
            )
            if rb.get("applicability_reason"):
                st.caption(rb["applicability_reason"])
            for i, s in enumerate(rb.get("rollback_steps", []), start=1):
                st.markdown(f"{i}. {s}")
            if rb.get("guarantee_disclaimer"):
                st.warning(rb["guarantee_disclaimer"])
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">I. Dependencies and Prerequisites</div>', unsafe_allow_html=True)
    deps = pkg.get("dependencies", [])
    if deps:
        for dep in deps:
            st.markdown(f"- {dep}")
    else:
        st.caption("No dependencies listed.")
    preconds = list(dict.fromkeys(p for r in recs for p in r.get("preconditions", [])))
    if preconds:
        st.markdown("**Preconditions:**")
        for p in preconds:
            st.markdown(f"- {p}")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">J. Approval History & Audit Trail</div>', unsafe_allow_html=True)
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
        st.info("No human approval decisions recorded yet. Package remains at **Pending Approval**.")
    st.markdown("</div>", unsafe_allow_html=True)
