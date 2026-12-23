"""System Health Monitoring page — service status, topology dependencies, and readiness."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.styles.theme import get_theme_tokens


def render_system_health(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    overview = api_client.get_overview()
    health_meta = api_client.get_health()
    services = overview.get("service_health", [])

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">System Health Monitoring</h1>
            <span class="rc-page-sub">Service readiness, dependency topology, and infrastructure health posture</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    overall = overview.get("overall_health", "HEALTHY")
    o_color = t["success"] if overall == "HEALTHY" else (t["warning"] if overall == "DEGRADED" else t["danger"])
    healthy_cnt = sum(1 for s in services if s["status"] == "healthy")
    degraded_cnt = sum(1 for s in services if s["status"] == "degraded")
    critical_cnt = sum(1 for s in services if s["status"] == "critical")

    st.markdown(
        f"""
        <div class="rc-kpi-strip">
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Overall Status</div>
                <div class="rc-kpi-value" style="color:{o_color};">{html.escape(overall)}</div>
                <div class="rc-kpi-sub">Source: {html.escape(str(overview.get('data_source', 'SIMULATED')))}</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Healthy Services</div>
                <div class="rc-kpi-value" style="color:{t['success']};">{healthy_cnt}</div>
                <div class="rc-kpi-sub">Within nominal thresholds</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Degraded Services</div>
                <div class="rc-kpi-value" style="color:{t['warning'] if degraded_cnt else t['text']};">{degraded_cnt}</div>
                <div class="rc-kpi-sub">Elevated latency or usage</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Critical Services</div>
                <div class="rc-kpi-value" style="color:{t['danger'] if critical_cnt else t['text']};">{critical_cnt}</div>
                <div class="rc-kpi-sub">Immediate attention needed</div>
            </div>
            <div class="rc-kpi-cell">
                <div class="rc-kpi-label">Backend Engine</div>
                <div class="rc-kpi-value" style="font-size:1rem;">{html.escape(str(health_meta.get('status', 'ok')).upper())}</div>
                <div class="rc-kpi-sub">READ-ONLY verified</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if overview.get("data_source", "SIMULATED") == "SIMULATED":
        st.caption("Showing clearly labeled **SIMULATED** demonstration telemetry. Connect Prometheus in System Settings for live production metrics.")

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Service Health Matrix</div>', unsafe_allow_html=True)
    if services:
        df = pd.DataFrame(
            [
                {
                    "Service": s["service"],
                    "Status": s["status"].upper(),
                    "Dependencies": ", ".join(s.get("dependencies", [])) or "None (leaf)",
                    "Data Source": s["data_source"],
                    "Details": s["details"],
                }
                for s in services
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No service health records available for the current monitoring source.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Service Dependency Flow</div>', unsafe_allow_html=True)
    st.markdown(
        """
        - **api-gateway** → `checkout-api`, `auth-service`
        - **checkout-api** → `orders-db`, `redis-cache`, `payment-gateway`, `auth-service`
        - **auth-service** → `users-db`, `redis-cache`
        - **payment-gateway** → `external-psp`
        """
    )
    st.markdown("</div>", unsafe_allow_html=True)
