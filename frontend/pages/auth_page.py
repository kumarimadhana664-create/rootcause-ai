"""Login and Registration page for ROOTCAUSE AI."""

from __future__ import annotations

from typing import Literal

import streamlit as st

from frontend.api_client import api_client


def render_auth_page(theme_mode: Literal["light", "dark"] = "dark") -> None:
    auth_status = api_client.get_auth_status()
    has_users = auth_status.get("has_users", False)

    left_spacer, center, right_spacer = st.columns([1.1, 1.8, 1.1])
    with center:
        st.markdown(
            """
            <div class="rc-panel" style="margin-top: 2.5rem; text-align: center; padding: 24px 20px;">
                <div class="rc-brand-mark" style="width:44px;height:44px;font-size:1.05rem;margin:0 auto 12px;border-radius:10px;">RC</div>
                <h1 style="margin:0 0 6px;font-size:1.55rem;letter-spacing:-0.02em;">ROOTCAUSE AI</h1>
                <p style="margin:0 0 10px;opacity:0.78;font-size:0.86rem;">
                    Enterprise Multi-Agent Incident Detection &amp; Root-Cause Diagnosis
                </p>
                <div style="display:flex;justify-content:center;gap:8px;flex-wrap:wrap;">
                    <span class="rc-pill rc-pill-readonly">READ-ONLY MONITORING</span>
                    <span class="rc-pill rc-pill-info">HUMAN APPROVAL GATE</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if not has_users:
            st.info(
                "No accounts exist yet. Register the first account below — it will be assigned the **Admin** role. "
                "Subsequent self-registrations receive the **Viewer** role (least privilege)."
            )

        tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

        with tab_login:
            with st.form("rc_login_form"):
                email = st.text_input("Email address", placeholder="sre@company.com")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                submit_login = st.form_submit_button("Sign In", type="primary", use_container_width=True)
                if submit_login:
                    if not email.strip() or not password:
                        st.error("Please enter both email and password.")
                    else:
                        ok, result = api_client.login(email.strip(), password)
                        if ok and isinstance(result, dict):
                            st.session_state["auth_user"] = result["user"]
                            st.session_state["auth_tokens"] = result["tokens"]
                            st.session_state["nav_page"] = "Main Dashboard"
                            st.success("Signed in successfully.")
                            st.rerun()
                        else:
                            st.error(str(result))

        with tab_register:
            if has_users and not auth_status.get("allow_public_registration", True):
                st.warning("Public registration is disabled by administrator policy. Contact an Admin to provision an account.")
            else:
                with st.form("rc_register_form"):
                    full_name = st.text_input("Full Name", placeholder="Alex Rivera")
                    reg_email = st.text_input("Work Email", placeholder="alex@company.com")
                    reg_password = st.text_input(
                        "Password",
                        type="password",
                        help="Min 10 characters with uppercase, lowercase, digit, and special symbol.",
                    )
                    reg_confirm = st.text_input("Confirm Password", type="password")
                    submit_reg = st.form_submit_button("Create Account", type="primary", use_container_width=True)
                    if submit_reg:
                        if reg_password != reg_confirm:
                            st.error("Passwords do not match.")
                        else:
                            ok, msg = api_client.register(reg_email.strip(), reg_password, full_name.strip())
                            if ok:
                                st.success(msg)
                            else:
                                st.error(msg)

        st.caption(
            f"Password Hashing: `{auth_status.get('hash_algorithm', 'argon2id').upper()}` | "
            "Brute-force lockout enabled | "
            "Email verification & SMTP password reset are **not configured** in local mode."
        )
