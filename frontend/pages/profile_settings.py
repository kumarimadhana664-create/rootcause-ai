"""User Profile & Account Settings page."""

from __future__ import annotations

from typing import Literal

import streamlit as st

from frontend.api_client import api_client


def render_profile_settings(theme_mode: Literal["light", "dark"] = "dark") -> None:
    user = st.session_state.get("auth_user") or {}

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">User Profile & Account Settings</h1>
            <span class="rc-page-sub">Manage your account credentials, RBAC permissions, and display theme</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Profile Details</div>', unsafe_allow_html=True)
        st.write(f"**Name:** {user.get('full_name', 'Unknown')}")
        st.write(f"**Email:** `{user.get('email', 'Unknown')}`")
        st.write(f"**Role:** `{str(user.get('role', 'viewer')).upper()}`")
        st.write(f"**Created:** `{str(user.get('created_at', ''))[:19]}`")
        st.write(f"**Last Login:** `{str(user.get('last_login_at') or 'Current session')[:19]}`")
        perms = user.get("permissions", [])
        if perms:
            st.markdown("**Assigned Permissions:**")
            st.code(", ".join(perms))
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Display Preferences</div>', unsafe_allow_html=True)
        new_theme = st.selectbox(
            "Interface Theme",
            options=["dark", "light"],
            index=0 if theme_mode == "dark" else 1,
            key="profile_theme_select",
        )
        if st.button("Apply Theme"):
            st.session_state["ui_theme"] = new_theme
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    with c2:
        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Change Password</div>', unsafe_allow_html=True)
        with st.form("rc_change_pw_form"):
            current_pw = st.text_input("Current Password", type="password")
            new_pw = st.text_input(
                "New Password",
                type="password",
                help="Minimum 10 characters with upper, lower, digit, and special character.",
            )
            confirm_pw = st.text_input("Confirm New Password", type="password")
            submitted = st.form_submit_button("Update Password", type="primary")
            if submitted:
                if new_pw != confirm_pw:
                    st.error("New passwords do not match.")
                else:
                    ok, msg = api_client.change_password(user.get("user_id", ""), current_pw, new_pw)
                    if ok:
                        st.success(msg)
                        api_client.logout()
                        st.session_state.pop("auth_user", None)
                        st.session_state.pop("auth_tokens", None)
                        st.rerun()
                    else:
                        st.error(msg)
        st.markdown("</div>", unsafe_allow_html=True)
