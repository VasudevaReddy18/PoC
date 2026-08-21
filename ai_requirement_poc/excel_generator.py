"""Excel generation for the Test Case document.

Converts a validated `AnalysisResult` (see models.py) into a downloadable
.xlsx workbook. The sheet name, title rows, and core columns (Test Case No.,
Feature, Test Cases) mirror the reference "Test Specification Report" sheet
used by the team, extended with the additional generated fields
(Requirement ID, Preconditions, Steps, Expected Result, Test Type) as
trailing columns so none of the generated detail is lost.
"""

from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Iterable, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from models import AnalysisResult

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

_HEADER_FILL = PatternFill(start_color="1F3864", end_color="1F3864", fill_type="solid")
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
_TITLE_FONT = Font(bold=True, size=14, color="1F3864")
_LABEL_FONT = Font(bold=True, size=10)
_THIN_SIDE = Side(style="thin", color="BFBFBF")
_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)
_WRAP_TOP = Alignment(wrap_text=True, vertical="top")
_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)

_HEADERS = [
    "Test Case No.",
    "Feature",
    "Test Cases",
    "Requirement ID",
    "Preconditions",
    "Steps",
    "Expected Result",
    "Test Type",
]
_COLUMN_WIDTHS = [14, 32, 50, 14, 30, 40, 30, 14]


class ExcelGenerationError(Exception):
    """Raised when the Excel workbook cannot be generated from the given data."""


def _bulleted(items: Iterable[str]) -> str:
    items = list(items or [])
    if not items:
        return "Not specified"
    return "\n".join(f"- {item}" for item in items)


def _numbered(items: Iterable[str]) -> str:
    items = list(items or [])
    if not items:
        return "Not specified"
    return "\n".join(f"{i}. {item}" for i, item in enumerate(items, start=1))


def generate_test_case_excel(result: AnalysisResult) -> bytes:
    """Build the Test Case workbook: a title block plus the test case table,
    styled after the reference "Test Specification Report" sheet.

    Returns:
        The .xlsx file content as bytes.

    Raises:
        ExcelGenerationError: if the workbook cannot be built.
    """
    try:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Test Specification Report"

        num_cols = len(_HEADERS)

        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=num_cols)
        title_cell = sheet.cell(row=1, column=1, value="TestSpecification/Report")
        title_cell.font = _TITLE_FONT
        title_cell.alignment = Alignment(horizontal="center")

        sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=num_cols)
        project_cell = sheet.cell(row=2, column=1, value=result.project.name or "Not specified")
        project_cell.font = _LABEL_FONT
        project_cell.alignment = Alignment(horizontal="center")

        sheet.merge_cells(start_row=3, start_column=1, end_row=3, end_column=num_cols)
        section_cell = sheet.cell(row=3, column=1, value="Test Cases / Test Data")
        section_cell.font = _LABEL_FONT
        section_cell.alignment = Alignment(horizontal="center")

        header_row = 4
        for col_idx, header in enumerate(_HEADERS, start=1):
            cell = sheet.cell(row=header_row, column=col_idx, value=header)
            cell.font = _HEADER_FONT
            cell.fill = _HEADER_FILL
            cell.alignment = _CENTER
            cell.border = _BORDER

        row_idx = header_row + 1
        for test_case in result.test_cases:
            values = [
                test_case.id,
                test_case.feature,
                test_case.scenario,
                test_case.requirement_id,
                _bulleted(test_case.preconditions),
                _numbered(test_case.steps),
                test_case.expected_result,
                test_case.test_type,
            ]
            for col_idx, value in enumerate(values, start=1):
                cell = sheet.cell(row=row_idx, column=col_idx, value=value)
                cell.alignment = _WRAP_TOP
                cell.border = _BORDER
            row_idx += 1

        if not result.test_cases:
            sheet.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=num_cols)
            empty_cell = sheet.cell(row=row_idx, column=1, value="No test cases were generated.")
            empty_cell.alignment = Alignment(horizontal="center")

        for col_idx, width in enumerate(_COLUMN_WIDTHS, start=1):
            sheet.column_dimensions[get_column_letter(col_idx)].width = width

        sheet.freeze_panes = f"A{header_row + 1}"

        buffer = BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()
    except Exception as exc:  # noqa: BLE001 - surface any openpyxl failure clearly
        raise ExcelGenerationError(f"Failed to generate Test Case Excel workbook: {exc}") from exc


def build_excel_filename(project_name: str, doc_type: str) -> str:
    """Build a safe, timestamped .xlsx filename from the project name and document type."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (project_name or "").strip()).strip("_")
    base = cleaned or "project"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{base}_{doc_type}_{timestamp}.xlsx"


def save_excel_to_output(excel_bytes: bytes, filename: str) -> str:
    """Save Excel bytes to the local output/ directory and return the file path.

    Raises:
        ExcelGenerationError: if the file cannot be written to disk.
    """
    try:
        OUTPUT_DIR.mkdir(exist_ok=True)
        filepath = OUTPUT_DIR / filename
        filepath.write_bytes(excel_bytes)
        return str(filepath)
    except OSError as exc:
        raise ExcelGenerationError(f"Failed to save Excel workbook to disk: {exc}") from exc
