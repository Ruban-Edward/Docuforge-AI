"""Generate the final standardised .docx from a document's completed sections."""

from app.services.generation.builder import GenerationInput, SectionContent, build_docx, default_base

__all__ = ["GenerationInput", "SectionContent", "build_docx", "default_base"]
