"""Level 02 Page: Risk Assessment — per-recommendation risk breakdown, blast radius, and mitigations."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.styles.theme import get_theme_tokens


def render_risk_assessment(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Risk & Impact Assessment</h1>
            <span class="rc-page-sub">Per-recommendation technical, security, availability, data integrity, and business risk analysis</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        st.info("No diagnosed incidents available yet. Run an investigation from **Main Dashboard** first.")
        return

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    idx = ids.index(selected_id) if selected_id in ids else 0
    chosen_id = st.selectbox("Select Incident", ids, index=idx, key="risk_inc_select")
    st.session_state["selected_incident_id"] = chosen_id

    pkg = api_client.get_approval_package(chosen_id)
    if not pkg:
        st.warning("No risk assessment generated for this incident yet.")
        if st.button("Generate Risk Assessment", type="primary"):
            api_client.generate_approval_package(chosen_id)
            st.rerun()
        return

    ra = pkg.get("risk_assessment", {})
    per_recs = ra.get("per_recommendation_risks") or [ra]

    for item in per_recs:
        title = item.get("recommendation_title", "Aggregate Incident Risk")
        overall = item.get("overall_risk_level", "MEDIUM")
        o_color = t["danger"] if overall in {"CRITICAL", "HIGH"} else (t["warning"] if overall == "MEDIUM" else t["success"])
        st.markdown(
            f"""
            <div class="rc-panel">
                <div class="rc-panel-title">
                    {html.escape(title)}
                    <span style="float:right;color:{o_color};">Overall Risk: {html.escape(overall)}</span>
                </div>
            """,
            unsafe_allow_html=True,
        )
        if item.get("uncertain"):
            st.warning(f"**Uncertain Assessment — Manual Review Required:** {item.get('uncertainty_reason', '')}")
        if item.get("blast_radius"):
            st.markdown(f"**Blast Radius:** {item['blast_radius']}")

        dims = [
            item.get("technical_risks"),
            item.get("security_risks"),
            item.get("availability_risks"),
            item.get("data_integrity_risks"),
            item.get("performance_impact"),
            item.get("downtime_possibility"),
            item.get("business_impact"),
            item.get("dependencies_and_prerequisites"),
        ]
        rows = [
            {"Dimension": d["category"], "Severity": d["severity"], "Reasoning": d["reasoning"]}
            for d in dims
            if d
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        if item.get("mitigation_suggestions"):
            st.markdown("**Risk Mitigation Suggestions:**")
            for m in item["mitigation_suggestions"]:
                st.markdown(f"- {m}")
        st.markdown("</div>", unsafe_allow_html=True)
