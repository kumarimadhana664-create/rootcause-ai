"""System Health Monitoring page — service status, topology dependencies, and readiness."""

from __future__ import annotations

import html
from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client
from frontend.components.ui import render_empty_state, render_kpi_strip, render_page_header
from frontend.styles.theme import get_theme_tokens


def render_system_health(theme_mode: Literal["light", "dark"] = "dark") -> None:
    t = get_theme_tokens(theme_mode)
    overview = api_client.get_overview()
    health_meta = api_client.get_health()
    services = overview.get("service_health", [])

    render_page_header(
        "System Health Monitoring",
        "Service readiness, dependency topology, and infrastructure health posture",
    )

    overall = overview.get("overall_health", "HEALTHY")
    o_color = t["success"] if overall == "HEALTHY" else (t["warning"] if overall == "DEGRADED" else t["danger"])
    healthy_cnt = sum(1 for s in services if s["status"] == "healthy")
    degraded_cnt = sum(1 for s in services if s["status"] == "degraded")
    critical_cnt = sum(1 for s in services if s["status"] == "critical")

    render_kpi_strip(
        [
            {"label": "Overall Status", "value": overall, "sub": f"Source: {overview.get('data_source', 'SIMULATED')}", "color": o_color},
            {"label": "Healthy Services", "value": str(healthy_cnt), "sub": "Within nominal thresholds", "color": t["success"]},
            {"label": "Degraded Services", "value": str(degraded_cnt), "sub": "Elevated latency or usage", "color": t["warning"] if degraded_cnt else t["text"]},
            {"label": "Critical Services", "value": str(critical_cnt), "sub": "Immediate attention needed", "color": t["danger"] if critical_cnt else t["text"]},
            {"label": "Backend Engine", "value": str(health_meta.get("status", "ok")).upper(), "sub": "READ-ONLY verified", "value_style": "font-size:1rem;"},
        ]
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
