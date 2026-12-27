"""Page 4: AI Agent Activity — actual LangGraph execution telemetry of all 5 agents."""

from __future__ import annotations

from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client


def render_ai_agents(theme_mode: Literal["light", "dark"] = "light") -> None:
    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">AI Agent Activity</h1>
            <span class="rc-page-sub">Live execution trace and structured outputs from the five LangGraph agents</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    user = st.session_state.get("auth_user") or {}
    can_run = str(user.get("role", "viewer")).lower() in {"admin", "engineer"}

    col1, col2 = st.columns([2.2, 1.0])
    scenarios = api_client.list_scenarios()
    scenario_ids = [s["id"] for s in scenarios["scenarios"]]
    with col1:
        curr_sc = scenarios.get("current", "normal")
        idx = scenario_ids.index(curr_sc) if curr_sc in scenario_ids else 0
        chosen_sc = st.selectbox(
            "Scenario for Workflow Execution (SIMULATED)",
            scenario_ids,
            index=idx,
            key="agents_sc_select",
            disabled=not can_run or not scenario_ids,
        )
    with col2:
        st.write("")
        if st.button(
            "Execute Agent Pipeline",
            type="primary",
            use_container_width=True,
            disabled=not can_run or not scenario_ids,
        ):
            with st.spinner("Running Monitoring -> Anomaly -> Investigation -> Root Cause -> Evidence..."):
                res = api_client.run_workflow(scenario=chosen_sc)
            if res.get("error"):
                st.error(str(res["error"]))
            else:
                st.session_state["last_workflow_run"] = res
                if res.get("incident"):
                    st.session_state["selected_incident_id"] = res["incident"]["incident_id"]
                st.rerun()

    if not can_run:
        st.caption("Viewer role has read-only access. Sign in as Engineer or Admin to run the agent pipeline.")

    # Show latest run in session or load most recent runs from SQLite
    runs = api_client.list_agent_runs(limit=50)
    last_run = st.session_state.get("last_workflow_run")

    latest_executions = last_run.get("agent_executions", []) if last_run else []
    if not latest_executions and runs:
        latest_run_id = runs[0]["run_id"]
        latest_executions = [r for r in reversed(runs) if r["run_id"] == latest_run_id]

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Most Recent Pipeline Execution (5 Agents)</div>', unsafe_allow_html=True)
    if latest_executions:
        summary_df = pd.DataFrame(
            [
                {
                    "Agent": ex["agent_name"],
                    "Task": ex["current_task"],
                    "Status": ex["execution_status"].upper(),
                    "Source": ex.get("data_source") or "—",
                    "Model": ex.get("model_name") or "—",
                    "Retries": int(ex.get("retry_count") or 0),
                    "Duration (ms)": round(float(ex.get("duration_ms", 0.0)), 2),
                    "Timestamp": ex["execution_timestamp"][:19],
                    "Failure / Fallback": ex.get("failure_reason") or "—",
                    "Findings": ex["findings"],
                }
                for ex in latest_executions
            ]
        )
        st.dataframe(summary_df, use_container_width=True, hide_index=True)

        st.markdown("##### Structured Agent Outputs")
        for ex in latest_executions:
            with st.expander(
                f"{ex['agent_name']} — [{ex['execution_status'].upper()}] ({ex.get('duration_ms', 0.0)} ms)"
            ):
                st.write(f"**Findings:** {ex['findings']}")
                st.json(ex.get("output", {}))
    else:
        st.info("No agent workflow runs recorded yet. Click 'Execute Agent Pipeline' above to run all five agents.")
    st.markdown("</div>", unsafe_allow_html=True)

    # Full persisted history
    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Persisted Agent Execution History</div>', unsafe_allow_html=True)
    if runs:
        hist_df = pd.DataFrame(
            [
                {
                    "Run ID": r["run_id"],
                    "Incident ID": r["incident_id"] or "—",
                    "Agent": r["agent_name"],
                    "Status": r["execution_status"].upper(),
                    "Duration (ms)": r["duration_ms"],
                    "Timestamp": r["execution_timestamp"][:19],
                    "Findings": r["findings"],
                }
                for r in runs
            ]
        )
        st.dataframe(hist_df, use_container_width=True, hide_index=True)
    else:
        st.caption("No historical agent execution logs in local SQLite yet.")
    st.markdown("</div>", unsafe_allow_html=True)
