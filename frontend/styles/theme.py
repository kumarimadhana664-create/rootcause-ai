"""Enterprise CSS theme and color tokens for ROOTCAUSE AI."""

from __future__ import annotations

from typing import Literal


def get_theme_tokens(mode: Literal["light", "dark"] = "light") -> dict[str, str]:
    if mode == "dark":
        return {
            "bg": "#0B1220",
            "surface": "#111A2E",
            "surface_alt": "#16223B",
            "border": "#24324D",
            "text": "#F1F5F9",
            "text_muted": "#94A3B8",
            "accent": "#3B82F6",
            "accent_soft": "rgba(59, 130, 246, 0.14)",
            "success": "#22C55E",
            "success_bg": "rgba(34, 197, 94, 0.14)",
            "warning": "#F59E0B",
            "warning_bg": "rgba(245, 158, 11, 0.14)",
            "danger": "#EF4444",
            "danger_bg": "rgba(239, 68, 68, 0.14)",
            "grid": "#1E293B",
            "plotly_template": "plotly_dark",
        }
    return {
        "bg": "#F7F8FA",
        "surface": "#FFFFFF",
        "surface_alt": "#F1F3F6",
        "border": "#E2E5EB",
        "text": "#111827",
        "text_muted": "#6B7280",
        "accent": "#2563EB",
        "accent_soft": "#EFF6FF",
        "success": "#15803D",
        "success_bg": "#ECFDF5",
        "warning": "#B45309",
        "warning_bg": "#FFFBEB",
        "danger": "#B91C1C",
        "danger_bg": "#FEF2F2",
        "grid": "#ECEFF4",
        "plotly_template": "plotly_white",
    }


def inject_enterprise_css(mode: Literal["light", "dark"] = "light") -> str:
    t = get_theme_tokens(mode)
    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        color: {t["text"]};
    }}

    .stApp {{
        background-color: {t["bg"]};
    }}

    /* Reduce excessive Streamlit top padding */
    .block-container {{
        padding-top: 1.1rem;
        padding-bottom: 2rem;
        max-width: 1400px;
    }}

    /* Sidebar styling */
    section[data-testid="stSidebar"] {{
        background-color: {t["surface"]};
        border-right: 1px solid {t["border"]};
    }}

    section[data-testid="stSidebar"] .stRadio > div {{
        gap: 0.2rem;
    }}

    section[data-testid="stSidebar"] label {{
        font-size: 0.875rem;
        font-weight: 500;
        color: {t["text"]};
    }}

    /* Top bar */
    .rc-topbar {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 10px 16px;
        margin-bottom: 16px;
    }}

    .rc-brand {{
        display: flex;
        align-items: center;
        gap: 10px;
    }}

    .rc-brand-mark {{
        width: 24px;
        height: 24px;
        border-radius: 4px;
        background-color: {t["accent"]};
        color: #FFFFFF;
        font-weight: 700;
        font-size: 0.78rem;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        letter-spacing: 0.02em;
    }}

    .rc-brand-title {{
        font-size: 0.95rem;
        font-weight: 600;
        color: {t["text"]};
        letter-spacing: -0.01em;
    }}

    .rc-brand-sub {{
        font-size: 0.78rem;
        color: {t["text_muted"]};
        border-left: 1px solid {t["border"]};
        padding-left: 10px;
    }}

    .rc-topbar-meta {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px;
        font-size: 0.78rem;
    }}

    .rc-pill {{
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 3px 9px;
        border-radius: 4px;
        font-size: 0.75rem;
        font-weight: 500;
        border: 1px solid {t["border"]};
        background-color: {t["surface_alt"]};
        color: {t["text"]};
    }}

    .rc-pill-readonly {{
        background-color: {t["success_bg"]};
        color: {t["success"]};
        border-color: {t["border"]};
        font-weight: 600;
    }}

    .rc-pill-warn {{
        background-color: {t["warning_bg"]};
        color: {t["warning"]};
    }}

    .rc-pill-danger {{
        background-color: {t["danger_bg"]};
        color: {t["danger"]};
    }}

    .rc-pill-info {{
        background-color: {t["accent_soft"]};
        color: {t["accent"]};
    }}

    /* Section & page headers */
    .rc-page-header {{
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        border-bottom: 1px solid {t["border"]};
        padding-bottom: 8px;
        margin-bottom: 14px;
    }}

    .rc-page-title {{
        font-size: 1.25rem;
        font-weight: 600;
        color: {t["text"]};
        margin: 0;
        letter-spacing: -0.01em;
    }}

    .rc-page-sub {{
        font-size: 0.82rem;
        color: {t["text_muted"]};
    }}

    /* Compact KPI strip */
    .rc-kpi-strip {{
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        margin-bottom: 16px;
    }}

    .rc-kpi-cell {{
        padding: 12px 16px;
        border-right: 1px solid {t["border"]};
    }}

    .rc-kpi-cell:last-child {{
        border-right: none;
    }}

    .rc-kpi-label {{
        font-size: 0.74rem;
        font-weight: 500;
        color: {t["text_muted"]};
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 4px;
    }}

    .rc-kpi-value {{
        font-size: 1.25rem;
        font-weight: 600;
        color: {t["text"]};
        font-variant-numeric: tabular-nums;
    }}

    .rc-kpi-sub {{
        font-size: 0.75rem;
        color: {t["text_muted"]};
        margin-top: 2px;
    }}

    /* Structured panel (replaces floating card sprawl) */
    .rc-panel {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 14px 16px;
        margin-bottom: 14px;
    }}

    .rc-panel-title {{
        font-size: 0.86rem;
        font-weight: 600;
        color: {t["text"]};
        margin-bottom: 10px;
        padding-bottom: 6px;
        border-bottom: 1px solid {t["border"]};
    }}

    .rc-kv-row {{
        display: flex;
        justify-content: space-between;
        padding: 5px 0;
        font-size: 0.83rem;
        border-bottom: 1px solid {t["surface_alt"]};
    }}

    .rc-kv-key {{
        color: {t["text_muted"]};
        font-weight: 500;
    }}

    .rc-kv-val {{
        color: {t["text"]};
        font-weight: 500;
        font-variant-numeric: tabular-nums;
        text-align: right;
    }}

    .rc-log-box {{
        background-color: {t["surface_alt"]};
        border: 1px solid {t["border"]};
        border-radius: 4px;
        padding: 10px 12px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 0.78rem;
        line-height: 1.5;
        color: {t["text"]};
        overflow-x: auto;
    }}

    @media (max-width: 960px) {{
        .rc-kpi-strip {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
        .rc-kpi-cell {{
            border-bottom: 1px solid {t["border"]};
        }}
    }}

    @media (max-width: 600px) {{
        .rc-kpi-strip {{
            grid-template-columns: 1fr;
        }}
        .rc-kpi-cell {{
            border-right: none;
            border-bottom: 1px solid {t["border"]};
        }}
        .rc-topbar {{
            flex-direction: column;
            align-items: flex-start;
        }}
    }}
    </style>
    """
