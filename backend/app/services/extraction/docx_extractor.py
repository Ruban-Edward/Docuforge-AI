"""DOCX extraction with python-docx, preserving heading levels, lists and tables."""

from __future__ import annotations

import io
import re
import zipfile

from docx import Document as load_docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.services.extraction.base import (
    CONTENT_TOO_LARGE,
    EXTRACTION_FAILED,
    INVALID_FILE_TYPE,
    ExtractedDocument,
    ExtractionError,
    MarkdownBuilder,
    clean_inline,
)

# A .docx is a zip. Refuse packages that expand to something huge (zip bombs).
MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024

_HEADING_STYLE = re.compile(r"^heading\s*(\d)$", re.IGNORECASE)
_BOLD_HEADING_LEVEL = 3
_MAX_BOLD_HEADING_WORDS = 12


def check_docx_package(data: bytes, max_uncompressed: int) -> None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ExtractionError("This file is not a valid .docx document.", INVALID_FILE_TYPE) from None
    with archive:
        if "word/document.xml" not in archive.namelist():
            raise ExtractionError("This file is not a valid .docx document.", INVALID_FILE_TYPE)
        if sum(info.file_size for info in archive.infolist()) > max_uncompressed:
            raise ExtractionError("This document is too large to process.", CONTENT_TOO_LARGE)


def _outline_level(ppr) -> int | None:
    """Heading level from <w:outlineLvl> (0-based; 9 means body text)."""
    if ppr is None:
        return None
    element = ppr.find(qn("w:outlineLvl"))
    if element is None:
        return None
    try:
        value = int(element.get(qn("w:val")))
    except (TypeError, ValueError):
        return None
    return value + 1 if 0 <= value < 9 else None


def _styled_heading_level(paragraph: Paragraph) -> int | None:
    style = paragraph.style
    name = (style.name or "").strip() if style is not None else ""
    if name.lower() == "title":
        return 1
    match = _HEADING_STYLE.match(name)
    if match:
        return int(match.group(1))
    # Outline level covers localised style names ("Überschrift 1") and custom heading styles.
    return _outline_level(paragraph._p.pPr) or (
        _outline_level(style.element.pPr) if style is not None else None
    )


def _is_bold(paragraph: Paragraph) -> bool:
    runs = [run for run in paragraph.runs if run.text.strip()]
    if not runs:
        return False
    style_bold = bool(paragraph.style is not None and paragraph.style.font.bold)
    return all(run.bold or (run.bold is None and style_bold) for run in runs)


def _is_list_item(paragraph: Paragraph) -> bool:
    ppr = paragraph._p.pPr
    if ppr is not None and ppr.numPr is not None:
        return True
    style = paragraph.style
    return style is not None and "list" in (style.name or "").lower()


def _table_rows(table: Table) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.rows:
        cells: list[str] = []
        previous = None
        for cell in row.cells:
            if cell._tc is previous:  # horizontally merged cells repeat the same element
                continue
            previous = cell._tc
            cells.append(clean_inline(cell.text))
        rows.append(cells)
    return rows


def extract_docx(data: bytes, max_uncompressed: int = MAX_UNCOMPRESSED_BYTES) -> ExtractedDocument:
    check_docx_package(data, max_uncompressed)
    try:
        document = load_docx(io.BytesIO(data))
        # First pass: classify blocks in document order.
        items: list[tuple[str, object]] = []
        for block in document.iter_inner_content():
            if isinstance(block, Table):
                items.append(("table", _table_rows(block)))
                continue
            text = block.text.strip()
            if not text:
                continue
            level = _styled_heading_level(block)
            if level is not None:
                items.append(("heading", (level, text)))
            elif _is_list_item(block):
                items.append(("list", text))
            else:
                items.append(("paragraph", (text, _is_bold(block))))
        image_count = len(document.inline_shapes)
    except ExtractionError:
        raise
    except Exception:
        raise ExtractionError("This .docx file could not be read. It may be corrupted.", EXTRACTION_FAILED) from None

    # Authors who never use heading styles often mark headings as short bold lines.
    # Only trust that signal when the document has no real heading styles at all.
    has_styled_headings = any(kind == "heading" for kind, _ in items)

    builder = MarkdownBuilder()
    for kind, payload in items:
        if kind == "heading":
            builder.heading(*payload)
        elif kind == "list":
            builder.list_item(payload)
        elif kind == "table":
            builder.table(payload)
        else:
            text, bold = payload
            short = len(text.split()) <= _MAX_BOLD_HEADING_WORDS and "\n" not in text
            if bold and short and not has_styled_headings and not text.endswith((".", ",", ";", "?", "!")):
                builder.heading(_BOLD_HEADING_LEVEL, text.rstrip(":"))
            else:
                builder.paragraph(text)

    warnings = []
    if image_count:
        warnings.append(
            f"{image_count} image(s) were not extracted. Describe any important diagrams or screenshots in text."
        )
    return ExtractedDocument(text=builder.build(), source_format="docx", warnings=warnings)
