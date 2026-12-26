"""Page 7: Settings — monitoring mode, Prometheus URL, sensitivity, LLM provider, theme."""

from __future__ import annotations

from typing import Literal

import streamlit as st

from frontend.api_client import api_client


def render_settings(theme_mode: Literal["light", "dark"] = "light") -> None:
    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">System Settings</h1>
            <span class="rc-page-sub">Configure monitoring inputs, anomaly thresholds, optional LLM reasoning, and display preferences</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cfg = api_client.get_settings()
    if cfg.get("error"):
        st.error(f"Could not load settings: {cfg['error']}")
        return

    user = st.session_state.get("auth_user") or {}
    can_write = str(user.get("role", "viewer")).lower() == "admin"

    st.info(
        "READ-ONLY SECURITY POLICY ACTIVE: External monitoring integrations are strictly restricted to HTTP GET requests. "
        "API credentials are masked and never exposed to frontend logs or browser state."
    )
    if not can_write:
        st.warning("Read-only view: Only **Admin** users can modify system settings or test external integrations.")

    with st.form("rootcause_settings_form"):
        c1, c2 = st.columns(2)
        with c1:
            environment = st.text_input("Environment Label", value=cfg.get("environment", "production-sim"))
            monitoring_mode = st.selectbox(
                "Monitoring Mode",
                options=["simulated", "prometheus"],
                index=0 if cfg.get("monitoring_mode", "simulated") == "simulated" else 1,
            )
            prometheus_url = st.text_input("Prometheus Base URL (GET-only)", value=cfg.get("prometheus_url", "http://localhost:9090"))
            monitoring_interval = st.number_input(
                "Monitoring Interval (seconds)",
                min_value=1,
                max_value=300,
                value=int(cfg.get("monitoring_interval_seconds", 5)),
            )
            sensitivity_opts = ["low", "medium", "high"]
            curr_sens = cfg.get("anomaly_sensitivity", "medium")
            anomaly_sensitivity = st.selectbox(
                "Anomaly Detection Sensitivity",
                options=sensitivity_opts,
                index=sensitivity_opts.index(curr_sens) if curr_sens in sensitivity_opts else 1,
            )

        with c2:
            provider_opts = ["deterministic", "ollama", "openai", "gemini", "anthropic"]
            curr_prov = cfg.get("llm_provider", "deterministic")
            llm_provider = st.selectbox(
                "Reasoning / LLM Provider",
                options=provider_opts,
                index=provider_opts.index(curr_prov) if curr_prov in provider_opts else 0,
                help="Uses deterministic evidence-based diagnosis when 'deterministic' or when no API key is configured.",
            )
            llm_model = st.text_input("Model Name", value=cfg.get("llm_model", "llama3.1"))
            ollama_base_url = st.text_input("Ollama Base URL (if using Ollama)", value=cfg.get("ollama_base_url", "http://localhost:11434"))
            api_key_placeholder = "******** (configured)" if cfg.get("has_api_key") else ""
            new_api_key = st.text_input(
                "Optional API Credential (write-only, never displayed)",
                value="",
                type="password",
                placeholder=api_key_placeholder or "Leave blank for deterministic / local Ollama mode",
            )
            ui_theme = st.selectbox(
                "Dashboard Theme",
                options=["light", "dark"],
                index=0 if cfg.get("ui_theme", "light") == "light" else 1,
            )

        submitted = st.form_submit_button("Save Settings", type="primary", disabled=not can_write)
        if submitted and can_write:
            patch = {
                "environment": environment,
                "monitoring_mode": monitoring_mode,
                "prometheus_url": prometheus_url,
                "monitoring_interval_seconds": int(monitoring_interval),
                "anomaly_sensitivity": anomaly_sensitivity,
                "llm_provider": llm_provider,
                "llm_model": llm_model,
                "ollama_base_url": ollama_base_url,
                "ui_theme": ui_theme,
            }
            if new_api_key.strip():
                patch["llm_api_key"] = new_api_key.strip()
            updated = api_client.update_settings(patch)
            if updated.get("error"):
                st.error(f"Failed to save settings: {updated['error']}")
            else:
                st.session_state["ui_theme"] = updated.get("ui_theme", "light")
                st.success("Settings updated safely.")
                st.rerun()

    st.markdown('<div class="rc-panel"><div class="rc-panel-title">Prometheus Read-Only Connectivity Check</div>', unsafe_allow_html=True)
    if st.button("Test Prometheus GET Endpoint", disabled=not can_write):
        res = api_client.test_prometheus(cfg.get("prometheus_url", "http://localhost:9090"))
        if res.get("error"):
            st.error(f"Permission or request error: {res['error']}")
        elif res.get("reachable"):
            st.success(f"{res['message']} (Method: {res['method_used']})")
        else:
            st.warning(f"{res['message']} — Simulator fallback remains active.")
    st.markdown("</div>", unsafe_allow_html=True)
