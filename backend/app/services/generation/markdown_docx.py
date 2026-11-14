"""Render the Markdown stored in document sections as native Word content.

Supported: paragraphs, headings, bullet and numbered lists (nested), bold, italic,
inline code, code blocks, links, block quotes and pipe tables. Raw HTML is shown
as plain text, never interpreted.

Styles are looked up by name and fall back gracefully, so an organisation's own
base .docx works even if it lacks some built-in styles (e.g. "List Bullet").
"""

from __future__ import annotations

from docx.document import Document as DocxDocument
from docx.enum.text import WD_BREAK
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph
from markdown_it import MarkdownIt
from markdown_it.token import Token

CODE_FONT = "Consolas"
_LIST_INDENT_CM = 0.63

_markdown = MarkdownIt("commonmark", {"html": False}).enable("table")


def style_or_none(document: DocxDocument, name: str) -> str | None:
    """The style name if the document defines it, else None (Word then uses Normal)."""
    return name if name in document.styles else None


class MarkdownRenderer:
    def __init__(self, document: DocxDocument, heading_offset: int = 1):
        self.document = document
        # Section titles use Heading 1, so a "# Heading" inside content becomes Heading 2.
        self.heading_offset = heading_offset

    def render(self, text: str) -> None:
        tokens = _markdown.parse(text or "")
        self._lists: list[dict] = []  # stack of {"ordered": bool, "counter": int}
        self._pending_item = False  # next paragraph is the first one of a list item
        self._in_quote = 0
        self._paragraph: Paragraph | None = None
        i = 0
        while i < len(tokens):
            i = self._handle(tokens, i)

    # --- block tokens -----------------------------------------------------------

    def _handle(self, tokens: list[Token], i: int) -> int:
        token = tokens[i]
        kind = token.type

        if kind == "heading_open":
            level = min(int(token.tag[1]) + self.heading_offset, 9)
            self._paragraph = self.document.add_paragraph(style=style_or_none(self.document, f"Heading {level}"))
        elif kind == "paragraph_open":
            self._paragraph = self._new_paragraph()
        elif kind == "inline" and self._paragraph is not None:
            self._add_inline(self._paragraph, token.children or [])
        elif kind in ("heading_close", "paragraph_close"):
            self._paragraph = None
        elif kind in ("bullet_list_open", "ordered_list_open"):
            start = int(token.attrGet("start") or 1)
            self._lists.append({"ordered": kind == "ordered_list_open", "counter": start - 1})
        elif kind in ("bullet_list_close", "ordered_list_close"):
            self._lists.pop()
        elif kind == "list_item_open":
            self._lists[-1]["counter"] += 1
            self._pending_item = True
        elif kind == "blockquote_open":
            self._in_quote += 1
        elif kind == "blockquote_close":
            self._in_quote -= 1
        elif kind in ("fence", "code_block"):
            self._add_code_block(token.content)
        elif kind == "html_block":
            self.document.add_paragraph(token.content.strip())
        elif kind == "table_open":
            return self._add_table(tokens, i)
        return i + 1

    def _new_paragraph(self) -> Paragraph:
        doc = self.document
        if self._lists:
            depth = len(self._lists)
            current = self._lists[-1]
            if self._pending_item:
                self._pending_item = False
                if not current["ordered"]:
                    style = style_or_none(doc, "List Bullet" if depth == 1 else f"List Bullet {min(depth, 3)}")
                    if style:
                        return doc.add_paragraph(style=style)
                    paragraph = doc.add_paragraph()
                    paragraph.add_run("• ")
                else:
                    # Literal numbers: Word's shared "List Number" numbering would continue
                    # across separate lists (1, 2, 3 ... then 4, 5 in the next section).
                    paragraph = doc.add_paragraph()
                    paragraph.add_run(f"{current['counter']}. ")
                paragraph.paragraph_format.left_indent = Cm(_LIST_INDENT_CM * depth)
                return paragraph
            # A further paragraph inside the same list item: indent to align with the text.
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(_LIST_INDENT_CM * depth)
            return paragraph
        if self._in_quote:
            style = style_or_none(doc, "Quote")
            paragraph = doc.add_paragraph(style=style)
            if not style:
                paragraph.paragraph_format.left_indent = Cm(1)
            return paragraph
        return doc.add_paragraph()

    def _add_code_block(self, code: str) -> None:
        paragraph = self.document.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(_LIST_INDENT_CM * (len(self._lists) or 0.5))
        lines = code.rstrip("\n").split("\n")
        for index, line in enumerate(lines):
            run = paragraph.add_run(line)
            run.font.name = CODE_FONT
            run.font.size = Pt(9.5)
            if index < len(lines) - 1:
                run.add_break(WD_BREAK.LINE)

    def _add_table(self, tokens: list[Token], i: int) -> int:
        rows: list[list[list[Token]]] = []
        header_rows = 0
        in_head = False
        i += 1
        while tokens[i].type != "table_close":
            token = tokens[i]
            if token.type == "thead_open":
                in_head = True
            elif token.type == "thead_close":
                in_head = False
            elif token.type == "tr_open":
                rows.append([])
                header_rows += 1 if in_head else 0
            elif token.type == "inline":
                rows[-1].append(token.children or [])
            i += 1
        if rows:
            width = max(len(row) for row in rows)
            table = self.document.add_table(rows=len(rows), cols=width)
            if style_or_none(self.document, "Table Grid"):
                table.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, cell_tokens in enumerate(row):
                    paragraph = table.cell(r, c).paragraphs[0]
                    self._add_inline(paragraph, cell_tokens, bold=r < header_rows)
            self.document.add_paragraph()  # breathing room after the table
        return i + 1

    # --- inline tokens ----------------------------------------------------------

    def _add_inline(self, paragraph: Paragraph, children: list[Token], bold: bool = False) -> None:
        bold_depth = 1 if bold else 0
        italic_depth = 0
        link_href: str | None = None
        link_text = ""

        def add(text: str, code: bool = False) -> None:
            nonlocal link_text
            if not text:
                return
            run = paragraph.add_run(text)
            run.bold = bold_depth > 0 or None
            run.italic = italic_depth > 0 or None
            if code:
                run.font.name = CODE_FONT
            if link_href is not None:
                link_text += text

        for child in children:
            kind = child.type
            if kind == "text":
                add(child.content)
            elif kind == "code_inline":
                add(child.content, code=True)
            elif kind == "softbreak":
                add(" ")
            elif kind == "hardbreak":
                paragraph.add_run().add_break(WD_BREAK.LINE)
            elif kind == "strong_open":
                bold_depth += 1
            elif kind == "strong_close":
                bold_depth -= 1
            elif kind == "em_open":
                italic_depth += 1
            elif kind == "em_close":
                italic_depth -= 1
            elif kind == "link_open":
                link_href, link_text = child.attrGet("href") or "", ""
            elif kind == "link_close":
                href = link_href or ""
                link_href = None
                if href and href != link_text:
                    add(f" ({href})")
            elif kind == "image":
                add(f"[image: {child.content or child.attrGet('alt') or 'untitled'}]")
            elif kind == "html_inline":
                add(child.content)
