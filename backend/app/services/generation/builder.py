"""Assemble the final .docx: base styling + title + details table + completed sections.

Styling comes from a *base document*:
  * the template version's uploaded .docx (fonts, heading styles, header/footer, logo,
    page setup); its body text is discarded and only the styling and page setup are kept;
  * or, if none was uploaded, a neutral built-in default created here in code.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from app.services.generation.markdown_docx import MarkdownRenderer, style_or_none

BODY_FONT = "Calibri"
ACCENT = RGBColor(0x1F, 0x3A, 0x5F)  # navy
MUTED = RGBColor(0x6B, 0x72, 0x80)  # grey


@dataclass(frozen=True)
class SectionContent:
    title: str
    content: str  # Markdown


@dataclass(frozen=True)
class GenerationInput:
    title: str
    template_name: str
    template_version: str
    author: str
    generated_at: datetime
    source_label: str
    sections: list[SectionContent]


# --- built-in default base ------------------------------------------------------


def _set_font(style, name: str, size: float | None = None, bold: bool | None = None, color: RGBColor | None = None):
    style.font.name = name
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is not None:
        # Theme font attributes override explicit names in Word; drop them.
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rfonts.attrib.pop(qn(attr), None)
        rfonts.set(qn("w:eastAsia"), name)
    if size is not None:
        style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if color is not None:
        style.font.color.rgb = color


def _add_field(paragraph, instruction: str) -> None:
    """Insert a Word field (e.g. PAGE, NUMPAGES) that Word computes when the file is opened."""
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instr, separate, placeholder, end):
        run._r.append(element)


def default_base(template_name: str) -> DocxDocument:
    document = Document()
    styles = document.styles
    _set_font(styles["Normal"], BODY_FONT, 11)
    styles["Normal"].paragraph_format.space_after = Pt(6)
    styles["Normal"].paragraph_format.line_spacing = 1.15
    _set_font(styles["Title"], BODY_FONT, 24, True, ACCENT)
    for level, size in ((1, 15), (2, 12.5), (3, 11.5), (4, 11)):
        style = styles[f"Heading {level}"]
        _set_font(style, BODY_FONT, size, True, ACCENT)
        style.font.italic = False
        style.paragraph_format.space_before = Pt(16 if level == 1 else 10)
        style.paragraph_format.space_after = Pt(4)

    section = document.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)  # A4
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Cm(2.2))

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = header.add_run(template_name)
    run.font.size, run.font.color.rgb = Pt(9), MUTED

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for part in ("Page ", "PAGE", " of ", "NUMPAGES"):
        if part.isupper():
            _add_field(footer, part)
        else:
            footer.add_run(part)
    for run in footer.runs:
        run.font.size, run.font.color.rgb = Pt(9), MUTED
    return document


def _clear_body(document: DocxDocument) -> None:
    """Remove a base document's body content, keeping page setup (and so header/footer)."""
    body = document.element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)


# --- assembly -------------------------------------------------------------------


def _details_table(document: DocxDocument, data: GenerationInput) -> None:
    rows = [
        ("Template", f"{data.template_name} (v{data.template_version})"),
        ("Author", data.author),
        ("Generated", data.generated_at.strftime("%d %b %Y, %H:%M UTC")),
        ("Source", data.source_label),
    ]
    table = document.add_table(rows=len(rows), cols=2)
    if style_or_none(document, "Table Grid"):
        table.style = "Table Grid"
    table.autofit = False
    widths = (Cm(3.5), Cm(13.1))
    for column, width in zip(table.columns, widths):
        column.width = width  # grid widths (LibreOffice and others read these)
    for index, (label, value) in enumerate(rows):
        label_cell, value_cell = table.rows[index].cells
        label_cell.width, value_cell.width = widths  # cell widths (Word reads these)
        label_run = label_cell.paragraphs[0].add_run(label)
        label_run.bold = True
        value_cell.paragraphs[0].add_run(value)


def build_docx(data: GenerationInput, base_path: Path | None = None) -> bytes:
    if base_path is not None:
        document = Document(str(base_path))
        _clear_body(document)
    else:
        document = default_base(data.template_name)

    document.add_paragraph(data.title, style=style_or_none(document, "Title"))
    _details_table(document, data)

    renderer = MarkdownRenderer(document, heading_offset=1)
    for number, section in enumerate(data.sections, start=1):
        document.add_paragraph(f"{number}. {section.title}", style=style_or_none(document, "Heading 1"))
        renderer.render(section.content)

    properties = document.core_properties
    properties.title = data.title[:255]
    properties.author = data.author[:255]
    properties.subject = data.template_name[:255]
    properties.created = data.generated_at
    properties.comments = "Generated by DocuForge AI"

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
