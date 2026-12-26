"""Level 02 Page: Validation & Rollback — pre-change baseline, validation steps, and recovery plan."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.sample_data import render_guided_empty_state


def render_validation_rollback(theme_mode: Literal["light", "dark"] = "dark") -> None:
    user = st.session_state.get("auth_user") or {}
    can_generate = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Validation & Rollback Plan</h1>
            <span class="rc-page-sub">Structured verification criteria and recovery procedures (planning only — never executed against infrastructure)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        render_guided_empty_state("val_rb")
        st.stop()

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    idx = ids.index(selected_id) if selected_id in ids else 0
    chosen_id = st.selectbox("Select Incident", ids, index=idx, key="val_inc_select")
    st.session_state["selected_incident_id"] = chosen_id

    pkg = api_client.get_approval_package(chosen_id)
    if not pkg:
        st.warning("No validation or rollback plan generated for this incident yet.")
        if can_generate:
            if st.button("Generate Validation & Rollback Plan", type="primary"):
                generated = api_client.generate_approval_package(chosen_id)
                if generated is None:
                    st.error(api_client.last_error or "Failed to generate validation and rollback plan.")
                else:
                    st.rerun()
        else:
            st.caption("Viewer role has read-only access. Sign in as Engineer or Admin to generate plans.")
        return

    vp = pkg.get("validation_plan", {})
    rp = pkg.get("rollback_plan", {})

    st.markdown(
        f"""
        <div class="rc-safety-banner">
            <div class="rc-safety-banner-title">READ-ONLY PLANNING MODE — NO VALIDATION OR ROLLBACK ACTIONS EXECUTED</div>
            <div class="rc-safety-banner-meta">
                These checklists are prepared for human review prior to any approved maintenance window.
                Execution Status: <code>{html.escape(pkg.get('execution_status', 'NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE'))}</code>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_v, col_r = st.columns(2)

    with col_v:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title"><span>Validation Plan</span><span class="rc-badge rc-badge-low">READ-ONLY</span></div>', unsafe_allow_html=True)

        st.markdown("**Current Baseline (Pre-Remediation):**")
        baseline = vp.get("pre_remediation_baseline", {})
        if baseline:
            st.dataframe(
                pd.DataFrame([{"Metric": k, "Baseline Value": str(v)} for k, v in baseline.items()]),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No baseline measurements available.")

        st.markdown("**Expected Measurements (Post-Remediation):**")
        expected = vp.get("expected_measurements", {})
        if expected:
            st.dataframe(
                pd.DataFrame([{"Metric": k, "Expected Target": str(v)} for k, v in expected.items()]),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No expected targets specified.")

        if vp.get("has_estimated_thresholds"):
            st.warning("Some thresholds are proposed estimates requiring human review due to missing baseline history.")

        st.markdown("**Threshold Sources & Calculation:**")
        ts_list = vp.get("threshold_sources", [])
        if ts_list:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Metric": ts.get("metric", ""),
                            "Direction": ts.get("direction", "unknown"),
                            "Success": ts.get("success_threshold", ""),
                            "Failure": ts.get("failure_threshold", ""),
                            "Source": ts.get("data_source", ""),
                            "Calculation": ts.get("calculation", ""),
                        }
                        for ts in ts_list
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No threshold provenance recorded.")

        st.markdown("**Validation Steps:**")
        for i, step in enumerate(vp.get("validation_steps", []), start=1):
            st.markdown(f"{i}. {step}")

        st.markdown("**Required Metrics to Monitor:**")
        metrics_list = vp.get("metrics_to_monitor", [])
        st.code(", ".join(metrics_list) if metrics_list else "None listed")

        st.markdown("**Success Criteria:**")
        for sc in vp.get("success_criteria", []):
            st.markdown(f"- {sc}")

        st.markdown("**Failure Criteria:**")
        for fc in vp.get("failure_criteria", []):
            st.markdown(f"- {fc}")

        if vp.get("post_remediation_verification"):
            st.markdown("**Post-Remediation Verification:**")
            for pv in vp["post_remediation_verification"]:
                st.markdown(f"- {pv}")

        st.info(f"**Observation Period:** {vp.get('observation_period', '15–30 minutes')}")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_r:
        per_rbs = pkg.get("per_recommendation_rollbacks") or []
        rec_by_id = {
            r.get("recommendation_id"): r
            for r in pkg.get("recommendations", [])
            if r.get("recommendation_id")
        }
        st.markdown('<div class="rc-panel"><div class="rc-panel-title"><span>Individual Rollback Assessments</span></div>', unsafe_allow_html=True)
        if not per_rbs:
            st.caption("No individual rollback assessments attached to this package.")
        for rb in per_rbs:
            rb_id = rb.get("recommendation_id") or "unlinked"
            matched_rec = rec_by_id.get(rb_id)
            rec_title = f" — {matched_rec.get('title', '')}" if matched_rec else ""
            rb_applicable = rb.get("rollback_applicable", True)
            rb_label = "APPLICABLE" if rb_applicable else "NOT APPLICABLE / ONE-WAY"
            rb_badge = "rc-badge-low" if rb_applicable else "rc-badge-medium"
            st.markdown(
                f'<div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;">'
                f'<strong><code>{html.escape(str(rb_id))}</code>{html.escape(rec_title)} &nbsp;({html.escape(str(rb.get("rollback_type", "configuration_change")))})</strong>'
                f'<span class="rc-badge {rb_badge}">{rb_label}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if rb.get("applicability_reason"):
                st.info(rb["applicability_reason"])
            st.warning(rb.get("guarantee_disclaimer", "Rollback is NOT guaranteed."))

            st.markdown(
                f"""
                <div class="rc-kv-row"><span class="rc-kv-key">Artifact / Config to Restore</span><span class="rc-kv-val">{html.escape(str(rb.get('artifact_to_restore', 'Verify before change')))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Responsible Role</span><span class="rc-kv-val">{html.escape(str(rb.get('responsible_role', 'On-Call SRE')))}</span></div>
                <div class="rc-kv-row"><span class="rc-kv-key">Expected Recovery Time</span><span class="rc-kv-val">{html.escape(str(rb.get('expected_recovery_time', '5–15 minutes')))}</span></div>
                """,
                unsafe_allow_html=True,
            )

            st.markdown("**Trigger Conditions:**")
            for tc in rb.get("trigger_conditions", []):
                st.markdown(f"- {tc}")

            st.markdown("**Rollback Steps:**")
            for i, step in enumerate(rb.get("rollback_steps", []), start=1):
                st.markdown(f"{i}. {step}")

            st.markdown("**Prerequisites:**")
            for pre in rb.get("recovery_prerequisites", []):
                st.markdown(f"- {pre}")

            st.markdown("**Backup Requirements:**")
            for bkp in rb.get("backup_requirements", []):
                st.markdown(f"- {bkp}")

            st.markdown("**Rollback Validation:**")
            for i, rv in enumerate(rb.get("rollback_validation", []), start=1):
                st.markdown(f"{i}. {rv}")

            st.markdown("**Remaining / Rollback Risks:**")
            for rr in rb.get("rollback_risks", []):
                st.markdown(f"- {rr}")

            if rb.get("manual_recovery_requirements"):
                st.markdown("**Manual Recovery Requirements:**")
                for mr in rb["manual_recovery_requirements"]:
                    st.markdown(f"- {mr}")
            st.divider()
        st.markdown("</div>", unsafe_allow_html=True)
