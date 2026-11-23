"""Coaching slide decks API (C5)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from apiripple.coaching.content import build_outline
from apiripple.coaching.export import export_pptx, export_zip_bundle
from apiripple.coaching.models import CoachingDeckProject
from apiripple.coaching.repo import CoachingRepo, DuplicateName
from apiripple.coaching.schemas import (
    DeckDetailResponse,
    DeckListResponse,
    DeckSaveRequest,
    OutlineRequest,
    OutlineResponse,
    RoleMappingUpdate,
    TemplateListResponse,
    TemplateUploadResponse,
)
from apiripple.coaching.source import CoachingSourceAdapter
from apiripple.coaching.template_io import (
    TemplateImportError,
    inspect_template_bytes,
    normalize_upload,
)
from apiripple.config import get_settings
from apiripple.features import coaching_enabled
from apiripple.store.db import Store

router = APIRouter(prefix="/api/coaching", tags=["coaching"])


def _guard() -> None:
    if not coaching_enabled():
        raise HTTPException(status_code=403, detail="Coaching decks are disabled")


def _repo() -> CoachingRepo:
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    return CoachingRepo(store, settings)


def _adapter(store: Store) -> CoachingSourceAdapter:
    return CoachingSourceAdapter(store)


@router.get("/endpoints")
def api_coaching_endpoints(
    q: str = "",
    source_id: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    _guard()
    settings = get_settings()
    store = Store(settings.db_path())
    return _adapter(store).catalogue_endpoints(q=q, source_id=source_id, limit=limit, offset=offset)


@router.get("/templates", response_model=TemplateListResponse)
def api_list_templates() -> dict[str, Any]:
    _guard()
    return {"items": _repo().list_templates()}


@router.post("/templates", status_code=201, response_model=TemplateUploadResponse)
async def api_upload_template(
    file: UploadFile = File(...),
    name: str = Form(""),
    description: str = Form(""),
) -> dict[str, Any]:
    _guard()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing file name")
    raw = await file.read()
    try:
        data, original_name, fmt = normalize_upload(file.filename, raw)
        inv, warnings, digest = inspect_template_bytes(data)
    except TemplateImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    profile_name = (name or "").strip() or original_name.rsplit(".", 1)[0]
    repo = _repo()
    try:
        profile = repo.create_template(
            name=profile_name,
            description=description.strip(),
            original_name=original_name,
            fmt=fmt,
            file_sha256=digest,
            inventory=inv,
            warnings=warnings,
            data=data,
        )
    except DuplicateName as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"profile": profile}


@router.put("/templates/{profile_id}/roles", response_model=TemplateUploadResponse)
def api_update_template_roles(profile_id: int, body: RoleMappingUpdate) -> dict[str, Any]:
    _guard()
    repo = _repo()
    try:
        profile = repo.update_template_mapping(profile_id, body.role_mapping)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Template profile not found") from exc
    return {"profile": profile}


@router.delete("/templates/{profile_id}", status_code=204)
def api_delete_template(profile_id: int) -> Response:
    _guard()
    if not _repo().delete_template(profile_id):
        raise HTTPException(status_code=404, detail="Template profile not found")
    return Response(status_code=204)


@router.post("/outline", response_model=OutlineResponse)
def api_build_outline(body: OutlineRequest) -> dict[str, Any]:
    _guard()
    settings = get_settings()
    store = Store(settings.db_path())
    adapter = _adapter(store)
    ordered = adapter.ordered_page_ids(
        page_ids=body.brief.page_ids,
        postman_collection_id=body.brief.postman_collection_id,
    )
    docs = adapter.page_documents(ordered)
    missing = [p for p in ordered if p not in docs]
    outline = build_outline(body.brief, docs, ordered_page_ids=ordered)
    return {"outline": outline, "missing_page_ids": missing}


@router.get("/decks", response_model=DeckListResponse)
def api_list_decks() -> dict[str, Any]:
    _guard()
    return {"items": _repo().list_decks()}


@router.get("/decks/{deck_id}", response_model=DeckDetailResponse)
def api_get_deck(deck_id: int) -> dict[str, Any]:
    _guard()
    found = _repo().get_deck(deck_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Deck not found")
    return {"deck": found}


@router.post("/decks", response_model=DeckDetailResponse)
def api_save_deck(body: DeckSaveRequest) -> dict[str, Any]:
    _guard()
    project = CoachingDeckProject(
        id=body.deck_id,
        name=body.name,
        brief=body.brief,
        outline=body.outline,
        template_profile_id=body.template_profile_id,
    )
    if not project.outline and project.brief.page_ids:
        settings = get_settings()
        store = Store(settings.db_path())
        adapter = _adapter(store)
        ordered = adapter.ordered_page_ids(
            page_ids=project.brief.page_ids,
            postman_collection_id=project.brief.postman_collection_id,
        )
        docs = adapter.page_documents(ordered)
        project.outline = build_outline(project.brief, docs, ordered_page_ids=ordered)
    saved = _repo().save_deck(project)
    return {"deck": saved}


@router.delete("/decks/{deck_id}", status_code=204)
def api_delete_deck(deck_id: int) -> Response:
    _guard()
    if not _repo().delete_deck(deck_id):
        raise HTTPException(status_code=404, detail="Deck not found")
    return Response(status_code=204)


@router.get("/decks/{deck_id}/export")
def api_export_deck(deck_id: int, part: str = "pptx") -> Response:
    _guard()
    repo = _repo()
    project = repo.get_deck(deck_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Deck not found")
    try:
        if part == "zip":
            payload, name = export_zip_bundle(repo, project)
            media = "application/zip"
        elif part == "pptx":
            payload, name, _warnings = export_pptx(repo, project)
            media = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        else:
            raise HTTPException(status_code=400, detail="part must be pptx or zip")
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=payload,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )