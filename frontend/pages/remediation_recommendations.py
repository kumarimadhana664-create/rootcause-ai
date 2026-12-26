"""Level 02 Page: Remediation Recommendations — corrective actions, risks, and impact."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.sample_data import render_guided_empty_state
from frontend.styles.theme import get_theme_tokens


def render_remediation_recommendations(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    user = st.session_state.get("auth_user") or {}
    can_generate = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Remediation Recommendations</h1>
            <span class="rc-page-sub">Evidence-linked corrective actions, impact, dependencies, and risks (advisory only — NOT executed)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        render_guided_empty_state("remediation")
        st.stop()

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    idx = ids.index(selected_id) if selected_id in ids else 0
    chosen_id = st.selectbox("Select Incident", ids, index=idx, key="rem_inc_select")
    st.session_state["selected_incident_id"] = chosen_id

    pkg = api_client.get_approval_package(chosen_id)
    if not pkg:
        st.warning("No remediation package generated for this incident yet.")
        if can_generate:
            if st.button("Generate Level 2 Remediation & Approval Package", type="primary"):
                generated = api_client.generate_approval_package(chosen_id)
                if generated is None:
                    st.error(api_client.last_error or "Failed to generate remediation package.")
                else:
                    st.rerun()
        else:
            st.caption("Viewer role has read-only access. Sign in as Engineer or Admin to generate packages.")
        return

    st.markdown(
        f"""
        <div class="rc-safety-banner">
            <div class="rc-safety-banner-title">HUMAN APPROVAL REQUIRED — NOT EXECUTED</div>
            <div class="rc-safety-banner-meta">
                {html.escape(pkg.get('human_approval_banner', 'No infrastructure changes have been applied.'))}<br>
                Execution Status: <code>{html.escape(pkg.get('execution_status', 'NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE'))}</code>
                &nbsp;|&nbsp; Linked Incident: <code>{html.escape(chosen_id)}</code>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    recs = pkg.get("recommendations", [])
    ra_data = pkg.get("risk_assessment", {})
    risk_by_rec = {
        item.get("recommendation_id"): item
        for item in (ra_data.get("per_recommendation_risks") or [])
        if item.get("recommendation_id")
    }
    rb_by_rec = {
        rb.get("recommendation_id"): rb
        for rb in (pkg.get("per_recommendation_rollbacks") or [])
        if rb.get("recommendation_id")
    }
    vp_data = pkg.get("validation_plan", {})
    pkg_status = str(pkg.get("approval_status", "Pending Approval"))
    for idx_r, rec in enumerate(recs, start=1):
        rec_id = rec.get("recommendation_id", f"REC-{idx_r}")
        matched_risk = risk_by_rec.get(rec_id)
        matched_rb = rb_by_rec.get(rec_id)
        risk = str((matched_risk or {}).get("overall_risk_level") or rec.get("risk_level", "MEDIUM")).upper()
        badge_cls = f"rc-badge-{risk.lower()}" if risk in {"LOW", "MEDIUM", "HIGH", "CRITICAL"} else "rc-badge-medium"
        rec_status = "BLOCKED — Manual Review Required" if rec.get("approval_blocked") else pkg_status
        st.markdown(
            f"""
            <div class="rc-panel">
                <div class="rc-panel-title">
                    <span>#{idx_r} &nbsp;<code>{html.escape(str(rec_id))}</code> &nbsp;[{html.escape(str(rec.get('priority', 'P1')))}] — {html.escape(str(rec.get('title', '')))}</span>
                    <span class="rc-badge {badge_cls}">Risk: {html.escape(risk)}</span>
                </div>
                <div class="rc-kv-row"><span class="rc-kv-key">Execution State</span><span class="rc-kv-val" style="color:{t['danger']};font-weight:600;">NOT EXECUTED (Advisory Only)</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Approval Status</span><span class="rc-kv-val">{html.escape(rec_status)}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Linked Incident</span><span class="rc-kv-val">{html.escape(chosen_id)} (v{int(rec.get('version', pkg.get('recommendation_version', 1)))})</span></div>
            """,
            unsafe_allow_html=True,
        )
        if matched_rb:
            rb_app = "APPLICABLE" if matched_rb.get("rollback_applicable", True) else "NOT APPLICABLE / ONE-WAY"
            st.markdown(
                f"**Matched Rollback (`{rec_id}`):** `{matched_rb.get('rollback_type', 'configuration_change')}` — "
                f"**{rb_app}** ({matched_rb.get('responsible_role', 'On-Call SRE')})"
            )
        val_metrics = ", ".join(vp_data.get("metrics_to_monitor", [])) or "Manual validation required"
        st.markdown(
            f"**Validation Criteria:** `{val_metrics}` "
            f"({'estimated/manual thresholds present' if vp_data.get('has_estimated_thresholds') else 'baseline/SLO derived'})"
        )
        st.markdown(f"**Proposed Action:** {rec.get('proposed_action', 'N/A')}")
        st.markdown(f"**Reason for Recommendation:** {rec.get('problem_addressed', 'N/A')}")
        if rec.get("why_appropriate"):
            st.markdown(f"**Why Appropriate:** {rec['why_appropriate']}")

        st.markdown(f"**Expected Technical Impact:** {rec.get('technical_explanation', 'N/A')} — *Outcome:* {rec.get('expected_outcome', 'N/A')}")
        st.markdown(f"**Expected Business Impact:** {rec.get('business_impact', 'N/A')}")
        st.markdown(f"**Operational Impact:** {rec.get('operational_impact', 'N/A')}")

        if rec.get("approval_blocked"):
            st.error(
                f"**APPROVAL BLOCKED (Unresolved Evidence Issue):** "
                f"{rec.get('blocked_reason') or 'Actionable remediation is blocked pending manual investigation.'}"
            )
        elif rec.get("requires_manual_investigation"):
            st.warning("Manual investigation required — available evidence is insufficient for automated configuration recommendations.")

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Supporting Evidence:**")
            refs = rec.get("supporting_evidence_refs", [])
            if refs:
                for ref in refs:
                    st.markdown(f"- {ref}")
            else:
                st.caption("No explicit evidence references attached.")

            st.markdown("**Dependencies & Required Resources:**")
            deps = list(dict.fromkeys(list(rec.get("dependencies", [])) + list(rec.get("required_resources", []))))
            if deps:
                for dep in deps:
                    st.markdown(f"- {dep}")
            else:
                st.caption("No dependencies listed.")

        with c2:
            st.markdown("**Potential Side Effects:**")
            side_effects = rec.get("potential_side_effects", [])
            if side_effects:
                for se in side_effects:
                    st.markdown(f"- {se}")
            else:
                st.caption("None identified.")

            st.markdown("**Preconditions:**")
            preconds = rec.get("preconditions", [])
            if preconds:
                for pre in preconds:
                    st.markdown(f"- {pre}")
            else:
                st.caption("None specified.")

        with st.expander("Verified Facts, AI Hypotheses & Assumptions"):
            st.markdown("**Confirmed / Verified Facts:**")
            for f in rec.get("verified_facts", []):
                st.markdown(f"- {f}")
            st.markdown("**AI Hypotheses (Unverified — Not Confirmed Fact):**")
            for h in rec.get("ai_hypotheses", []):
                st.markdown(f"- {h}")
            if rec.get("assumptions"):
                st.markdown("**Assumptions:**")
                for a in rec["assumptions"]:
                    st.markdown(f"- {a}")
        st.markdown("</div>", unsafe_allow_html=True)

    ra = pkg.get("risk_assessment", {})
    if ra:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">8-Dimension Risk Summary</div>', unsafe_allow_html=True)
        dims = [
            ra.get("technical_risks"),
            ra.get("security_risks"),
            ra.get("availability_risks"),
            ra.get("data_integrity_risks"),
            ra.get("performance_impact"),
            ra.get("downtime_possibility"),
            ra.get("business_impact"),
            ra.get("dependencies_and_prerequisites"),
        ]
        rows = [
            {"Dimension": d["category"], "Severity": d["severity"], "Reasoning": d["reasoning"]}
            for d in dims
            if d
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.markdown("</div>", unsafe_allow_html=True)
