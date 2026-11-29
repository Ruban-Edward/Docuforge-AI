# DocuForge AI – Development Progress

## Overview

This document tracks the completion status of planning and implementation work for DocuForge AI. It serves as the single source of truth for what has been designed, what has been built, and what remains to be done. Update this file at the start and completion of each phase and significant milestone.

---

## Planning Phase Status

| Item | Status | Completed At | Notes |
|------|--------|--------------|-------|
| Repository Inspection | ✅ Complete | 2026-11-08 | Fresh repository with only README.md and LICENSE. No prior implementation found. |
| Architecture Planning | ✅ Complete | 2026-11-08 | Full architecture designed and documented in ARCHITECTURE.md |
| Database Design | ✅ Complete | 2026-11-08 | Full schema documented in DATABASE_SCHEMA.md |
| API Specification | ✅ Complete | 2026-11-08 | Full API documented in API_SPECIFICATION.md |
| Requirements Documentation | ✅ Complete | 2026-11-08 | Documented in REQUIREMENTS.md |
| Technical Decisions | ✅ Complete | 2026-11-08 | Documented in TECHNICAL_DECISIONS.md |
| Development Plan | ✅ Complete | 2026-11-08 | Documented in DEVELOPMENT_PLAN.md |

---

## Implementation Phase Status

| Phase | Description | Status | Started | Completed |
|-------|-------------|--------|---------|-----------|
| Phase 1 | Project foundation, backend setup, database, auth, template management | 🟡 In Progress | 2026-11-08 | — |
| Phase 2 | Document upload, content extraction, AI integration | 🟡 In Progress (extraction + AI mapping done; async jobs deferred per TD-020) | 2026-11-15 | — |
| Phase 3 | Heading mapping, missing-section detection, interactive validation | 🟡 In Progress (mapping, fill/skip API and review UI done) | 2026-11-15 | — |
| Phase 4 | DOCX generation, PDF export, document preview and editing | ✅ Complete | 2026-11-29 | 2026-11-29 |
| Phase 5 | Document history, versioning, administration, review workflows | ✅ Complete | 2026-11-29 | 2026-11-29 |
| Phase 6 | Testing, security verification, Docker, deployment | ✅ Complete | 2026-11-29 | 2026-11-29 |

---

## Repository Inspection Findings

- Repository contains only `.git/`, `README.md`, and `LICENSE`.
- MIT License, copyright 2026 Ruban Edward.
- Single initial commit.
- No existing frontend, backend, database, or Docker configuration found.
- No package dependencies detected.
- No prior implementation to preserve.
- Entire codebase will be built from scratch following the architecture plan.

---

## Change Log

| Date | Action | Description |
|------|--------|-------------|
| 2026-11-08 | Planning | Complete repository inspection and architecture planning phase |
| 2026-11-08 | Phase 1 Start | Commenced Phase 1: Foundation, backend setup, database models, auth, and template management |
| 2026-11-15 | Fixes | Section reorder route was shadowed by `/sections/{section_id}` (always 422) — moved above it. Migration `20261115000000` adds 5 `template_sections` columns the model used but the initial migration never created. Removed import-time DB init and the SQLite fallback that silently ignored failed migrations. Tests now use an isolated temp DB per run. |
| 2026-11-15 | Direction | Switched to a thin vertical slice (seed template → extraction → Gemini mapping → fill/skip → DOCX) before further admin features. LLM provider: Google Gemini. |
| 2026-11-15 | Slice step 1 | Seeded default "Developer Task Document" template (`DEV-TASK-DOC`, v1.0 published, 11 sections, 5 mandatory). Added `description` to template sections as AI + user guidance. Organisation-neutral by design; the real org template stays private. |
| 2026-11-15 | Slice step 2 | Text extraction: `POST /documents/paste`, `POST /documents/upload` (DOCX, PDF, MD, TXT), `GET /documents`, `GET /documents/{id}`. Everything normalised to Markdown with headings/lists/tables preserved; file signatures checked (not just extensions); zip-bomb, size, page and character limits; documents private to their author. PDF library changed PyMuPDF → pdfplumber for licensing (TD-013a). |
| 2026-11-15 | Slice step 3 | AI mapping with Google Gemini: `POST /documents/{id}/map`, `GET /documents/{id}/sections`. Provider layer (`app/services/ai/`) with retries and model fallback; structured JSON output validated with Pydantic; evidence quotes verified against the source (TD-008a); unmapped content surfaced; jobs and token usage recorded. Migration `20261115010000` adds status/confidence/evidence to `document_sections`. Default model `gemini-3.5-flash-lite` (TD-006a). Opt-in live test: `RUN_LIVE_AI=1 pytest tests/test_live_ai.py`. |
| 2026-11-15 | Slice step 4 | Fill/skip: `PUT /documents/{id}/sections/{key}`, `POST .../{key}/skip`, `POST .../{key}/restore`, `POST .../sections/skip-optional`; mandatory sections cannot be skipped; `ready_for_generation` when no section is missing. Frontend: New document page (paste/upload + template), review page (section cards with status, evidence quotes, inline edit/fill/skip, progress panel, unplaced content), My documents list. Frontend auth fixed: real `/auth/me` user instead of a hardcoded admin, no prefilled credentials, silent token refresh, admin pages only for admin roles. |
| 2026-11-15 | Slice step 5 | DOCX generation: `POST /documents/{id}/generate` (requires every section mapped/filled/skipped), `GET /documents/{id}/versions`, `GET .../versions/{n}/download`. Base-document styling per template version with admin upload/remove (TD-012a); built-in default style. Frontend Generate button, auto-download, version history. Fixes: `require_roles`/`require_permissions` returned 500 instead of 403 (bad `ForbiddenException` kwarg); API timestamps now carry UTC offset (SQLite drops it). **The vertical slice is complete end to end.** |
| 2026-11-29 | Phase 4 | Added PDF output for every generated version, a protected PDF download route, an in-app final-document preview, and PDF/DOCX download controls in the version history. |
| 2026-11-29 | Phase 5 | Added review submission and resolution APIs, audit logging, review history, document/review status updates, and frontend review controls for owners and approvers. |
| 2026-11-29 | Phase 6 | Established full backend verification (97 passing tests), frontend and Docker image builds, production-secret validation, security response headers, database-backed readiness checks, non-root containers, and migration startup failure handling. |
| 2026-11-29 | Runtime fix | Removed host source bind mounts that blocked non-root containers, corrected frontend image ownership, loaded ignored local environment files through Compose, and verified the full stack, readiness, frontend response, configured admin login, and AI key presence. |

---

## Notes

- All planning documents (`REQUIREMENTS.md`, `ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `API_SPECIFICATION.md`, `DEVELOPMENT_PLAN.md`, `TECHNICAL_DECISIONS.md`) created on 2026-11-08.
- Phase 1 implementation should not begin until this document is reviewed and planning is confirmed complete.
- Update this file at the start and completion of each phase and significant milestone.
