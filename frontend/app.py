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
from frontend.components.sample_data import sync_diagnosis_state
from frontend.pages.admin_panel import render_admin_dashboard, render_audit_logs
from frontend.pages.ai_agents import render_ai_agents
from frontend.pages.anomaly_detection import render_anomaly_detection
from frontend.pages.approval_centre import render_approval_centre
from frontend.pages.auth_page import render_auth_page
from frontend.pages.evidence_explorer import render_evidence_explorer
from frontend.pages.incidents import render_incidents
from frontend.pages.live_monitoring import render_live_monitoring
from frontend.pages.overview import render_overview
from frontend.pages.performance import render_performance
from frontend.pages.profile_settings import render_profile_settings
from frontend.pages.remediation_recommendations import render_remediation_recommendations
from frontend.pages.reports import render_reports
from frontend.pages.risk_assessment import render_risk_assessment
from frontend.pages.root_cause_analysis import render_root_cause_analysis
from frontend.pages.settings_page import render_settings
from frontend.pages.system_health import render_system_health
from frontend.pages.validation_rollback import render_validation_rollback
from frontend.styles.theme import inject_enterprise_css


def sync_navigation_state(state: dict, allowed_pages: list[str], default_page: str = "Main Dashboard") -> str:
    """Keep ``nav_page`` and ``sidebar_nav_radio`` synchronized across programmatic navigation.

    Handles three cases cleanly:
    1. A button requested navigation via ``pending_nav_page`` (applied before the radio renders).
    2. A page directly set ``nav_page`` before calling ``st.rerun()``.
    3. The current ``nav_page`` or ``sidebar_nav_radio`` is missing or unauthorized for this role.
    """
    pending = state.pop("pending_nav_page", None)
    if pending and pending in allowed_pages:
        state["nav_page"] = pending
        state["sidebar_nav_radio"] = pending
        return pending

    current_nav = state.get("nav_page")
    if current_nav not in allowed_pages:
        current_nav = default_page if default_page in allowed_pages else allowed_pages[0]
        state["nav_page"] = current_nav

    # Always synchronize the radio widget state to nav_page before st.radio() renders,
    # because Streamlit ignores `index=` once `key="sidebar_nav_radio"` exists in session_state.
    if state.get("sidebar_nav_radio") != current_nav:
        state["sidebar_nav_radio"] = current_nav
    return current_nav


def navigate_to(page: str) -> None:
    """Programmatically navigate to another page and rerun safely."""
    st.session_state["pending_nav_page"] = page
    st.session_state["nav_page"] = page
    st.rerun()


# Branded favicon (inline SVG data URI) & page title
_FAVICON_SVG = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E"
    "%3Cstop offset='0%25' stop-color='%236366F1'/%3E"
    "%3Cstop offset='100%25' stop-color='%238B5CF6'/%3E"
    "%3C/linearGradient%3E%3C/defs%3E"
    "%3Crect width='64' height='64' rx='14' fill='url(%23g)'/%3E"
    "%3Ctext x='50%25' y='56%25' font-family='Inter,Arial,sans-serif' font-size='26' "
    "font-weight='700' fill='white' text-anchor='middle'%3ERC%3C/text%3E%3C/svg%3E"
)

st.set_page_config(
    page_title="ROOTCAUSE AI — Incident Detection & Diagnosis",
    page_icon=_FAVICON_SVG,
    layout="wide",
    initial_sidebar_state="expanded",
)

if "ui_theme" not in st.session_state:
    st.session_state["ui_theme"] = "dark"

theme_mode = st.session_state["ui_theme"]
st.markdown(inject_enterprise_css(theme_mode), unsafe_allow_html=True)

# Re-hydrate API client tokens on Streamlit reruns
auth_tokens = st.session_state.get("auth_tokens")
if auth_tokens:
    api_client.set_tokens(auth_tokens.get("access_token"), auth_tokens.get("refresh_token"))

auth_user = st.session_state.get("auth_user")
if not auth_user:
    render_auth_page(theme_mode)
    st.stop()

role = str(auth_user.get("role", "viewer")).lower()
PAGES = [
    "Main Dashboard",
    "Incident Investigation",
    "AI Root-Cause Analysis",
    "Remediation Recommendations",
    "Risk Assessment",
    "Validation & Rollback",
    "Approval Centre",
    "System Health",
    "Live Metrics",
    "Anomaly Detection",
    "Evidence Explorer",
    "AI Agent Activity",
    "Reports & Exports",
    "Performance Monitoring",
    "User Profile & Settings",
]
if role in {"admin", "engineer"}:
    PAGES.extend(["Audit Trail", "System Settings"])
if role == "admin":
    PAGES.append("Admin Dashboard")

# Synchronize nav_page & sidebar_nav_radio BEFORE creating the st.radio widget
active_page = sync_navigation_state(st.session_state, PAGES)

settings = api_client.get_settings()
incidents = api_client.list_incidents()
latest_diag = sync_diagnosis_state(incidents)
active_count = sum(1 for i in incidents if i.get("lifecycle_status", "active") != "resolved")
critical_count = sum(1 for i in incidents if i["severity"] == "CRITICAL")


def _on_sidebar_nav_change() -> None:
    chosen = st.session_state.get("sidebar_nav_radio")
    if chosen in PAGES:
        st.session_state["nav_page"] = chosen


with st.sidebar:
    st.markdown(
        """
        <div class="rc-sidebar-brand">
            <span class="rc-brand-mark">RC</span>
            <div>
                <div class="rc-sidebar-title">ROOTCAUSE AI</div>
                <div class="rc-sidebar-sub">Enterprise AIOps · READ-ONLY</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.divider()
    radio_kwargs = {
        "label": "Navigation",
        "options": PAGES,
        "label_visibility": "collapsed",
        "key": "sidebar_nav_radio",
        "on_change": _on_sidebar_nav_change,
    }
    if "sidebar_nav_radio" not in st.session_state:
        radio_kwargs["index"] = PAGES.index(active_page)
    selected_page = st.radio(**radio_kwargs)
    if selected_page != st.session_state["nav_page"]:
        st.session_state["nav_page"] = selected_page

    st.divider()
    if latest_diag:
        last_name = html.escape(str(st.session_state.get("incident_name", latest_diag["incident_id"]))[:42])
        last_ts = html.escape(str(latest_diag.get("incident_timestamp", ""))[:19].replace("T", " "))
        last_status_html = (
            f'<div style="font-size:0.72rem;color:#CBD5E1;margin-bottom:8px;padding:7px 9px;'
            f'background:#151F32;border:1px solid #263449;border-radius:6px;">'
            f'<div style="color:#38BDF8;font-weight:600;margin-bottom:2px;">Last investigation</div>'
            f'<div>{last_name}</div>'
            f'<div style="color:#94A3B8;font-size:0.68rem;">{last_ts} UTC</div>'
            f'</div>'
        )
    else:
        last_status_html = (
            '<div style="font-size:0.72rem;color:#94A3B8;margin-bottom:8px;padding:7px 9px;'
            'background:#151F32;border:1px solid #263449;border-radius:6px;">'
            'No investigation run yet'
            '</div>'
        )
    st.markdown(last_status_html, unsafe_allow_html=True)

    mode_label = str(settings.get("monitoring_mode", "simulated")).upper()
    llm_label = str(settings.get("llm_provider", "deterministic"))
    st.markdown(
        f"""
        <div class="rc-sidebar-user">
            <div style="font-weight:600;color:inherit;">{html.escape(str(auth_user.get('full_name', 'User')))}</div>
            <div style="opacity:0.75;font-size:0.72rem;margin-bottom:4px;">{html.escape(str(auth_user.get('email', '')))}</div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;">
                <span class="rc-pill rc-pill-info">{html.escape(role.upper())}</span>
                <span class="rc-pill rc-pill-readonly">READ-ONLY</span>
            </div>
            <div style="margin-top:6px;opacity:0.75;font-size:0.71rem;">
                Mode: {html.escape(mode_label)} · LLM: {html.escape(llm_label)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    col_t, col_o = st.columns(2)
    with col_t:
        if st.button("Light Mode" if theme_mode == "dark" else "Dark Mode", use_container_width=True):
            st.session_state["ui_theme"] = "light" if theme_mode == "dark" else "dark"
            st.rerun()
    with col_o:
        if st.button("Sign Out", use_container_width=True):
            api_client.logout()
            st.session_state.pop("auth_user", None)
            st.session_state.pop("auth_tokens", None)
            st.session_state.pop("nav_page", None)
            st.session_state.pop("sidebar_nav_radio", None)
            st.session_state.pop("pending_nav_page", None)
            st.rerun()

conn_label = "FastAPI Connected" if api_client.api_connected else "In-Process Engine"
conn_pill_class = "rc-pill-info" if api_client.api_connected else "rc-pill"
alert_pill_class = "rc-pill-danger" if critical_count > 0 else ("rc-pill-warn" if active_count > 0 else "rc-pill")

env_escaped = html.escape(str(settings.get("environment", "development")))
user_escaped = html.escape(str(auth_user.get("full_name", "User")))
role_escaped = html.escape(role.upper())
active_page_escaped = html.escape(active_page)
source_label = "REAL (Prometheus)" if settings.get("monitoring_mode") == "prometheus" else "SIMULATED DEMO"
source_pill_class = "rc-pill-readonly" if settings.get("monitoring_mode") == "prometheus" else "rc-pill-warn"

st.markdown(
    f"""
    <div class="rc-topbar">
        <div class="rc-brand">
            <span class="rc-brand-mark">RC</span>
            <span class="rc-brand-title">ROOTCAUSE AI</span>
            <span class="rc-brand-crumb">{active_page_escaped}</span>
            <span class="rc-brand-sub">Env: {env_escaped}</span>
        </div>
        <div class="rc-topbar-meta">
            <span class="rc-pill rc-pill-readonly"><span class="rc-status-dot is-ok" aria-hidden="true"></span>READ-ONLY</span>
            <span class="rc-pill {source_pill_class}"><span class="rc-status-dot {'is-ok' if settings.get('monitoring_mode') == 'prometheus' else 'is-warn'}" aria-hidden="true"></span>{source_label}</span>
            <span class="rc-pill {conn_pill_class}">{conn_label}</span>
            <span class="rc-pill {alert_pill_class}"><span class="rc-status-dot {'is-danger' if critical_count > 0 else ('is-warn' if active_count > 0 else 'is-ok')}" aria-hidden="true"></span>Active: {active_count} ({critical_count} Crit.)</span>
            <span class="rc-pill">{user_escaped} · {role_escaped}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Belt-and-braces compact quick-navigation row so core pages stay reachable
# even if the sidebar is collapsed on mobile or small screens.
QUICK_NAV_PAGES = [
    ("Main Dashboard", "Overview"),
    ("AI Root-Cause Analysis", "Root Cause"),
    ("Remediation Recommendations", "Remediation"),
    ("Risk Assessment", "Risk (8-Dim)"),
    ("Validation & Rollback", "Validation & Rollback"),
    ("Approval Centre", "Approval Centre"),
]
qn_cols = st.columns(len(QUICK_NAV_PAGES))
for q_col, (target_page, label) in zip(qn_cols, QUICK_NAV_PAGES):
    with q_col:
        is_current = active_page == target_page
        if st.button(
            label,
            key=f"quick_nav_{target_page}",
            type="primary" if is_current else "secondary",
            use_container_width=True,
        ):
            if not is_current:
                navigate_to(target_page)

page = st.session_state["nav_page"]
if page == "Main Dashboard":
    render_overview(theme_mode)
elif page == "System Health":
    render_system_health(theme_mode)
elif page == "Live Metrics":
    render_live_monitoring(theme_mode)
elif page == "Anomaly Detection":
    render_anomaly_detection(theme_mode)
elif page == "AI Root-Cause Analysis":
    render_root_cause_analysis(theme_mode)
elif page == "Remediation Recommendations":
    render_remediation_recommendations(theme_mode)
elif page == "Risk Assessment":
    render_risk_assessment(theme_mode)
elif page == "Validation & Rollback":
    render_validation_rollback(theme_mode)
elif page == "Approval Centre":
    render_approval_centre(theme_mode)
elif page == "Incident Investigation":
    render_incidents(theme_mode)
elif page == "Evidence Explorer":
    render_evidence_explorer(theme_mode)
elif page == "AI Agent Activity":
    render_ai_agents(theme_mode)
elif page == "Reports & Exports":
    render_reports(theme_mode)
elif page == "Performance Monitoring":
    render_performance(theme_mode)
elif page == "User Profile & Settings":
    render_profile_settings(theme_mode)
elif page == "System Settings":
    if role not in {"admin", "engineer"}:
        st.error("Access denied: System Settings requires Engineer or Admin role.")
    else:
        render_settings(theme_mode)
elif page == "Admin Dashboard":
    if role != "admin":
        st.error("Access denied: Admin Dashboard requires Admin role.")
    else:
        render_admin_dashboard(theme_mode)
elif page == "Audit Trail":
    if role not in {"admin", "engineer"}:
        st.error("Access denied: Audit Trail requires Engineer or Admin role.")
    else:
        render_audit_logs(theme_mode)
