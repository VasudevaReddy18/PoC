"""PDF generation.

Converts a validated `AnalysisResult` (see models.py) into a professionally
formatted, multi-page PDF using ReportLab's Platypus layout engine, which
automatically paginates content and wraps text within table columns - no
manual page-break or overflow handling needed.
"""

from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Dict, Iterable, List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, StyleSheet1, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from models import AnalysisResult

OUTPUT_DIR = Path(__file__).resolve().parent / "output"


class PDFGenerationError(Exception):
    """Raised when the PDF cannot be generated from the given data."""


def _safe(text: object) -> str:
    """Escape text so it cannot break ReportLab's Paragraph mini-markup parser."""
    if text is None:
        return ""
    return escape(str(text))


def _build_styles() -> StyleSheet1:
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            fontSize=14,
            leading=18,
            spaceBefore=16,
            spaceAfter=8,
            textColor=colors.HexColor("#1F3864"),
            fontName="Helvetica-Bold",
        )
    )
    styles.add(
        ParagraphStyle(
            name="SubHeading",
            fontSize=11,
            leading=14,
            spaceBefore=10,
            spaceAfter=6,
            textColor=colors.HexColor("#2E5395"),
            fontName="Helvetica-Bold",
        )
    )
    styles.add(
        ParagraphStyle(
            name="CellText",
            parent=styles["BodyText"],
            fontSize=8,
            leading=10,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CellHeader",
            parent=styles["BodyText"],
            fontSize=8.5,
            leading=10,
            textColor=colors.white,
            fontName="Helvetica-Bold",
        )
    )
    styles.add(
        ParagraphStyle(
            name="Placeholder",
            parent=styles["BodyText"],
            fontName="Helvetica-Oblique",
            textColor=colors.HexColor("#8A8A98"),
        )
    )
    return styles


def _cell(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_safe(text), style)


def _bullet_cell(items: Iterable[str], style: ParagraphStyle) -> Paragraph:
    items = list(items or [])
    if not items:
        return Paragraph("Not specified", style)
    html = "<br/>".join(f"\u2022 {_safe(item)}" for item in items)
    return Paragraph(html, style)


def _table_style() -> TableStyle:
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3864")),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F2F2")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
    )


def _build_project_section(
    result: AnalysisResult, styles: StyleSheet1, doc_title: str, heading: str
) -> List:
    project = result.project
    story: List = [
        Paragraph(doc_title, styles["Title"]),
        Spacer(1, 0.4 * cm),
        Paragraph(heading, styles["SectionHeading"]),
        Paragraph(f"<b>Project Name:</b> {_safe(project.name)}", styles["BodyText"]),
        Paragraph(f"<b>Description:</b> {_safe(project.description)}", styles["BodyText"]),
        Paragraph(f"<b>Objective:</b> {_safe(project.objective)}", styles["BodyText"]),
        Spacer(1, 0.3 * cm),
    ]
    return story


def _build_requirements_section(result: AnalysisResult, styles: StyleSheet1, heading: str) -> List:
    story: List = [Paragraph(heading, styles["SectionHeading"])]
    requirements = result.requirements

    if not requirements:
        story.append(Paragraph("No requirements were generated from the provided input.", styles["BodyText"]))
        return story

    grouped: Dict[str, list] = {}
    for req in requirements:
        grouped.setdefault(req.type or "Unspecified", []).append(req)

    header = ["ID", "Type", "Description", "Priority", "Source", "Acceptance Criteria"]
    col_widths = [2 * cm, 2.2 * cm, 5.3 * cm, 1.8 * cm, 2.2 * cm, 4.5 * cm]

    for req_type, reqs in grouped.items():
        story.append(Paragraph(f"{_safe(req_type)} Requirements", styles["SubHeading"]))
        rows = [[_cell(h, styles["CellHeader"]) for h in header]]
        for req in reqs:
            rows.append(
                [
                    _cell(req.id, styles["CellText"]),
                    _cell(req.type, styles["CellText"]),
                    _cell(req.description, styles["CellText"]),
                    _cell(req.priority, styles["CellText"]),
                    _cell(req.source, styles["CellText"]),
                    _bullet_cell(req.acceptance_criteria, styles["CellText"]),
                ]
            )
        table = Table(rows, colWidths=col_widths, repeatRows=1)
        table.setStyle(_table_style())
        story.append(table)
        story.append(Spacer(1, 0.4 * cm))

    return story


def _build_impact_section(result: AnalysisResult, styles: StyleSheet1, heading: str) -> List:
    story: List = [Paragraph(heading, styles["SectionHeading"])]
    items = result.impact_analysis

    if not items:
        story.append(
            Paragraph(
                "The provided input did not contain enough information to determine impact.",
                styles["BodyText"],
            )
        )
        return story

    header = ["ID", "Area", "Description", "Impact Type", "Risk", "Recommended Action"]
    col_widths = [1.8 * cm, 2.5 * cm, 5.7 * cm, 2.3 * cm, 2.2 * cm, 3.5 * cm]
    rows = [[_cell(h, styles["CellHeader"]) for h in header]]
    for item in items:
        rows.append(
            [
                _cell(item.id, styles["CellText"]),
                _cell(item.area, styles["CellText"]),
                _cell(item.description, styles["CellText"]),
                _cell(item.impact_type, styles["CellText"]),
                _cell(item.risk, styles["CellText"]),
                _cell(item.recommended_action, styles["CellText"]),
            ]
        )
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(_table_style())
    story.append(table)
    story.append(Spacer(1, 0.4 * cm))
    return story


def _build_security_section(styles: StyleSheet1, heading: str) -> List:
    """Standard Bosch cybersecurity & data protection review sections.

    These require sign-off from a real DSPIE / Security Manager and are
    intentionally left as placeholders - the AI tool must never invent
    security assessments, TARA findings, or classifications.
    """
    story: List = [Paragraph(heading, styles["SectionHeading"])]
    story.append(
        Paragraph(
            "This section follows the standard Bosch cybersecurity &amp; data protection "
            "review process. It must be completed and signed off by the assigned DSPIE "
            "(Data Security &amp; Privacy Impact Engineer) and Security Manager before this "
            "document is finalized - none of the content below is generated or assessed by "
            "the AI tool.",
            styles["Placeholder"],
        )
    )
    story.append(Spacer(1, 0.25 * cm))

    story.append(
        Paragraph("4.1 Cyber Security &amp; Data Protection Relevance Assessment", styles["SubHeading"])
    )
    story.append(Paragraph("<b>DSPIE:</b> Not yet assigned", styles["BodyText"]))
    story.append(Paragraph("<b>Feedback:</b> Not yet assessed", styles["BodyText"]))
    story.append(Spacer(1, 0.25 * cm))

    story.append(Paragraph("4.2 Data Security Classification", styles["SubHeading"]))
    story.append(
        Paragraph(
            "Data processed by the application (access, process, transfer, archive, etc.) must "
            "be reviewed by the DSPIE and classified as per CD2900.",
            styles["BodyText"],
        )
    )
    deliverables = [
        ("Customer Cybersecurity Agreement (CCA)", "Development"),
        ("Cybersecurity Requirements Interface (CRI)", "Development"),
        ("Supplier Cybersecurity Agreement (SCA)", "Development"),
        ("Cybersecurity State-of-the-Art (SoTA)", "Development"),
        ("Threat and Risk Analysis for Cyber Security (TARA)", "Development"),
        ("Security monitoring", "Operation / Support"),
        ("Vulnerability Management", "Operation / Support"),
        ("Impact on security posture due to changes", "Operation / Support"),
        ("Security incident management", "Operation / Support"),
        ("Decommissioning - cybersecurity related", "Retirement"),
        ("Decommissioning - data protection related", "Retirement"),
    ]
    header = ["Deliverable", "Phase", "Responsible", "Remarks"]
    col_widths = [6.5 * cm, 3.2 * cm, 3.5 * cm, 3.8 * cm]
    rows = [[_cell(h, styles["CellHeader"]) for h in header]]
    for deliverable, phase in deliverables:
        rows.append(
            [
                _cell(deliverable, styles["CellText"]),
                _cell(phase, styles["CellText"]),
                _cell("To be completed", styles["CellText"]),
                _cell("To be completed", styles["CellText"]),
            ]
        )
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(_table_style())
    story.append(table)
    story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph("4.3 Cyber Security Implementation", styles["SubHeading"]))
    story.append(
        Paragraph(
            "Security requirements as per CD7900 must be implemented. The Security Manager "
            "prepares the Threat and Risk Analysis (TARA) document and recommends further "
            "actions based on identified risks. <b>Status: Pending.</b>",
            styles["BodyText"],
        )
    )
    story.append(Spacer(1, 0.25 * cm))

    story.append(Paragraph("4.4 Data Security Implementation", styles["SubHeading"]))
    for line in [
        "The DSPIE supports data protection requirements as per CD2900.",
        "Data processed, CIA classification, cross-border data transfer, and third-party data "
        "exchange must be assessed.",
        "An IS/DS checklist and risk assessment must be prepared for every application during "
        "onboarding.",
    ]:
        story.append(Paragraph(f"\u2022 {line}", styles["BodyText"]))
    story.append(Spacer(1, 0.3 * cm))
    return story


def _build_deletion_concept_section(styles: StyleSheet1, heading: str) -> List:
    """Deletion/retention concept table - requires input from the process
    owner / DSPIE, so it is intentionally left as a placeholder."""
    story: List = [Paragraph(heading, styles["SectionHeading"])]
    story.append(
        Paragraph(
            "To be completed by the process owner / DSPIE based on the actual data retention "
            "policy for this application - not generated by the AI tool.",
            styles["Placeholder"],
        )
    )
    story.append(Spacer(1, 0.15 * cm))

    labels = [
        "Deletion period for personal data",
        "Deletion period for non-personal data",
        "Retention period of the personal data",
        "Retention period of the non-personal data",
        "Legal basis to retain the data",
    ]
    header = ["Requirement", "Implementation Measure"]
    col_widths = [8 * cm, 9 * cm]
    rows = [[_cell(h, styles["CellHeader"]) for h in header]]
    for label in labels:
        rows.append([_cell(label, styles["CellText"]), _cell("To be completed", styles["CellText"])])
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(_table_style())
    story.append(table)
    story.append(Spacer(1, 0.4 * cm))
    return story


def _build_appendix_section(styles: StyleSheet1, heading: str) -> List:
    story: List = [Paragraph(heading, styles["SectionHeading"])]

    story.append(Paragraph("6.1 Change History", styles["SubHeading"]))
    today = datetime.now().strftime("%Y-%m-%d")
    header = ["Ver.", "Date", "Changed By", "Modification"]
    col_widths = [1.5 * cm, 2.5 * cm, 3.5 * cm, 9.5 * cm]
    rows = [[_cell(h, styles["CellHeader"]) for h in header]]
    rows.append(
        [
            _cell("1", styles["CellText"]),
            _cell(today, styles["CellText"]),
            _cell("AI Requirement &amp; Test Document Generator", styles["CellText"]),
            _cell(
                "Initial version generated automatically from the provided project prompt.",
                styles["CellText"],
            ),
        ]
    )
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(_table_style())
    story.append(table)
    story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph("6.2 Related Links", styles["SubHeading"]))
    story.append(Paragraph("To be added.", styles["Placeholder"]))
    story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph("6.3 Glossary", styles["SubHeading"]))
    glossary = [
        ("LH", "Lastenheft - German for the customer/business requirements specification document."),
        ("DSPIE", "Data Security &amp; Privacy Impact Engineer."),
        ("TARA", "Threat and Risk Analysis (for cyber security)."),
        (
            "CCA / CRI / SCA / SoTA",
            "Customer/Supplier Cybersecurity Agreement, Cybersecurity Requirements Interface, "
            "and Cybersecurity State-of-the-Art deliverables.",
        ),
        ("RBEI", "Robert Bosch Engineering and Business Solutions Limited."),
    ]
    header = ["Term", "Definition"]
    col_widths = [3.5 * cm, 13.5 * cm]
    rows = [[_cell(h, styles["CellHeader"]) for h in header]]
    for term, definition in glossary:
        rows.append([_cell(term, styles["CellText"]), _cell(definition, styles["CellText"])])
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(_table_style())
    story.append(table)
    return story


def generate_lastenheft_pdf(result: AnalysisResult) -> bytes:
    """Build the Lastenheft (LH) document: project info, requirements, impact
    analysis, and the standard Bosch Security / Deletion Concept / Appendix
    sections (as placeholders - these require sign-off from a DSPIE / Security
    Manager / process owner and are never auto-filled by the AI). Returns the
    PDF bytes.

    Raises:
        PDFGenerationError: if the PDF cannot be built (e.g. a rendering error).
    """
    try:
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=1.5 * cm,
            rightMargin=1.5 * cm,
            topMargin=1.5 * cm,
            bottomMargin=1.5 * cm,
            title="Lastenheft - Business Requirements Specification",
        )
        styles = _build_styles()

        story: List = []
        story.extend(
            _build_project_section(
                result,
                styles,
                doc_title="Lastenheft (Business Requirements Specification)",
                heading="Section 1: Project Information",
            )
        )
        story.extend(
            _build_requirements_section(
                result, styles, heading="Section 2: Requirements &amp; Acceptance Criteria"
            )
        )
        story.extend(_build_impact_section(result, styles, heading="Section 3: Impact Analysis"))
        story.extend(_build_security_section(styles, heading="Section 4: Security &amp; Data Protection"))
        story.extend(_build_deletion_concept_section(styles, heading="Section 5: Deletion Concept"))
        story.extend(_build_appendix_section(styles, heading="Section 6: Appendix"))

        doc.build(story)
        return buffer.getvalue()
    except Exception as exc:  # noqa: BLE001 - surface any ReportLab failure clearly
        raise PDFGenerationError(f"Failed to generate Lastenheft PDF: {exc}") from exc


def build_output_filename(project_name: str, doc_type: str) -> str:
    """Build a safe, timestamped PDF filename from the project name and document type."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (project_name or "").strip()).strip("_")
    base = cleaned or "project"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{base}_{doc_type}_{timestamp}.pdf"


def save_pdf_to_output(pdf_bytes: bytes, filename: str) -> str:
    """Save PDF bytes to the local output/ directory and return the file path.

    Raises:
        PDFGenerationError: if the file cannot be written to disk.
    """
    try:
        OUTPUT_DIR.mkdir(exist_ok=True)
        filepath = OUTPUT_DIR / filename
        filepath.write_bytes(pdf_bytes)
        return str(filepath)
    except OSError as exc:
        raise PDFGenerationError(f"Failed to save PDF to disk: {exc}") from exc
