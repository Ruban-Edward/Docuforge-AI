"""Render a completed document as a PDF."""

from __future__ import annotations

import io
import html
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.generation.builder import GenerationInput


def _inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.+?)\*", r"<i>\1</i>", text)
    text = re.sub(r"`(.+?)`", r"<font name='Courier'>\1</font>", text)
    return text


def build_pdf(data: GenerationInput) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2.2 * cm,
        leftMargin=2.2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=data.title,
        author=data.author,
        subject=data.template_name,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "DocuForgeTitle",
        parent=styles["Title"],
        textColor=colors.HexColor("#1F3A5F"),
        spaceAfter=16,
    )
    heading = ParagraphStyle(
        "DocuForgeHeading",
        parent=styles["Heading1"],
        textColor=colors.HexColor("#1F3A5F"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body = ParagraphStyle(
        "DocuForgeBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )

    story = [Paragraph(html.escape(data.title), title)]
    details = [
        ("Template", f"{data.template_name} (v{data.template_version})"),
        ("Author", data.author),
        ("Generated", data.generated_at.strftime("%d %b %Y, %H:%M UTC")),
        ("Source", data.source_label),
    ]
    table = Table([[html.escape(a), html.escape(b)] for a, b in details], colWidths=[3.5 * cm, 11.8 * cm])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([table, Spacer(1, 10)])

    for number, section in enumerate(data.sections, start=1):
        story.append(Paragraph(f"{number}. {html.escape(section.title)}", heading))
        in_table = False
        table_rows: list[list[str]] = []
        for line in section.content.splitlines():
            stripped = line.strip()
            if "|" in stripped and stripped.startswith("|") and stripped.endswith("|"):
                cells = [cell.strip() for cell in stripped.strip("|").split("|")]
                if all(set(cell) <= {"-", ":", " "} for cell in cells):
                    continue
                table_rows.append(cells)
                in_table = True
                continue
            if in_table and table_rows:
                pdf_table = Table([[html.escape(cell) for cell in row] for row in table_rows], repeatRows=1)
                pdf_table.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFF6FF")),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]))
                story.extend([pdf_table, Spacer(1, 6)])
                table_rows = []
                in_table = False
            if not stripped:
                continue
            if stripped.startswith("### "):
                story.append(Paragraph(_inline(stripped[4:]), styles["Heading3"]))
            elif stripped.startswith("## "):
                story.append(Paragraph(_inline(stripped[3:]), styles["Heading2"]))
            elif stripped.startswith("# "):
                story.append(Paragraph(_inline(stripped[2:]), styles["Heading1"]))
            elif re.match(r"^[-*+]\s+", stripped):
                story.append(Paragraph("• " + _inline(re.sub(r"^[-*+]\s+", "", stripped)), body))
            elif re.match(r"^\d+\.\s+", stripped):
                story.append(Paragraph(_inline(stripped), body))
            else:
                story.append(Paragraph(_inline(stripped), body))
        if in_table and table_rows:
            pdf_table = Table([[html.escape(cell) for cell in row] for row in table_rows])
            pdf_table.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(pdf_table)

    document.build(story)
    return buffer.getvalue()
