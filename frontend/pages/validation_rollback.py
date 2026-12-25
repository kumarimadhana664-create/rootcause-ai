"""Level 02 Page: Validation & Rollback — pre-change baseline, validation checklist, and rollback plan."""

from __future__ import annotations

from typing import Literal

import streamlit as st

from frontend.api_client import api_client


def render_validation_rollback(theme_mode: Literal["light", "dark"] = "dark") -> None:
    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Validation & Rollback Plan</h1>
            <span class="rc-page-sub">Pre-remediation baseline, verification checklist, success/failure criteria, and recovery plan</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        st.info("No diagnosed incidents available yet. Run an investigation first.")
        return

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    idx = ids.index(selected_id) if selected_id in ids else 0
    chosen_id = st.selectbox("Select Incident", ids, index=idx, key="val_inc_select")
    st.session_state["selected_incident_id"] = chosen_id

    pkg = api_client.get_approval_package(chosen_id)
    if not pkg:
        st.warning("No validation or rollback plan generated for this incident yet.")
        if st.button("Generate Validation & Rollback Plan", type="primary"):
            api_client.generate_approval_package(chosen_id)
            st.rerun()
        return

    vp = pkg.get("validation_plan", {})
    rp = pkg.get("rollback_plan", {})

    col_v, col_r = st.columns(2)

    with col_v:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Validation Strategy</div>', unsafe_allow_html=True)
        st.markdown("**Pre-Remediation Baseline:**")
        st.json(vp.get("pre_remediation_baseline", {}))

        if vp.get("expected_measurements"):
            st.markdown("**Expected Measurements:**")
            st.json(vp["expected_measurements"])

        if vp.get("has_estimated_thresholds"):
            st.warning("Some thresholds are proposed estimates requiring human review due to missing baseline history.")

        if vp.get("threshold_sources"):
            st.markdown("**Threshold Data Sources:**")
            for ts in vp["threshold_sources"]:
                st.caption(f"• `{ts['metric']}`: success `{ts['success_threshold']}`, failure `{ts['failure_threshold']}` (source: `{ts['data_source']}`)")

        st.markdown("**Validation Steps:**")
        for step in vp.get("validation_steps", []):
            st.markdown(f"- {step}")

        st.markdown("**Metrics to Monitor:**")
        st.code(", ".join(vp.get("metrics_to_monitor", [])))

        st.markdown("**Success Criteria:**")
        for sc in vp.get("success_criteria", []):
            st.markdown(f"- {sc}")

        st.markdown("**Failure Criteria:**")
        for fc in vp.get("failure_criteria", []):
            st.markdown(f"- {fc}")

        st.markdown("**Post-Remediation Verification:**")
        for pv in vp.get("post_remediation_verification", []):
            st.markdown(f"- {pv}")

        st.caption(f"Suggested Observation Period: **{vp.get('observation_period', '15–30 minutes')}**")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_r:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Rollback Plan</div>', unsafe_allow_html=True)
        st.warning(rp.get("guarantee_disclaimer", "Rollback is NOT guaranteed."))
        st.markdown(f"**Artifact / Config to Restore:** `{rp.get('artifact_to_restore', 'Verify before change')}`")
        st.markdown(f"**Responsible Role:** `{rp.get('responsible_role', 'On-Call SRE')}`")

        st.markdown("**Trigger Conditions:**")
        for tc in rp.get("trigger_conditions", []):
            st.markdown(f"- {tc}")

        st.markdown("**Rollback Steps:**")
        for step in rp.get("rollback_steps", []):
            st.markdown(f"- {step}")

        st.markdown("**Recovery Prerequisites:**")
        for pre in rp.get("recovery_prerequisites", []):
            st.markdown(f"- {pre}")

        st.markdown("**Backup / Snapshot Requirements:**")
        for bkp in rp.get("backup_requirements", []):
            st.markdown(f"- {bkp}")

        st.markdown(f"**Expected Recovery Time:** `{rp.get('expected_recovery_time', '5–15 minutes')}`")

        st.markdown("**Rollback Validation:**")
        for rv in rp.get("rollback_validation", []):
            st.markdown(f"- {rv}")

        st.markdown("**Potential Rollback Risks:**")
        for rr in rp.get("rollback_risks", []):
            st.markdown(f"- {rr}")
        st.markdown("</div>", unsafe_allow_html=True)
