"""Level 02 Page: Risk Assessment — 8-dimension risk breakdown, blast radius, and mitigations."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.sample_data import render_guided_empty_state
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


def _badge(level: str) -> str:
    lvl = str(level or "UNKNOWN").upper()
    cls = f"rc-badge-{lvl.lower()}" if lvl in {"LOW", "MEDIUM", "HIGH", "CRITICAL"} else "rc-badge-medium"
    return f'<span class="rc-badge {cls}">{html.escape(lvl)}</span>'


def render_risk_assessment(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    user = st.session_state.get("auth_user") or {}
    can_generate = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Risk & Impact Assessment</h1>
            <span class="rc-page-sub">All eight risk dimensions, overall severity, blast radius, and mitigation guidance</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        render_guided_empty_state("risk")
        st.stop()

    ids = [inc["incident_id"] for inc in incidents]
    selected_id = st.session_state.get("selected_incident_id")
    idx = ids.index(selected_id) if selected_id in ids else 0
    chosen_id = st.selectbox("Select Incident", ids, index=idx, key="risk_inc_select")
    st.session_state["selected_incident_id"] = chosen_id

    pkg = api_client.get_approval_package(chosen_id)
    if not pkg:
        st.warning("No risk assessment generated for this incident yet.")
        if can_generate:
            if st.button("Generate Risk Assessment", type="primary"):
                generated = api_client.generate_approval_package(chosen_id)
                if generated is None:
                    st.error(api_client.last_error or "Failed to generate risk assessment.")
                else:
                    st.rerun()
        else:
            st.caption("Viewer role has read-only access. Sign in as Engineer or Admin to generate assessments.")
        return

    ra = pkg.get("risk_assessment", {})
    overall_agg = str(ra.get("overall_risk_level", "UNKNOWN")).upper()
    o_color = t["danger"] if overall_agg in {"CRITICAL", "HIGH"} else (t["warning"] if overall_agg == "MEDIUM" else t["success"])

    # Aggregate Overview Strip
    agg_score = ra.get("overall_risk_score")
    score_display = f"{agg_score}/100" if agg_score is not None else "N/A"
    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Overall Risk Level</div>
                <div class="rc-kpi-value" style="color:{o_color};">{html.escape(overall_agg)}</div>
                <div class="rc-kpi-sub">Score: {html.escape(score_display)} (8-dim formula)</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Dimensions Evaluated</div>
                <div class="rc-kpi-value">8 / 8</div>
                <div class="rc-kpi-sub">Mandatory Round 2 coverage</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Recommendations Assessed</div>
                <div class="rc-kpi-value">{len(ra.get('per_recommendation_risks') or [])}</div>
                <div class="rc-kpi-sub">Package v{int(pkg.get('recommendation_version', 1))}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Uncertainty Flag</div>
                <div class="rc-kpi-value" style="font-size:1.0rem;">{'MANUAL REVIEW' if ra.get('uncertain') else 'CLEAR'}</div>
                <div class="rc-kpi-sub">No fabricated scores</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Execution State</div>
                <div class="rc-kpi-value" style="font-size:0.95rem;">NOT EXECUTED</div>
                <div class="rc-kpi-sub">Read-only evaluation</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if ra.get("aggregation_formula"):
        st.caption(f"**Aggregation Formula:** {ra['aggregation_formula']}")

    if ra.get("uncertain"):
        st.warning(f"**Uncertain Assessment — Manual Review Required:** {ra.get('uncertainty_reason', '')}")

    # Aggregate 8-Dimension Table
    st.markdown('<div class="rc-panel"><div class="rc-panel-title"><span>Aggregate 8-Dimension Risk Matrix</span>' + _badge(overall_agg) + '</div>', unsafe_allow_html=True)
    if ra.get("blast_radius"):
        st.markdown(f"**Blast Radius:** {ra['blast_radius']}")
    agg_rows = []
    for key, label in RISK_DIMENSION_KEYS:
        d = ra.get(key)
        if d:
            agg_rows.append(
                {
                    "Dimension": label,
                    "Severity": d.get("severity", "UNKNOWN"),
                    "Reasoning": d.get("reasoning", ""),
                }
            )
    if agg_rows:
        st.dataframe(pd.DataFrame(agg_rows), use_container_width=True, hide_index=True)
    if ra.get("mitigation_suggestions"):
        st.markdown("**Aggregate Mitigation Recommendations:**")
        for m in ra["mitigation_suggestions"]:
            st.markdown(f"- {m}")
    st.markdown("</div>", unsafe_allow_html=True)

    # Per-Recommendation Risk Details
    per_recs = ra.get("per_recommendation_risks") or []
    if per_recs:
        st.markdown("##### Per-Recommendation Risk Breakdown")
        for item in per_recs:
            title = item.get("recommendation_title", "Recommendation")
            rec_id = item.get("recommendation_id", "")
            overall = str(item.get("overall_risk_level", "UNKNOWN")).upper()
            st.markdown(
                f"""
                <div class="rc-panel">
                    <div class="rc-panel-title">
                        <span><code>{html.escape(str(rec_id))}</code> — {html.escape(title)}</span>
                        {_badge(overall)}
                    </div>
                """,
                unsafe_allow_html=True,
            )
            if item.get("uncertain"):
                st.warning(f"**Uncertain Assessment:** {item.get('uncertainty_reason', '')}")
            if item.get("blast_radius"):
                st.markdown(f"**Blast Radius:** {item['blast_radius']}")

            rows = [
                {
                    "Dimension": label,
                    "Severity": item[key]["severity"],
                    "Reasoning": item[key]["reasoning"],
                }
                for key, label in RISK_DIMENSION_KEYS
                if item.get(key)
            ]
            if rows:
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            if item.get("mitigation_suggestions"):
                st.markdown("**Mitigation Recommendations:**")
                for m in item["mitigation_suggestions"]:
                    st.markdown(f"- {m}")
            st.markdown("</div>", unsafe_allow_html=True)
