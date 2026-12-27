"""Interactive, high-craft HTML/SVG/Canvas animated components for Streamlit.

Built with ``streamlit.components.v1.html`` so animations run natively at 60 FPS
inside Streamlit Community Cloud with zero external CDN dependencies.

STRICT TRUTHFULNESS CONTRACT:
- Every metric, node status, edge animation, and inspector detail comes from
  real backend data passed by the caller.
- Missing metrics render as ``N/A`` (never animated to fabricated numbers).
- Animations respect ``prefers-reduced-motion: reduce``.
"""

from __future__ import annotations

import html
import json
from typing import Sequence

import streamlit.components.v1 as components


def render_command_hero(
    *,
    health: str,
    data_source: str,
    total_incidents: int,
    active_incidents: int,
    critical_incidents: int,
    pending_approvals: int,
    approval_status: str,
    latest_incident_id: str | None = None,
    latest_confidence: int | None = None,
) -> None:
    """Render an animated Command Center hero with particle canvas, AI core orb, and real count-up KPIs."""
    h_upper = str(health or "UNKNOWN").upper()
    if h_upper == "HEALTHY":
        h_color, h_glow = "#22C55E", "rgba(34,197,94,0.45)"
    elif h_upper == "DEGRADED":
        h_color, h_glow = "#F59E0B", "rgba(245,158,11,0.45)"
    else:
        h_color, h_glow = "#EF4444", "rgba(239,68,68,0.5)"

    is_real = str(data_source).upper() == "REAL"
    src_text = "REAL · PROMETHEUS GET" if is_real else "SIMULATED DEMO DATA"
    src_color = "#22C55E" if is_real else "#F59E0B"
    src_bg = "rgba(34,197,94,0.12)" if is_real else "rgba(245,158,11,0.12)"

    conf_display = f"{int(latest_confidence)}%" if latest_confidence is not None else "N/A"
    conf_target = int(latest_confidence) if latest_confidence is not None else -1
    inc_label = html.escape(latest_incident_id) if latest_incident_id else "No active incident yet"
    app_label = html.escape(str(approval_status or "No Package"))

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: transparent;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    color: #F8FAFC;
    overflow: hidden;
  }}
  .hero {{
    position: relative;
    border-radius: 14px;
    padding: 20px 22px 18px 22px;
    background: linear-gradient(135deg, #0D1528 0%, #111D35 55%, #0B1222 100%);
    border: 1px solid rgba(99, 102, 241, 0.36);
    box-shadow: 0 12px 36px rgba(0, 0, 0, 0.36), inset 0 1px 0 rgba(255,255,255,0.06);
    overflow: hidden;
  }}
  .hero::before {{
    content: "";
    position: absolute;
    top: 0; left: -100%; right: 0; height: 2px;
    width: 200%;
    background: linear-gradient(90deg, transparent 0%, #6366F1 25%, #38BDF8 50%, #22C55E 75%, transparent 100%);
    animation: borderSweep 4.5s linear infinite;
  }}
  @keyframes borderSweep {{
    0% {{ transform: translateX(0); }}
    100% {{ transform: translateX(50%); }}
  }}
  canvas#particles {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    opacity: 0.72;
  }}
  .hero-inner {{
    position: relative;
    z-index: 2;
  }}
  .top-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 14px;
    margin-bottom: 16px;
  }}
  .brand-cluster {{
    display: flex;
    align-items: center;
    gap: 14px;
  }}
  .orb {{
    position: relative;
    width: 50px;
    height: 50px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .ring-outer {{
    position: absolute;
    inset: 0;
    border-radius: 50%;
    border: 2px solid rgba(99,102,241,0.2);
    border-top-color: #6366F1;
    border-right-color: #38BDF8;
    animation: spin 3.2s linear infinite;
  }}
  .ring-inner {{
    position: absolute;
    inset: 7px;
    border-radius: 50%;
    border: 1.5px dashed rgba(56,189,248,0.55);
    animation: spinRev 4.6s linear infinite;
  }}
  .orb-core {{
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: radial-gradient(circle at 35% 35%, #FFFFFF 0%, #38BDF8 38%, #6366F1 100%);
    box-shadow: 0 0 18px rgba(99,102,241,0.9), 0 0 32px rgba(56,189,248,0.55);
    animation: breathe 2.6s ease-in-out infinite;
  }}
  @keyframes spin {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
  @keyframes spinRev {{ from {{ transform: rotate(360deg); }} to {{ transform: rotate(0deg); }} }}
  @keyframes breathe {{
    0%, 100% {{ transform: scale(0.95); opacity: 0.92; }}
    50% {{ transform: scale(1.12); opacity: 1; }}
  }}
  .title {{
    font-size: 1.25rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    background: linear-gradient(90deg, #F8FAFC 0%, #CBD5E1 48%, #38BDF8 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
  }}
  .subtitle {{
    font-size: 0.78rem;
    color: #94A3B8;
    margin-top: 2px;
  }}
  .pills {{
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    align-items: center;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    border: 1px solid rgba(255,255,255,0.12);
    background: rgba(15,23,42,0.72);
    backdrop-filter: blur(8px);
  }}
  .dot {{
    width: 7px; height: 7px; border-radius: 50%;
    animation: pulse 1.8s ease-in-out infinite;
  }}
  @keyframes pulse {{
    0%, 100% {{ transform: scale(1); opacity: 1; }}
    50% {{ transform: scale(1.38); opacity: 0.6; }}
  }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
  }}
  .kpi {{
    position: relative;
    padding: 11px 13px;
    border-radius: 10px;
    background: rgba(15, 23, 42, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.16);
    backdrop-filter: blur(10px);
    transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
    opacity: 0;
    transform: translateY(10px);
    animation: cardIn 0.45s cubic-bezier(0.22, 1, 0.36, 1) forwards;
  }}
  .kpi:nth-child(1) {{ animation-delay: 0.05s; }}
  .kpi:nth-child(2) {{ animation-delay: 0.11s; }}
  .kpi:nth-child(3) {{ animation-delay: 0.17s; }}
  .kpi:nth-child(4) {{ animation-delay: 0.23s; }}
  .kpi:nth-child(5) {{ animation-delay: 0.29s; }}
  @keyframes cardIn {{
    to {{ opacity: 1; transform: translateY(0); }}
  }}
  .kpi:hover {{
    transform: translateY(-3px);
    border-color: rgba(56, 189, 248, 0.48);
    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.35), 0 0 18px rgba(99, 102, 241, 0.18);
  }}
  .kpi-label {{
    font-size: 0.64rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: #94A3B8;
    margin-bottom: 5px;
  }}
  .kpi-val {{
    font-size: 1.32rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.1;
  }}
  .kpi-sub {{
    font-size: 0.67rem;
    color: #64748B;
    margin-top: 4px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  @media (max-width: 780px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{ animation: none !important; transition: none !important; opacity: 1 !important; transform: none !important; }}
  }}
</style>
</head>
<body>
  <div class="hero">
    <canvas id="particles"></canvas>
    <div class="hero-inner">
      <div class="top-row">
        <div class="brand-cluster">
          <div class="orb" aria-hidden="true">
            <div class="ring-outer"></div>
            <div class="ring-inner"></div>
            <div class="orb-core"></div>
          </div>
          <div>
            <div class="title">ROOTCAUSE AI — Autonomous Incident Command Center</div>
            <div class="subtitle">Multi-Agent LangGraph Diagnostics · Latest: {inc_label} · Gate: {app_label}</div>
          </div>
        </div>
        <div class="pills">
          <span class="pill" style="color:#22C55E;border-color:rgba(34,197,94,0.38);background:rgba(34,197,94,0.10);">
            <span class="dot" style="background:#22C55E;"></span>READ-ONLY
          </span>
          <span class="pill" style="color:{src_color};border-color:{src_color}55;background:{src_bg};">
            <span class="dot" style="background:{src_color};"></span>{src_text}
          </span>
          <span class="pill" style="color:#38BDF8;border-color:rgba(56,189,248,0.38);background:rgba(56,189,248,0.10);">
            HUMAN APPROVAL GATE
          </span>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi">
          <div class="kpi-label">System Health</div>
          <div class="kpi-val" style="color:{h_color};text-shadow:0 0 14px {h_glow};">{html.escape(h_upper)}</div>
          <div class="kpi-sub">Real backend status</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Total Incidents</div>
          <div class="kpi-val" data-count="{int(total_incidents)}" style="color:#F8FAFC;">{int(total_incidents)}</div>
          <div class="kpi-sub">Persisted in SQLite</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Active Incidents</div>
          <div class="kpi-val" data-count="{int(active_incidents)}" style="color:{'#F59E0B' if active_incidents else '#22C55E'};">{int(active_incidents)}</div>
          <div class="kpi-sub">Critical: {int(critical_incidents)}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Pending Approvals</div>
          <div class="kpi-val" data-count="{int(pending_approvals)}" style="color:{'#F59E0B' if pending_approvals else '#94A3B8'};">{int(pending_approvals)}</div>
          <div class="kpi-sub">Zero auto-execution</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Latest Confidence</div>
          <div class="kpi-val" data-pct="{conf_target}" style="color:#38BDF8;">{conf_display}</div>
          <div class="kpi-sub">Evidence-grounded score</div>
        </div>
      </div>
    </div>
  </div>
<script>
(function() {{
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // Subtle count-up for real backend integers only
  if (!reduce) {{
    document.querySelectorAll('[data-count]').forEach(el => {{
      const target = parseInt(el.getAttribute('data-count'), 10);
      if (isNaN(target) || target <= 0) return;
      const start = performance.now();
      const dur = 680;
      const tick = now => {{
        const p = Math.min(1, (now - start) / dur);
        const eased = 1 - Math.pow(1 - p, 3);
        el.textContent = Math.round(target * eased);
        if (p < 1) requestAnimationFrame(tick);
      }};
      requestAnimationFrame(tick);
    }});
    document.querySelectorAll('[data-pct]').forEach(el => {{
      const target = parseInt(el.getAttribute('data-pct'), 10);
      if (isNaN(target) || target < 0) return;
      const start = performance.now();
      const dur = 760;
      const tick = now => {{
        const p = Math.min(1, (now - start) / dur);
        const eased = 1 - Math.pow(1 - p, 3);
        el.textContent = Math.round(target * eased) + '%';
        if (p < 1) requestAnimationFrame(tick);
      }};
      requestAnimationFrame(tick);
    }});
  }}

  // Lightweight ambient constellation particles
  const canvas = document.getElementById('particles');
  if (!canvas || reduce) return;
  const ctx = canvas.getContext('2d');
  let w = 0, h = 0;
  function resize() {{
    w = canvas.width = canvas.offsetWidth * (window.devicePixelRatio || 1);
    h = canvas.height = canvas.offsetHeight * (window.devicePixelRatio || 1);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
  }}
  resize();
  const count = 26;
  const pts = Array.from({{ length: count }}, (_, i) => ({{
    x: Math.random() * w,
    y: Math.random() * h,
    vx: (Math.random() - 0.5) * 0.45,
    vy: (Math.random() - 0.5) * 0.45,
    r: 1.4 + Math.random() * 1.8,
    c: i % 2 === 0 ? 'rgba(99,102,241,0.55)' : 'rgba(56,189,248,0.55)'
  }}));
  function draw() {{
    ctx.clearRect(0, 0, w, h);
    for (let i = 0; i < pts.length; i++) {{
      const p = pts[i];
      p.x += p.vx; p.y += p.vy;
      if (p.x < 0 || p.x > w) p.vx *= -1;
      if (p.y < 0 || p.y > h) p.vy *= -1;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = p.c;
      ctx.fill();
      for (let j = i + 1; j < pts.length; j++) {{
        const q = pts[j];
        const dx = p.x - q.x, dy = p.y - q.y;
        const d = Math.hypot(dx, dy);
        if (d < 130) {{
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(q.x, q.y);
          ctx.strokeStyle = `rgba(99,102,241,${{(1 - d / 130) * 0.18}})`;
          ctx.lineWidth = 1;
          ctx.stroke();
        }}
      }}
    }}
    requestAnimationFrame(draw);
  }}
  draw();
}})();
</script>
</body>
</html>"""
    components.html(page, height=198, scrolling=False)


def render_interactive_agent_graph(executions: Sequence[dict]) -> None:
    """Render an interactive SVG 5-agent neural pipeline graph with animated data-flow particles.

    Clicking any agent node opens its real backend execution details inside the inspector strip.
    """
    if not executions:
        return

    payload = []
    for idx, ex in enumerate(executions[:5]):
        raw_status = str(ex.get("execution_status") or "pending").lower()
        data_source = str(ex.get("data_source") or "N/A").upper()
        if raw_status in {"failed", "timed_out"}:
            visual_state = "failed"
        elif raw_status == "running":
            visual_state = "running"
        elif data_source == "FALLBACK" or raw_status in {"fallback", "partial"}:
            visual_state = "fallback"
        elif raw_status == "completed":
            visual_state = "completed"
        else:
            visual_state = "pending"

        payload.append(
            {
                "idx": idx,
                "name": str(ex.get("agent_name") or f"Agent {idx+1}"),
                "short": str(ex.get("agent_name") or f"Agent {idx+1}").replace(" Agent", ""),
                "task": str(ex.get("current_task") or "—"),
                "status": raw_status.upper(),
                "visual": visual_state,
                "source": data_source,
                "model": str(ex.get("model_name") or "deterministic / N/A"),
                "retries": int(ex.get("retry_count") or 0),
                "duration": round(float(ex.get("duration_ms") or 0.0), 2),
                "ts": str(ex.get("execution_timestamp") or "")[:19].replace("T", " "),
                "failure": str(ex.get("failure_reason") or ""),
                "findings": str(ex.get("findings") or "No findings recorded."),
            }
        )

    data_json = json.dumps(payload).replace("</", "<\\/")

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: transparent;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    color: #F8FAFC;
  }}
  .wrap {{
    border-radius: 14px;
    padding: 16px 18px 14px 18px;
    background: linear-gradient(155deg, #0E1729 0%, #131F36 100%);
    border: 1px solid rgba(56, 189, 248, 0.24);
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.32);
  }}
  .hdr {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .hdr-title {{
    font-size: 0.86rem;
    font-weight: 700;
    letter-spacing: 0.01em;
    color: #E2E8F0;
    display: flex;
    align-items: center;
    gap: 8px;
  }}
  .hdr-sub {{
    font-size: 0.72rem;
    color: #94A3B8;
  }}
  .graph-stage {{
    position: relative;
    width: 100%;
    padding: 8px 0 10px 0;
  }}
  svg.edges {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    overflow: visible;
  }}
  .flow-dash {{
    stroke-dasharray: 8 10;
    animation: dashMove 1.4s linear infinite;
  }}
  @keyframes dashMove {{
    from {{ stroke-dashoffset: 36; }}
    to {{ stroke-dashoffset: 0; }}
  }}
  .nodes {{
    position: relative;
    z-index: 2;
    display: grid;
    grid-template-columns: repeat({len(payload)}, minmax(0, 1fr));
    gap: 14px;
  }}
  .node {{
    cursor: pointer;
    position: relative;
    padding: 12px 11px 10px 11px;
    border-radius: 11px;
    background: rgba(15, 23, 42, 0.92);
    border: 1px solid #263449;
    transition: transform 0.18s ease, box-shadow 0.2s ease, border-color 0.2s ease;
    text-align: left;
  }}
  .node:hover {{
    transform: translateY(-4px);
    box-shadow: 0 10px 26px rgba(0,0,0,0.4);
  }}
  .node.selected {{
    box-shadow: 0 0 0 2px #38BDF8, 0 10px 28px rgba(56,189,248,0.22);
    transform: translateY(-3px);
  }}
  .node.completed {{ border-color: rgba(34,197,94,0.48); }}
  .node.fallback {{ border-color: rgba(245,158,11,0.58); }}
  .node.failed {{ border-color: rgba(239,68,68,0.68); animation: errPulse 2.2s ease-in-out infinite; }}
  .node.running {{ border-color: rgba(99,102,241,0.75); }}
  @keyframes errPulse {{
    0%, 100% {{ box-shadow: 0 0 0 0 rgba(239,68,68,0.0); }}
    50% {{ box-shadow: 0 0 18px rgba(239,68,68,0.32); }}
  }}
  .node-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 6px;
  }}
  .step-tag {{
    font-size: 0.62rem;
    font-weight: 700;
    color: #94A3B8;
    letter-spacing: 0.06em;
  }}
  .badge {{
    font-size: 0.6rem;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 999px;
    letter-spacing: 0.03em;
  }}
  .b-completed {{ background: rgba(34,197,94,0.16); color: #4ADE80; border: 1px solid rgba(34,197,94,0.35); }}
  .b-fallback {{ background: rgba(245,158,11,0.16); color: #FBBF24; border: 1px solid rgba(245,158,11,0.38); }}
  .b-failed {{ background: rgba(239,68,68,0.16); color: #F87171; border: 1px solid rgba(239,68,68,0.42); }}
  .b-running {{ background: rgba(99,102,241,0.2); color: #A5B4FC; border: 1px solid rgba(99,102,241,0.45); }}
  .b-pending {{ background: rgba(148,163,184,0.14); color: #CBD5E1; border: 1px solid rgba(148,163,184,0.3); }}
  .node-name {{
    font-size: 0.78rem;
    font-weight: 700;
    color: #F8FAFC;
    margin-bottom: 4px;
    line-height: 1.25;
  }}
  .node-meta {{
    font-size: 0.66rem;
    color: #94A3B8;
    font-variant-numeric: tabular-nums;
  }}
  .inspector {{
    margin-top: 12px;
    padding: 12px 14px;
    border-radius: 10px;
    background: rgba(11, 17, 32, 0.88);
    border: 1px solid rgba(148, 163, 184, 0.2);
    transition: opacity 0.2s ease;
  }}
  .insp-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 6px;
  }}
  .insp-title {{ font-size: 0.84rem; font-weight: 700; color: #38BDF8; }}
  .insp-chips {{ display: flex; flex-wrap: wrap; gap: 6px; font-size: 0.66rem; color: #CBD5E1; }}
  .chip {{
    padding: 2px 8px;
    border-radius: 6px;
    background: rgba(30, 41, 59, 0.85);
    border: 1px solid #334155;
  }}
  .insp-body {{ font-size: 0.76rem; color: #E2E8F0; line-height: 1.48; }}
  .insp-err {{
    margin-top: 7px;
    padding: 6px 9px;
    border-radius: 6px;
    background: rgba(245,158,11,0.12);
    border: 1px solid rgba(245,158,11,0.35);
    color: #FCD34D;
    font-size: 0.72rem;
  }}
  .insp-err.is-fail {{
    background: rgba(239,68,68,0.12);
    border-color: rgba(239,68,68,0.4);
    color: #FCA5A5;
  }}
  @media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{ animation: none !important; transition: none !important; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <div class="hdr-title">⚡ Interactive Multi-Agent Neural Pipeline</div>
    <div class="hdr-sub">Click any agent node to inspect real backend telemetry &amp; findings</div>
  </div>
  <div class="graph-stage" id="stage">
    <svg class="edges" id="edgeSvg"></svg>
    <div class="nodes" id="nodes"></div>
  </div>
  <div class="inspector" id="inspector"></div>
</div>
<script>
const AGENTS = {data_json};
let selectedIdx = 0;

function esc(s) {{
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}

function renderNodes() {{
  const container = document.getElementById('nodes');
  container.innerHTML = AGENTS.map((a, i) => `
    <div class="node ${{a.visual}} ${{i === selectedIdx ? 'selected' : ''}}" data-idx="${{i}}">
      <div class="node-top">
        <span class="step-tag">AGENT 0${{i+1}}</span>
        <span class="badge b-${{a.visual}}">${{esc(a.visual === 'fallback' ? 'FALLBACK' : a.status)}}</span>
      </div>
      <div class="node-name">${{esc(a.short)}}</div>
      <div class="node-meta">${{a.duration.toFixed(1)}} ms · ${{esc(a.source)}}</div>
    </div>
  `).join('');
  container.querySelectorAll('.node').forEach(el => {{
    el.addEventListener('click', () => {{
      selectedIdx = parseInt(el.getAttribute('data-idx'), 10);
      renderNodes();
      renderInspector();
      drawEdges();
    }});
  }});
}}

function renderInspector() {{
  const a = AGENTS[selectedIdx];
  if (!a) return;
  const errHtml = a.failure
    ? `<div class="insp-err ${{a.visual === 'failed' ? 'is-fail' : ''}}"><strong>Reason:</strong> ${{esc(a.failure)}}</div>`
    : '';
  document.getElementById('inspector').innerHTML = `
    <div class="insp-head">
      <div class="insp-title">${{esc(a.name)}} — ${{esc(a.task)}}</div>
      <div class="insp-chips">
        <span class="chip">Status: <strong>${{esc(a.status)}}</strong></span>
        <span class="chip">Source: <strong>${{esc(a.source)}}</strong></span>
        <span class="chip">Model: <strong>${{esc(a.model)}}</strong></span>
        <span class="chip">Retries: <strong>${{a.retries}}</strong></span>
        <span class="chip">Duration: <strong>${{a.duration}} ms</strong></span>
      </div>
    </div>
    <div class="insp-body"><strong>Findings:</strong> ${{esc(a.findings)}}</div>
    ${{errHtml}}
  `;
}}

function drawEdges() {{
  const stage = document.getElementById('stage');
  const svg = document.getElementById('edgeSvg');
  const cards = Array.from(stage.querySelectorAll('.node'));
  if (cards.length < 2) return;
  const sRect = stage.getBoundingClientRect();
  svg.setAttribute('viewBox', `0 0 ${{sRect.width}} ${{sRect.height}}`);
  let out = '';
  for (let i = 0; i < cards.length - 1; i++) {{
    const r1 = cards[i].getBoundingClientRect();
    const r2 = cards[i+1].getBoundingClientRect();
    const x1 = r1.right - sRect.left;
    const y1 = r1.top + r1.height / 2 - sRect.top;
    const x2 = r2.left - sRect.left;
    const y2 = r2.top + r2.height / 2 - sRect.top;
    const aNext = AGENTS[i+1];
    const color = aNext.visual === 'failed' ? '#EF4444'
                : aNext.visual === 'fallback' ? '#F59E0B'
                : aNext.visual === 'running' ? '#6366F1'
                : '#22C55E';
    out += `<line x1="${{x1}}" y1="${{y1}}" x2="${{x2}}" y2="${{y2}}" stroke="${{color}}" stroke-opacity="0.28" stroke-width="2.5" />`;
    out += `<line class="flow-dash" x1="${{x1}}" y1="${{y1}}" x2="${{x2}}" y2="${{y2}}" stroke="${{color}}" stroke-width="2.5" stroke-linecap="round" />`;
  }}
  svg.innerHTML = out;
}}

renderNodes();
renderInspector();
setTimeout(drawEdges, 60);
window.addEventListener('resize', drawEdges);
</script>
</body>
</html>"""
    components.html(page, height=275, scrolling=False)


def render_confidence_gauge(score: int | float, label: str = "Root-Cause Confidence") -> None:
    """Render an animated SVG radial confidence gauge grounded in the actual backend score."""
    val = max(0, min(100, int(round(float(score)))))
    if val >= 75:
        color = "#22C55E"
    elif val >= 45:
        color = "#F59E0B"
    else:
        color = "#EF4444"
    circumference = 2 * 3.14159265 * 42
    offset = circumference * (1 - val / 100.0)

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: transparent; font-family: 'Inter', sans-serif; color: #F8FAFC; }}
  .card {{
    display: flex; align-items: center; gap: 16px;
    padding: 12px 16px; border-radius: 12px;
    background: linear-gradient(135deg, #101A30 0%, #15223B 100%);
    border: 1px solid rgba(56,189,248,0.28);
  }}
  svg {{ width: 96px; height: 96px; transform: rotate(-90deg); flex-shrink: 0; }}
  circle.bg {{ fill: none; stroke: #24344D; stroke-width: 9; }}
  circle.fg {{
    fill: none; stroke: {color}; stroke-width: 9; stroke-linecap: round;
    stroke-dasharray: {circumference:.2f};
    stroke-dashoffset: {circumference:.2f};
    filter: drop-shadow(0 0 6px {color});
    animation: sweep 1.0s cubic-bezier(0.22, 1, 0.36, 1) forwards;
  }}
  @keyframes sweep {{ to {{ stroke-dashoffset: {offset:.2f}; }} }}
  .meta-val {{ font-size: 1.6rem; font-weight: 800; color: {color}; font-variant-numeric: tabular-nums; }}
  .meta-lbl {{ font-size: 0.78rem; font-weight: 600; color: #E2E8F0; }}
  .meta-sub {{ font-size: 0.7rem; color: #94A3B8; margin-top: 2px; }}
  @media (prefers-reduced-motion: reduce) {{ circle.fg {{ animation: none; stroke-dashoffset: {offset:.2f}; }} }}
</style></head>
<body>
  <div class="card">
    <svg viewBox="0 0 100 100" aria-label="{html.escape(label)} {val}%">
      <circle class="bg" cx="50" cy="50" r="42" />
      <circle class="fg" cx="50" cy="50" r="42" />
    </svg>
    <div>
      <div class="meta-val">{val}/100</div>
      <div class="meta-lbl">{html.escape(label)}</div>
      <div class="meta-sub">Evidence-weighted backend confidence score</div>
    </div>
  </div>
</body></html>"""
    components.html(page, height=128, scrolling=False)
