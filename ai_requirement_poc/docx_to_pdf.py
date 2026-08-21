"""DOCX -> PDF conversion using local Microsoft Word (Windows only).

Uses Word's COM automation (via `pywin32`) to open a .docx file and export it
as PDF (`Document.SaveAs` with the PDF file format). This preserves the
source document's formatting exactly, since Word itself renders the PDF -
no reimplementation of layout/styling is involved.

No cloud services, no external conversion APIs - Word must be installed
locally (this machine has Microsoft Word available).
"""

from __future__ import annotations

import os
from pathlib import Path

# Word's "SaveAs" format code for PDF output.
_WD_FORMAT_PDF = 17


class DocxToPdfError(Exception):
    """Raised when a DOCX file cannot be converted to PDF locally."""


def convert_docx_to_pdf(docx_path: str | Path, pdf_path: str | Path) -> Path:
    """Convert `docx_path` to a PDF at `pdf_path` using local Microsoft Word.

    Args:
        docx_path: Path to the source .docx file.
        pdf_path: Path where the resulting .pdf file should be written.

    Returns:
        The resolved `Path` to the generated PDF file.

    Raises:
        DocxToPdfError: if Word/COM automation is unavailable, the source
            file does not exist, or the conversion otherwise fails.
    """
    docx_path = Path(docx_path).resolve()
    pdf_path = Path(pdf_path).resolve()

    if not docx_path.exists():
        raise DocxToPdfError(f"DOCX file not found: {docx_path}")

    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise DocxToPdfError(
            "pywin32 is required to convert DOCX to PDF locally. Install it with "
            "`pip install pywin32`."
        ) from exc

    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    pythoncom.CoInitialize()
    word = None
    document = None
    try:
        try:
            word = win32com.client.DispatchEx("Word.Application")
        except Exception as exc:  # noqa: BLE001 - COM raises generic errors
            raise DocxToPdfError(
                "Could not start Microsoft Word via COM automation. Make sure "
                "Microsoft Word is installed on this machine."
            ) from exc

        word.Visible = False
        word.DisplayAlerts = 0

        try:
            document = word.Documents.Open(str(docx_path), ReadOnly=True)
            document.SaveAs(str(pdf_path), FileFormat=_WD_FORMAT_PDF)
        except Exception as exc:  # noqa: BLE001 - COM raises generic errors
            raise DocxToPdfError(f"Word failed to convert '{docx_path.name}' to PDF: {exc}") from exc
    finally:
        if document is not None:
            document.Close(False)
        if word is not None:
            word.Quit()
        pythoncom.CoUninitialize()

    if not pdf_path.exists():
        raise DocxToPdfError(f"Conversion reported success but no PDF was produced at {pdf_path}")

    return pdf_path
