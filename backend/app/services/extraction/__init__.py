"""Turn uploaded files or pasted text into normalised Markdown.

Public entry points:
    extract_upload(data, filename, max_chars=...)  -> ExtractedDocument
    extract_pasted_text(text, max_chars=...)       -> ExtractedDocument

Both raise ExtractionError with a user-facing message and a code
(INVALID_FILE_TYPE, EXTRACTION_FAILED, CONTENT_TOO_LARGE).
"""

from __future__ import annotations

from pathlib import Path

from app.services.extraction.base import (
    CONTENT_TOO_LARGE,
    EXTRACTION_FAILED,
    INVALID_FILE_TYPE,
    ExtractedDocument,
    ExtractionError,
    Heading,
    outline_from_markdown,
)
from app.services.extraction.docx_extractor import extract_docx
from app.services.extraction.pdf_extractor import extract_pdf
from app.services.extraction.text_extractor import (
    decode_text,
    extract_markdown,
    extract_plain_text,
    looks_like_markdown,
)

__all__ = [
    "CONTENT_TOO_LARGE",
    "EXTRACTION_FAILED",
    "INVALID_FILE_TYPE",
    "SUPPORTED_EXTENSIONS",
    "ExtractedDocument",
    "ExtractionError",
    "Heading",
    "extract_pasted_text",
    "extract_upload",
    "outline_from_markdown",
]

SUPPORTED_EXTENSIONS = {
    ".docx": "docx",
    ".pdf": "pdf",
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
}


def _finish(document: ExtractedDocument, max_chars: int) -> ExtractedDocument:
    if not document.text.strip():
        raise ExtractionError("No text could be found in this content.", EXTRACTION_FAILED)
    if len(document.text) > max_chars:
        raise ExtractionError(
            f"The content is {len(document.text):,} characters long; the limit is {max_chars:,}. "
            "Split it into smaller documents.",
            CONTENT_TOO_LARGE,
        )
    return document


def extract_upload(data: bytes, filename: str, *, max_chars: int) -> ExtractedDocument:
    """Extract an uploaded file. The extension picks the format; the bytes must agree with it."""
    extension = Path(filename or "").suffix.lower()
    if extension == ".doc":
        raise ExtractionError(
            "Old-style .doc files aren't supported. Open the file in Word, save it as .docx and upload that.",
            INVALID_FILE_TYPE,
        )
    kind = SUPPORTED_EXTENSIONS.get(extension)
    if kind is None:
        raise ExtractionError(
            f"Unsupported file type '{extension or 'no extension'}'. Upload a .docx, .pdf, .md or .txt file.",
            INVALID_FILE_TYPE,
        )
    if not data:
        raise ExtractionError("The file is empty.", EXTRACTION_FAILED)

    # Never trust the extension or the client's MIME type alone: check the file signature.
    is_pdf = b"%PDF-" in data[:1024]
    is_zip = data.startswith(b"PK\x03\x04")
    if kind == "pdf" and not is_pdf:
        raise ExtractionError("This file has a .pdf extension but is not a PDF.", INVALID_FILE_TYPE)
    if kind == "docx" and not is_zip:
        raise ExtractionError("This file has a .docx extension but is not a Word document.", INVALID_FILE_TYPE)
    if kind in ("markdown", "text") and (is_pdf or is_zip):
        raise ExtractionError(f"This file has a {extension} extension but is not a text file.", INVALID_FILE_TYPE)

    if kind == "docx":
        document = extract_docx(data)
    elif kind == "pdf":
        document = extract_pdf(data)
    else:
        text = decode_text(data)
        document = extract_markdown(text) if kind == "markdown" else extract_plain_text(text)
    return _finish(document, max_chars)


def extract_pasted_text(text: str, *, max_chars: int) -> ExtractedDocument:
    """Extract pasted content. Markdown (e.g. copied from a wiki) is kept; plain text gets heading hints."""
    if len(text) > max_chars * 2:  # cheap guard before doing any work on a huge paste
        raise ExtractionError(f"The pasted content is too long; the limit is {max_chars:,} characters.", CONTENT_TOO_LARGE)
    document = extract_markdown(text) if looks_like_markdown(text) else extract_plain_text(text)
    return _finish(document, max_chars)
