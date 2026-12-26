"""Evidence Explorer page — cross-incident searchable logs, events, and epistemic evidence."""

from __future__ import annotations

from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.sample_data import render_guided_empty_state


def render_evidence_explorer(theme_mode: Literal["light", "dark"] = "dark") -> None:
    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Evidence Explorer</h1>
            <span class="rc-page-sub">Search logs, correlated events, and confirmed vs. unverified evidence across investigations</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        render_guided_empty_state("evidence")
        st.stop()

    query = st.text_input("Search evidence text, service, or incident ID", placeholder="e.g., HikariPool, timeout, orders-db")
    tab_logs, tab_events, tab_gaps = st.tabs(["Logs", "Correlated Events", "Missing Evidence & Conflicts"])

    with tab_logs:
        log_rows = []
        for inc in incidents:
            for log in inc.get("related_logs", []):
                row = {
                    "Incident ID": inc["incident_id"],
                    "Timestamp": log["timestamp"][:19],
                    "Service": log["service"],
                    "Level": log["level"],
                    "Source": log["data_source"],
                    "Message": log["message"],
                }
                if not query or query.lower() in str(row).lower():
                    log_rows.append(row)
        if log_rows:
            st.dataframe(pd.DataFrame(log_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No matching log evidence found.")

    with tab_events:
        ev_rows = []
        for inc in incidents:
            for ev in inc.get("correlated_events", []):
                row = {
                    "Incident ID": inc["incident_id"],
                    "Severity": inc["severity"],
                    "Source": inc["data_source"],
                    "Event": ev,
                }
                if not query or query.lower() in str(row).lower():
                    ev_rows.append(row)
        if ev_rows:
            st.dataframe(pd.DataFrame(ev_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No matching event evidence found.")

    with tab_gaps:
        gap_rows = []
        for inc in incidents:
            for gap in inc.get("missing_evidence", []):
                gap_rows.append({"Incident ID": inc["incident_id"], "Type": "MISSING_EVIDENCE", "Detail": gap})
            for conf in inc.get("conflicting_signals", []):
                gap_rows.append({"Incident ID": inc["incident_id"], "Type": "CONFLICTING_SIGNAL", "Detail": conf})
        if query:
            gap_rows = [r for r in gap_rows if query.lower() in str(r).lower()]
        if gap_rows:
            st.dataframe(pd.DataFrame(gap_rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No missing evidence or conflicting signals recorded.")
