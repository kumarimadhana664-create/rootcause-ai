"""Enterprise CSS theme and color tokens for ROOTCAUSE AI.

Dark mode uses the exact enterprise AIOps palette:
- Main background: #0B1120
- Sidebar: #0F172A
- Card / surface: #151F32
- Secondary surface: #1B2940
- Primary accent: #38BDF8
- Secondary accent: #6366F1
- Success: #22C55E
- Warning: #F59E0B
- Critical: #EF4444
- Main text: #F8FAFC
- Secondary text: #94A3B8
- Borders: #263449
"""

from __future__ import annotations

from typing import Literal


def get_theme_tokens(mode: Literal["light", "dark"] = "dark") -> dict[str, str]:
    if mode == "dark":
        return {
            "bg": "#0B1120",
            "sidebar": "#0F172A",
            "surface": "#151F32",
            "surface_alt": "#1B2940",
            "border": "#263449",
            "text": "#F8FAFC",
            "text_muted": "#94A3B8",
            "accent": "#38BDF8",
            "accent_secondary": "#6366F1",
            "accent_soft": "rgba(56, 189, 248, 0.12)",
            "success": "#22C55E",
            "success_bg": "rgba(34, 197, 94, 0.12)",
            "warning": "#F59E0B",
            "warning_bg": "rgba(245, 158, 11, 0.12)",
            "danger": "#EF4444",
            "danger_bg": "rgba(239, 68, 68, 0.12)",
            "grid": "#1E293B",
            "plotly_template": "plotly_dark",
        }
    return {
        "bg": "#F4F6FA",
        "sidebar": "#FFFFFF",
        "surface": "#FFFFFF",
        "surface_alt": "#F1F5F9",
        "border": "#E2E8F0",
        "text": "#0F172A",
        "text_muted": "#64748B",
        "accent": "#0284C7",
        "accent_secondary": "#4F46E5",
        "accent_soft": "#E0F2FE",
        "success": "#15803D",
        "success_bg": "#ECFDF5",
        "warning": "#B45309",
        "warning_bg": "#FFFBEB",
        "danger": "#B91C1C",
        "danger_bg": "#FEF2F2",
        "grid": "#E2E8F0",
        "plotly_template": "plotly_white",
    }


def inject_enterprise_css(mode: Literal["light", "dark"] = "dark") -> str:
    t = get_theme_tokens(mode)
    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        color: {t["text"]};
    }}

    .stApp,
    [data-testid="stAppViewContainer"] {{
        background-color: {t["bg"]} !important;
        background-image:
            radial-gradient(ellipse 68% 45% at 12% 10%, rgba(99, 102, 241, 0.22), transparent 62%),
            radial-gradient(ellipse 58% 42% at 88% 14%, rgba(56, 189, 248, 0.16), transparent 60%),
            radial-gradient(ellipse 60% 45% at 50% 98%, rgba(139, 92, 246, 0.14), transparent 62%),
            linear-gradient(rgba(148, 163, 184, 0.045) 1px, transparent 1px),
            linear-gradient(90deg, rgba(148, 163, 184, 0.045) 1px, transparent 1px) !important;
        background-size: auto, auto, auto, 42px 42px, 42px 42px !important;
        background-attachment: fixed !important;
    }}

    [data-testid="stMain"],
    .main {{
        background: transparent !important;
    }}

    @keyframes rcAuroraShift {{
        0%, 100% {{ opacity: 0.72; transform: translate3d(0, 0, 0) scale(1); }}
        50% {{ opacity: 1; transform: translate3d(0, -10px, 0) scale(1.03); }}
    }}

    [data-testid="stAppViewContainer"]::before {{
        content: "";
        position: fixed;
        inset: 0;
        pointer-events: none;
        z-index: 0;
        background:
            radial-gradient(circle at 22% 18%, rgba(99, 102, 241, 0.14), transparent 34%),
            radial-gradient(circle at 78% 26%, rgba(56, 189, 248, 0.11), transparent 32%);
        animation: rcAuroraShift 12s ease-in-out infinite;
    }}

    .block-container {{
        position: relative;
        z-index: 1;
    }}

    /* Enterprise motion keyframes (strictly state-driven & reduced-motion safe) */
    @keyframes rcFadeUp {{
        from {{
            opacity: 0;
            transform: translateY(8px);
        }}
        to {{
            opacity: 1;
            transform: translateY(0);
        }}
    }}

    @keyframes rcPulseDot {{
        0%, 100% {{
            transform: scale(1);
            opacity: 1;
        }}
        50% {{
            transform: scale(1.35);
            opacity: 0.65;
        }}
    }}

    @keyframes rcRadarSpin {{
        from {{ transform: rotate(0deg); }}
        to {{ transform: rotate(360deg); }}
    }}

    @keyframes rcRadarSpinRev {{
        from {{ transform: rotate(360deg); }}
        to {{ transform: rotate(0deg); }}
    }}

    @keyframes rcFlowPulse {{
        0% {{ background-position: 0% 50%; }}
        100% {{ background-position: 200% 50%; }}
    }}

    /* Safe chrome-hiding CSS ONLY — MUST keep header/stSidebarCollapsedControl visible
       so the sidebar expand/collapse arrow (>>) always works on desktop and mobile! */
    #MainMenu {{
        visibility: hidden;
    }}
    footer {{
        visibility: hidden;
    }}
    div[data-testid="stDecoration"],
    .stDeployButton,
    .viewerBadge_container__r5tak,
    a[href*="streamlit.io/cloud"] {{
        display: none !important;
    }}
    header[data-testid="stHeader"] {{
        background-color: transparent !important;
    }}
    [data-testid="stSidebarCollapsedControl"],
    [data-testid="stExpandSidebarButton"],
    button[kind="header"] {{
        visibility: visible !important;
        display: inline-flex !important;
        color: {t["text"]} !important;
        background-color: {t["surface"]} !important;
        border: 1px solid {t["border"]} !important;
        border-radius: 6px !important;
    }}

    .block-container {{
        padding-top: 1.0rem;
        padding-bottom: 2.2rem;
        max-width: 1440px;
    }}

    /* Sidebar shell */
    section[data-testid="stSidebar"] {{
        background-color: {t["sidebar"]};
        border-right: 1px solid {t["border"]};
    }}

    section[data-testid="stSidebar"] > div:first-child {{
        padding-top: 1rem;
    }}

    section[data-testid="stSidebar"] .stRadio > div {{
        gap: 0.16rem;
    }}

    section[data-testid="stSidebar"] .stRadio label {{
        font-size: 0.84rem;
        font-weight: 500;
        color: {t["text_muted"]};
        padding: 0.34rem 0.65rem;
        border-radius: 6px;
        border: 1px solid transparent;
        transition: background-color 0.12s ease, color 0.12s ease, border-color 0.12s ease;
        width: 100%;
    }}

    section[data-testid="stSidebar"] .stRadio label:hover {{
        background-color: {t["surface_alt"]};
        color: {t["text"]};
    }}

    section[data-testid="stSidebar"] .stRadio label:has(input:checked) {{
        background: linear-gradient(90deg, rgba(99, 102, 241, 0.22) 0%, rgba(56, 189, 248, 0.10) 100%);
        color: {t["accent"]};
        border-color: rgba(56, 189, 248, 0.38);
        box-shadow: inset 3px 0 0 #38BDF8, 0 2px 10px rgba(56, 189, 248, 0.12);
        font-weight: 600;
    }}

    section[data-testid="stSidebar"] .stRadio label p {{
        font-size: 0.84rem;
        line-height: 1.3;
        margin: 0;
    }}

    .rc-sidebar-brand {{
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 2px 4px 10px 4px;
    }}

    .rc-sidebar-title {{
        font-size: 0.96rem;
        font-weight: 700;
        color: {t["text"]};
        letter-spacing: 0.01em;
        line-height: 1.2;
    }}

    .rc-sidebar-sub {{
        font-size: 0.72rem;
        color: {t["text_muted"]};
    }}

    .rc-sidebar-user {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 8px;
        padding: 10px 12px;
        margin: 6px 0 10px 0;
        font-size: 0.78rem;
        line-height: 1.45;
    }}

    /* Compact topbar */
    .rc-topbar {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
        background: linear-gradient(135deg, rgba(21, 31, 50, 0.92) 0%, rgba(15, 23, 42, 0.94) 100%);
        backdrop-filter: blur(12px);
        border: 1px solid rgba(99, 102, 241, 0.26);
        border-radius: 12px;
        padding: 11px 16px;
        margin-bottom: 16px;
        box-shadow: 0 8px 26px rgba(0, 0, 0, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.05);
        animation: rcFadeUp 0.26s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    .rc-brand {{
        display: flex;
        align-items: center;
        gap: 10px;
    }}

    .rc-brand-mark {{
        width: 28px;
        height: 28px;
        border-radius: 8px;
        background: linear-gradient(135deg, #6366F1 0%, #8B5CF6 55%, #38BDF8 100%);
        border: 1px solid rgba(139, 92, 246, 0.65);
        box-shadow: 0 0 16px rgba(99, 102, 241, 0.45);
        color: #FFFFFF;
        font-weight: 700;
        font-size: 0.76rem;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        letter-spacing: 0.03em;
        flex-shrink: 0;
    }}

    .rc-brand-title {{
        font-size: 0.94rem;
        font-weight: 600;
        color: {t["text"]};
        letter-spacing: -0.01em;
    }}

    .rc-brand-crumb {{
        font-size: 0.8rem;
        color: {t["text_muted"]};
        border-left: 1px solid {t["border"]};
        padding-left: 10px;
    }}

    .rc-brand-sub {{
        font-size: 0.76rem;
        color: {t["text_muted"]};
        border-left: 1px solid {t["border"]};
        padding-left: 10px;
    }}

    .rc-topbar-meta {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px;
        font-size: 0.76rem;
    }}

    .rc-pill {{
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 3px 9px;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 600;
        border: 1px solid {t["border"]};
        background-color: {t["surface_alt"]};
        color: {t["text"]};
        letter-spacing: 0.01em;
    }}

    .rc-pill-readonly {{
        background-color: {t["success_bg"]};
        color: {t["success"]};
        border-color: rgba(34, 197, 94, 0.35);
    }}

    .rc-pill-warn {{
        background-color: {t["warning_bg"]};
        color: {t["warning"]};
        border-color: rgba(245, 158, 11, 0.35);
    }}

    .rc-pill-danger {{
        background-color: {t["danger_bg"]};
        color: {t["danger"]};
        border-color: rgba(239, 68, 68, 0.35);
    }}

    .rc-pill-info {{
        background-color: {t["accent_soft"]};
        color: {t["accent"]};
        border-color: rgba(56, 189, 248, 0.35);
    }}

    /* Page header */
    .rc-page-header {{
        display: flex;
        flex-wrap: wrap;
        align-items: baseline;
        justify-content: space-between;
        gap: 8px;
        border-bottom: 1px solid {t["border"]};
        padding-bottom: 10px;
        margin-bottom: 14px;
        animation: rcFadeUp 0.28s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    .rc-page-title {{
        font-size: 1.32rem;
        font-weight: 600;
        color: {t["text"]};
        margin: 0;
        letter-spacing: -0.02em;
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
        border-radius: 10px;
        margin-bottom: 16px;
        overflow: hidden;
        box-shadow: 0 4px 18px rgba(0, 0, 0, 0.18);
        animation: rcFadeUp 0.32s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    .rc-kpi-cell {{
        padding: 13px 16px;
        border-right: 1px solid {t["border"]};
        min-width: 0;
        transition: background-color 0.18s ease, box-shadow 0.18s ease;
    }}

    .rc-kpi-cell:hover {{
        background-color: rgba(56, 189, 248, 0.04);
    }}

    .rc-kpi-cell:last-child {{
        border-right: none;
    }}

    .rc-kpi-label {{
        font-size: 0.7rem;
        font-weight: 600;
        color: {t["text_muted"]};
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 5px;
    }}

    .rc-kpi-value {{
        font-size: 1.25rem;
        font-weight: 700;
        color: {t["text"]};
        font-variant-numeric: tabular-nums;
        overflow-wrap: anywhere;
    }}

    .rc-kpi-sub {{
        font-size: 0.74rem;
        color: {t["text_muted"]};
        margin-top: 3px;
    }}

    /* Structured panel */
    .rc-panel {{
        background-color: {t["surface"]};
        border: 1px solid {t["border"]};
        border-radius: 10px;
        padding: 15px 18px;
        margin-bottom: 14px;
        overflow-wrap: anywhere;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.16);
        transition: border-color 0.18s ease, box-shadow 0.18s ease;
        animation: rcFadeUp 0.34s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    .rc-panel:hover {{
        border-color: rgba(99, 102, 241, 0.32);
    }}

    .rc-panel-title {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        font-size: 0.9rem;
        font-weight: 600;
        color: {t["text"]};
        margin-bottom: 10px;
        padding-bottom: 8px;
        border-bottom: 1px solid {t["border"]};
    }}

    .rc-kv-row {{
        display: flex;
        justify-content: space-between;
        gap: 12px;
        padding: 6px 0;
        font-size: 0.82rem;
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
        border-radius: 8px;
        padding: 9px 11px;
        font-size: 0.8rem;
        min-width: 0;
        transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }}

    .rc-step:hover {{
        transform: translateY(-2px);
        border-color: rgba(56, 189, 248, 0.38);
        box-shadow: 0 6px 14px rgba(0, 0, 0, 0.22);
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
        font-size: 0.68rem;
        color: {t["text_muted"]};
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }}

    .rc-step-label {{
        font-weight: 600;
        color: {t["text"]};
        margin: 2px 0;
        overflow-wrap: anywhere;
    }}

    .rc-step-status {{
        font-size: 0.7rem;
        font-weight: 700;
        letter-spacing: 0.03em;
    }}

    /* Visual causal chain */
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
        border-radius: 8px;
        padding: 10px 12px;
        min-width: 0;
        overflow-wrap: anywhere;
        transition: transform 0.16s ease, box-shadow 0.16s ease;
    }}

    .rc-causal-node:hover {{
        transform: translateY(-2px);
        box-shadow: 0 6px 16px rgba(0, 0, 0, 0.22);
    }}

    /* Status indicator dot (pulses ONLY for active/critical states) */
    .rc-status-dot {{
        display: inline-block;
        width: 7px;
        height: 7px;
        border-radius: 999px;
        flex-shrink: 0;
        background-color: {t["text_muted"]};
    }}
    .rc-status-dot.is-ok {{
        background-color: {t["success"]};
        box-shadow: 0 0 8px rgba(34, 197, 94, 0.55);
    }}
    .rc-status-dot.is-warn {{
        background-color: {t["warning"]};
        box-shadow: 0 0 8px rgba(245, 158, 11, 0.45);
    }}
    .rc-status-dot.is-danger {{
        background-color: {t["danger"]};
        box-shadow: 0 0 10px rgba(239, 68, 68, 0.65);
        animation: rcPulseDot 1.8s ease-in-out infinite;
    }}
    .rc-status-dot.is-active {{
        background-color: {t["accent"]};
        box-shadow: 0 0 10px rgba(56, 189, 248, 0.7);
        animation: rcPulseDot 1.4s ease-in-out infinite;
    }}

    /* AI Scanner banner (rotation ONLY when backend state is running) */
    .rc-scanner-bar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 14px;
        background: linear-gradient(135deg, rgba(21, 31, 50, 0.96) 0%, rgba(15, 23, 42, 0.96) 100%);
        border: 1px solid {t["border"]};
        border-radius: 10px;
        padding: 13px 16px;
        margin-bottom: 14px;
        box-shadow: 0 6px 20px rgba(0, 0, 0, 0.2);
        animation: rcFadeUp 0.28s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
    .rc-scanner-bar.state-completed {{ border-color: rgba(34, 197, 94, 0.42); }}
    .rc-scanner-bar.state-fallback, .rc-scanner-bar.state-partial {{ border-color: rgba(245, 158, 11, 0.45); }}
    .rc-scanner-bar.state-failed {{ border-color: rgba(239, 68, 68, 0.48); }}
    .rc-scanner-bar.state-running {{ border-color: rgba(99, 102, 241, 0.55); }}

    .rc-scanner-left {{
        display: flex;
        align-items: center;
        gap: 14px;
        min-width: 0;
    }}
    .rc-scanner-orb {{
        position: relative;
        width: 42px;
        height: 42px;
        flex-shrink: 0;
        display: inline-flex;
        align-items: center;
        justify-content: center;
    }}
    .rc-scanner-ring {{
        position: absolute;
        inset: 0;
        border-radius: 999px;
        border: 2px solid {t["border"]};
    }}
    .rc-scanner-ring-inner {{
        position: absolute;
        inset: 6px;
        border-radius: 999px;
        border: 1.5px dashed rgba(148, 163, 184, 0.35);
    }}
    .rc-scanner-core {{
        width: 12px;
        height: 12px;
        border-radius: 999px;
        background-color: {t["text_muted"]};
    }}
    .rc-scanner-bar.state-running .rc-scanner-ring {{
        border-color: rgba(99, 102, 241, 0.25);
        border-top-color: #6366F1;
        border-right-color: #38BDF8;
        animation: rcRadarSpin 1.8s linear infinite;
    }}
    .rc-scanner-bar.state-running .rc-scanner-ring-inner {{
        border-color: rgba(56, 189, 248, 0.45);
        animation: rcRadarSpinRev 2.6s linear infinite;
    }}
    .rc-scanner-bar.state-running .rc-scanner-core {{
        background: linear-gradient(135deg, #6366F1, #38BDF8);
        box-shadow: 0 0 12px rgba(99, 102, 241, 0.8);
    }}
    .rc-scanner-bar.state-completed .rc-scanner-ring {{ border-color: rgba(34, 197, 94, 0.65); }}
    .rc-scanner-bar.state-completed .rc-scanner-core {{
        background-color: {t["success"]};
        box-shadow: 0 0 10px rgba(34, 197, 94, 0.55);
    }}
    .rc-scanner-bar.state-fallback .rc-scanner-ring,
    .rc-scanner-bar.state-partial .rc-scanner-ring {{ border-color: rgba(245, 158, 11, 0.7); }}
    .rc-scanner-bar.state-fallback .rc-scanner-core,
    .rc-scanner-bar.state-partial .rc-scanner-core {{
        background-color: {t["warning"]};
        box-shadow: 0 0 10px rgba(245, 158, 11, 0.55);
    }}
    .rc-scanner-bar.state-failed .rc-scanner-ring {{ border-color: rgba(239, 68, 68, 0.75); }}
    .rc-scanner-bar.state-failed .rc-scanner-core {{
        background-color: {t["danger"]};
        box-shadow: 0 0 10px rgba(239, 68, 68, 0.6);
    }}
    .rc-scanner-title {{
        font-size: 0.9rem;
        font-weight: 600;
        color: {t["text"]};
        line-height: 1.3;
    }}
    .rc-scanner-sub {{
        font-size: 0.77rem;
        color: {t["text_muted"]};
        line-height: 1.4;
    }}

    /* Command Center 5-agent pipeline cards */
    .rc-agent-grid {{
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        gap: 10px;
        margin: 8px 0 14px 0;
    }}
    .rc-agent-card {{
        position: relative;
        background-color: {t["surface_alt"]};
        border: 1px solid {t["border"]};
        border-top: 3px solid {t["border"]};
        border-radius: 9px;
        padding: 11px 12px;
        min-width: 0;
        transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }}
    .rc-agent-card:hover {{
        transform: translateY(-2px);
        box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
    }}
    .rc-agent-card.is-completed {{
        border-top-color: {t["success"]};
        border-color: rgba(34, 197, 94, 0.30);
    }}
    .rc-agent-card.is-fallback, .rc-agent-card.is-partial {{
        border-top-color: {t["warning"]};
        border-color: rgba(245, 158, 11, 0.38);
    }}
    .rc-agent-card.is-failed {{
        border-top-color: {t["danger"]};
        border-color: rgba(239, 68, 68, 0.42);
    }}
    .rc-agent-card.is-running {{
        border-top-color: {t["accent_secondary"]};
        border-color: rgba(99, 102, 241, 0.48);
    }}
    .rc-agent-card-head {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 6px;
        margin-bottom: 5px;
    }}
    .rc-agent-name {{
        font-size: 0.78rem;
        font-weight: 600;
        color: {t["text"]};
        line-height: 1.25;
        overflow-wrap: anywhere;
    }}
    .rc-agent-meta {{
        font-size: 0.7rem;
        color: {t["text_muted"]};
        line-height: 1.4;
        margin-top: 4px;
        font-variant-numeric: tabular-nums;
    }}
    .rc-agent-reason {{
        margin-top: 6px;
        padding: 4px 7px;
        border-radius: 5px;
        background-color: {t["warning_bg"]};
        color: {t["warning"]};
        font-size: 0.68rem;
        line-height: 1.35;
        overflow-wrap: anywhere;
    }}
    .rc-agent-card.is-failed .rc-agent-reason {{
        background-color: {t["danger_bg"]};
        color: {t["danger"]};
    }}

    .rc-causal-node-label {{
        font-size: 0.69rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: {t["text_muted"]};
        margin-bottom: 4px;
    }}

    .rc-causal-node-body {{
        font-size: 0.82rem;
        color: {t["text"]};
        line-height: 1.45;
    }}

    .rc-causal-arrow {{
        display: flex;
        align-items: center;
        color: {t["accent"]};
        font-weight: 700;
        font-size: 1rem;
        padding: 0 2px;
    }}

    /* Mandatory safety gate banner */
    .rc-safety-banner {{
        background-color: {t["danger_bg"]};
        border: 1px solid rgba(239, 68, 68, 0.45);
        border-left: 4px solid {t["danger"]};
        border-radius: 8px;
        padding: 12px 16px;
        margin-bottom: 14px;
        color: {t["text"]};
    }}

    .rc-safety-banner-title {{
        font-size: 0.88rem;
        font-weight: 700;
        color: {t["danger"]};
        letter-spacing: 0.03em;
        margin-bottom: 4px;
    }}

    .rc-safety-banner-meta {{
        font-size: 0.8rem;
        color: {t["text"]};
        line-height: 1.5;
    }}

    /* Empty state */
    .rc-empty-state {{
        background-color: {t["surface"]};
        border: 1px dashed {t["border"]};
        border-radius: 8px;
        padding: 28px 20px;
        text-align: center;
        margin: 12px 0;
    }}

    .rc-empty-title {{
        font-size: 0.96rem;
        font-weight: 600;
        color: {t["text"]};
        margin-bottom: 6px;
    }}

    .rc-empty-sub {{
        font-size: 0.82rem;
        color: {t["text_muted"]};
    }}

    /* Status & severity badges */
    .rc-badge {{
        display: inline-block;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.7rem;
        font-weight: 600;
        letter-spacing: 0.03em;
        border: 1px solid {t["border"]};
    }}

    .rc-badge-low {{
        background-color: {t["success_bg"]};
        color: {t["success"]};
        border-color: rgba(34, 197, 94, 0.35);
    }}

    .rc-badge-medium {{
        background-color: {t["warning_bg"]};
        color: {t["warning"]};
        border-color: rgba(245, 158, 11, 0.35);
    }}

    .rc-badge-high, .rc-badge-critical {{
        background-color: {t["danger_bg"]};
        color: {t["danger"]};
        border-color: rgba(239, 68, 68, 0.35);
    }}

    .rc-badge-info {{
        background-color: {t["accent_soft"]};
        color: {t["accent"]};
        border-color: rgba(56, 189, 248, 0.35);
    }}

    /* Buttons, tabs, dataframes & inputs */
    .stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
        border-radius: 10px;
        font-weight: 600;
        font-size: 0.85rem;
        border: 1px solid {t["border"]};
        transition: transform 0.08s ease, border-color 0.12s ease, opacity 0.12s ease;
    }}

    .stButton > button[kind="primary"],
    .stDownloadButton > button[kind="primary"],
    .stFormSubmitButton > button[kind="primary"] {{
        background: linear-gradient(135deg, #6366F1 0%, #8B5CF6 100%);
        border: 1px solid rgba(139, 92, 246, 0.55);
        color: #FFFFFF;
        box-shadow: 0 4px 14px rgba(99, 102, 241, 0.25);
    }}

    .stButton > button[kind="primary"]:hover,
    .stDownloadButton > button[kind="primary"]:hover,
    .stFormSubmitButton > button[kind="primary"]:hover {{
        opacity: 0.94;
        border-color: #A78BFA;
    }}

    /* Restyled dark input fields matching card surface with indigo focus ring */
    div[data-testid="stTextInput"] label p,
    div[data-testid="stNumberInput"] label p,
    div[data-testid="stTextArea"] label p,
    div[data-testid="stSelectbox"] label p {{
        font-size: 0.8125rem;
        font-weight: 500;
        color: #CBD5E1;
    }}

    div[data-baseweb="input"],
    div[data-baseweb="base-input"],
    div[data-baseweb="textarea"] {{
        background-color: #16233C !important;
        border-color: #24344D !important;
        border-radius: 10px !important;
        color: #E8EEF7 !important;
    }}

    div[data-baseweb="input"] input,
    div[data-baseweb="base-input"] input,
    div[data-baseweb="textarea"] textarea {{
        background-color: transparent !important;
        color: #E8EEF7 !important;
    }}

    div[data-baseweb="input"]:focus-within,
    div[data-baseweb="textarea"]:focus-within {{
        border-color: #6366F1 !important;
        box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.28) !important;
    }}

    /* Auth split-screen brand panel & segmented pill toggle */
    .rc-auth-brand-panel {{
        position: relative;
        overflow: hidden;
        background: linear-gradient(155deg, rgba(17, 26, 46, 0.96) 0%, rgba(11, 18, 34, 0.98) 100%);
        backdrop-filter: blur(14px);
        border: 1px solid rgba(99, 102, 241, 0.34);
        border-radius: 16px;
        padding: 36px 32px;
        margin-top: 2.0rem;
        box-shadow: 0 18px 46px rgba(0, 0, 0, 0.38), 0 0 40px rgba(99, 102, 241, 0.12);
        animation: rcFadeUp 0.42s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    .rc-auth-brand-panel::before {{
        content: "";
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 3px;
        background: linear-gradient(90deg, #6366F1 0%, #8B5CF6 45%, #38BDF8 100%);
    }}

    .rc-auth-logo-row {{
        display: flex;
        align-items: center;
        gap: 14px;
        margin-bottom: 18px;
    }}

    .rc-auth-logo-wrap {{
        position: relative;
        width: 56px;
        height: 56px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}

    .rc-auth-logo-halo {{
        position: absolute;
        inset: -3px;
        border-radius: 16px;
        border: 1.5px solid transparent;
        border-top-color: #6366F1;
        border-right-color: #38BDF8;
        animation: rcRadarSpin 5s linear infinite;
        opacity: 0.85;
    }}

    .rc-auth-logo-tile {{
        width: 46px;
        height: 46px;
        border-radius: 12px;
        background: linear-gradient(135deg, #6366F1 0%, #8B5CF6 60%, #38BDF8 100%);
        color: #FFFFFF;
        font-weight: 700;
        font-size: 1.1rem;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        letter-spacing: 0.03em;
        box-shadow: 0 0 24px rgba(99, 102, 241, 0.48);
        flex-shrink: 0;
    }}

    .rc-auth-title {{
        margin: 0;
        font-size: 1.85rem;
        font-weight: 700;
        color: #E8EEF7;
        letter-spacing: -0.025em;
        line-height: 1.15;
    }}

    .rc-auth-tagline {{
        margin: 0 0 18px 0;
        font-size: 0.92rem;
        color: #94A3B8;
        line-height: 1.5;
    }}

    .rc-auth-features {{
        display: flex;
        flex-direction: column;
        gap: 12px;
        margin: 22px 0 24px 0;
        padding-top: 18px;
        border-top: 1px solid #24344D;
    }}

    .rc-auth-feature {{
        display: flex;
        align-items: flex-start;
        gap: 12px;
        background-color: rgba(22, 35, 60, 0.86);
        border: 1px solid #24344D;
        border-radius: 10px;
        padding: 11px 14px;
        transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
        animation: rcFadeUp 0.48s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
    .rc-auth-feature:nth-child(2) {{ animation-delay: 0.08s; }}
    .rc-auth-feature:nth-child(3) {{ animation-delay: 0.16s; }}
    .rc-auth-feature:hover {{
        transform: translateX(4px);
        border-color: rgba(56, 189, 248, 0.45);
        box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
    }}

    .rc-auth-feature-dot {{
        width: 8px;
        height: 8px;
        border-radius: 999px;
        background: #38BDF8;
        margin-top: 6px;
        flex-shrink: 0;
    }}

    .rc-auth-feature-title {{
        font-size: 0.85rem;
        font-weight: 600;
        color: #E8EEF7;
        margin-bottom: 2px;
    }}

    .rc-auth-feature-desc {{
        font-size: 0.77rem;
        color: #94A3B8;
        line-height: 1.4;
    }}

    .rc-auth-meta {{
        font-size: 0.74rem;
        color: #64748B;
        display: flex;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px;
    }}

    .rc-auth-form-card {{
        position: relative;
        overflow: hidden;
        background: linear-gradient(160deg, rgba(17, 26, 46, 0.96) 0%, rgba(15, 23, 42, 0.98) 100%);
        backdrop-filter: blur(14px);
        border: 1px solid rgba(56, 189, 248, 0.28);
        border-radius: 16px;
        padding: 24px 26px 10px 26px;
        margin-top: 2.0rem;
        box-shadow: 0 18px 46px rgba(0, 0, 0, 0.36), 0 0 36px rgba(56, 189, 248, 0.08);
        animation: rcFadeUp 0.48s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
    .rc-auth-form-card::before {{
        content: "";
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 3px;
        background: linear-gradient(90deg, #38BDF8 0%, #6366F1 100%);
    }}

    .rc-auth-setup-note {{
        background-color: rgba(56, 189, 248, 0.08);
        border: 1px solid rgba(56, 189, 248, 0.28);
        border-radius: 10px;
        padding: 10px 13px;
        font-size: 0.79rem;
        color: #CBD5E1;
        margin-bottom: 14px;
        line-height: 1.45;
    }}

    .rc-pw-meter-wrap {{
        margin: 4px 0 10px 0;
    }}

    .rc-pw-meter-track {{
        height: 6px;
        width: 100%;
        background-color: #24344D;
        border-radius: 999px;
        overflow: hidden;
        margin-bottom: 4px;
    }}

    .rc-pw-meter-bar {{
        height: 100%;
        border-radius: 999px;
        transition: width 0.18s ease;
    }}

    .rc-auth-footer {{
        text-align: center;
        font-size: 0.76rem;
        color: #94A3B8;
        margin-top: 14px;
        line-height: 1.5;
    }}

    div[data-testid="stRadio"][aria-label="Authentication Mode"] > div {{
        background-color: #16233C;
        border: 1px solid #24344D;
        border-radius: 10px;
        padding: 4px;
        gap: 6px;
    }}

    div[data-testid="stRadio"][aria-label="Authentication Mode"] label {{
        flex: 1 1 0;
        justify-content: center;
        border-radius: 8px;
        padding: 6px 12px;
        margin: 0;
        font-size: 0.84rem;
        font-weight: 500;
        color: #94A3B8;
    }}

    div[data-testid="stRadio"][aria-label="Authentication Mode"] label:has(input:checked) {{
        background: linear-gradient(135deg, #6366F1 0%, #8B5CF6 100%);
        color: #FFFFFF;
        font-weight: 600;
    }}

    div[data-testid="stRadio"][aria-label="Authentication Mode"] input {{
        display: none;
    }}

    .stDataFrame {{
        font-size: 0.82rem;
        border-radius: 6px;
        overflow: hidden;
    }}

    .stTabs [data-baseweb="tab-list"] {{
        gap: 6px;
        border-bottom: 1px solid {t["border"]};
    }}

    .stTabs [data-baseweb="tab"] {{
        font-size: 0.83rem;
        font-weight: 500;
        padding: 8px 14px;
        border-radius: 6px 6px 0 0;
    }}

    div[data-testid="stExpander"] {{
        background-color: {t["surface_alt"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
    }}

    .rc-log-box {{
        background-color: {t["bg"]};
        border: 1px solid {t["border"]};
        border-radius: 6px;
        padding: 10px 12px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 0.77rem;
        line-height: 1.55;
        color: {t["text"]};
        overflow-x: auto;
        white-space: pre-wrap;
        overflow-wrap: anywhere;
    }}

    @media (max-width: 1120px) {{
        .rc-agent-grid {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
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
        .rc-kpi-strip, .rc-stepper, .rc-agent-grid {{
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
        .rc-brand-crumb, .rc-brand-sub {{
            border-left: none;
            padding-left: 0;
        }}
        .rc-causal-arrow {{
            display: none;
        }}
    }}

    @media (prefers-reduced-motion: reduce) {{
        *, *::before, *::after {{
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.01ms !important;
        }}
    }}
    </style>
    """
