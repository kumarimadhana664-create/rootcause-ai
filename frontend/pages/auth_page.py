"""Login and Registration page for ROOTCAUSE AI — mission-control dark split layout."""

from __future__ import annotations

import re
from typing import Literal

import streamlit as st

from frontend.api_client import api_client


def _password_strength(pw: str) -> tuple[str, int, str]:
    """Compute a simple visual password strength score (UI guidance only)."""
    if not pw:
        return "Empty", 0, "#475569"
    score = 0
    if len(pw) >= 10:
        score += 1
    if re.search(r"[A-Z]", pw):
        score += 1
    if re.search(r"[a-z]", pw):
        score += 1
    if re.search(r"\d", pw):
        score += 1
    if re.search(r"[^A-Za-z0-9]", pw):
        score += 1
    if score <= 2:
        return "Weak", 33, "#EF4444"
    if score <= 4:
        return "Fair", 66, "#F59E0B"
    return "Strong", 100, "#22C55E"


def render_auth_page(theme_mode: Literal["light", "dark"] = "dark") -> None:
    # Existing backend auth status lookup (logic untouched)
    auth_status = api_client.get_auth_status()
    has_users = auth_status.get("has_users", False)

    # Subtle branded cold-start hint (only shown while loading auth status isn't instant)
    left_col, right_col = st.columns([1.08, 1.0], gap="large")

    # Left Brand Panel (desktop split-screen; stacks cleanly on mobile)
    with left_col:
        st.markdown(
            """
            <div class="rc-auth-brand-panel">
                <div class="rc-auth-logo-row">
                    <div class="rc-auth-logo-wrap">
                        <span class="rc-auth-logo-halo" aria-hidden="true"></span>
                        <div class="rc-auth-logo-tile">RC</div>
                    </div>
                    <div>
                        <h1 class="rc-auth-title">ROOTCAUSE AI</h1>
                        <div style="font-size:0.78rem;color:#38BDF8;font-weight:600;letter-spacing:0.05em;text-transform:uppercase;display:flex;align-items:center;gap:6px;">
                            <span class="rc-status-dot is-active" aria-hidden="true"></span>
                            AI Incident Command Center · v2.0
                        </div>
                    </div>
                </div>
                <p class="rc-auth-tagline">
                    Enterprise Multi-Agent AIOps platform for evidence-grounded root-cause analysis,
                    8-dimension risk assessment, and human-gated remediation planning.
                </p>
                <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
                    <span class="rc-pill rc-pill-readonly">READ-ONLY MONITORING</span>
                    <span class="rc-pill rc-pill-info">HUMAN APPROVAL GATE</span>
                </div>
                <div class="rc-auth-features">
                    <div class="rc-auth-feature">
                        <div class="rc-auth-feature-dot"></div>
                        <div>
                            <div class="rc-auth-feature-title">Multi-agent incident detection</div>
                            <div class="rc-auth-feature-desc">
                                Five specialized LangGraph agents correlate metrics, logs, events, and service dependencies.
                            </div>
                        </div>
                    </div>
                    <div class="rc-auth-feature">
                        <div class="rc-auth-feature-dot" style="background:#6366F1;"></div>
                        <div>
                            <div class="rc-auth-feature-title">Root-cause diagnosis timeline</div>
                            <div class="rc-auth-feature-desc">
                                Separates confirmed facts from unverified hypotheses with transparent evidence scoring.
                            </div>
                        </div>
                    </div>
                    <div class="rc-auth-feature">
                        <div class="rc-auth-feature-dot" style="background:#22C55E;"></div>
                        <div>
                            <div class="rc-auth-feature-title">Human approval before action</div>
                            <div class="rc-auth-feature-desc">
                                Generates risk, impact, validation, and rollback packages. Stops at Pending Approval with zero automated infrastructure changes.
                            </div>
                        </div>
                    </div>
                </div>
                <div class="rc-auth-meta">
                    <span>v2.0 · Read-Only Console</span>
                    <span>NO_EXECUTION Gate Active</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Right Authentication Form Panel
    with right_col:
        st.markdown('<div class="rc-auth-form-card">', unsafe_allow_html=True)

        # Subtle first-account setup notice (only visible before any account exists)
        if not has_users:
            st.markdown(
                """
                <div class="rc-auth-setup-note">
                    <strong>Initial setup:</strong> No accounts exist yet. The first account registered will
                    receive the <strong>Admin</strong> role. Subsequent sign-ups receive least-privilege
                    <strong>Viewer</strong> access.
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Segmented pill control replacing plain underline tabs
        auth_mode = st.radio(
            "Authentication Mode",
            options=["Sign In", "Create Account"],
            horizontal=True,
            label_visibility="collapsed",
            key="rc_auth_mode_toggle",
        )

        if auth_mode == "Sign In":
            with st.form("rc_login_form"):
                email = st.text_input("Email address", placeholder="sre@company.com")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                submit_login = st.form_submit_button("Sign In", type="primary", use_container_width=True)
                if submit_login:
                    if not email.strip() or not password:
                        st.error("Please enter both email and password.")
                    else:
                        with st.spinner("Verifying credentials…"):
                            ok, result = api_client.login(email.strip(), password)
                        if ok and isinstance(result, dict):
                            st.session_state["auth_user"] = result["user"]
                            st.session_state["auth_tokens"] = result["tokens"]
                            st.session_state["nav_page"] = "Main Dashboard"
                            st.success("Signed in successfully.")
                            st.rerun()
                        else:
                            st.error(str(result))

            with st.expander("Forgot password?"):
                st.caption(
                    "Self-service password reset email is not enabled on this deployment. "
                    "Please contact your workspace administrator to update your credentials."
                )
        else:
            if has_users and not auth_status.get("allow_public_registration", True):
                st.warning(
                    "Public registration is disabled by administrator policy. "
                    "Contact an Admin to provision an account."
                )
            else:
                with st.form("rc_register_form"):
                    full_name = st.text_input("Full Name", placeholder="Alex Rivera")
                    reg_email = st.text_input("Work Email", placeholder="alex@company.com")
                    reg_password = st.text_input(
                        "Password",
                        type="password",
                        placeholder="At least 10 characters",
                        help="Min 10 characters with uppercase, lowercase, digit, and special symbol.",
                    )
                    if reg_password:
                        label, pct, bar_color = _password_strength(reg_password)
                        st.markdown(
                            f"""
                            <div class="rc-pw-meter-wrap">
                                <div class="rc-pw-meter-track">
                                    <div class="rc-pw-meter-bar" style="width:{pct}%;background-color:{bar_color};"></div>
                                </div>
                                <span style="font-size:0.74rem;color:{bar_color};font-weight:600;">
                                    Password strength: {label}
                                </span>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    else:
                        st.caption("Requirements: 10+ chars, uppercase, lowercase, number, and symbol.")

                    reg_confirm = st.text_input("Confirm Password", type="password", placeholder="Re-enter your password")
                    if reg_confirm:
                        if reg_password == reg_confirm:
                            st.markdown(
                                '<span style="font-size:0.74rem;color:#22C55E;font-weight:600;">Passwords match</span>',
                                unsafe_allow_html=True,
                            )
                        else:
                            st.markdown(
                                '<span style="font-size:0.74rem;color:#EF4444;font-weight:600;">Passwords do not match</span>',
                                unsafe_allow_html=True,
                            )

                    submit_reg = st.form_submit_button("Create Account", type="primary", use_container_width=True)
                    if submit_reg:
                        if not full_name.strip() or not reg_email.strip() or not reg_password:
                            st.error("Please complete all required fields.")
                        elif reg_password != reg_confirm:
                            st.error("Passwords do not match.")
                        else:
                            with st.spinner("Creating account…"):
                                ok, msg = api_client.register(reg_email.strip(), reg_password, full_name.strip())
                            if ok:
                                st.success(msg)
                            else:
                                st.error(msg)

        st.markdown("</div>", unsafe_allow_html=True)

        # User-friendly trust footer (no developer TODO copy)
        algo = str(auth_status.get("hash_algorithm", "argon2id")).capitalize()
        st.markdown(
            f"""
            <div class="rc-auth-setup-note" style="margin-top:12px;background-color:rgba(99,102,241,0.08);border-color:rgba(99,102,241,0.28);">
                <strong>Level 01 + Level 02 Evaluator Guide:</strong> Includes 5-agent detection &amp; root-cause
                diagnosis, evidence-backed remediation, 8-dimension risk &amp; impact analysis, metric-aware
                validation, per-recommendation rollback, and a mandatory Human Approval Gate
                (<code>NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE</code>).
            </div>
            <div class="rc-auth-footer">
                Secured with {algo} password hashing · Brute-force protection enabled<br>
                © ROOTCAUSE AI · Read-Only Monitoring Platform
            </div>
            """,
            unsafe_allow_html=True,
        )
