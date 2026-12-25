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

from backend.schemas import ApprovalPackage, IncidentReport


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


def generate_approval_package_pdf(package: ApprovalPackage) -> bytes:
    """Render an 18-section Technical Review Board Approval Package PDF (strictly non-executing)."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=f"ROOTCAUSE AI Approval Package - {package.incident_id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RC_PkgTitle",
        parent=styles["Heading1"],
        fontSize=15,
        leading=19,
        textColor=colors.HexColor("#111827"),
        spaceAfter=4,
    )
    banner_style = ParagraphStyle(
        "RC_PkgBanner",
        parent=styles["Normal"],
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#991B1B"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "RC_PkgSection",
        parent=styles["Heading2"],
        fontSize=10.5,
        leading=13.5,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=8,
        spaceAfter=3,
    )
    body_style = ParagraphStyle(
        "RC_PkgBody",
        parent=styles["Normal"],
        fontSize=9,
        leading=12.5,
        textColor=colors.HexColor("#1F2937"),
        spaceAfter=3,
    )

    story = [
        Paragraph(
            f"ROOTCAUSE AI — Remediation Approval Package ({escape(package.package_id)} / {escape(package.incident_id)})",
            title_style,
        ),
        Paragraph(
            f"<b>NO REMEDIATION EXECUTED:</b> {escape(package.human_approval_banner)} | "
            f"<b>Execution Status:</b> {escape(package.execution_status)} | "
            f"<b>Generated:</b> {escape(package.updated_at[:19])} UTC",
            banner_style,
        ),
    ]

    meta_rows = [
        ["Incident ID", package.incident_id, "Package Version", f"v{package.recommendation_version}"],
        ["Approval Status", package.approval_status.value, "Overall Risk", package.risk_assessment.overall_risk_level],
        ["Affected Services", ", ".join(package.affected_services), "Confidence Score", f"{package.confidence_score}/100"],
        ["Data Source", package.data_source.value, "Updated At", package.updated_at[:19]],
    ]
    meta_table = Table(meta_rows, colWidths=[1.3 * inch, 2.25 * inch, 1.3 * inch, 2.25 * inch])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F3F4F6")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F3F4F6")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 6))

    def _add_sec(title: str, items: str | list[str]) -> None:
        story.append(Paragraph(escape(title), section_style))
        if isinstance(items, str):
            story.append(Paragraph(escape(items), body_style))
        elif items:
            for it in items:
                story.append(Paragraph(f"• {escape(str(it))}", body_style))
        else:
            story.append(Paragraph("None recorded.", body_style))

    _add_sec("1–4. Incident Summary, Detection & Affected Services", [
        f"Summary: {package.incident_summary}",
        f"Detection Info: {package.detection_info}",
        f"Affected Services: {', '.join(package.affected_services)}",
    ])
    _add_sec("5–7. Root Cause Diagnosis, Evidence & Confidence", [
        f"Diagnosis: {package.root_cause_diagnosis}",
        f"Confidence: {package.confidence_score}/100 — {package.confidence_explanation}",
        *[f"Evidence: {ev}" for ev in package.supporting_evidence[:6]],
    ])
    rec_lines = [
        f"[{r.priority} | Risk {r.risk_level}] {r.title}: {r.proposed_action} (Expected: {r.expected_outcome})"
        for r in package.recommendations
    ]
    _add_sec("8. Recommended Remediation Actions", rec_lines)
    ra = package.risk_assessment
    _add_sec("9–11. Risk Assessment, Business & Technical Impact", [
        f"Overall Risk: {ra.overall_risk_level} | Blast Radius: {ra.blast_radius}"
        + (f" | UNCERTAIN: {ra.uncertainty_reason}" if ra.uncertain else ""),
        f"Technical ({ra.technical_risks.severity}): {ra.technical_risks.reasoning}",
        f"Security ({ra.security_risks.severity}): {ra.security_risks.reasoning}",
        f"Availability ({ra.availability_risks.severity}): {ra.availability_risks.reasoning}",
        f"Data Integrity ({ra.data_integrity_risks.severity}): {ra.data_integrity_risks.reasoning}",
        f"Performance ({ra.performance_impact.severity}): {ra.performance_impact.reasoning}",
        f"Downtime ({ra.downtime_possibility.severity}): {ra.downtime_possibility.reasoning}",
        f"Business Impact ({ra.business_impact.severity}): {package.business_impact_summary}",
        *[f"Mitigation: {m}" for m in ra.mitigation_suggestions],
    ])
    vp = package.validation_plan
    _add_sec("12–13. Dynamic Validation Approach & Success Criteria", [
        f"Baseline: {vp.pre_remediation_baseline}",
        f"Expected Measurements: {vp.expected_measurements}",
        *[f"Threshold Source ({ts.get('metric')}): {ts.get('data_source')}" for ts in vp.threshold_sources],
        *vp.validation_steps,
        *[f"Success Criterion: {c}" for c in vp.success_criteria],
        *[f"Failure Criterion: {c}" for c in vp.failure_criteria],
        f"Observation Period: {vp.observation_period}",
    ])
    rp = package.rollback_plan
    _add_sec("14–15. Rollback Plan & Dependencies", [
        f"Artifact to Restore: {rp.artifact_to_restore}",
        f"Responsible Role: {rp.responsible_role}",
        *[f"Trigger: {t}" for t in rp.trigger_conditions],
        *rp.rollback_steps,
        f"Expected Recovery Time: {rp.expected_recovery_time}",
        f"Dependencies: {', '.join(package.dependencies)}",
        f"Disclaimer: {rp.guarantee_disclaimer}",
    ])
    dec_lines = [
        f"[{d.timestamp[:19]}] {d.new_status.value} by {d.approver_name} ({d.approver_role}) — {d.comments or 'No comment'} | {d.execution_blocked_notice}"
        for d in package.decision_history
    ] or ["Awaiting human review decision."]
    _add_sec("16–18. Human Approval Section, Status & Audit Trail", [
        f"Current Status: {package.approval_status.value}",
        f"Audit Summary: {package.audit_trail_summary}",
        *dec_lines,
    ])

    doc.build(story)
    return buffer.getvalue()
