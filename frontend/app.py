"""ROOTCAUSE AI — Enterprise Multi-Agent AIOps Observability Dashboard."""

from __future__ import annotations

import html
import sys
from pathlib import Path

import streamlit as st


ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from frontend.api_client import api_client
from frontend.pages.ai_agents import render_ai_agents
from frontend.pages.incidents import render_incidents
from frontend.pages.live_monitoring import render_live_monitoring
from frontend.pages.overview import render_overview
from frontend.pages.reports import render_reports
from frontend.pages.root_cause_analysis import render_root_cause_analysis
from frontend.pages.settings_page import render_settings
from frontend.styles.theme import inject_enterprise_css


st.set_page_config(
    page_title="ROOTCAUSE AI — Incident Detection & Diagnosis",
    layout="wide",
    initial_sidebar_state="expanded",
)

PAGES = [
    "Overview",
    "Live Monitoring",
    "Incidents",
    "AI Agents",
    "Root Cause Analysis",
    "Reports",
    "Settings",
]

if "nav_page" not in st.session_state:
    st.session_state["nav_page"] = "Overview"

settings = api_client.get_settings()
if "ui_theme" not in st.session_state:
    st.session_state["ui_theme"] = settings.get("ui_theme", "light")

theme_mode = st.session_state["ui_theme"]
st.markdown(inject_enterprise_css(theme_mode), unsafe_allow_html=True)

incidents = api_client.list_incidents()
active_count = len(incidents)
critical_count = sum(1 for i in incidents if i["severity"] == "CRITICAL")

# Left Sidebar Navigation (clean plain text, no decorative emojis)
with st.sidebar:
    st.markdown("**ROOTCAUSE AI**")
    st.caption("Autonomous Incident Diagnosis")
    st.divider()
    current_idx = PAGES.index(st.session_state["nav_page"]) if st.session_state["nav_page"] in PAGES else 0
    selected_page = st.radio(
        "Navigation",
        options=PAGES,
        index=current_idx,
        label_visibility="collapsed",
        key="sidebar_nav_radio",
    )
    if selected_page != st.session_state["nav_page"]:
        st.session_state["nav_page"] = selected_page
        st.rerun()

    st.divider()
    st.caption(f"Mode: {settings.get('monitoring_mode', 'simulated').upper()}")
    st.caption(f"Reasoning: {settings.get('llm_provider', 'deterministic')}")
    st.caption("Security: READ-ONLY (GET)")

# Top Navigation Bar
conn_label = "FastAPI Connected" if api_client.api_connected else "In-Process Engine"
conn_pill_class = "rc-pill-info" if api_client.api_connected else "rc-pill"
alert_pill_class = "rc-pill-danger" if critical_count > 0 else ("rc-pill-warn" if active_count > 0 else "rc-pill")

env_escaped = html.escape(str(settings.get("environment", "production-sim")))
st.markdown(
    f"""
    <div class="rc-topbar">
        <div class="rc-brand">
            <span class="rc-brand-mark">RC</span>
            <span class="rc-brand-title">ROOTCAUSE AI</span>
            <span class="rc-brand-sub">Env: {env_escaped}</span>
        </div>
        <div class="rc-topbar-meta">
            <span class="rc-pill rc-pill-readonly">READ-ONLY MODE</span>
            <span class="rc-pill {conn_pill_class}">{conn_label}</span>
            <span class="rc-pill {alert_pill_class}">Incidents: {active_count} ({critical_count} Critical)</span>
            <span class="rc-pill">SRE On-Call</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

page = st.session_state["nav_page"]
if page == "Overview":
    render_overview(theme_mode)
elif page == "Live Monitoring":
    render_live_monitoring(theme_mode)
elif page == "Incidents":
    render_incidents(theme_mode)
elif page == "AI Agents":
    render_ai_agents(theme_mode)
elif page == "Root Cause Analysis":
    render_root_cause_analysis(theme_mode)
elif page == "Reports":
    render_reports(theme_mode)
elif page == "Settings":
    render_settings(theme_mode)
