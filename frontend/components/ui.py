"""Reusable enterprise UI components for ROOTCAUSE AI Streamlit pages."""

from __future__ import annotations

import html
from typing import Sequence

import streamlit as st


def render_page_header(title: str, subtitle: str) -> None:
    """Render a consistent enterprise page header."""
    st.markdown(
        f"""
        <div class="rc-page-header">
            <h1 class="rc-page-title">{html.escape(title)}</h1>
            <span class="rc-page-sub">{html.escape(subtitle)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_badge(label: str, tone: str = "info") -> str:
    """Return HTML markup for a restrained rounded pill badge."""
    cls_map = {
        "success": "rc-badge-low",
        "low": "rc-badge-low",
        "warning": "rc-badge-medium",
        "medium": "rc-badge-medium",
        "danger": "rc-badge-high",
        "high": "rc-badge-high",
        "critical": "rc-badge-critical",
        "info": "rc-badge-info",
    }
    badge_cls = cls_map.get(tone.lower(), "rc-badge-info")
    return f'<span class="rc-badge {badge_cls}">{html.escape(label)}</span>'


def render_severity_badge(severity: str) -> str:
    """Return HTML badge matching severity level."""
    sev = str(severity or "UNKNOWN").upper()
    return render_status_badge(sev, tone=sev.lower())


def render_kpi_strip(items: Sequence[dict[str, str]]) -> None:
    """Render a 5-column responsive KPI strip from structured dicts.

    Each item accepts: ``label``, ``value``, ``sub``, optional ``color`` and ``value_style``.
    """
    cells: list[str] = []
    for item in items:
        style_parts: list[str] = []
        if item.get("color"):
            style_parts.append(f"color:{item['color']};")
        if item.get("value_style"):
            style_parts.append(item["value_style"])
        style_attr = f' style="{" ".join(style_parts)}"' if style_parts else ""
        cells.append(
            f'<div class="rc-kpi-cell">'
            f'<div class="rc-kpi-label">{html.escape(str(item.get("label", "")))}</div>'
            f'<div class="rc-kpi-value"{style_attr}>{html.escape(str(item.get("value", "N/A")))}</div>'
            f'<div class="rc-kpi-sub">{html.escape(str(item.get("sub", "")))}</div>'
            f"</div>"
        )
    st.markdown(f'<div class="rc-kpi-strip">{"".join(cells)}</div>', unsafe_allow_html=True)


def render_safety_gate_banner(
    execution_status: str = "NOT_EXECUTED_HUMAN_APPROVAL_GATE_ACTIVE",
    title: str = "HUMAN APPROVAL REQUIRED",
    message: str = "RootCause AI does not execute remediation. No infrastructure changes have been applied.",
) -> None:
    """Render the permanent non-negotiable human approval safety banner."""
    st.markdown(
        f"""
        <div class="rc-safety-banner">
            <div class="rc-safety-banner-title">{html.escape(title)}</div>
            <div class="rc-safety-banner-meta">
                <strong>{html.escape(message)}</strong><br>
                Execution Status: <code>{html.escape(execution_status)}</code>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, subtitle: str) -> None:
    """Render a clean bordered empty-state panel."""
    st.markdown(
        f"""
        <div class="rc-empty-state">
            <div class="rc-empty-title">{html.escape(title)}</div>
            <div class="rc-empty-sub">{html.escape(subtitle)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kv_row(key: str, value: str, color: str | None = None) -> str:
    """Return HTML markup for a key-value metadata row."""
    val_style = f' style="color:{color};font-weight:600;"' if color else ""
    return (
        f'<div class="rc-kv-row">'
        f'<span class="rc-kv-key">{html.escape(key)}</span>'
        f'<span class="rc-kv-val"{val_style}>{html.escape(value)}</span>'
        f"</div>"
    )


def render_agent_scanner(
    state: str,
    title: str,
    subtitle: str,
    badge_label: str | None = None,
) -> None:
    """Render a state-driven AI scanner banner.

    Rings animate ONLY when ``state == 'running'``. Other states display static
    color-coded indicators matching real backend execution outcomes.
    """
    norm = str(state or "idle").lower()
    allowed = {"running", "completed", "fallback", "partial", "failed", "idle"}
    state_cls = norm if norm in allowed else "idle"
    tone_map = {
        "completed": "success",
        "fallback": "warning",
        "partial": "warning",
        "failed": "critical",
        "running": "info",
        "idle": "info",
    }
    badge_html = (
        render_status_badge(badge_label, tone=tone_map.get(state_cls, "info"))
        if badge_label
        else ""
    )
    st.markdown(
        f"""
        <div class="rc-scanner-bar state-{state_cls}">
            <div class="rc-scanner-left">
                <div class="rc-scanner-orb" aria-hidden="true">
                    <span class="rc-scanner-ring"></span>
                    <span class="rc-scanner-ring-inner"></span>
                    <span class="rc-scanner-core"></span>
                </div>
                <div>
                    <div class="rc-scanner-title">{html.escape(title)}</div>
                    <div class="rc-scanner-sub">{html.escape(subtitle)}</div>
                </div>
            </div>
            <div>{badge_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_agent_pipeline_cards(executions: Sequence[dict]) -> None:
    """Render the 5-agent visual pipeline card strip from real backend execution records."""
    cards: list[str] = ['<div class="rc-agent-grid">']
    for ex in executions:
        raw_status = str(ex.get("execution_status") or "pending").lower()
        data_source = str(ex.get("data_source") or "").upper()
        failure_reason = str(ex.get("failure_reason") or "").strip()

        if raw_status in {"failed", "timed_out"}:
            cls = "is-failed"
            tone = "critical"
            dot_cls = "is-danger"
        elif raw_status == "running":
            cls = "is-running"
            tone = "info"
            dot_cls = "is-active"
        elif data_source == "FALLBACK" or raw_status in {"fallback", "partial"}:
            cls = "is-fallback"
            tone = "warning"
            dot_cls = "is-warn"
        elif raw_status == "completed":
            cls = "is-completed"
            tone = "success"
            dot_cls = "is-ok"
        else:
            cls = "is-pending"
            tone = "info"
            dot_cls = ""

        name = html.escape(str(ex.get("agent_name", "Agent")))
        dur = float(ex.get("duration_ms") or 0.0)
        retries = int(ex.get("retry_count") or 0)
        model = str(ex.get("model_name") or "").strip()
        src_label = data_source or "N/A"
        status_label = raw_status.upper()
        if raw_status == "completed" and data_source == "FALLBACK":
            status_label = "FALLBACK"

        meta_parts = [f"{dur:.1f} ms", f"src: {src_label}"]
        if retries > 0:
            meta_parts.append(f"retries: {retries}")
        if model:
            meta_parts.append(model)

        reason_html = (
            f'<div class="rc-agent-reason">{html.escape(failure_reason[:140])}</div>'
            if failure_reason
            else ""
        )
        cards.append(
            f'<div class="rc-agent-card {cls}">'
            f'<div class="rc-agent-card-head">'
            f'<span style="display:inline-flex;align-items:center;gap:6px;min-width:0;">'
            f'<span class="rc-status-dot {dot_cls}" aria-hidden="true"></span>'
            f'<span class="rc-agent-name">{name}</span>'
            f"</span>"
            f"{render_status_badge(status_label, tone=tone)}"
            f"</div>"
            f'<div class="rc-agent-meta">{html.escape(" · ".join(meta_parts))}</div>'
            f"{reason_html}"
            f"</div>"
        )
    cards.append("</div>")
    st.markdown("".join(cards), unsafe_allow_html=True)
