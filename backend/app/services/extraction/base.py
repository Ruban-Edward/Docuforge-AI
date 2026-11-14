"""Shared types and helpers for turning source documents into normalised Markdown.

Every extractor produces the same output: Markdown text in which the author's
headings are `#` headings, list items are `- ` lines and tables are pipe tables.
Downstream code (AI mapping, outline previews) only ever sees this format.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# Error codes understood by the API layer (see app.api.v1.documents).
INVALID_FILE_TYPE = "INVALID_FILE_TYPE"
EXTRACTION_FAILED = "EXTRACTION_FAILED"
CONTENT_TOO_LARGE = "CONTENT_TOO_LARGE"


class ExtractionError(Exception):
    """A user-facing problem with the submitted content. `message` is shown to the user."""

    def __init__(self, message: str, code: str = EXTRACTION_FAILED):
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class Heading:
    level: int
    text: str


@dataclass
class ExtractedDocument:
    text: str
    source_format: str  # "docx" | "pdf" | "markdown" | "text"
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def headings(self) -> list[Heading]:
        return outline_from_markdown(self.text)


# --- text normalisation -------------------------------------------------------

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SPACES = re.compile(r"[ \t  -   　]+")


def normalize_text(raw: str) -> str:
    """Unicode-normalise, unify line endings, drop invisible characters and squeeze blank lines."""
    text = unicodedata.normalize("NFC", raw).translate(_ZERO_WIDTH)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    text = _CONTROL.sub("", text)
    text = "\n".join(line.replace(" ", " ").rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_inline(text: str) -> str:
    """Collapse a fragment (cell, heading, list item) onto one tidy line."""
    text = unicodedata.normalize("NFC", text or "").translate(_ZERO_WIDTH)
    text = _CONTROL.sub("", text.replace("\n", " ").replace("\r", " "))
    return _SPACES.sub(" ", text).strip()


# --- outline ------------------------------------------------------------------

_ATX = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)(?:\s+#+)?\s*$")
_FENCE = re.compile(r"^ {0,3}(```|~~~)")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)\s*$")
_NOT_SETEXT_TEXT = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|\||>|#)")


def outline_from_markdown(text: str) -> list[Heading]:
    """Headings in a Markdown document, ignoring anything inside fenced code blocks."""
    headings: list[Heading] = []
    in_fence = False
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _ATX.match(line)
        if match:
            headings.append(Heading(len(match.group(1)), match.group(2).strip()))
            continue
        # Setext: a text line underlined with === (h1) or --- (h2).
        if (
            i + 1 < len(lines)
            and line.strip()
            and not _NOT_SETEXT_TEXT.match(line)
            and (underline := _SETEXT.match(lines[i + 1]))
            and len(underline.group(1)) >= 3
        ):
            headings.append(Heading(1 if underline.group(1)[0] == "=" else 2, line.strip()))
    return headings


# --- Markdown builder -----------------------------------------------------------


class MarkdownBuilder:
    """Accumulates structural blocks and renders them as Markdown."""

    def __init__(self) -> None:
        self._blocks: list[tuple[str, str]] = []

    def heading(self, level: int, text: str) -> None:
        text = clean_inline(text)
        if text:
            self._blocks.append(("heading", f"{'#' * min(max(level, 1), 6)} {text}"))

    def paragraph(self, text: str) -> None:
        lines = [clean_inline(line) for line in (text or "").split("\n")]
        body = "\n".join(line for line in lines if line)
        if not body:
            return
        if body.startswith("#"):
            body = "\\" + body  # e.g. "#123 fixed": keep it from being read as a heading
        self._blocks.append(("paragraph", body))

    def list_item(self, text: str) -> None:
        text = clean_inline(text)
        if not text:
            return
        if self._blocks and self._blocks[-1][0] == "list":
            self._blocks[-1] = ("list", f"{self._blocks[-1][1]}\n- {text}")
        else:
            self._blocks.append(("list", f"- {text}"))

    def table(self, rows: list[list[str]]) -> None:
        rows = [[clean_inline(cell).replace("|", "\\|") for cell in row] for row in rows]
        rows = [row for row in rows if any(row)]
        if not rows:
            return
        width = max(len(row) for row in rows)
        rows = [row + [""] * (width - len(row)) for row in rows]
        lines = [
            "| " + " | ".join(rows[0]) + " |",
            "|" + "|".join([" --- "] * width) + "|",
            *("| " + " | ".join(row) + " |" for row in rows[1:]),
        ]
        self._blocks.append(("table", "\n".join(lines)))

    def build(self) -> str:
        return "\n\n".join(block for _, block in self._blocks)
