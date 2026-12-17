"""Knowledge bases: CRUD, documents, reindex, search and test query (package 04a).

Search and test query are POST because the query travels in the body, but they read only:
they stay open in read-only access mode (write-flag scan exemption, like login).
ACL is applied in the query for the caller, or through X-On-Behalf-Of for the end user: the
caller's role and every role below it, plus the caller's own id; a document with no ACL is open
to the project's members (C15).
"""

import asyncio
import re
import uuid
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile, status
from sqlalchemy import and_, func, or_, select, tuple_

from ffcore.api.common import (
    ERROR_RESPONSES,
    SessionDep,
    conflict,
    invalid,
    not_found,
    path_resource,
)
from ffcore.api.knowledge_schemas import (
    DocumentAttachmentOut,
    DocumentList,
    DocumentOut,
    DocumentUpdate,
    GateDecision,
    IngestGateReport,
    KnowledgeBaseCreate,
    KnowledgeBaseList,
    KnowledgeBaseOut,
    KnowledgeBaseUpdate,
    QueryStats,
    ReindexAccepted,
    ReindexLayer,
    ReindexRequest,
    ReindexStatus,
    ScoreStats,
    SearchRequest,
    SearchResponse,
    ThresholdTableRow,
    UploadedDocument,
    UploadResult,
)
from ffcore.api.schemas import Role
from ffcore.core.audit import audited
from ffcore.core.auth import ROLE_ORDER, Actor, authorize, require_role
from ffcore.core.config import Settings, get_settings
from ffcore.core.errors import ApiError
from ffcore.knowledge import (
    ingest,
    jobs,
    raw_staging,
    reindex_status,
    removal,
    report,
    search,
    thresholds,
)
from ffcore.knowledge.chunking import ChunkSettings
from ffcore.knowledge.normalize import normalizer_config_id
from ffcore.knowledge.store import PgKnowledgeStore
from ffcore.knowledge.vectorstore.base import VectorFilters, VectorStoreError, metadata_items
from ffcore.models.knowledge import Attachment, Chunk, Document, KnowledgeBase
from ffcore.models.sources import DataSource
from ffcore.runtime import checkpoints
from ffcore.services import retention

router = APIRouter(
    prefix="/projects/{project_id}/knowledge-bases",
    tags=["knowledge-bases"],
    responses=ERROR_RESPONSES,
)

Reader = Annotated[Actor, Depends(require_role("analyst"))]
Editor = Annotated[Actor, Depends(require_role("analyst", write=True))]
KbAdmin = Annotated[Actor, Depends(require_role("admin", write=True))]
# 04b-1 r2 (MINOR-2 A): a document's ACL is changed by a project admin only; the check
# depends on the body, so it runs inside the route through the same authorize().
ACL_CHANGE = require_role("admin", write=True)
SettingsDep = Annotated[Settings, Depends(get_settings)]
KbIdDep = Annotated[str, Depends(path_resource("kb_id"))]
DocumentIdDep = Annotated[str, Depends(path_resource("document_id"))]
RunIdHeader = Annotated[
    UUID | None,
    Header(alias="X-Run-Id", description="Run this search belongs to; stored in kb_queries (C12)."),
]
# A manual upload without an ACL gets this, shown in the response (brief 04, C15).
DEFAULT_UPLOAD_ROLES = ["analyst"]
# Audit payloads of document mutations keep only safe fields (K-04a-0017): ids, version,
# status, counts, hashes, gate decisions. These are masked: file names and free text may carry
# personal data. test_04a_r1_7_document_fields_are_classified keeps the split complete.
DOCUMENT_AUDIT_MASKED = (
    "filename",
    "metadata",
    "breadcrumb",
    "error",
    "mime_sniffed",
    "source",  # 16-3: library or space name, as the breadcrumb
    "source_url",  # 16-3: the file path and name at the source
    "attachments",  # 04-6: attachment names are file names
)


def queue_dependency(settings: Annotated[Settings, Depends(get_settings)]) -> jobs.JobQueue:
    return jobs.get_queue(settings)


QueueDep = Annotated[jobs.JobQueue, Depends(queue_dependency)]


async def _kb(session, project_id: UUID, kb_id: UUID) -> KnowledgeBase:
    kb = await session.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id,
            KnowledgeBase.project_id == project_id,
            KnowledgeBase.deleted_at.is_(None),
        )
    )
    if kb is None:
        raise not_found("knowledge_base")
    return kb


def visible(filters: VectorFilters):
    """The document ACL as a SQL condition (C15): no ACL at all, a listed role or the caller.
    Applied to search and to every metadata surface: get, list and counts (K-04a-0017)."""
    conditions = [
        and_(func.cardinality(Document.acl_roles) == 0, func.cardinality(Document.acl_users) == 0)
    ]
    if filters.acl_roles:
        conditions.append(Document.acl_roles.overlap(list(filters.acl_roles)))
    if filters.acl_users:
        conditions.append(Document.acl_users.overlap([uuid.UUID(u) for u in filters.acl_users]))
    return or_(*conditions)


async def _kb_out(
    session, kb: KnowledgeBase, request: Request, filters: VectorFilters
) -> KnowledgeBaseOut:
    documents = await session.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.kb_id == kb.id, Document.deleted_at.is_(None), visible(filters))
    )
    chunks = await session.scalar(
        select(func.count())
        .select_from(Chunk)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.kb_id == kb.id, Document.deleted_at.is_(None), visible(filters))
    )
    data = {c.key: getattr(kb, c.key) for c in KnowledgeBase.__table__.columns}
    if kb.last_reindex and not _manages_acl(request):
        # 10-5 r1: they count documents the caller may not read (K-04a-0017).
        hidden = dict.fromkeys(("documents", "done", "failed"))
        data["last_reindex"] = {**kb.last_reindex, **hidden}
    return KnowledgeBaseOut(
        **data,
        chunk_max_tokens=ChunkSettings.from_kb(kb.chunk_size, kb.chunk_overlap).max_tokens,
        document_count=documents,
        chunk_count=chunks,
    )


async def _kb_before(
    session, project_id: UUID, kb_id: UUID, request: Request, actor: Actor, **_
) -> KnowledgeBaseOut:
    kb = await _kb(session, project_id, kb_id)
    return await _kb_out(session, kb, request, acl_for(request, actor))


EK_N = re.compile(r"Ek [0-9]+")


def _attachments_out(document: Document, rows: list[Attachment]) -> list[DocumentAttachmentOut]:
    """`rows` as `PgKnowledgeStore.attachments` orders them. The stored name is the shown one
    (`Ek <n>` for personnel data, else through the text filter); a personnel-data row from before
    that rule holds the real name and is numbered here, so the name never leaves."""
    source = str((document.meta or {}).get("source") or "")
    numbered = raw_staging.personnel_data(source, document.filename) and not all(
        EK_N.fullmatch(row.filename) for row in rows
    )
    return [
        DocumentAttachmentOut(
            name=f"Ek {n}" if numbered else row.filename,
            size=row.size,
            convert_engine=row.convert_engine,
            gate0=GateDecision(status=row.gate0_status, reason=row.gate0_reason),
            gate2=GateDecision(status=row.gate2_status, reason=row.gate2_reason),
        )
        for n, row in enumerate(rows, 1)
    ]


async def _documents_out(session, documents: list[Document]) -> list[DocumentOut]:
    ids = [d.id for d in documents]
    counts = await _chunk_counts(session, ids)
    attachments = await PgKnowledgeStore(session).attachments(ids) if ids else {}
    return [_document_out(d, counts.get(d.id, 0), attachments.get(d.id, [])) for d in documents]


def _document_out(
    document: Document, chunk_count: int, attachments: list[Attachment]
) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        kb_id=document.kb_id,
        filename=document.filename,
        mime_sniffed=document.mime_sniffed,
        size=document.size,
        sha256=document.sha256,
        status=document.status,
        error=document.error,
        page_count=document.page_count,
        acl_roles=document.acl_roles,
        acl_users=document.acl_users,
        metadata=document.meta,
        version=document.version,
        breadcrumb=document.breadcrumb,
        updated_at_source=document.updated_at_source,
        language=document.language,
        duplicate_of=document.duplicate_of,
        gate0=GateDecision(status=document.gate0_status, reason=document.gate0_reason),
        gate1=GateDecision(status=document.gate1_status, reason=document.gate1_reason),
        gate2=GateDecision(status=document.gate2_status, reason=document.gate2_reason),
        convert_engine=document.convert_engine,
        convert_seconds=document.convert_seconds,
        chunk_count=chunk_count,
        source=document.meta.get("source") if document.source_item_id else None,
        source_url=document.meta.get("source_url") if document.source_item_id else None,
        data_source_id=document.meta.get("data_source_id") if document.source_item_id else None,
        attachments=_attachments_out(document, attachments),
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


async def _chunk_counts(session, document_ids: list[UUID]) -> dict[UUID, int]:
    if not document_ids:
        return {}
    rows = await session.execute(
        select(Chunk.document_id, func.count())
        .where(Chunk.document_id.in_(document_ids))
        .group_by(Chunk.document_id)
    )
    return dict(rows.all())


def _check_installation_model(body: KnowledgeBaseCreate, settings: Settings) -> None:
    """One embedding model per installation (P5): a different choice is refused, not ignored."""
    if body.embed_dim is not None and body.embed_dim != settings.embed_dim:
        raise ApiError(
            400,
            "invalid_request_error",
            "embed_dim_mismatch",
            f"embed_dim {body.embed_dim} differs from EMBED_DIM {settings.embed_dim}.",
        )
    if body.embed_model is not None and body.embed_model != settings.embed_model:
        raise ApiError(
            400,
            "invalid_request_error",
            "embed_model_mismatch",
            f"This installation embeds with {settings.embed_model} only.",
        )


def _check_chunking(chunk_size: int, chunk_overlap: int) -> None:
    try:
        ChunkSettings.from_kb(chunk_size, chunk_overlap)
    except ValueError:
        raise invalid(
            "chunk_overlap_unsupported", "Chunk overlap is not supported; it must be 0."
        ) from None


def _vector_error(exc: VectorStoreError) -> ApiError:
    return ApiError(503, "api_error", exc.code, str(exc))


@router.get("", response_model=KnowledgeBaseList)
async def list_knowledge_bases(
    project_id: UUID, request: Request, actor: Reader, session: SessionDep
):
    kbs = (
        await session.scalars(
            select(KnowledgeBase)
            .where(KnowledgeBase.project_id == project_id, KnowledgeBase.deleted_at.is_(None))
            .order_by(KnowledgeBase.key)
        )
    ).all()
    acl = acl_for(request, actor)
    return KnowledgeBaseList(data=[await _kb_out(session, kb, request, acl) for kb in kbs])


@router.post("", response_model=KnowledgeBaseOut, status_code=status.HTTP_201_CREATED)
@audited("create_knowledge_base", "knowledge_base")
async def create_knowledge_base(
    project_id: UUID,
    body: KnowledgeBaseCreate,
    request: Request,
    actor: KbAdmin,
    session: SessionDep,
    settings: SettingsDep,
):
    _check_installation_model(body, settings)
    _check_chunking(body.chunk_size, body.chunk_overlap)
    taken = await session.scalar(
        select(KnowledgeBase.id).where(
            KnowledgeBase.project_id == project_id,
            KnowledgeBase.key == body.key,
            KnowledgeBase.deleted_at.is_(None),
        )
    )
    if taken is not None:
        raise conflict("knowledge_base_key_taken", "This knowledge base key is already used.")
    kb = KnowledgeBase(
        project_id=project_id,
        key=body.key,
        name=body.name,
        description=body.description,
        embed_model=settings.embed_model,
        embed_dim=settings.embed_dim,
        chunk_size=body.chunk_size,
        chunk_overlap=body.chunk_overlap,
        hybrid=body.hybrid,
        rerank=body.rerank,
        rerank_model=settings.rerank_model,
        default_top_k=body.default_top_k,
        default_min_score=body.default_min_score,
        default_filter=body.default_filter,
        normalizer_config_id=normalizer_config_id(settings),
        created_by=actor.actor_id,
    )
    session.add(kb)
    await session.flush()
    await session.refresh(kb)
    return await _kb_out(session, kb, request, acl_for(request, actor))


@router.get("/{kb_id}", response_model=KnowledgeBaseOut)
async def get_knowledge_base(
    project_id: UUID, kb_id: UUID, request: Request, actor: Reader, session: SessionDep
):
    kb = await _kb(session, project_id, kb_id)
    return await _kb_out(session, kb, request, acl_for(request, actor))


@router.patch("/{kb_id}", response_model=KnowledgeBaseOut)
@audited("update_knowledge_base", "knowledge_base", load_before=_kb_before)
async def update_knowledge_base(
    project_id: UUID,
    kb_id: UUID,
    body: KnowledgeBaseUpdate,
    request: Request,
    actor: KbAdmin,
    session: SessionDep,
):
    kb = await _kb(session, project_id, kb_id)
    changes = body.model_dump(exclude_unset=True)
    _check_chunking(changes.get("chunk_size", kb.chunk_size), changes.get("chunk_overlap", 0))
    for field, value in changes.items():
        setattr(kb, field, value)
    await session.flush()
    await session.refresh(kb)
    return await _kb_out(session, kb, request, acl_for(request, actor))


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
@audited("delete_knowledge_base", "knowledge_base", load_before=_kb_before)
async def delete_knowledge_base(
    project_id: UUID,
    kb_id: UUID,
    request: Request,
    actor: KbAdmin,
    session: SessionDep,
    settings: SettingsDep,
    resource_id: KbIdDep,
) -> None:
    kb = await _kb(session, project_id, kb_id)
    # 16-1 r1 MINOR-1: a live data source would go on feeding a deleted knowledge base.
    feeding = await session.scalar(
        select(func.count())
        .select_from(DataSource)
        .where(
            DataSource.kb_id == kb.id,
            DataSource.deleted_at.is_(None),
            DataSource.status == "active",
        )
    )
    if feeding:
        raise conflict(
            "knowledge_base_has_sources",
            f"{feeding} active data sources feed this knowledge base; pause or delete them first.",
        )
    # Vector store first, for the same reason as delete_document.
    try:
        await jobs.get_vector_store(settings).drop_collection(kb.id)
    except VectorStoreError as exc:
        raise _vector_error(exc) from None
    kb.deleted_at = func.now()
    deleted = await session.scalars(
        Document.__table__.update()
        .where(Document.kb_id == kb.id, Document.deleted_at.is_(None))
        .values(deleted_at=func.now())
        .returning(Document.id)
    )
    # Live runs that showed these documents end source_deleted (FOLLOWUP-116); finished ones
    # lose the text they kept, in the same transaction (03c, FOLLOWUP-119).
    document_ids = deleted.all()
    await checkpoints.mark_document_runs(session, document_ids)
    await retention.clear_document_content(session, document_ids)
    await removal.remove_silver(session, document_ids)


@router.get("/{kb_id}/documents", response_model=DocumentList)
async def list_documents(
    project_id: UUID,
    kb_id: UUID,
    request: Request,
    actor: Reader,
    session: SessionDep,
    limit: Annotated[
        int | None,
        Query(ge=1, le=200, description="Documents per page. Omitted: every document."),
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    document_id: Annotated[
        UUID | None,
        Query(
            description="With `limit`: the page that holds this document, whatever `offset` says. "
            "A document that the caller cannot read or that does not exist changes nothing."
        ),
    ] = None,
):
    kb = await _kb(session, project_id, kb_id)
    readable = (
        Document.kb_id == kb.id,
        Document.deleted_at.is_(None),
        visible(acl_for(request, actor)),
    )
    count = select(func.count()).select_from(Document).where(*readable)
    if limit is not None and document_id is not None:
        place = tuple_(Document.filename, Document.id)
        wanted = select(Document.filename, Document.id).where(Document.id == document_id, *readable)
        if (found := (await session.execute(wanted)).one_or_none()) is not None:
            before = await session.scalar(count.where(place < tuple_(*found)))
            offset = before // limit * limit
    documents = (
        await session.scalars(
            select(Document)
            .where(*readable)
            .order_by(Document.filename, Document.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return DocumentList(
        data=await _documents_out(session, list(documents)),
        total=await session.scalar(count),
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{kb_id}/documents", response_model=UploadResult, status_code=status.HTTP_202_ACCEPTED
)
@audited("upload_documents", "document", redact_fields=DOCUMENT_AUDIT_MASKED)
async def upload_documents(
    project_id: UUID,
    kb_id: UUID,
    request: Request,
    actor: Editor,
    session: SessionDep,
    settings: SettingsDep,
    queue: QueueDep,
    resource_id: KbIdDep,
    files: Annotated[list[UploadFile], File(description="One or more files.")],
    acl_roles: Annotated[
        list[Role] | None,
        Form(
            description="Roles that may read the files. Omitted: analyst (shown in the "
            "response). An empty ACL is only set with acl_open=true (C15)."
        ),
    ] = None,
    acl_users: Annotated[list[UUID] | None, Form(description="Users that may read.")] = None,
    acl_open: Annotated[
        bool,
        Form(description="Open the files to every project member (empty ACL), on purpose."),
    ] = False,
    updated_at_source: Annotated[
        datetime | None,
        Form(
            description="When the source last changed (ISO 8601), for every file of the request. "
            "Omitted: unknown (null), listed after dated sources; set later with PATCH."
        ),
    ] = None,
):
    kb = await _kb(session, project_id, kb_id)
    roles = [r.value for r in acl_roles or []]
    users = list(acl_users or [])
    if acl_open and (roles or users):
        raise invalid("acl_conflict", "acl_open cannot be combined with acl_roles or acl_users.")
    explicit_acl = acl_open or bool(roles) or bool(users)
    if not explicit_acl:
        roles = list(DEFAULT_UPLOAD_ROLES)
    names = [upload.filename or "upload" for upload in files]
    # Every check before any file is staged or written (04b-1 r3): a refusal changes nothing.
    existing = await _same_name_documents(session, kb.id, names, acl_for(request, actor))
    await _check_reupload(request, actor, project_id, existing, explicit_acl, roles, users)
    uploaded = []
    for upload, name in zip(files, names, strict=True):
        current = existing.get(name)
        # Without ACL fields a re-upload keeps the document's ACL; the default is for new ones.
        keep = current is not None and not explicit_acl
        document, outcome = await ingest.register_upload(
            session,
            kb.id,
            filename=name,
            staged=await asyncio.to_thread(ingest.stage_upload, upload.file, name, settings),
            acl_roles=list(current.acl_roles) if keep else roles,
            acl_users=list(current.acl_users) if keep else users,
            created_by=actor.actor_id,
            settings=settings,
            vector_store=jobs.get_vector_store(settings),
        )
        if updated_at_source is not None:
            document.updated_at_source = updated_at_source
        uploaded.append((document, outcome))
    out = []
    attachments = await PgKnowledgeStore(session).attachments([d.id for d, _ in uploaded])
    for document, outcome in uploaded:
        # The worker re-reads the row; a job for a row not committed yet retries (worker.py).
        if outcome != "unchanged" and document.status == "pending":
            await queue.enqueue("ingest_document_job", str(document.id))
        # The query above wrote the source date; the database then sets `updated_at` (BUG-304).
        await session.refresh(document, ["updated_at"])
        shown = _document_out(document, 0, attachments.get(document.id, []))
        out.append(UploadedDocument(outcome=outcome, document=shown))
    return UploadResult(data=out)


async def _same_name_documents(session, kb_id: UUID, names: list[str], filters: VectorFilters):
    """The live documents of the KB under these names, with whether the caller may read them."""
    rows = await session.execute(
        select(
            Document.filename,
            Document.acl_roles,
            Document.acl_users,
            visible(filters).label("readable"),
        ).where(
            Document.kb_id == kb_id,
            Document.filename.in_(names),
            Document.deleted_at.is_(None),
        )
    )
    return {row.filename: row for row in rows}


async def _check_reupload(request, actor, project_id, existing, explicit_acl, roles, users):
    """04b-1 r3. A same-name document a non-admin cannot read is never overwritten (MAJOR-2:
    409 document_name_taken; the name's existence shows, its content and ACL do not). Its ACL
    is changed by a project admin only (MAJOR-1): the same authorize() as PATCH, 403
    insufficient_role with its audit row. Invariant: a document's ACL changes only through
    PATCH and upload, and both pass ACL_CHANGE."""
    wanted = (sorted(roles), sorted(map(str, users)))
    admin = _manages_acl(request)
    changes_acl = False
    for row in existing.values():
        if not row.readable and not admin:
            raise conflict(
                "document_name_taken",
                "A document with this name already exists in this knowledge base.",
            )
        if explicit_acl and wanted != (sorted(row.acl_roles), sorted(map(str, row.acl_users))):
            changes_acl = True
    if changes_acl:
        await authorize(request, actor, str(project_id), ACL_CHANGE)


def _manages_acl(request: Request) -> bool:
    """The project admin (a superadmin's grant is admin too): the one who sets a document's ACL,
    so it manages a user-only document it cannot read (C15). The single rule for the same-name
    upload (K-04B-0013 A) and the single document GET/PATCH/DELETE (FOLLOWUP-202); the list,
    search and ingest report keep the read filter for everyone (S-1)."""
    return request.state.grant.role == "admin"


async def _managed_document(
    request: Request, actor: Actor, session, project_id: UUID, kb_id: UUID, document_id: UUID
) -> Document:
    """The single document routes: the admin sees every document, others only what they read."""
    filters = None if _manages_acl(request) else acl_for(request, actor)
    return await _document(session, project_id, kb_id, document_id, filters)


async def _document(
    session, project_id: UUID, kb_id: UUID, document_id: UUID, filters: VectorFilters | None
) -> Document:
    """A document the caller may read (`filters`; None: no read filter, _manages_acl only);
    otherwise 404, the same as a missing one (K-04a-0017)."""
    kb = await _kb(session, project_id, kb_id)
    query = select(Document).where(
        Document.id == document_id, Document.kb_id == kb.id, Document.deleted_at.is_(None)
    )
    if filters is not None:
        query = query.where(visible(filters))
    document = await session.scalar(query)
    if document is None:
        raise not_found("document")
    return document


@router.get("/{kb_id}/documents/{document_id}", response_model=DocumentOut)
async def get_document(
    project_id: UUID,
    kb_id: UUID,
    document_id: UUID,
    request: Request,
    actor: Reader,
    session: SessionDep,
):
    document = await _managed_document(request, actor, session, project_id, kb_id, document_id)
    return (await _documents_out(session, [document]))[0]


@router.patch("/{kb_id}/documents/{document_id}", response_model=DocumentOut)
@audited("update_document", "document", redact_fields=DOCUMENT_AUDIT_MASKED)
async def update_document(
    project_id: UUID,
    kb_id: UUID,
    document_id: UUID,
    body: DocumentUpdate,
    request: Request,
    actor: Editor,
    session: SessionDep,
    settings: SettingsDep,
    resource_id: DocumentIdDep,
):
    """Document metadata the uploader may correct; the source date orders search results at
    once (it is read from the document, no reindex). An ACL change (FOLLOWUP-86) reaches the
    vector store before the answer; a store failure leaves the document as it was (503).
    Only a project admin changes the ACL (04b-1 r2); the other fields stay the uploader's."""
    document = await _managed_document(request, actor, session, project_id, kb_id, document_id)
    changes = body.model_dump(exclude_unset=True)
    acl = {
        key: changes.pop(key) for key in ("acl_roles", "acl_users", "acl_open") if key in changes
    }
    if acl:
        # 403 insufficient_role with its audit row, like every role check (core/auth.py).
        await authorize(request, actor, str(project_id), ACL_CHANGE)
    for field, value in changes.items():
        setattr(document, field, value)
    if acl:
        roles, users = _acl_update(document, acl)
        try:
            store = jobs.get_vector_store(settings)
            await store.update_acl(document.kb_id, document.id, roles, users)
        except VectorStoreError as exc:
            raise _vector_error(exc) from None
        document.acl_roles, document.acl_users = roles, users
    await session.flush()
    await session.refresh(document)
    return (await _documents_out(session, [document]))[0]


def _acl_update(document: Document, acl: dict) -> tuple[list[str], list[UUID]]:
    """The upload rules (C15): an empty ACL only with acl_open=true, never with a list."""
    roles = acl.get("acl_roles")
    users = acl.get("acl_users")
    if acl.get("acl_open"):
        if roles or users:
            raise invalid(
                "acl_conflict", "acl_open cannot be combined with acl_roles or acl_users."
            )
        return [], []
    roles = [r.value for r in roles] if roles is not None else list(document.acl_roles)
    users = list(users) if users is not None else list(document.acl_users)
    if not roles and not users:
        raise invalid(
            "acl_empty", "An empty ACL opens the document to every member; set acl_open=true."
        )
    return roles, users


@router.get("/{kb_id}/ingest-report", response_model=IngestGateReport)
async def ingest_report(
    project_id: UUID,
    kb_id: UUID,
    request: Request,
    actor: Reader,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=1000, description="Listed rows per list.")] = 100,
):
    """Source x gate x reason counts and the rejected documents and chunks with their reasons
    (brief 04 "Rapor"); per gate the counts add up to `documents`."""
    kb = await _kb(session, project_id, kb_id)
    result = await report.gate_report(session, kb.id, visible(acl_for(request, actor)), limit=limit)
    return IngestGateReport(**result.__dict__)


@router.get("/{kb_id}/query-stats", response_model=QueryStats)
async def query_stats(
    project_id: UUID,
    kb_id: UUID,
    actor: Reader,
    session: SessionDep,
    settings: SettingsDep,
    days: Annotated[int, Query(ge=1, le=365, description="Look-back window in days.")] = 30,
):
    """Score distribution of the KB's queries against the thresholds in force and the
    threshold table row of its embedding model (04b-2 D5). Information only."""
    kb = await _kb(session, project_id, kb_id)
    stats = await thresholds.query_stats(
        session,
        kb.id,
        days=days,
        rerank_threshold=settings.rerank_min_score,
        embed_threshold=kb.default_min_score,
    )
    row = thresholds.row(kb.embed_model)
    return QueryStats(
        **{k: v for k, v in stats.__dict__.items() if k not in {"rerank", "embed"}},
        rerank=ScoreStats(**stats.rerank.__dict__),
        embed=ScoreStats(**stats.embed.__dict__),
        table=ThresholdTableRow(**row.__dict__) if row else None,
    )


@router.delete("/{kb_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
@audited("delete_document", "document")
async def delete_document(
    project_id: UUID,
    kb_id: UUID,
    document_id: UUID,
    request: Request,
    actor: Editor,
    session: SessionDep,
    settings: SettingsDep,
    resource_id: DocumentIdDep,
) -> None:
    """Soft delete: the document leaves search at once (chunks removed); raw stays (D3)."""
    document = await _managed_document(request, actor, session, project_id, kb_id, document_id)
    await _refuse_source_document(session, document)
    # One removal order for every caller (knowledge/removal.py): the vector store first, a
    # store failure leaves the document as it was (503); then rows, runs, retention, silver.
    try:
        await removal.remove_vectors(jobs.get_vector_store(settings), [document.id])
    except VectorStoreError as exc:
        raise _vector_error(exc) from None
    await removal.remove_rows(session, [document.id])


async def _refuse_source_document(session, document: Document) -> None:
    """16-3 (S4 A): a document a live data source brought back would return with its next run;
    it leaves through the source (delete it there, or narrow the source's filter)."""
    source_id = document.meta.get("data_source_id") if document.source_item_id else None
    if source_id is None:
        return
    live = await session.scalar(
        select(DataSource.id).where(
            DataSource.id == uuid.UUID(source_id), DataSource.deleted_at.is_(None)
        )
    )
    if live is not None:
        raise conflict(
            "document_from_source",
            "This document comes from a data source; delete it at the source or narrow the"
            " source's filter, and the next run removes it.",
        )


@router.post(
    "/{kb_id}/reindex", response_model=ReindexAccepted, status_code=status.HTTP_202_ACCEPTED
)
@audited("reindex_knowledge_base", "knowledge_base")
async def reindex_knowledge_base(
    project_id: UUID,
    kb_id: UUID,
    body: ReindexRequest,
    request: Request,
    actor: Editor,
    session: SessionDep,
    queue: QueueDep,
    resource_id: KbIdDep,
):
    """One rebuild at a time per knowledge base (FOLLOWUP-323): while one is queued or running
    and shows a sign of life, 409 `reindex_running`; other knowledge bases rebuild meanwhile."""
    kb = await _kb(session, project_id, kb_id)
    if body.preset is not None and body.layer != ReindexLayer.silver:
        raise invalid("preset_requires_silver", "A preset reconverts from raw: use layer=silver.")
    try:
        await reindex_status.claim(session, kb.id)  # the row lock stays until the commit
    except reindex_status.ReindexRunning as exc:
        raise conflict(exc.code, str(exc)) from None
    if body.layer == ReindexLayer.silver:
        # FOLLOWUP-172 N1: refuse here (409) instead of a 202 whose job fails; the job keeps the
        # same check (the API body has no personnel-data flag, the CLI has).
        try:
            await ingest.check_reindex_silver(kb.id, full=body.full, preset=body.preset)
        except ingest.ReindexRefused as exc:
            raise conflict(exc.code, str(exc)) from None
    scope = (body.layer.value, body.full, body.preset)
    documents = await ingest.reindex_document_count(kb.id, *scope)
    if body.preset is not None:
        job_id = await queue.enqueue(
            "reindex_job", str(kb.id), body.layer.value, body.full, False, body.preset
        )
    else:
        job_id = await queue.enqueue("reindex_job", str(kb.id), body.layer.value, body.full)
    await reindex_status.queued(session, kb.id, job_id, *scope, documents)
    return ReindexAccepted(
        job_id=job_id, layer=body.layer, full=body.full, preset=body.preset, documents=documents
    )


@router.post("/{kb_id}/reindex/cancel", response_model=ReindexStatus)
@audited("cancel_reindex", "knowledge_base")
async def cancel_reindex(
    project_id: UUID,
    kb_id: UUID,
    request: Request,
    actor: Editor,
    session: SessionDep,
    resource_id: KbIdDep,
):
    """FOLLOWUP-323, as a data source run's cancel: a queued rebuild, or one without a sign of
    life, is cancelled at once; a running one stops after its current document
    (`cancel_requested`). The documents done are rebuilt, the rest keep their earlier layer.
    409 `reindex_not_running` when no rebuild is open."""
    kb = await _kb(session, project_id, kb_id)
    try:
        record = await reindex_status.cancel(session, kb.id)
    except reindex_status.ReindexNotRunning as exc:
        raise conflict(exc.code, str(exc)) from None
    if not _manages_acl(request):
        record = {**record, **dict.fromkeys(("documents", "done", "failed"))}
    return ReindexStatus(**record)


def acl_for(request: Request, actor: Actor) -> VectorFilters:
    """The caller's role and every role below it, plus the caller's id."""
    grant = request.state.grant
    roles = ROLE_ORDER if grant.is_superadmin else ROLE_ORDER[: ROLE_ORDER.index(grant.role) + 1]
    return VectorFilters(acl_roles=tuple(roles), acl_users=(actor.actor_id,))


async def _search(request, actor, session, settings, project_id, kb_id, body, run_id, source):
    kb = await _kb(session, project_id, kb_id)
    acl = acl_for(request, actor)
    filters = VectorFilters(
        document_ids=tuple(body.filters.document_ids),
        acl_roles=acl.acl_roles,
        acl_users=acl.acl_users,
        metadata=metadata_items(body.filters.metadata),
    )
    try:
        result = await search.search(
            session,
            kb,
            body.query,
            filters=filters,
            top_k=body.top_k,
            hybrid=body.hybrid,
            run_id=run_id,
            user_id=actor.actor_id,
            source=source,
            settings=settings,
            store=jobs.get_vector_store(settings),
        )
    except VectorStoreError as exc:
        raise _vector_error(exc) from None
    except search.NormalizerMismatch as exc:
        raise conflict(
            "normalizer_config_mismatch",
            f"Documents of this knowledge base are in normalizer form {exc.found}, queries "
            f"would be in {exc.expected}; rebuild silver first: make reindex LAYER=silver FULL=1.",
        ) from None
    await session.commit()
    return SearchResponse.from_result(result)


@router.post("/{kb_id}/search", response_model=SearchResponse)
async def search_knowledge_base(
    project_id: UUID,
    kb_id: UUID,
    body: SearchRequest,
    request: Request,
    actor: Reader,
    session: SessionDep,
    settings: SettingsDep,
    run_id: RunIdHeader = None,
):
    """Hybrid search with ACL applied in the query for the caller (or, through
    X-On-Behalf-Of, the end user)."""
    return await _search(request, actor, session, settings, project_id, kb_id, body, run_id, "api")


@router.post("/{kb_id}/test-query", response_model=SearchResponse)
async def test_query(
    project_id: UUID,
    kb_id: UUID,
    body: SearchRequest,
    request: Request,
    actor: Reader,
    session: SessionDep,
    settings: SettingsDep,
):
    """Playground: same search, logged with source=playground."""
    return await _search(
        request, actor, session, settings, project_id, kb_id, body, None, "playground"
    )
