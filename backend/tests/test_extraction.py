import io
import zipfile

import pytest

from app.services.extraction import (
    CONTENT_TOO_LARGE,
    EXTRACTION_FAILED,
    INVALID_FILE_TYPE,
    ExtractionError,
    Heading,
    extract_pasted_text,
    extract_upload,
    outline_from_markdown,
)
from app.services.extraction.docx_extractor import extract_docx
from tests.samples import make_docx, make_pdf

LIMIT = 200_000


def _extract(data: bytes, filename: str):
    return extract_upload(data, filename, max_chars=LIMIT)


# --- DOCX ---------------------------------------------------------------------


def test_docx_keeps_heading_levels_lists_and_tables():
    def build(doc):
        doc.add_heading("Payment Retry Fix", level=0)  # "Title" style
        doc.add_heading("Problem", level=1)
        doc.add_paragraph("Payments failed when the gateway timed out.")
        doc.add_heading("Changes", level=2)
        doc.add_paragraph("Added exponential backoff", style="List Bullet")
        doc.add_paragraph("Capped retries at 5", style="List Bullet")
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Case", "Result"
        table.rows[1].cells[0].text, table.rows[1].cells[1].text = "Timeout", "Pass"

    result = _extract(make_docx(build), "fix.docx")

    assert result.source_format == "docx"
    assert result.headings == [Heading(1, "Payment Retry Fix"), Heading(1, "Problem"), Heading(2, "Changes")]
    assert "- Added exponential backoff\n- Capped retries at 5" in result.text
    assert "| Case | Result |" in result.text and "| Timeout | Pass |" in result.text


def test_docx_bold_lines_become_headings_only_without_heading_styles():
    def bold_only(doc):
        doc.add_paragraph().add_run("Testing:").bold = True
        doc.add_paragraph("Ran the unit tests.")

    assert _extract(make_docx(bold_only), "a.docx").headings == [Heading(3, "Testing")]

    def styled_and_bold(doc):
        doc.add_heading("Testing", level=1)
        doc.add_paragraph().add_run("Do not deploy on Friday").bold = True

    result = _extract(make_docx(styled_and_bold), "b.docx")
    assert result.headings == [Heading(1, "Testing")]
    assert "Do not deploy on Friday" in result.text


def test_docx_zip_bomb_guard():
    data = make_docx(lambda doc: doc.add_paragraph("x" * 5000))
    with pytest.raises(ExtractionError) as exc:
        extract_docx(data, max_uncompressed=1000)
    assert exc.value.code == CONTENT_TOO_LARGE


def test_zip_that_is_not_a_docx_is_rejected():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(ExtractionError) as exc:
        _extract(buffer.getvalue(), "fake.docx")
    assert exc.value.code == INVALID_FILE_TYPE


# --- PDF ----------------------------------------------------------------------


def test_pdf_headings_from_font_size_and_bold_and_furniture_removed():
    body = "The service now retries failed payments with backoff."
    pages = [
        [
            ("Acme Internal", 9, False),  # running header on every page
            ("Payment Retry Fix", 20, True),
            ("Background", 15, True),
            (body, 11, False),
            ("Testing", 11, True),  # bold, body-size heading
            ("All integration tests pass.", 11, False),
            ("- Timeout case covered", 11, False),
            ("1", 9, False),  # page number
        ],
        [
            ("Acme Internal", 9, False),
            ("Risks", 15, True),
            ("Gateway rate limits may still apply.", 11, False),
            ("2", 9, False),
        ],
    ]
    result = _extract(make_pdf(pages), "doc.pdf")

    assert result.page_count == 2
    assert result.headings == [
        Heading(1, "Payment Retry Fix"),
        Heading(2, "Background"),
        Heading(3, "Testing"),
        Heading(2, "Risks"),
    ]
    assert body in result.text
    assert "- Timeout case covered" in result.text
    assert "Acme Internal" not in result.text
    assert "\n1\n" not in f"\n{result.text}\n"


def test_pdf_without_text_layer_gives_scanned_hint():
    with pytest.raises(ExtractionError) as exc:
        _extract(make_pdf([[]]), "scan.pdf")
    assert exc.value.code == EXTRACTION_FAILED
    assert "scanned" in exc.value.message


def test_corrupt_pdf_is_reported_not_crashed():
    with pytest.raises(ExtractionError) as exc:
        _extract(b"%PDF-1.4\nthis is not really a pdf", "broken.pdf")
    assert exc.value.code == EXTRACTION_FAILED


# --- Markdown / text / paste --------------------------------------------------


def test_markdown_outline_ignores_code_fences_and_reads_setext():
    text = "Overview\n========\n\nIntro.\n\n```bash\n# not a heading\n```\n\n## Testing\n\nDone."
    assert outline_from_markdown(text) == [Heading(1, "Overview"), Heading(2, "Testing")]


def test_plain_text_heading_hints_and_bullets():
    text = "TASK SUMMARY\nFixed login bug.\n\nTesting:\n* unit tests\n* manual QA\n\nNote: nothing else changed."
    result = _extract(text.encode(), "notes.txt")
    assert result.headings == [Heading(2, "TASK SUMMARY"), Heading(2, "Testing")]
    assert "- unit tests\n- manual QA" in result.text
    assert "Note: nothing else changed." in result.text  # inline colon is not a heading


def test_text_decoding_falls_back_to_windows_1252():
    result = _extract("Café – résumé".encode("cp1252"), "legacy.txt")
    assert result.text == "Café – résumé"


def test_paste_keeps_markdown_and_upgrades_plain_text():
    md = extract_pasted_text("# Fix\n\nSome *markdown*.", max_chars=LIMIT)
    assert md.source_format == "markdown" and md.text == "# Fix\n\nSome *markdown*."
    plain = extract_pasted_text("APPROACH\nUsed a queue.", max_chars=LIMIT)
    assert plain.source_format == "text" and plain.headings == [Heading(2, "APPROACH")]


def test_paragraph_starting_with_hash_is_not_a_heading():
    def build(doc):
        doc.add_paragraph("#123 was fixed in this task")

    assert _extract(make_docx(build), "a.docx").headings == []


# --- type checks and limits ---------------------------------------------------


@pytest.mark.parametrize(
    "data, filename",
    [
        (b"plain text pretending", "fake.pdf"),
        (b"plain text pretending", "fake.docx"),
        (b"%PDF-1.4 ...", "sneaky.txt"),
        (b"MZ\x90\x00binary", "tool.exe"),
        (b"text", "noextension"),
        (b"\x00\x01\x02binary", "data.txt"),
        (b"old word", "legacy.doc"),
    ],
)
def test_rejects_wrong_or_unsupported_types(data, filename):
    with pytest.raises(ExtractionError) as exc:
        _extract(data, filename)
    assert exc.value.code == INVALID_FILE_TYPE


def test_empty_and_whitespace_only_content_rejected():
    for data in (b"", b"   \n\n  "):
        with pytest.raises(ExtractionError) as exc:
            _extract(data, "empty.txt")
        assert exc.value.code == EXTRACTION_FAILED


def test_character_limit():
    with pytest.raises(ExtractionError) as exc:
        extract_upload(b"word " * 100, "big.txt", max_chars=50)
    assert exc.value.code == CONTENT_TOO_LARGE
