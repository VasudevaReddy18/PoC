"""Lastenheft (LH) document generation from the Bosch BD LH DOCX template.

Instead of building a PDF from scratch, this module populates a working
COPY of `templates/BD_LH_template.docx` with AI-generated content using
python-docx, preserving the template's section numbering, headings, table
structures, fonts and overall Bosch document layout.

Important constraints (do not violate):
  - The original template file is never modified - only a fresh working
    copy (saved under `output/`) is edited for each generation.
  - Security / cyber-security / data-protection / deletion-concept content
    is NEVER invented by the LLM. Those sections only ever get explicit
    placeholders ("To be completed", "Not yet assessed", "Pending review")
    or are left exactly as the template already has them (e.g. the
    Deletion Concept table's existing "NA" defaults).
  - Only the "1 Requirements" section (plus a new "Impact Analysis"
    sub-section placed inside it) is filled with LLM-generated content.
"""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from models import AnalysisResult, ImpactItem, Requirement

TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "BD_LH_template.docx"
OUTPUT_DIR = Path(__file__).resolve().parent / "output"

_TABLE_STYLE = "Table Grid"

# Static, non-invented replacements for the example security content that
# ships in the template. These never come from the LLM.
_SECURITY_PLACEHOLDER = "To be completed"
_SECURITY_NOT_ASSESSED = "Not yet assessed"

GLOSSARY_TERMS: List[Tuple[str, str]] = [
    ("LH", "Lastenheft - business requirements specification document."),
    ("DSPIE", "Data & System Privacy Information Expert - assesses data protection impact."),
    ("TARA", "Threat and Risk Analysis - cybersecurity risk assessment methodology."),
    ("CCA", "Customer Cybersecurity Agreement."),
    ("CRI", "Cybersecurity Requirements Interface."),
    ("SCA", "Supplier Cybersecurity Agreement."),
    ("SoTA", "Cybersecurity State-of-the-Art."),
]


class LHDocumentGenerationError(Exception):
    """Raised when the LH DOCX document cannot be generated from the template."""


def _slugify(text: str) -> str:
    keep = [c if c.isalnum() else "_" for c in text.strip()]
    slug = "".join(keep).strip("_") or "project"
    return slug[:60]


def build_output_filename(result: AnalysisResult, suffix: str) -> str:
    """Build a timestamped output filename, e.g. `LH_MyProject_20260813.docx`."""
    stamp = date.today().strftime("%Y%m%d")
    slug = _slugify(result.project.name)
    return f"LH_{slug}_{stamp}.{suffix}"


def _find_paragraph(doc: Document, text: str, *, style: Optional[str] = None) -> Tuple[int, Paragraph]:
    for i, p in enumerate(doc.paragraphs):
        if p.text.strip() == text and (style is None or (p.style and p.style.name == style)):
            return i, p
    raise LHDocumentGenerationError(f"Could not locate expected template paragraph: {text!r}")


def _set_paragraph_text(paragraph: Paragraph, text: str) -> None:
    """Replace a paragraph's visible text while keeping its first run's formatting."""
    if not paragraph.runs:
        paragraph.add_run(text)
        return
    paragraph.runs[0].text = text
    for run in paragraph.runs[1:]:
        run.text = ""


def _insert_paragraph_after(paragraph: Paragraph, text: str = "", style: Optional[str] = None) -> Paragraph:
    new_p_element = OxmlElement("w:p")
    paragraph._p.addnext(new_p_element)
    new_paragraph = Paragraph(new_p_element, paragraph._parent)
    if style:
        new_paragraph.style = style
    if text:
        new_paragraph.add_run(text)
    return new_paragraph


def _remove_paragraph(paragraph: Paragraph) -> None:
    element = paragraph._p
    element.getparent().remove(element)


def _move_table_before(table: Table, paragraph: Paragraph) -> None:
    """Move an already-created table element to sit directly before `paragraph`."""
    paragraph._p.addprevious(table._tbl)


def _apply_table_style(table: Table) -> None:
    try:
        table.style = _TABLE_STYLE
    except KeyError:
        pass


# --------------------------------------------------------------------------
# Section 1: Requirements + Impact Analysis
# --------------------------------------------------------------------------

def _replace_requirements_section(doc: Document, requirements: List[Requirement], impact_items: List[ImpactItem]) -> None:
    _, anchor_start = _find_paragraph(doc, "It is recommended to use the following structure:")
    _, anchor_end = _find_paragraph(doc, "Security", style="List Paragraph")

    # Collect and remove every example paragraph between the two anchors.
    to_remove: List[Paragraph] = []
    collecting = False
    for p in doc.paragraphs:
        if p._p is anchor_start._p:
            collecting = True
            continue
        if p._p is anchor_end._p:
            break
        if collecting:
            to_remove.append(p)
    for p in to_remove:
        _remove_paragraph(p)

    # Insert generated requirements, in order, directly after anchor_start.
    cursor = anchor_start
    if not requirements:
        cursor = _insert_paragraph_after(cursor, "No requirements were provided.", style="Normal")
    for req in requirements:
        cursor = _insert_paragraph_after(cursor, f"Requirement {req.id} ({req.type})", style="Heading 3")
        cursor = _insert_paragraph_after(cursor, req.description, style="Normal")
        cursor = _insert_paragraph_after(
            cursor, f"Priority: {req.priority}    Source: {req.source}", style="Normal"
        )
        if req.acceptance_criteria:
            cursor = _insert_paragraph_after(cursor, "Acceptance Criteria:", style="Normal")
            for criterion in req.acceptance_criteria:
                cursor = _insert_paragraph_after(cursor, f"\u2022 {criterion}", style="List Paragraph")

    # Impact Analysis sub-section, placed inside "1 Requirements" (the
    # template has no dedicated section for it, and we must not add a new
    # top-level numbered section).
    cursor = _insert_paragraph_after(cursor, "Impact Analysis", style="Heading 3")
    cursor = _insert_paragraph_after(
        cursor,
        "Analysis of the impact this change has on existing processes, systems and stakeholders.",
        style="Normal",
    )
    table_anchor = _insert_paragraph_after(cursor, "")

    table = doc.add_table(rows=1, cols=6)
    _apply_table_style(table)
    headers = ["ID", "Area", "Description", "Impact Type", "Risk", "Recommended Action"]
    for cell, header in zip(table.rows[0].cells, headers):
        cell.text = header

    rows_data = impact_items or []
    if not rows_data:
        row = table.add_row()
        row.cells[0].text = "-"
        for cell in row.cells[1:]:
            cell.text = "Not specified"
    else:
        for item in rows_data:
            row = table.add_row()
            values = [item.id, item.area, item.description, item.impact_type, item.risk, item.recommended_action]
            for cell, value in zip(row.cells, values):
                cell.text = value

    _move_table_before(table, table_anchor)
    _remove_paragraph(table_anchor)


# --------------------------------------------------------------------------
# Section 2: Security - replace example content with safe placeholders only
# --------------------------------------------------------------------------

def _sanitize_security_section(doc: Document) -> None:
    replacements = {
        "DSPIE: Kaviarasu": f"DSPIE: {_SECURITY_PLACEHOLDER}",
        "Feedback: There is no personal data processed in this tool": f"Feedback: {_SECURITY_NOT_ASSESSED}",
        "No Personal data processed": _SECURITY_NOT_ASSESSED,
    }
    for p in doc.paragraphs:
        text = p.text.strip()
        if text in replacements:
            _set_paragraph_text(p, replacements[text])

    # Fill genuinely blank "Responsible" / "Remarks" cells in the three
    # cyber-security deliverable tables (identified by their shared header).
    for table in doc.tables:
        if not table.rows:
            continue
        header = [c.text.strip() for c in table.rows[0].cells]
        if header[:1] == ["Deliverables"]:
            for row in table.rows[1:]:
                for cell in row.cells[1:]:
                    if not cell.text.strip():
                        cell.text = _SECURITY_PLACEHOLDER


# --------------------------------------------------------------------------
# Appendix: Change History / Related Links / Glossary
# --------------------------------------------------------------------------

def _update_appendix(doc: Document) -> None:
    # Change History: replace the example row with a real first-version entry.
    for table in doc.tables:
        header = [c.text.strip() for c in table.rows[0].cells] if table.rows else []
        if header == ["ID", "Change", "Cust. Req", "Prod. Req", "Date", "Who", "Reason"] and len(table.rows) > 1:
            data_row = table.rows[1]
            values = [
                "1",
                "Initial version generated automatically from the provided project prompt.",
                "",
                "",
                date.today().strftime("%Y-%m-%d"),
                "AI Requirement & Test Document Generator",
                "Initial generation",
            ]
            for cell, value in zip(data_row.cells, values):
                cell.text = value
            break

    # Related Links: add a placeholder line under the heading.
    _, related_links_heading = _find_paragraph(doc, "Related Links (if required)", style="Heading 1")
    _insert_paragraph_after(related_links_heading, "To be added", style="Normal")

    # Glossary: add a two-column terms table under the heading.
    _, glossary_heading = _find_paragraph(doc, "Glossary (if required)", style="Heading 1")
    table_anchor = _insert_paragraph_after(glossary_heading, "")
    table = doc.add_table(rows=1, cols=2)
    _apply_table_style(table)
    table.rows[0].cells[0].text = "Term"
    table.rows[0].cells[1].text = "Definition"
    for term, definition in GLOSSARY_TERMS:
        row = table.add_row()
        row.cells[0].text = term
        row.cells[1].text = definition
    _move_table_before(table, table_anchor)
    _remove_paragraph(table_anchor)


def generate_lastenheft_docx(result: AnalysisResult) -> Path:
    """Populate a working copy of the BD LH template and save it to `output/`.

    Returns the path to the generated `.docx` file.
    """
    if not TEMPLATE_PATH.exists():
        raise LHDocumentGenerationError(f"LH template not found at {TEMPLATE_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    working_path = OUTPUT_DIR / build_output_filename(result, "docx")

    try:
        doc = Document(str(TEMPLATE_PATH))

        _replace_requirements_section(doc, result.requirements, result.impact_analysis)
        _sanitize_security_section(doc)
        _update_appendix(doc)

        doc.core_properties.title = f"Lastenheft - {result.project.name}"
        doc.core_properties.subject = result.project.objective

        doc.save(str(working_path))
    except LHDocumentGenerationError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LHDocumentGenerationError(f"Failed to generate the LH document: {exc}") from exc

    return working_path
