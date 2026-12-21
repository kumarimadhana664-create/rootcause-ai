"""Clean enterprise Plotly chart builders for ROOTCAUSE AI."""

from __future__ import annotations

from typing import Any, Literal

import pandas as pd
import plotly.graph_objects as go

from frontend.styles.theme import get_theme_tokens


def _base_layout(
    fig: go.Figure,
    title: str,
    yaxis_title: str,
    theme_mode: Literal["light", "dark"] = "light",
    height: int = 240,
) -> go.Figure:
    t = get_theme_tokens(theme_mode)
    fig.update_layout(
        title=dict(text=title, font=dict(size=13, color=t["text"], family="Inter, sans-serif"), x=0.0, y=0.96),
        height=height,
        margin=dict(l=46, r=16, t=34, b=32),
        paper_bgcolor=t["surface"],
        plot_bgcolor=t["surface"],
        font=dict(family="Inter, sans-serif", size=11, color=t["text_muted"]),
        xaxis=dict(
            showgrid=True,
            gridcolor=t["grid"],
            zeroline=False,
            tickformat="%H:%M:%S",
            title=None,
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor=t["grid"],
            zeroline=False,
            title=dict(text=yaxis_title, font=dict(size=11)),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            font=dict(size=10),
        ),
        hovermode="x unified",
    )
    return fig


def make_timeseries_chart(
    history: list[dict[str, Any]],
    series: list[tuple[str, str, str]],
    title: str,
    yaxis_title: str,
    threshold: float | None = None,
    theme_mode: Literal["light", "dark"] = "light",
    height: int = 240,
) -> go.Figure:
    """Create a clean multi-series time-series line chart with optional threshold line."""
    fig = go.Figure()
    if not history:
        return _base_layout(fig, title, yaxis_title, theme_mode, height)

    df = pd.DataFrame(history)
    df["ts"] = pd.to_datetime(df["timestamp"], errors="coerce")

    for field, label, color in series:
        if field in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df["ts"],
                    y=df[field],
                    mode="lines",
                    name=label,
                    line=dict(color=color, width=2),
                    hovertemplate=f"{label}: %{{y:.2f}}<extra></extra>",
                )
            )

    if threshold is not None:
        fig.add_hline(
            y=threshold,
            line_dash="dot",
            line_color="#B91C1C",
            line_width=1.2,
            annotation_text=f"Threshold ({threshold})",
            annotation_position="top left",
            annotation_font_size=10,
        )

    return _base_layout(fig, title, yaxis_title, theme_mode, height)


def make_confidence_breakdown_chart(
    breakdown: dict[str, int],
    theme_mode: Literal["light", "dark"] = "light",
) -> go.Figure:
    """Horizontal bar breakdown of the evidence-based confidence score."""
    t = get_theme_tokens(theme_mode)
    labels = {
        "metric_corroboration": "Metric Corroboration (max 30)",
        "log_corroboration": "Log Confirmation (max 25)",
        "event_correlation": "Event Correlation (max 20)",
        "topology_alignment": "Topology Alignment (max 15)",
        "signal_consistency": "Signal Consistency (max 10)",
        "conflict_penalty": "Conflict Penalty",
    }
    y_vals = [labels.get(k, k) for k in breakdown.keys()]
    x_vals = list(breakdown.values())
    colors = [t["accent"] if v >= 0 else t["danger"] for v in x_vals]

    min_x = min(0, min(x_vals, default=0)) - 5
    max_x = max(35, max(x_vals, default=35) + 5)

    fig = go.Figure(
        go.Bar(
            x=x_vals,
            y=y_vals,
            orientation="h",
            marker_color=colors,
            text=[f"{v:+d}" if v < 0 else str(v) for v in x_vals],
            textposition="outside",
        )
    )
    fig.update_layout(
        title=dict(text="Confidence Score Evidence Breakdown", font=dict(size=13, color=t["text"]), x=0.0),
        height=240,
        margin=dict(l=180, r=30, t=34, b=24),
        paper_bgcolor=t["surface"],
        plot_bgcolor=t["surface"],
        font=dict(family="Inter, sans-serif", size=11, color=t["text_muted"]),
        xaxis=dict(range=[min_x, max_x], showgrid=True, gridcolor=t["grid"], title="Points"),
        yaxis=dict(autorange="reversed"),
    )
    return fig
