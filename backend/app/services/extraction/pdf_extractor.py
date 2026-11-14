"""PDF extraction with pdfplumber (MIT licence).

PDFs carry no heading markup, so headings are inferred from typography: a short
line set noticeably larger than the body text, or entirely bold, is a heading.
Repeated page headers/footers and page numbers are dropped.
"""

from __future__ import annotations

import io
import math
import re
from collections import Counter
from dataclasses import dataclass

import pdfplumber

from app.services.extraction.base import (
    CONTENT_TOO_LARGE,
    EXTRACTION_FAILED,
    ExtractedDocument,
    ExtractionError,
    MarkdownBuilder,
    clean_inline,
)

MAX_PAGES = 300

_BOLD_FONT = re.compile(r"bold|black|heavy|semibold|demi", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[•●▪◦·‣∙*–-]|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+(.*)$")
_PAGE_NUMBER = re.compile(r"^(?:page\s*)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?$", re.IGNORECASE)

_HEADING_SIZE_RATIO = 1.15  # at least 15% larger than body text
_MAX_HEADING_WORDS = 15
_PARAGRAPH_GAP_RATIO = 0.8  # vertical gap (in line heights) that starts a new paragraph


@dataclass
class _Line:
    text: str
    size: float
    bold: bool
    top: float
    bottom: float
    page: int

    @property
    def height(self) -> float:
        return max(self.bottom - self.top, 1.0)


def _read_lines(pdf) -> tuple[list[_Line], int, int]:
    """All text lines with their dominant font size and boldness, plus image and table counts."""
    lines: list[_Line] = []
    images = tables = 0
    for page_number, page in enumerate(pdf.pages):
        images += len(page.images)
        tables += len(page.find_tables())
        for text_line in page.extract_text_lines(return_chars=True, strip=True):
            chars = [c for c in text_line["chars"] if c["text"].strip()]
            text = clean_inline(text_line["text"])
            if not chars or not text:
                continue
            sizes = Counter(round(float(c["size"]), 1) for c in chars)
            bold_chars = sum(1 for c in chars if _BOLD_FONT.search(c.get("fontname", "")))
            lines.append(
                _Line(
                    text=text,
                    size=sizes.most_common(1)[0][0],
                    bold=bold_chars >= 0.8 * len(chars),
                    top=float(text_line["top"]),
                    bottom=float(text_line["bottom"]),
                    page=page_number,
                )
            )
    return lines, images, tables


def _drop_page_furniture(lines: list[_Line], page_count: int) -> list[_Line]:
    """Remove page numbers and text repeated on most pages (running headers/footers)."""
    lines = [line for line in lines if not _PAGE_NUMBER.match(line.text)]
    if page_count < 2:
        return lines
    pages_per_text: dict[str, set[int]] = {}
    for line in lines:
        pages_per_text.setdefault(line.text, set()).add(line.page)
    threshold = max(2, math.ceil(page_count / 2))
    repeated = {text for text, pages in pages_per_text.items() if len(pages) >= threshold and len(text) < 100}
    return [line for line in lines if line.text not in repeated]


def _is_heading_candidate(line: _Line, body_size: float) -> bool:
    if len(line.text.split()) > _MAX_HEADING_WORDS or _BULLET.match(line.text):
        return False
    if line.text.endswith((".", ",", ";")):
        return False
    return line.size >= body_size * _HEADING_SIZE_RATIO or line.bold


def extract_pdf(data: bytes, max_pages: int = MAX_PAGES) -> ExtractedDocument:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            page_count = len(pdf.pages)
            if page_count > max_pages:
                raise ExtractionError(
                    f"This PDF has {page_count} pages; the limit is {max_pages}.", CONTENT_TOO_LARGE
                )
            lines, image_count, table_count = _read_lines(pdf)
    except ExtractionError:
        raise
    except Exception:
        raise ExtractionError(
            "This PDF could not be read. It may be corrupted or password-protected.", EXTRACTION_FAILED
        ) from None

    lines = _drop_page_furniture(lines, page_count)
    if not lines:
        raise ExtractionError(
            "No selectable text was found in this PDF. It is probably a scanned image, which isn't "
            "supported yet. Upload the original DOCX, or paste the text instead.",
            EXTRACTION_FAILED,
        )

    weighted_sizes: Counter[float] = Counter()
    for line in lines:
        weighted_sizes[line.size] += len(line.text)
    body_size = weighted_sizes.most_common(1)[0][0]
    body_is_bold = sum(len(l.text) for l in lines if l.bold) > 0.5 * sum(len(l.text) for l in lines)

    # Rank heading sizes: largest = level 1. Bold body-size headings sit one level below the smallest.
    heading_sizes = sorted(
        {l.size for l in lines if l.size >= body_size * _HEADING_SIZE_RATIO and _is_heading_candidate(l, body_size)},
        reverse=True,
    )
    level_for_size = {size: min(index + 1, 5) for index, size in enumerate(heading_sizes)}
    bold_level = min(len(heading_sizes) + 1, 6)

    builder = MarkdownBuilder()
    buffer: list[str] = []  # current paragraph or list item text
    buffer_kind: str | None = None  # "paragraph" | "list"
    pending_heading: tuple[int, str, _Line] | None = None
    previous: _Line | None = None

    def flush_buffer() -> None:
        nonlocal buffer, buffer_kind
        if buffer:
            text = " ".join(buffer)
            builder.list_item(text) if buffer_kind == "list" else builder.paragraph(text)
        buffer, buffer_kind = [], None

    def flush_heading() -> None:
        nonlocal pending_heading
        if pending_heading:
            builder.heading(pending_heading[0], pending_heading[1])
        pending_heading = None

    def append_text(text: str) -> None:
        # Re-join words hyphenated across line breaks ("imple-" + "mentation").
        if buffer and buffer[-1].endswith("-") and text[:1].islower():
            buffer[-1] = buffer[-1][:-1] + text
        else:
            buffer.append(text)

    for line in lines:
        is_heading = _is_heading_candidate(line, body_size) and not (line.bold and body_is_bold and line.size < body_size * _HEADING_SIZE_RATIO)
        if is_heading:
            level = level_for_size.get(line.size, bold_level)
            flush_buffer()
            # A heading that wraps onto a second line: same style, same page, directly below.
            if (
                pending_heading
                and pending_heading[0] == level
                and previous is pending_heading[2]
                and line.page == previous.page
                and line.top - previous.bottom < line.height * _PARAGRAPH_GAP_RATIO
            ):
                pending_heading = (level, f"{pending_heading[1]} {line.text}", line)
            else:
                flush_heading()
                pending_heading = (level, line.text, line)
            previous = line
            continue

        flush_heading()
        bullet = _BULLET.match(line.text)
        if bullet:
            flush_buffer()
            buffer_kind = "list"
            buffer = [bullet.group(1)]
        else:
            new_block = (
                previous is None
                or not buffer
                or (line.page == previous.page and line.top - previous.bottom > line.height * _PARAGRAPH_GAP_RATIO)
                or (line.page != previous.page and buffer[-1].endswith((".", ":", "!", "?")))
            )
            if new_block:
                flush_buffer()
                buffer_kind = "paragraph"
            append_text(line.text)
        previous = line

    flush_buffer()
    flush_heading()

    warnings = []
    if image_count:
        warnings.append(
            f"{image_count} image(s) were not extracted. Describe any important diagrams or screenshots in text."
        )
    if table_count:
        warnings.append("Tables in PDFs are extracted as plain lines of text; check them in the preview.")
    return ExtractedDocument(text=builder.build(), source_format="pdf", page_count=page_count, warnings=warnings)
