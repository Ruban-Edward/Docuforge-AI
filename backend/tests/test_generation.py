import io
from datetime import datetime, timezone

from docx import Document

from app.services.generation import GenerationInput, SectionContent, build_docx, build_pdf
from tests.samples import make_docx


def _input(*sections: SectionContent) -> GenerationInput:
    return GenerationInput(
        title="PAY-482 Retry for failed payments",
        template_name="Developer Task Document",
        template_version="1.0",
        author="Dev One",
        generated_at=datetime(2026, 11, 15, 10, 30, tzinfo=timezone.utc),
        source_label="Pasted text",
        sections=list(sections),
    )


def _open(data: bytes):
    return Document(io.BytesIO(data))


def test_pdf_has_pdf_header_and_document_content():
    pdf = build_pdf(_input(SectionContent("Task Overview", "Adds retries.")))
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 500


def _styled(document):
    return [(p.style.name, p.text) for p in document.paragraphs if p.text.strip()]


def test_title_details_and_numbered_section_headings():
    doc = _open(build_docx(_input(SectionContent("Task Overview", "Adds retries."), SectionContent("Testing", "All green."))))
    assert _styled(doc) == [
        ("Title", "PAY-482 Retry for failed payments"),
        ("Heading 1", "1. Task Overview"),
        ("Normal", "Adds retries."),
        ("Heading 1", "2. Testing"),
        ("Normal", "All green."),
    ]
    details = {row.cells[0].text: row.cells[1].text for row in doc.tables[0].rows}
    assert details == {
        "Template": "Developer Task Document (v1.0)",
        "Author": "Dev One",
        "Generated": "15 Nov 2026, 10:30 UTC",
        "Source": "Pasted text",
    }
    assert doc.core_properties.title == "PAY-482 Retry for failed payments"
    assert doc.core_properties.author == "Dev One"


def test_default_base_has_header_and_page_numbers():
    doc = _open(build_docx(_input(SectionContent("A", "x"))))
    section = doc.sections[0]
    assert section.header.paragraphs[0].text == "Developer Task Document"
    footer_xml = section.footer._element.xml
    assert "PAGE" in footer_xml and "NUMPAGES" in footer_xml
    assert round(section.page_width.cm, 1) == 21.0  # A4


def test_markdown_becomes_native_word_formatting():
    md = (
        "Uses **bold**, *italic* and `code` with a [link](https://example.com).\n\n"
        "- one\n- two\n  - nested\n\n"
        "1. first\n2. second\n\n"
        "```\nline 1\nline 2\n```\n\n"
        "| Case | Result |\n|---|---|\n| Timeout | Pass |\n\n"
        "> quoted\n\n"
        "## Sub heading\n\n"
        "<b>raw html</b>"
    )
    doc = _open(build_docx(_input(SectionContent("Details", md))))
    paragraphs = {p.text: p for p in doc.paragraphs if p.text.strip()}

    intro = paragraphs["Uses bold, italic and code with a link (https://example.com)."]
    runs = {r.text: r for r in intro.runs}
    assert runs["bold"].bold and runs["italic"].italic and runs["code"].font.name == "Consolas"

    assert paragraphs["one"].style.name == "List Bullet"
    assert paragraphs["nested"].style.name == "List Bullet 2"
    assert "1. first" in paragraphs and "2. second" in paragraphs  # literal numbers, restart per list
    assert "line 1\nline 2" in paragraphs  # code block keeps its lines
    assert paragraphs["quoted"].style.name == "Quote"
    assert paragraphs["Sub heading"].style.name == "Heading 3"  # one below the section heading
    assert "<b>raw html</b>" in paragraphs  # shown as text, never interpreted

    table = doc.tables[1]
    assert [[c.text for c in row.cells] for row in table.rows] == [["Case", "Result"], ["Timeout", "Pass"]]
    assert table.rows[0].cells[0].paragraphs[0].runs[0].bold


def test_numbered_lists_restart_in_each_section():
    doc = _open(build_docx(_input(SectionContent("A", "1. a\n2. b"), SectionContent("B", "1. c"))))
    assert "1. c" in [p.text for p in doc.paragraphs]


def test_organisation_base_document_supplies_styling_not_content():
    def base(document):
        document.sections[0].header.paragraphs[0].text = "ACME Corp - Internal"
        document.add_paragraph("Placeholder body text that must not appear")

    base_bytes = make_docx(base)
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "base.docx"
        path.write_bytes(base_bytes)
        doc = _open(build_docx(_input(SectionContent("Task Overview", "Adds retries.")), base_path=path))

    assert doc.sections[0].header.paragraphs[0].text == "ACME Corp - Internal"
    texts = [p.text for p in doc.paragraphs]
    assert "Placeholder body text that must not appear" not in texts
    assert "1. Task Overview" in texts


def test_missing_styles_in_base_document_fall_back(tmp_path):
    # Simulate an organisation template that lacks the list and table styles.
    base_bytes = make_docx(lambda d: None)
    from docx import Document as load

    base = load(io.BytesIO(base_bytes))
    for name in ("List Bullet", "List Bullet 2", "Table Grid", "Quote"):
        base.styles[name].element.getparent().remove(base.styles[name].element)
    path = tmp_path / "bare.docx"
    base.save(path)

    doc = _open(build_docx(_input(SectionContent("A", "- item\n\n> q\n\n| a | b |\n|---|---|\n| 1 | 2 |")), base_path=path))
    texts = [p.text for p in doc.paragraphs]
    assert "• item" in texts and "q" in texts
    assert doc.tables[1].rows[1].cells[1].text == "2"
