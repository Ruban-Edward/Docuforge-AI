"""Plain-text and Markdown extraction (also used for pasted content)."""

from __future__ import annotations

import codecs
import re

from app.services.extraction.base import (
    INVALID_FILE_TYPE,
    ExtractedDocument,
    ExtractionError,
    normalize_text,
    outline_from_markdown,
)


def decode_text(data: bytes) -> str:
    """Decode an uploaded text file: UTF-8/UTF-16 with BOM, then UTF-8, then Windows-1252."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    if b"\x00" in data[:8192]:
        raise ExtractionError("This file looks like binary data, not text.", INVALID_FILE_TYPE)
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")  # never fails


def looks_like_markdown(text: str) -> bool:
    return bool(outline_from_markdown(text))


def extract_markdown(text: str) -> ExtractedDocument:
    return ExtractedDocument(text=normalize_text(text), source_format="markdown")


# Plain-text heading heuristics: deliberately conservative. A missed heading only
# costs a hint; the AI still reads the text. A false heading can mislead the mapping.
_BULLET = re.compile(r"^\s*[•●▪◦·‣∙*–-]\s+(.*)$")
_UNDERLINE = re.compile(r"^\s*(=+|-+)\s*$")
_MAX_HEADING_WORDS = 8
_MAX_HEADING_CHARS = 80


def _txt_heading(line: str) -> str | None:
    s = line.strip()
    if not s or len(s) > _MAX_HEADING_CHARS or len(s.split()) > _MAX_HEADING_WORDS or _BULLET.match(s):
        return None
    # "Testing:" alone on a line
    if s.endswith(":") and s.count(":") == 1 and len(s) > 1:
        return s[:-1].strip()
    # "TEST RESULTS"
    letters = [c for c in s if c.isalpha()]
    if len(letters) >= 3 and all(c.isupper() for c in letters) and not s.endswith((".", ",", ";")):
        return s
    return None


def extract_plain_text(text: str) -> ExtractedDocument:
    lines = normalize_text(text).split("\n")
    out: list[str] = []
    skip_next = False
    for i, line in enumerate(lines):
        if skip_next:
            skip_next = False
            continue
        prev_blank = i == 0 or not lines[i - 1].strip()
        nxt = lines[i + 1] if i + 1 < len(lines) else ""

        underline = _UNDERLINE.match(nxt)
        if line.strip() and underline and len(underline.group(1)) >= 3:
            out += ["", f"{'#' if underline.group(1)[0] == '=' else '##'} {line.strip()}", ""]
            skip_next = True
            continue

        heading = _txt_heading(line) if prev_blank else None
        if heading:
            out += ["", f"## {heading}", ""]
            continue

        bullet = _BULLET.match(line)
        out.append(f"- {bullet.group(1).strip()}" if bullet else line)
    return ExtractedDocument(text=normalize_text("\n".join(out)), source_format="text")
