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
        overflow-wrap: anywhere;
    }}

    .rc-panel-title {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        font-size: 0.88rem;
        font-weight: 600;
        color: {t["text"]};
        margin-bottom: 10px;
        padding-bottom: 6px;
        border-bottom: 1px solid {t["border"]};
    }}

    .rc-kv-row {{
        display: flex;
        justify-content: space-between;
        gap: 12px;
        padding: 5px 0;
        font-size: 0.83rem;
        border-bottom: 1px solid {t["surface_alt"]};
    }}

    .rc-kv-key {{
        color: {t["text_muted"]};
        font-weight: 500;
        flex-shrink: 0;
    }}

    .rc-kv-val {{
        color: {t["text"]};
        font-weight: 500;
        font-variant-numeric: tabular-nums;
        text-align: right;
        overflow-wrap: anywhere;
    }}

    /* Round 2 workflow progress stepper */
    .rc-stepper {{
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 8px;
        margin-bottom: 10px;
    }}

    .rc-step {{
        background-color: {t["surface_alt"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 8px 10px;
        font-size: 0.8rem;
        min-width: 0;
    }}

    .rc-step-done {{
        border-left: 3px solid {t["success"]};
    }}

    .rc-step-pending {{
        border-left: 3px solid {t["warning"]};
    }}

    .rc-step-failed {{
        border-left: 3px solid {t["danger"]};
    }}

    .rc-step-num {{
        font-size: 0.7rem;
        color: {t["text_muted"]};
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}

    .rc-step-label {{
        font-weight: 600;
        color: {t["text"]};
        margin: 2px 0;
        overflow-wrap: anywhere;
    }}

    .rc-step-status {{
        font-size: 0.72rem;
        font-weight: 600;
    }}

    /* Visual causal chain (Anomaly -> Investigation -> Evidence -> Root Cause) */
    .rc-causal-chain {{
        display: flex;
        flex-wrap: wrap;
        align-items: stretch;
        gap: 8px;
        margin: 10px 0 14px 0;
    }}

    .rc-causal-node {{
        flex: 1 1 160px;
        background-color: {t["surface_alt"]};
        border: 1px solid {t["border"]};
        border-top: 3px solid {t["accent"]};
        border-radius: 6px;
        padding: 10px 12px;
        min-width: 0;
        overflow-wrap: anywhere;
    }}

    .rc-causal-node-label {{
        font-size: 0.7rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: {t["text_muted"]};
        margin-bottom: 4px;
    }}

    .rc-causal-node-body {{
        font-size: 0.82rem;
        color: {t["text"]};
        line-height: 1.4;
    }}

    .rc-causal-arrow {{
        display: flex;
        align-items: center;
        color: {t["text_muted"]};
        font-weight: 700;
        font-size: 1rem;
        padding: 0 2px;
    }}

    /* Prominent safety gate banner */
    .rc-safety-banner {{
        background-color: {t["danger_bg"]};
        border: 1px solid {t["danger"]};
        border-left: 4px solid {t["danger"]};
        border-radius: 6px;
        padding: 12px 16px;
        margin-bottom: 14px;
        color: {t["text"]};
    }}

    .rc-safety-banner-title {{
        font-size: 0.9rem;
        font-weight: 700;
        color: {t["danger"]};
        letter-spacing: 0.02em;
        margin-bottom: 4px;
    }}

    .rc-safety-banner-meta {{
        font-size: 0.8rem;
        color: {t["text"]};
        line-height: 1.45;
    }}

    /* Status & severity badges */
    .rc-badge {{
        display: inline-block;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.03em;
        border: 1px solid {t["border"]};
    }}

    .rc-badge-low {{
        background-color: {t["success_bg"]};
        color: {t["success"]};
    }}

    .rc-badge-medium {{
        background-color: {t["warning_bg"]};
        color: {t["warning"]};
    }}

    .rc-badge-high, .rc-badge-critical {{
        background-color: {t["danger_bg"]};
        color: {t["danger"]};
    }}

    /* Improved table & button readability */
    .stDataFrame {{
        font-size: 0.82rem;
    }}

    .stButton > button {{
        border-radius: 5px;
        font-weight: 500;
        font-size: 0.82rem;
    }}

    section[data-testid="stSidebar"] .stRadio label p {{
        font-size: 0.84rem;
        line-height: 1.3;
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
        white-space: pre-wrap;
        overflow-wrap: anywhere;
    }}

    @media (max-width: 960px) {{
        .rc-kpi-strip {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
        .rc-stepper {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
        .rc-kpi-cell {{
            border-bottom: 1px solid {t["border"]};
        }}
        .rc-page-header {{
            flex-direction: column;
            align-items: flex-start;
            gap: 4px;
        }}
    }}

    @media (max-width: 600px) {{
        .rc-kpi-strip, .rc-stepper {{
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
        .rc-causal-arrow {{
            display: none;
        }}
    }}
    </style>
    """
