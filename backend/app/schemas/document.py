from __future__ import annotations

from app.schemas.common import UTCDateTime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field
from typing import Literal


class DocumentPaste(BaseModel):
    content: str = Field(..., min_length=1)
    title: Optional[str] = Field(default=None, max_length=255)
    template_id: Optional[UUID] = None


class OutlineHeading(BaseModel):
    level: int
    text: str


class DocumentSummary(BaseModel):
    id: UUID
    title: str
    status: str
    review_status: str = "pending"
    source_type: str
    template_id: Optional[UUID] = None
    template_version_id: Optional[UUID] = None
    created_at: UTCDateTime
    updated_at: UTCDateTime


class DocumentOut(DocumentSummary):
    content: Optional[str] = None
    """Extracted source content as normalised Markdown."""
    outline: list[OutlineHeading] = []
    """Headings found in the submitted content (the author's own, before mapping)."""
    character_count: int = 0
    word_count: int = 0
    warnings: list[str] = []
    """Extraction notes for the user (e.g. images that were skipped). Only returned on creation."""


class MapRequest(BaseModel):
    template_id: Optional[UUID] = None
    """Map against this template (its latest published version). Defaults to the document's template."""
    force: bool = False
    """Re-map even if sections were already filled or skipped by the user (their work is discarded)."""


class MappedSectionOut(BaseModel):
    section_key: str
    title: str
    description: Optional[str] = None
    is_required: bool
    order_index: int
    status: str
    """mapped | missing | filled | skipped"""
    content: Optional[str] = None
    confidence: Optional[str] = None
    """high | medium | low (AI's own rating, forced to low when evidence can't be found in the source)."""
    evidence: list[str] = []
    """Passages quoted from the submitted content that support this section."""
    evidence_verified: Optional[bool] = None


class AIUsageOut(BaseModel):
    input_tokens: int
    output_tokens: int


class DocumentSectionsOut(BaseModel):
    document_id: UUID
    template_id: Optional[UUID] = None
    template_version_id: Optional[UUID] = None
    sections: list[MappedSectionOut]
    missing_required: list[str]
    """Keys of mandatory sections with no content: must be filled before generation."""
    missing_optional: list[str]
    """Keys of optional sections with no content: may be filled or skipped."""
    unmapped_content: list[str] = []
    """Information from the submission that fits no section, so the user can place it."""
    ready_for_generation: bool = False
    """True when every section is mapped, filled or skipped (no section is still missing)."""
    model: Optional[str] = None
    usage: Optional[AIUsageOut] = None
    warnings: list[str] = []


class SectionContentUpdate(BaseModel):
    content: str = Field(..., max_length=20_000)


class DocumentVersionOut(BaseModel):
    version_number: int
    file_name: str
    pdf_file_name: Optional[str] = None
    size_bytes: int
    section_count: int
    created_at: UTCDateTime


class ReviewRecordOut(BaseModel):
    id: UUID
    document_id: UUID
    reviewer_id: UUID
    version_id: Optional[UUID] = None
    status: str
    comment: Optional[str] = None
    reviewed_at: Optional[UTCDateTime] = None
    created_at: UTCDateTime


class ReviewDecision(BaseModel):
    status: Literal["approved", "rejected", "changes_requested"]
    comment: Optional[str] = Field(default=None, max_length=10_000)
