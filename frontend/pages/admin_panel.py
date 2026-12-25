"""Admin Dashboard & Security Audit Logs page (RBAC: Admin only)."""

from __future__ import annotations

from typing import Literal

import pandas as pd
import streamlit as st

from frontend.api_client import api_client


def render_admin_dashboard(theme_mode: Literal["light", "dark"] = "dark") -> None:
    user = st.session_state.get("auth_user") or {}
    if user.get("role") != "admin":
        st.error("Access Denied — Administrator role is required to manage users.")
        return

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Admin Dashboard</h1>
            <span class="rc-page-sub">Manage user accounts, RBAC role assignments, and account activation</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    users = api_client.list_users()
    if users:
        st.dataframe(pd.DataFrame(users), use_container_width=True, hide_index=True)

        st.markdown('<div class="rc-panel"><div class="rc-panel-title">Update User Role / Status</div>', unsafe_allow_html=True)
        user_ids = [u["user_id"] for u in users]
        selected_uid = st.selectbox(
            "Select User",
            options=user_ids,
            format_func=lambda uid: next(
                (f"{u['email']} ({u['role'].upper()})" for u in users if u["user_id"] == uid), uid
            ),
        )
        target = next(u for u in users if u["user_id"] == selected_uid)
        c1, c2, c3 = st.columns([1.2, 1.0, 1.0])
        with c1:
            roles = ["admin", "engineer", "viewer"]
            new_role = st.selectbox("Role", roles, index=roles.index(target["role"]))
        with c2:
            new_active = st.checkbox("Account Active", value=bool(target["is_active"]))
        with c3:
            st.write("")
            if st.button("Save Changes", type="primary", use_container_width=True):
                ok, msg = api_client.update_user(selected_uid, user, role=new_role, is_active=new_active)
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)
        st.markdown("</div>", unsafe_allow_html=True)


def render_audit_logs(theme_mode: Literal["light", "dark"] = "dark") -> None:
    user = st.session_state.get("auth_user") or {}
    if user.get("role") not in {"admin", "engineer"}:
        st.error("Access Denied — Engineer or Administrator role is required to view the audit trail.")
        return

    st.markdown(
        """
        <div class="rc-page-header">
            <h1 class="rc-page-title">Audit Trail</h1>
            <span class="rc-page-sub">Immutable record of incidents, diagnoses, approval packages, human decisions, and security events</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    event_filter = st.selectbox(
        "Filter Event Type",
        options=[
            "ALL",
            "approval.package_generated",
            "approval.decision",
            "approval.package_pdf_exported",
            "workflow.run",
            "incident.lifecycle_updated",
            "auth.register",
            "auth.login",
            "auth.login_failed",
            "auth.lockout",
            "auth.logout",
            "auth.password_change",
            "rbac.denied",
            "rbac.user_updated",
            "settings.updated",
            "report.export_pdf",
            "report.export_csv",
        ],
    )
    logs = api_client.list_audit_logs(limit=200, event_type=None if event_filter == "ALL" else event_filter)
    if logs:
        df = pd.DataFrame(
            [
                {
                    "Timestamp": l["timestamp"][:19],
                    "Event": l["event_type"],
                    "Status": l["status"].upper(),
                    "Actor": l.get("actor_email") or "anonymous",
                    "Role": l.get("actor_role") or "—",
                    "Action": l["action"],
                    "Resource": l["resource"],
                    "IP": l["ip_address"],
                    "Details": str(l.get("details", {})),
                }
                for l in logs
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No audit events recorded for the selected filter.")
