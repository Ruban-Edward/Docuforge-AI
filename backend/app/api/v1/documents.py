"""Documents: intake (paste/upload -> Markdown) and AI mapping onto template sections."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import ContentSource, DocumentStatus, ErrorCode, ReviewStatus, SectionStatus, SourceType
from app.core.exceptions import AppException, ConflictException, ForbiddenException, NotFoundException, ValidationException
from app.database import get_db
from app.dependencies import get_ai_provider_dependency, get_current_user, require_roles
from app.models.audit import AIProcessingJob, AIUsageRecord, AuditLog, ReviewRecord
from app.models.document import Document, DocumentSection, DocumentVersion
from app.models.template import DocumentTemplate, TemplateSection, TemplateVersion
from app.models.user import User
from app.schemas.document import (
    AIUsageOut,
    DocumentOut,
    DocumentPaste,
    DocumentSectionsOut,
    DocumentSummary,
    DocumentVersionOut,
    MappedSectionOut,
    MapRequest,
    OutlineHeading,
    ReviewDecision,
    ReviewRecordOut,
    SectionContentUpdate,
)
from app.services.ai import AIProvider, AIProviderError, AIUsage
from app.services.extraction import (
    CONTENT_TOO_LARGE,
    INVALID_FILE_TYPE,
    ExtractedDocument,
    ExtractionError,
    extract_pasted_text,
    extract_upload,
    outline_from_markdown,
)
from app.services.generation import GenerationInput, SectionContent, build_docx, build_pdf
from app.services.mapping import MappingError, SectionSpec, map_content

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])

_READ_ALL = {"*", "documents:read_all"}
_WRITE_ALL = {"*", "documents:write_all"}
_UNTITLED = "Untitled document"


# --- helpers ------------------------------------------------------------------


def _permissions(user: User) -> set[str]:
    return set(user.role.permissions if user.role else [])


def _can_read(user: User, document: Document) -> bool:
    if document.created_by_id == user.id or _permissions(user) & _READ_ALL:
        return True
    return (
        "documents:read_department" in _permissions(user)
        and user.department_id is not None
        and document.department_id == user.department_id
    )


def _extraction_http_error(exc: ExtractionError) -> AppException:
    if exc.code == CONTENT_TOO_LARGE:
        return AppException(exc.message, ErrorCode.CONTENT_TOO_LARGE, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    if exc.code == INVALID_FILE_TYPE:
        return ValidationException(exc.message, code=ErrorCode.INVALID_FILE_TYPE)
    return ValidationException(exc.message, code=ErrorCode.EXTRACTION_FAILED)


async def _resolve_template(db: AsyncSession, template_id: UUID | None) -> tuple[UUID | None, UUID | None]:
    """Return (template_id, latest published version id), or (None, None) if no template was chosen."""
    if template_id is None:
        return None, None
    template = await db.get(DocumentTemplate, template_id)
    if template is None or not template.is_active:
        raise NotFoundException("Template not found", code=ErrorCode.TEMPLATE_NOT_FOUND)
    version = await db.scalar(
        select(TemplateVersion)
        .where(TemplateVersion.template_id == template_id, TemplateVersion.is_published.is_(True))
        .order_by(TemplateVersion.published_at.desc())
        .limit(1)
    )
    if version is None:
        raise ValidationException("This template has no published version yet.", code=ErrorCode.TEMPLATE_VERSION_NOT_FOUND)
    return template.id, version.id


def _choose_title(explicit: str | None, extracted: ExtractedDocument, filename: str | None = None) -> str:
    for candidate in (
        explicit,
        Path(filename).stem.replace("_", " ") if filename else None,
        extracted.headings[0].text if extracted.headings else None,
        extracted.text.split("\n", 1)[0].lstrip("#\\- ").strip(),
    ):
        if candidate and candidate.strip():
            return candidate.strip()[:255]
    return _UNTITLED


def _to_out(document: Document, warnings: list[str] | None = None) -> DocumentOut:
    content = document.content or ""
    return DocumentOut(
        id=document.id,
        title=document.title,
        status=document.status,
        review_status=document.review_status,
        source_type=document.source_type,
        template_id=document.template_id,
        template_version_id=document.template_version_id,
        created_at=document.created_at,
        updated_at=document.updated_at,
        content=document.content,
        outline=[OutlineHeading(level=h.level, text=h.text) for h in outline_from_markdown(content)],
        character_count=len(content),
        word_count=len(content.split()),
        warnings=warnings or [],
    )


async def _create_document(
    db: AsyncSession,
    user: User,
    extracted: ExtractedDocument,
    *,
    title: str,
    source_type: SourceType,
    template_ids: tuple[UUID | None, UUID | None],
    source_file_url: str | None = None,
) -> Document:
    document = Document(
        title=title,
        source_type=source_type.value,
        source_file_url=source_file_url,
        content=extracted.text,
        template_id=template_ids[0],
        template_version_id=template_ids[1],
        created_by_id=user.id,
        department_id=user.department_id,
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    return document


# --- routes -------------------------------------------------------------------


@router.post("/paste", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def paste_document(
    payload: DocumentPaste,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentOut:
    template_ids = await _resolve_template(db, payload.template_id)
    try:
        extracted = await asyncio.to_thread(
            extract_pasted_text, payload.content, max_chars=settings.MAX_EXTRACTED_CHARS
        )
    except ExtractionError as exc:
        raise _extraction_http_error(exc) from None
    document = await _create_document(
        db,
        current_user,
        extracted,
        title=_choose_title(payload.title, extracted),
        source_type=SourceType.PASTE,
        template_ids=template_ids,
    )
    return _to_out(document, extracted.warnings)


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(..., description="A .docx, .pdf, .md or .txt file"),
    title: str | None = Form(default=None, max_length=255),
    template_id: UUID | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentOut:
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    data = await file.read(max_bytes + 1)  # never buffer more than the limit
    if len(data) > max_bytes:
        raise AppException(
            f"The file is larger than {settings.MAX_UPLOAD_SIZE_MB} MB.",
            ErrorCode.FILE_TOO_LARGE,
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    filename = file.filename or ""
    template_ids = await _resolve_template(db, template_id)
    try:
        extracted = await asyncio.to_thread(
            extract_upload, data, filename, max_chars=settings.MAX_EXTRACTED_CHARS
        )
    except ExtractionError as exc:
        raise _extraction_http_error(exc) from None

    # Keep the original for auditing / re-extraction. Stored under a random name:
    # the client-supplied filename never touches the filesystem.
    relative_path = f"uploads/{uuid4().hex}{Path(filename).suffix.lower()}"
    stored_file = Path(settings.STORAGE_ROOT) / relative_path
    stored_file.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(stored_file.write_bytes, data)
    try:
        document = await _create_document(
            db,
            current_user,
            extracted,
            title=_choose_title(title, extracted, filename),
            source_type=SourceType.UPLOAD,
            template_ids=template_ids,
            source_file_url=relative_path,
        )
    except Exception:
        stored_file.unlink(missing_ok=True)
        raise
    return _to_out(document, extracted.warnings)


@router.get("", response_model=list[DocumentSummary])
async def list_documents(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[DocumentSummary]:
    """The caller's own documents, newest first."""
    result = await db.execute(
        select(Document)
        .where(Document.created_by_id == current_user.id)
        .order_by(Document.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    return [DocumentSummary.model_validate(d, from_attributes=True) for d in result.scalars().all()]


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentOut:
    document = await db.get(Document, document_id)
    # 404 rather than 403 for other people's documents: don't reveal that they exist.
    if document is None or not _can_read(current_user, document):
        raise NotFoundException("Document not found", code=ErrorCode.DOCUMENT_NOT_FOUND)
    return _to_out(document)


# --- AI mapping ---------------------------------------------------------------


def _can_edit(user: User, document: Document) -> bool:
    return document.created_by_id == user.id or bool(_permissions(user) & _WRITE_ALL)


async def _get_readable(db: AsyncSession, user: User, document_id: UUID) -> Document:
    document = await db.get(Document, document_id)
    if document is None or not _can_read(user, document):
        raise NotFoundException("Document not found", code=ErrorCode.DOCUMENT_NOT_FOUND)
    return document


async def _template_sections(db: AsyncSession, version_id: UUID | None) -> list[TemplateSection]:
    if version_id is None:
        return []
    result = await db.execute(
        select(TemplateSection)
        .where(TemplateSection.template_version_id == version_id, TemplateSection.status == "active")
        .order_by(TemplateSection.order_index.asc())
    )
    return list(result.scalars().all())


async def _document_sections(db: AsyncSession, document_id: UUID) -> list[DocumentSection]:
    result = await db.execute(
        select(DocumentSection).where(DocumentSection.document_id == document_id).order_by(DocumentSection.order_index.asc())
    )
    return list(result.scalars().all())


async def _latest_completed_job(db: AsyncSession, document_id: UUID) -> AIProcessingJob | None:
    return await db.scalar(
        select(AIProcessingJob)
        .where(AIProcessingJob.document_id == document_id, AIProcessingJob.status == "completed")
        .order_by(AIProcessingJob.finished_at.desc())
        .limit(1)
    )


def _sections_out(
    document: Document,
    sections: list[DocumentSection],
    template_sections: list[TemplateSection],
    job: AIProcessingJob | None,
    usage: AIUsage | None = None,
    warnings: list[str] | None = None,
) -> DocumentSectionsOut:
    descriptions = {t.section_key: t.description for t in template_sections}
    job_output = json.loads(job.output_summary) if job and job.output_summary else {}
    items = [
        MappedSectionOut(
            section_key=s.section_key,
            title=s.title,
            description=descriptions.get(s.section_key),
            is_required=s.is_required,
            order_index=s.order_index,
            status=s.status,
            content=s.content,
            confidence=s.confidence,
            evidence=s.evidence or [],
            evidence_verified=s.evidence_verified,
        )
        for s in sections
    ]
    missing = [s for s in items if s.status == SectionStatus.MISSING.value]
    return DocumentSectionsOut(
        document_id=document.id,
        template_id=document.template_id,
        template_version_id=document.template_version_id,
        sections=items,
        missing_required=[s.section_key for s in missing if s.is_required],
        missing_optional=[s.section_key for s in missing if not s.is_required],
        ready_for_generation=bool(items) and not missing,
        unmapped_content=job_output.get("unmapped_content", []),
        model=job.model_name if job else None,
        usage=AIUsageOut(input_tokens=usage.input_tokens, output_tokens=usage.output_tokens) if usage else None,
        warnings=warnings if warnings is not None else job_output.get("warnings", []),
    )


def _record_usage(db: AsyncSession, user: User, model: str, usage: AIUsage, request_id: str | None) -> None:
    if usage.total_tokens:
        # cost stays 0.0: prices change, and a made-up number is worse than none.
        db.add(
            AIUsageRecord(
                user_id=user.id,
                model_name=model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                total_tokens=usage.total_tokens,
                request_id=request_id,
            )
        )


@router.post("/{document_id}/map", response_model=DocumentSectionsOut)
async def map_document(
    document_id: UUID,
    payload: MapRequest | None = Body(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    provider: AIProvider = Depends(get_ai_provider_dependency),
) -> DocumentSectionsOut:
    """Have the AI place the document's content under the template's sections.

    Runs synchronously (typically a few seconds). Replaces any previous mapping.
    """
    payload = payload or MapRequest()
    document = await _get_readable(db, current_user, document_id)
    if not _can_edit(current_user, document):
        raise ForbiddenException("Only the author can map this document.")
    if not (document.content or "").strip():
        raise ValidationException("This document has no content to map.")

    if payload.template_id is not None:
        document.template_id, document.template_version_id = await _resolve_template(db, payload.template_id)
    elif document.template_version_id is None:
        raise ValidationException("Choose a template for this document first (template_id).")

    existing = await _document_sections(db, document.id)
    user_work = [s for s in existing if s.status in (SectionStatus.FILLED.value, SectionStatus.SKIPPED.value)]
    if user_work and not payload.force:
        raise ConflictException(
            f"Re-mapping would discard {len(user_work)} section(s) you filled in or skipped. "
            "Send force=true to re-map anyway."
        )

    template_sections = await _template_sections(db, document.template_version_id)
    if not template_sections:
        raise ValidationException("The selected template has no sections.")
    specs = [
        SectionSpec(t.section_key, t.title, t.description or "", t.is_required, t.section_type) for t in template_sections
    ]

    job = AIProcessingJob(
        document_id=document.id,
        status="processing",
        model_name=provider.model,
        started_at=datetime.now(timezone.utc),
        created_by_id=current_user.id,
        input_summary=json.dumps(
            {"template_version_id": str(document.template_version_id), "characters": len(document.content)}
        ),
    )
    db.add(job)
    await db.commit()

    try:
        outcome = await map_content(provider, document.content, specs)
    except AIProviderError as exc:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        job.error_message = f"{exc.message} {exc.detail}".strip()[:5000]
        if isinstance(exc, MappingError):
            _record_usage(db, current_user, exc.model or provider.model, exc.usage, None)
        await db.commit()
        raise AppException(exc.message, ErrorCode.AI_PROCESSING_FAILED, status.HTTP_502_BAD_GATEWAY) from None

    await db.execute(delete(DocumentSection).where(DocumentSection.document_id == document.id))
    new_sections = [
        DocumentSection(
            document_id=document.id,
            section_key=m.key,
            title=m.title,
            content=m.content,
            order_index=m.order_index,
            is_required=m.is_required,
            source_type="ai",
            content_source=(ContentSource.AI_EXTRACTED if m.found else ContentSource.NONE).value,
            status=(SectionStatus.MAPPED if m.found else SectionStatus.MISSING).value,
            confidence=m.confidence,
            evidence=m.evidence or None,
            evidence_verified=m.evidence_verified,
        )
        for m in outcome.sections
    ]
    db.add_all(new_sections)
    job.status = "completed"
    job.model_name = outcome.model
    job.finished_at = datetime.now(timezone.utc)
    job.output_summary = json.dumps({"unmapped_content": outcome.unmapped_content, "warnings": outcome.warnings})
    _record_usage(db, current_user, outcome.model, outcome.usage, outcome.request_id)
    await db.commit()

    return _sections_out(document, new_sections, template_sections, job, outcome.usage, outcome.warnings)


@router.get("/{document_id}/sections", response_model=DocumentSectionsOut)
async def get_document_sections(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentSectionsOut:
    """The current mapping. Empty `sections` means the document hasn't been mapped yet."""
    document = await _get_readable(db, current_user, document_id)
    return _sections_out(
        document,
        await _document_sections(db, document.id),
        await _template_sections(db, document.template_version_id),
        await _latest_completed_job(db, document.id),
    )


# --- developer edits: fill / skip ---------------------------------------------

_AI_SOURCES = {ContentSource.AI_EXTRACTED.value, ContentSource.AI_PLUS_USER.value}


async def _get_editable(db: AsyncSession, user: User, document_id: UUID) -> Document:
    document = await _get_readable(db, user, document_id)
    if not _can_edit(user, document):
        raise ForbiddenException("Only the author can edit this document.")
    return document


async def _get_section(db: AsyncSession, document: Document, section_key: str) -> DocumentSection:
    section = await db.scalar(
        select(DocumentSection).where(DocumentSection.document_id == document.id, DocumentSection.section_key == section_key)
    )
    if section is None:
        raise NotFoundException(f"Section '{section_key}' not found. Has the document been mapped?")
    return section


async def _current_state(db: AsyncSession, document: Document) -> DocumentSectionsOut:
    return _sections_out(
        document,
        await _document_sections(db, document.id),
        await _template_sections(db, document.template_version_id),
        await _latest_completed_job(db, document.id),
    )


def _skip(section: DocumentSection) -> None:
    if section.is_required:
        raise ValidationException(
            f"'{section.title}' is mandatory and cannot be skipped.", code=ErrorCode.SECTION_MANDATORY_CANNOT_SKIP
        )
    section.status = SectionStatus.SKIPPED.value  # content is kept so "restore" can bring it back


@router.put("/{document_id}/sections/{section_key}", response_model=DocumentSectionsOut)
async def fill_section(
    document_id: UUID,
    section_key: str,
    payload: SectionContentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentSectionsOut:
    """Write a missing section, or edit the AI's text for a mapped one."""
    document = await _get_editable(db, current_user, document_id)
    section = await _get_section(db, document, section_key)
    content = payload.content.strip()
    if not content:
        message = "This section is mandatory; write its content." if section.is_required else "Content is empty; skip the section instead."
        raise ValidationException(message)
    section.content_source = (
        ContentSource.AI_PLUS_USER if section.content_source in _AI_SOURCES else ContentSource.USER_PROVIDED
    ).value
    section.content = content
    section.status = SectionStatus.FILLED.value
    await db.commit()
    return await _current_state(db, document)


@router.post("/{document_id}/sections/skip-optional", response_model=DocumentSectionsOut)
async def skip_missing_optional_sections(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentSectionsOut:
    """Skip every optional section that is still missing."""
    document = await _get_editable(db, current_user, document_id)
    for section in await _document_sections(db, document.id):
        if section.status == SectionStatus.MISSING.value and not section.is_required:
            _skip(section)
    await db.commit()
    return await _current_state(db, document)


@router.post("/{document_id}/sections/{section_key}/skip", response_model=DocumentSectionsOut)
async def skip_section(
    document_id: UUID,
    section_key: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentSectionsOut:
    """Leave an optional section out of the final document."""
    document = await _get_editable(db, current_user, document_id)
    _skip(await _get_section(db, document, section_key))
    await db.commit()
    return await _current_state(db, document)


@router.post("/{document_id}/sections/{section_key}/restore", response_model=DocumentSectionsOut)
async def restore_section(
    document_id: UUID,
    section_key: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentSectionsOut:
    """Undo a skip."""
    document = await _get_editable(db, current_user, document_id)
    section = await _get_section(db, document, section_key)
    if section.status == SectionStatus.SKIPPED.value:
        if not section.content:
            section.status = SectionStatus.MISSING.value
        elif section.content_source == ContentSource.AI_EXTRACTED.value:
            section.status = SectionStatus.MAPPED.value
        else:
            section.status = SectionStatus.FILLED.value
        await db.commit()
    return await _current_state(db, document)


# --- generation -------------------------------------------------------------------

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_MEDIA_TYPE = "application/pdf"


def storage_path(relative: str) -> Path:
    """Resolve a stored relative path, refusing anything that escapes STORAGE_ROOT."""
    root = Path(settings.STORAGE_ROOT).resolve()
    path = (root / relative).resolve()
    if root not in path.parents:
        raise NotFoundException("File not found")
    return path


def _file_name(title: str, version_number: int) -> str:
    name = re.sub(r"[^\w\s.-]", " ", title).strip()
    name = re.sub(r"\s+", " ", name)[:80].strip(" .") or "document"
    return f"{name} v{version_number}.docx"


def _pdf_file_name(title: str, version_number: int) -> str:
    return _file_name(title, version_number).removesuffix(".docx") + ".pdf"


def _version_out(version: DocumentVersion) -> DocumentVersionOut:
    meta = json.loads(version.summary or "{}")
    return DocumentVersionOut(
        version_number=version.version_number,
        file_name=meta.get("file_name", f"document v{version.version_number}.docx"),
        pdf_file_name=meta.get("pdf_file_name"),
        size_bytes=meta.get("size_bytes", 0),
        section_count=meta.get("section_count", 0),
        created_at=version.created_at,
    )


def _review_out(review: ReviewRecord) -> ReviewRecordOut:
    return ReviewRecordOut(
        id=review.id,
        document_id=review.document_id,
        reviewer_id=review.reviewer_id,
        version_id=review.version_id,
        status=review.status,
        comment=review.comment,
        reviewed_at=review.reviewed_at,
        created_at=review.created_at,
    )


@router.post("/{document_id}/generate", response_model=DocumentVersionOut, status_code=status.HTTP_201_CREATED)
async def generate_document(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentVersionOut:
    """Build the standardised .docx from the completed sections and store it as a new version."""
    document = await _get_editable(db, current_user, document_id)
    state = await _current_state(db, document)
    if not state.sections:
        raise ValidationException("Map the document to its template first.")
    if not state.ready_for_generation:
        raise ConflictException(
            "Fill in or skip every section before generating.",
            details={"missing_required": state.missing_required, "missing_optional": state.missing_optional},
        )

    template = await db.get(DocumentTemplate, document.template_id)
    template_version = await db.get(TemplateVersion, document.template_version_id)
    author = await db.get(User, document.created_by_id)
    sections = [
        SectionContent(s.title, s.content or "")
        for s in await _document_sections(db, document.id)
        if s.status != SectionStatus.SKIPPED.value and (s.content or "").strip()
    ]

    base_path = None
    if template_version is not None and template_version.file_url:
        candidate = storage_path(template_version.file_url)
        if candidate.is_file():
            base_path = candidate
        else:
            logger.warning("Base document %s is missing; using the built-in default", candidate)

    now = datetime.now(timezone.utc)
    data = GenerationInput(
        title=document.title,
        template_name=template.name if template else "Document",
        template_version=template_version.version_number if template_version else "-",
        author=(author.full_name or author.email) if author else "Unknown",
        generated_at=now,
        source_label="Uploaded file" if document.source_type == SourceType.UPLOAD.value else "Pasted text",
        sections=sections,
    )
    content = await asyncio.to_thread(build_docx, data, base_path)
    pdf_content = await asyncio.to_thread(build_pdf, data)

    latest = await db.scalar(select(func.max(DocumentVersion.version_number)).where(DocumentVersion.document_id == document.id))
    version_number = (latest or 0) + 1
    relative_path = f"generated/{uuid4().hex}.docx"
    pdf_relative_path = f"generated/{uuid4().hex}.pdf"
    stored_file = storage_path(relative_path)
    pdf_stored_file = storage_path(pdf_relative_path)
    stored_file.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(stored_file.write_bytes, content)
    await asyncio.to_thread(pdf_stored_file.write_bytes, pdf_content)

    version = DocumentVersion(
        document_id=document.id,
        version_number=version_number,
        created_by_id=current_user.id,
        file_url=relative_path,
        summary=json.dumps(
            {
                "file_name": _file_name(document.title, version_number),
                "pdf_file_name": _pdf_file_name(document.title, version_number),
                "pdf_file_url": pdf_relative_path,
                "size_bytes": len(content),
                "section_count": len(sections),
            }
        ),
    )
    db.add(version)
    document.status = DocumentStatus.GENERATED.value
    try:
        await db.commit()
    except Exception:
        stored_file.unlink(missing_ok=True)
        pdf_stored_file.unlink(missing_ok=True)
        raise
    await db.refresh(version)
    return _version_out(version)


@router.get("/{document_id}/versions", response_model=list[DocumentVersionOut])
async def list_document_versions(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[DocumentVersionOut]:
    """Generated versions, newest first."""
    document = await _get_readable(db, current_user, document_id)
    result = await db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document.id)
        .order_by(DocumentVersion.version_number.desc())
    )
    return [_version_out(v) for v in result.scalars().all()]


@router.post("/{document_id}/submit-review", response_model=ReviewRecordOut, status_code=status.HTTP_201_CREATED)
async def submit_document_review(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewRecordOut:
    document = await _get_editable(db, current_user, document_id)
    state = await _current_state(db, document)
    if not state.ready_for_generation:
        raise ConflictException("Fill in or skip every section before submitting for review.")

    latest_version = await db.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document.id)
        .order_by(DocumentVersion.version_number.desc())
    )
    if latest_version is None:
        raise ConflictException("Generate the document before submitting it for review.")

    pending = await db.scalar(
        select(ReviewRecord).where(
            ReviewRecord.document_id == document.id,
            ReviewRecord.status == ReviewStatus.PENDING.value,
        )
    )
    if pending is not None:
        raise ConflictException("This document already has a pending review.")

    review = ReviewRecord(
        document_id=document.id,
        reviewer_id=current_user.id,
        version_id=latest_version.id,
        status=ReviewStatus.PENDING.value,
    )
    db.add(review)
    document.review_status = ReviewStatus.PENDING.value
    document.status = DocumentStatus.REVIEW_PENDING.value
    db.add(AuditLog(
        user_id=current_user.id,
        action="document.submitted_for_review",
        entity_type="document",
        entity_id=str(document.id),
        details=json.dumps({"version_id": str(latest_version.id), "version_number": latest_version.version_number}),
    ))
    await db.commit()
    await db.refresh(review)
    return _review_out(review)


@router.get("/{document_id}/reviews", response_model=list[ReviewRecordOut])
async def list_document_reviews(
    document_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ReviewRecordOut]:
    document = await _get_readable(db, current_user, document_id)
    result = await db.execute(
        select(ReviewRecord)
        .where(ReviewRecord.document_id == document.id)
        .order_by(ReviewRecord.created_at.desc())
    )
    return [_review_out(review) for review in result.scalars().all()]


@router.post("/{document_id}/reviews/{review_id}/resolve", response_model=ReviewRecordOut)
async def resolve_document_review(
    document_id: UUID,
    review_id: UUID,
    payload: ReviewDecision,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles("super_admin", "admin", "manager")),
) -> ReviewRecordOut:
    document = await db.get(Document, document_id)
    if document is None:
        raise NotFoundException("Document not found")
    if not (
        _permissions(current_user) & {"*", "documents:read_all"}
        or (
            "documents:read_department" in _permissions(current_user)
            and current_user.department_id is not None
            and document.department_id == current_user.department_id
        )
    ):
        raise NotFoundException("Document not found")

    review = await db.scalar(
        select(ReviewRecord).where(
            ReviewRecord.id == review_id,
            ReviewRecord.document_id == document.id,
        )
    )
    if review is None:
        raise NotFoundException("Review not found")
    if review.status != ReviewStatus.PENDING.value:
        raise ConflictException("This review has already been resolved.")

    review.status = payload.status
    review.reviewer_id = current_user.id
    review.comment = payload.comment
    review.reviewed_at = datetime.now(timezone.utc)
    document.review_status = payload.status
    document.status = (
        DocumentStatus.APPROVED.value
        if payload.status == ReviewStatus.APPROVED.value
        else DocumentStatus.REJECTED.value
        if payload.status == ReviewStatus.REJECTED.value
        else DocumentStatus.DRAFT.value
    )
    db.add(AuditLog(
        user_id=current_user.id,
        action=f"document.review.{payload.status}",
        entity_type="document",
        entity_id=str(document.id),
        details=json.dumps({"review_id": str(review.id), "comment": payload.comment}),
    ))
    await db.commit()
    await db.refresh(review)
    return _review_out(review)


@router.get("/{document_id}/versions/{version_number}/download")
async def download_document_version(
    document_id: UUID,
    version_number: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    document = await _get_readable(db, current_user, document_id)
    version = await db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == document.id, DocumentVersion.version_number == version_number
        )
    )
    if version is None or not version.file_url:
        raise NotFoundException("Version not found")
    path = storage_path(version.file_url)
    if not path.is_file():
        raise NotFoundException("The generated file is no longer available. Generate the document again.")
    return FileResponse(path, media_type=DOCX_MEDIA_TYPE, filename=_version_out(version).file_name)


@router.get("/{document_id}/versions/{version_number}/pdf")
async def download_document_version_pdf(
    document_id: UUID,
    version_number: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    document = await _get_readable(db, current_user, document_id)
    version = await db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == document.id, DocumentVersion.version_number == version_number
        )
    )
    if version is None:
        raise NotFoundException("Version not found")
    meta = json.loads(version.summary or "{}")
    pdf_relative = meta.get("pdf_file_url")
    if not pdf_relative:
        raise NotFoundException("A PDF is not available for this version. Generate the document again.")
    path = storage_path(pdf_relative)
    if not path.is_file():
        raise NotFoundException("The generated PDF is no longer available. Generate the document again.")
    return FileResponse(
        path,
        media_type=PDF_MEDIA_TYPE,
        filename=meta.get("pdf_file_name", _pdf_file_name(document.title, version_number)),
    )
