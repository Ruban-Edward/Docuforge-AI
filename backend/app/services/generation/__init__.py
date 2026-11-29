"""Generate final DOCX and PDF documents from completed sections."""

from app.services.generation.builder import GenerationInput, SectionContent, build_docx, default_base
from app.services.generation.pdf_builder import build_pdf

__all__ = ["GenerationInput", "SectionContent", "build_docx", "build_pdf", "default_base"]
