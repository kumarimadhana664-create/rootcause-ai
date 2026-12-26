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
