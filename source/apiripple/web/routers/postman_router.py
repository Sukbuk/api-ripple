"""Postman collection builder: endpoint catalogue, saved definitions, preview and export (A9)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel

from apiripple.config import get_settings
from apiripple.postman import BuildError, BuildResult, CollectionSpec, build, package_zip, serialize
from apiripple.postman.export import file_names
from apiripple.postman.repo import DuplicateName, PostmanRepo
from apiripple.postman.schemas import (
    PostmanCollectionList,
    PostmanEndpointPage,
    PostmanPreviewResult,
    PostmanSavedCollection,
)
from apiripple.store.db import Store

router = APIRouter(prefix="/api/postman", tags=["postman"])


def _repo() -> PostmanRepo:
    store = Store(get_settings().db_path())
    store.init_schema()
    return PostmanRepo(store)


def _build(repo: PostmanRepo, spec: CollectionSpec, key: str | None) -> BuildResult:
    documents = repo.documents([i.page_id for i in spec.items])
    try:
        return build(spec, documents, collection_key=key)
    except BuildError as exc:
        raise HTTPException(
            status_code=422, detail={"message": str(exc), "problems": exc.problems}
        ) from exc


def _key(collection_id: int | None) -> str | None:
    return f"collection-{collection_id}" if collection_id is not None else None


def _duplicate(exc: DuplicateName) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


class PreviewBody(BaseModel):
    spec: CollectionSpec
    collection_id: int | None = None  # keeps the same ids as the saved collection


@router.get("/endpoints", response_model=PostmanEndpointPage)
def api_endpoints(
    q: str = "",
    source_id: str = "",
    method: str = "",
    auth: str = "",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    return _repo().catalogue(
        q=q, source_id=source_id, method=method, auth=auth, limit=limit, offset=offset
    )


@router.get("/collections", response_model=PostmanCollectionList)
def api_list_collections() -> dict[str, Any]:
    return {"items": _repo().list()}


@router.post("/collections", status_code=201, response_model=PostmanSavedCollection)
def api_create_collection(spec: CollectionSpec) -> dict[str, Any]:
    repo = _repo()
    try:
        collection_id = repo.create(spec)
    except DuplicateName as exc:
        raise _duplicate(exc) from exc
    return _detail(repo, collection_id)


def _detail(repo: PostmanRepo, collection_id: int) -> dict[str, Any]:
    found = repo.get(collection_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Collection not found")
    found["pages"] = repo.pages([i["page_id"] for i in found["items"]])
    return found


@router.get("/collections/{collection_id}", response_model=PostmanSavedCollection)
def api_get_collection(collection_id: int) -> dict[str, Any]:
    return _detail(_repo(), collection_id)


@router.put("/collections/{collection_id}", response_model=PostmanSavedCollection)
def api_replace_collection(collection_id: int, spec: CollectionSpec) -> dict[str, Any]:
    repo = _repo()
    try:
        found = repo.replace(collection_id, spec)
    except DuplicateName as exc:
        raise _duplicate(exc) from exc
    if not found:
        raise HTTPException(status_code=404, detail="Collection not found")
    return _detail(repo, collection_id)


@router.delete("/collections/{collection_id}", status_code=204)
def api_delete_collection(collection_id: int) -> Response:
    if not _repo().delete(collection_id):
        raise HTTPException(status_code=404, detail="Collection not found")
    return Response(status_code=204)


@router.post("/preview", response_model=PostmanPreviewResult)
def api_preview(body: PreviewBody) -> dict[str, Any]:
    result = _build(_repo(), body.spec, _key(body.collection_id))
    return {
        "collection": result.collection,
        "environment": result.environment,
        "warnings": result.warnings,
        "missing": result.missing,
        "summary": result.summary,
    }


@router.get("/collections/{collection_id}/export")
def api_export(
    collection_id: int, part: Literal["zip", "collection", "environment"] = "zip"
) -> Response:
    repo = _repo()
    spec = repo.spec_of(collection_id)
    if spec is None:
        raise HTTPException(status_code=404, detail="Collection not found")
    result = _build(repo, spec, _key(collection_id))
    collection_file, environment_file, zip_file = file_names(spec.name)
    if part == "collection":
        content, media, filename = serialize(result.collection), "application/json", collection_file
    elif part == "environment":
        content, media, filename = (
            serialize(result.environment),
            "application/json",
            environment_file,
        )
    else:
        content = package_zip(spec.name, result.collection, result.environment)
        media, filename = "application/zip", zip_file
    exported = [i.page_id for i in spec.items if i.page_id not in set(result.missing)]
    repo.mark_exported(collection_id, exported)
    return Response(
        content=content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Postman-Warnings": str(len(result.warnings)),
        },
    )
