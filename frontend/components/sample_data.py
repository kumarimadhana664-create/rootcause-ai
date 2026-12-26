"""Sample diagnosis seeding & guided empty-state helpers (uses real 5-agent workflow)."""

from __future__ import annotations

import streamlit as st

from backend.schemas import ScenarioType
from frontend.api_client import api_client

# Three realistic SIMULATED demo scenarios run through the real LangGraph 5-agent pipeline
SAMPLE_SCENARIOS: list[tuple[str, str]] = [
    (ScenarioType.API_LATENCY_INCREASE.value, "Payment API latency spike"),
    (ScenarioType.MEMORY_INCREASE.value, "Memory leak / OOMKill pressure"),
    (ScenarioType.DB_CONNECTION_EXHAUSTION.value, "Database connection pool exhaustion"),
]


def _can_run_workflows() -> bool:
    user = st.session_state.get("auth_user") or {}
    return str(user.get("role", "viewer")).lower() in {"admin", "engineer"}


def sync_diagnosis_state(incidents: list[dict]) -> dict | None:
    """Keep single-source-of-truth session keys synced with persisted SQLite incidents.

    Restores ``st.session_state["diagnosis"]``, ``st.session_state["incident_name"]``,
    and ``st.session_state["selected_incident_id"]`` after F5 refresh or logout/login.
    """
    if not incidents:
        return None
    selected_id = st.session_state.get("selected_incident_id")
    active_inc = next((i for i in incidents if i.get("incident_id") == selected_id), incidents[0])
    st.session_state["selected_incident_id"] = active_inc["incident_id"]
    st.session_state["diagnosis"] = active_inc
    st.session_state["incident_name"] = active_inc.get("probable_root_cause") or active_inc["incident_id"]
    return active_inc


def seed_sample_diagnoses(*, only_if_empty: bool = True) -> tuple[int, str | None]:
    """Run the real 5-agent workflow for realistic SIMULATED sample incidents.

    Respects RBAC (only executes via ``api_client.run_workflow``) and stops at the
    mandatory Human Approval Gate (``Pending Approval`` / ``NOT_EXECUTED``).
    Returns ``(created_count, error_message)``.
    """
    if not _can_run_workflows():
        return 0, "Only Admin or Engineer roles can load or run sample investigations."

    existing = api_client.list_incidents()
    if only_if_empty and existing:
        sync_diagnosis_state(existing)
        return 0, None

    created = 0
    last_inc: dict | None = None
    last_res: dict | None = None
    for scenario_id, _label in SAMPLE_SCENARIOS:
        try:
            # Run 3 ticks so ramp reaches clear anomaly threshold on every scenario
            res: dict = {}
            for _ in range(3):
                res = api_client.run_workflow(scenario=scenario_id)
                if res.get("error"):
                    return created, str(res["error"])
            if res.get("incident"):
                created += 1
                last_inc = res["incident"]
                last_res = res
        except Exception as exc:
            return created, f"Sample investigation failed for '{scenario_id}': {exc}"

    if last_inc and last_res:
        st.session_state["last_workflow_run"] = last_res
        st.session_state["selected_incident_id"] = last_inc["incident_id"]
        st.session_state["diagnosis"] = last_inc
        st.session_state["incident_name"] = last_inc.get("probable_root_cause") or last_inc["incident_id"]
    return created, None


def render_guided_empty_state(page_key: str) -> None:
    """Replace dead-end warnings with actionable navigation and sample-data buttons."""
    can_run = _can_run_workflows()
    st.info(
        "No diagnosed incidents yet — run a 5-agent investigation to see the root-cause "
        "timeline, risk assessment, and approval package here."
    )
    c1, c2 = st.columns(2)
    with c1:
        if st.button(
            "Run Investigation on Main Dashboard",
            key=f"{page_key}_go_dashboard",
            type="primary",
            use_container_width=True,
        ):
            st.session_state["pending_nav_page"] = "Main Dashboard"
            st.session_state["nav_page"] = "Main Dashboard"
            st.rerun()
    with c2:
        if st.button(
            "Load Sample Incident (SIMULATED)",
            key=f"{page_key}_load_sample",
            disabled=not can_run,
            use_container_width=True,
        ):
            with st.spinner("Running 5-agent LangGraph pipeline on sample scenarios…"):
                created, err = seed_sample_diagnoses(only_if_empty=False)
            if err:
                st.error(err)
            else:
                st.success(f"Loaded {created} simulated sample incident(s).")
                st.rerun()
    if not can_run:
        st.caption("Viewer role has read-only access. Sign in as Admin or Engineer to load sample incidents.")
