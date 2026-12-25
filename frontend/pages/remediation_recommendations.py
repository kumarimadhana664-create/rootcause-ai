"""Level 02 Page: Remediation Recommendations — corrective actions, risks, and impact."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.styles.theme import get_theme_tokens


def render_remediation_recommendations(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Remediation Recommendations</h1>
            <span class="rc-page-sub">Evidence-linked corrective actions, risk levels, and technical/business impact (advisory only)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        st.info("No diagnosed incidents available yet. Run a 5-agent investigation from **Main Dashboard** first.")
        return

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    idx = ids.index(selected_id) if selected_id in ids else 0
    chosen_id = st.selectbox("Select Incident", ids, index=idx, key="rem_inc_select")
    st.session_state["selected_incident_id"] = chosen_id

    pkg = api_client.get_approval_package(chosen_id)
    if not pkg:
        st.warning("No remediation package generated for this incident yet.")
        if st.button("Generate Level 2 Remediation & Approval Package", type="primary"):
            pkg = api_client.generate_approval_package(chosen_id)
            st.rerun()
        return

    st.info(f"**{pkg.get('human_approval_banner', 'HUMAN APPROVAL REQUIRED – NO CHANGES HAVE BEEN APPLIED.')}**")

    recs = pkg.get("recommendations", [])
    for idx_r, rec in enumerate(recs, start=1):
        risk = rec.get("risk_level", "MEDIUM")
        risk_color = t["danger"] if risk in {"CRITICAL", "HIGH"} else (t["warning"] if risk == "MEDIUM" else t["success"])
        st.markdown(
            f"""
            <div class="rc-panel">
                <div class="rc-panel-title">
                    Recommendation #{idx_r} [{html.escape(rec['priority'])}] — {html.escape(rec['title'])}
                    <span style="float:right;color:{risk_color};">Risk: {html.escape(risk)}</span>
                </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(f"**Problem Addressed:** {rec['problem_addressed']}")
        st.markdown(f"**Proposed Corrective Action:** {rec['proposed_action']}")
        st.markdown(f"**Technical Explanation:** {rec['technical_explanation']}")
        if rec.get("why_appropriate"):
            st.markdown(f"**Why Appropriate:** {rec['why_appropriate']}")
        st.markdown(f"**Expected Outcome:** {rec['expected_outcome']}")
        if rec.get("requires_manual_investigation"):
            st.warning("Manual investigation required — available evidence is insufficient for automated configuration recommendations.")

        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**Business Impact:** {rec['business_impact']}")
            st.markdown(f"**Operational Impact:** {rec['operational_impact']}")
            st.markdown("**Required Resources & Dependencies:**")
            for dep in rec.get("required_resources", []):
                st.markdown(f"- {dep}")
        with c2:
            st.markdown("**Potential Side Effects:**")
            for se in rec.get("potential_side_effects", []):
                st.markdown(f"- {se}")
            st.markdown("**Preconditions:**")
            for pre in rec.get("preconditions", []):
                st.markdown(f"- {pre}")

        with st.expander("Verified Facts, AI Hypotheses & Assumptions"):
            st.markdown("**Verified Facts:**")
            for f in rec.get("verified_facts", []):
                st.markdown(f"- {f}")
            st.markdown("**AI Hypotheses (Unverified):**")
            for h in rec.get("ai_hypotheses", []):
                st.markdown(f"- {h}")
            if rec.get("assumptions"):
                st.markdown("**Assumptions:**")
                for a in rec["assumptions"]:
                    st.markdown(f"- {a}")
            st.markdown("**Linked Supporting Evidence:**")
            for ref in rec.get("supporting_evidence_refs", []):
                st.markdown(f"- {ref}")
        st.markdown("</div>", unsafe_allow_html=True)

    ra = pkg.get("risk_assessment", {})
    if ra:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">8-Dimension Risk & Impact Assessment</div>', unsafe_allow_html=True)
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
            {"Category": d["category"], "Severity": d["severity"], "Reasoning": d["reasoning"]}
            for d in dims
            if d
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.markdown("</div>", unsafe_allow_html=True)
