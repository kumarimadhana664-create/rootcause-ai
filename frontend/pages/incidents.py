"""Page 3: Incident Management — structured table of detected incidents and drill-down."""

from __future__ import annotations

from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client


def render_incidents(theme_mode: Literal["light", "dark"] = "light") -> None:
    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Incident Management</h1>
            <span class="rc-page-sub">Tracked incidents, investigation statuses, and diagnostic drill-down</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    incidents = api_client.list_incidents()
    if not incidents:
        st.info(
            "No incidents have been created yet. Run an investigation from Overview or select an abnormal scenario."
        )
        return

    # Filter bar
    f1, f2, f3 = st.columns([1.2, 1.2, 2.0])
    with f1:
        sev_filter = st.multiselect(
            "Filter Severity",
            options=["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"],
            default=[],
        )
    with f2:
        src_filter = st.multiselect(
            "Data Source",
            options=["SIMULATED", "REAL"],
            default=[],
        )
    with f3:
        query = st.text_input("Search service or root cause", placeholder="e.g., orders-db, connection pool")

    filtered = []
    for inc in incidents:
        if sev_filter and inc["severity"] not in sev_filter:
            continue
        if src_filter and inc["data_source"] not in src_filter:
            continue
        if query:
            hay = f"{inc['incident_id']} {inc['affected_service']} {inc['probable_root_cause']} {inc['detected_abnormal_signal']}".lower()
            if query.lower() not in hay:
                continue
        filtered.append(inc)

    table_rows = [
        {
            "Incident ID": inc["incident_id"],
            "Timestamp": inc["incident_timestamp"][:19],
            "Severity": inc["severity"],
            "Lifecycle": str(inc.get("lifecycle_status", "active")).upper(),
            "Affected Service": inc["affected_service"],
            "Anomaly Description": inc["detected_abnormal_signal"],
            "Investigation Status": inc["investigation_status"].upper(),
            "Diagnosis Status": inc["diagnosis_status"].upper(),
            "Confidence": f"{inc['confidence_score']}/100",
            "Source": inc["data_source"],
        }
        for inc in filtered
    ]
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

    user = st.session_state.get("auth_user") or {}
    can_write = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Open Incident Investigation</div>', unsafe_allow_html=True)
    if filtered:
        ids = [inc["incident_id"] for inc in filtered]
        current_sel = st.session_state.get("selected_incident_id")
        idx = ids.index(current_sel) if current_sel in ids else 0
        chosen_id = st.selectbox(
            "Select Incident ID to inspect",
            options=ids,
            index=idx,
            format_func=lambda iid: next(
                (f"{x['incident_id']} | {x['severity']} | {x['probable_root_cause']}" for x in filtered if x["incident_id"] == iid),
                iid,
            ),
        )
        col_a, col_b = st.columns([1.0, 3.0])
        with col_a:
            if st.button("Open Investigation Workspace", type="primary", use_container_width=True):
                st.session_state["selected_incident_id"] = chosen_id
                st.session_state["nav_page"] = "AI Root-Cause Analysis"
                st.rerun()
        with col_b:
            inc_obj = next((x for x in filtered if x["incident_id"] == chosen_id), None)
            if inc_obj:
                st.caption(
                    f"**Probable Root Cause:** {inc_obj['probable_root_cause']} — "
                    f"**Observed:** {inc_obj['observed_metric']} (Baseline: {inc_obj['expected_baseline']})"
                )

        if can_write and inc_obj:
            with st.expander("Update Incident Lifecycle Status"):
                lc_opts = ["active", "investigating", "resolved"]
                curr_lc = inc_obj.get("lifecycle_status", "active")
                lc_idx = lc_opts.index(curr_lc) if curr_lc in lc_opts else 0
                new_lc = st.selectbox("Lifecycle Status", lc_opts, index=lc_idx, key="inc_lc_sel")
                notes = st.text_area(
                    "Resolution / Investigation Notes",
                    value=inc_obj.get("resolution_notes", ""),
                    key="inc_lc_notes",
                )
                if st.button("Save Lifecycle Update", key="inc_lc_save"):
                    updated = api_client.update_incident_lifecycle(
                        chosen_id,
                        new_lc,
                        resolution_notes=notes,
                        owner_id=user.get("user_id"),
                    )
                    if updated:
                        st.success(f"Incident {chosen_id} updated to {new_lc.upper()}.")
                        st.rerun()
                    else:
                        st.error("Failed to update incident lifecycle.")
    st.markdown("</div>", unsafe_allow_html=True)
