"""Page 6: Reports — historical diagnostic reports, PDF downloads, and CSV exports."""

from __future__ import annotations

from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client


def render_reports(theme_mode: Literal["light", "dark"] = "light") -> None:
    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Diagnostic Reports & Export</h1>
            <span class="rc-page-sub">Download audit-ready PDF incident reports and export full incident history as CSV</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        st.info("No diagnostic reports are available yet. Run an incident investigation first.")
        return

    col1, col2 = st.columns([2.5, 1.0])
    with col1:
        st.markdown(f"**{len(incidents)}** investigated incident report(s) stored in local SQLite history.")
    with col2:
        csv_text = api_client.get_incidents_csv_text()
        st.download_button(
            label="Export All Incidents (CSV)",
            data=csv_text.encode("utf-8"),
            file_name="rootcause_incidents.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Investigation Report Archive</div>', unsafe_allow_html=True)
    df = pd.DataFrame(
        [
            {
                "Incident ID": i["incident_id"],
                "Timestamp": i["incident_timestamp"][:19],
                "Severity": i["severity"],
                "Affected Service": i["affected_service"],
                "Probable Root Cause": i["probable_root_cause"],
                "Confidence": f"{i['confidence_score']}/100",
                "Source": i["data_source"],
            }
            for i in incidents
        ]
    )
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Preview & Download Individual Report</div>', unsafe_allow_html=True)
    ids = [i["incident_id"] for i in incidents]
    sel_id = st.selectbox("Select Incident Report", ids, key="reports_sel_id")
    inc = api_client.get_incident(sel_id)
    if inc:
        c_left, c_right = st.columns([2.5, 1.0])
        with c_left:
            st.markdown(f"**{inc['incident_id']} — {inc['probable_root_cause']}**")
            st.write(inc["detailed_explanation"])
            st.caption(
                f"Observed: {inc['observed_metric']} | Baseline: {inc['expected_baseline']} | "
                f"Confidence: {inc['confidence_score']}/100"
            )
        with c_right:
            pdf_bytes = api_client.get_incident_pdf_bytes(sel_id)
            if pdf_bytes:
                st.download_button(
                    label="Download PDF Report",
                    data=pdf_bytes,
                    file_name=f"{sel_id}_diagnostic_report.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                )
    st.markdown("</div>", unsafe_allow_html=True)
