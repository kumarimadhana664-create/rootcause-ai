"""PDF and CSV diagnostic report generation for ROOTCAUSE AI."""

from __future__ import annotations

import csv
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.schemas import IncidentReport


def generate_incident_pdf(report: IncidentReport) -> bytes:
    """Render an enterprise-grade PDF diagnostic report for a single incident."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f"ROOTCAUSE AI Diagnostic Report - {report.incident_id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RC_Title",
        parent=styles["Heading1"],
        fontSize=16,
        leading=20,
        textColor=colors.HexColor("#111827"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "RC_Subtitle",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=12,
    )
    section_style = ParagraphStyle(
        "RC_Section",
        parent=styles["Heading2"],
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "RC_Body",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1F2937"),
        spaceAfter=4,
    )

    story = [
        Paragraph(f"ROOTCAUSE AI — Incident Diagnostic Report ({escape(report.incident_id)})", title_style),
        Paragraph(
            f"Generated for timestamp: {escape(report.incident_timestamp)} | "
            f"Data Source: {escape(report.data_source.value)} | "
            f"{escape(report.read_only_verification_status)}",
            subtitle_style,
        ),
    ]

    summary_rows = [
        ["Incident ID", report.incident_id, "Severity", report.severity.value],
        ["Affected Service", report.affected_service, "Affected Component", report.affected_component],
        ["Confidence Score", f"{report.confidence_score}/100", "Diagnosis Status", report.diagnosis_status.upper()],
        ["Observed Metric", report.observed_metric, "Expected Baseline", report.expected_baseline],
    ]
    meta_table = Table(summary_rows, colWidths=[1.35 * inch, 2.2 * inch, 1.35 * inch, 2.2 * inch])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F4F6")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F3F4F6")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#111827")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 8))

    def add_section(heading: str, items: list[str] | str) -> None:
        story.append(Paragraph(escape(heading), section_style))
        if isinstance(items, str):
            story.append(Paragraph(escape(items), body_style))
        elif items:
            for item in items:
                story.append(Paragraph(f"• {escape(item)}", body_style))
        else:
            story.append(Paragraph("None recorded.", body_style))

    add_section("Probable Root Cause", report.probable_root_cause)
    add_section("Detailed Explanation", report.detailed_explanation)
    add_section("Recommended Investigative Steps (Read-Only)", report.recommendations)
    add_section("Confidence Explanation", report.confidence_explanation)
    add_section("Investigation Summary", report.investigation_summary)
    add_section("Confirmed Observations", report.confirmed_observations or report.supporting_evidence)
    add_section("Supporting Evidence", report.supporting_evidence)
    add_section("Correlated Events", report.correlated_events)
    add_section("Alternative Possible Causes (Unverified Hypotheses)", report.alternative_possible_causes)
    add_section("Missing Evidence & Observability Gaps", report.missing_evidence)

    if report.timeline:
        cell_style = ParagraphStyle(
            "RC_TableCell",
            parent=styles["Normal"],
            fontSize=7.5,
            leading=10,
            textColor=colors.HexColor("#1F2937"),
        )
        story.append(Paragraph("Incident Timeline", section_style))
        tl_rows = [["Timestamp", "Source", "Event", "Severity"]]
        for entry in report.timeline[:15]:
            tl_rows.append([
                Paragraph(escape(entry.timestamp[:19]), cell_style),
                Paragraph(escape(entry.source), cell_style),
                Paragraph(escape(entry.event[:200]), cell_style),
                Paragraph(escape(entry.severity), cell_style),
            ])
        tl_table = Table(tl_rows, colWidths=[1.3 * inch, 1.3 * inch, 3.6 * inch, 0.9 * inch])
        tl_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(tl_table)

    doc.build(story)
    return buffer.getvalue()


def _csv_safe(value: object) -> str:
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def generate_incidents_csv(incidents: list[IncidentReport]) -> str:
    """Export incident records as RFC-4180 CSV text."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "incident_id",
            "incident_timestamp",
            "severity",
            "lifecycle_status",
            "affected_service",
            "affected_component",
            "data_source",
            "scenario",
            "detected_abnormal_signal",
            "observed_metric",
            "expected_baseline",
            "probable_root_cause",
            "confidence_score",
            "reasoning_mode",
            "diagnosis_status",
            "investigation_status",
            "read_only_verification_status",
        ]
    )
    for inc in incidents:
        writer.writerow(
            [
                _csv_safe(inc.incident_id),
                _csv_safe(inc.incident_timestamp),
                _csv_safe(inc.severity.value),
                _csv_safe(inc.lifecycle_status),
                _csv_safe(inc.affected_service),
                _csv_safe(inc.affected_component),
                _csv_safe(inc.data_source.value),
                _csv_safe(inc.scenario),
                _csv_safe(inc.detected_abnormal_signal),
                _csv_safe(inc.observed_metric),
                _csv_safe(inc.expected_baseline),
                _csv_safe(inc.probable_root_cause),
                _csv_safe(inc.confidence_score),
                _csv_safe(inc.reasoning_mode),
                _csv_safe(inc.diagnosis_status),
                _csv_safe(inc.investigation_status),
                _csv_safe(inc.read_only_verification_status),
            ]
        )
    return output.getvalue()
