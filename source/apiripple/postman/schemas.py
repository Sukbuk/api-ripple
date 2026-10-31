"""Response shapes of the Postman API, so the OpenAPI schema (and the generated TypeScript types)
describe what the routes return."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from apiripple.postman.models import AuthMode, FolderStrategy, VariableSpec


class PostmanEndpointRow(BaseModel):
    page_id: str
    source_id: str
    api_title: str | None = None
    title: str | None = None
    method: str | None = None
    path: str | None = None
    auth_context: str | None = None
    scopes: list[str]


class PostmanEndpointPage(BaseModel):
    items: list[PostmanEndpointRow]
    total: int
    limit: int
    offset: int


class PostmanCollectionRow(BaseModel):
    id: int
    name: str
    description: str
    created_at: str
    updated_at: str
    last_exported_at: str | None = None
    items: int
    changed: int
    missing: int


class PostmanCollectionList(BaseModel):
    items: list[PostmanCollectionRow]


class PostmanSavedItem(BaseModel):
    page_id: str
    folder: str | None = None
    name: str | None = None
    state: Literal["ok", "changed", "missing"]


class PostmanSavedCollection(BaseModel):
    id: int
    name: str
    description: str
    folder_strategy: FolderStrategy
    auth: AuthMode
    chain_ids: bool
    variables: list[VariableSpec]
    created_at: str
    updated_at: str
    last_exported_at: str | None = None
    items: list[PostmanSavedItem]
    pages: dict[str, PostmanEndpointRow]


class PostmanVariableRow(BaseModel):
    name: str
    value: str
    secret: bool
    description: str
    used_by: int
    custom: bool


class PostmanChainedRow(BaseModel):
    request: str
    variable: str


class PostmanPreviewSummary(BaseModel):
    requests: int
    folders: int
    auth_mode: Literal["none", "3lo", "2lo", "bearer_only", "mixed"]
    scopes_2lo: list[str]
    scopes_3lo: list[str]
    chained: list[PostmanChainedRow]
    variables: list[PostmanVariableRow]


class PostmanPreviewResult(BaseModel):
    collection: dict[str, Any]
    environment: dict[str, Any]
    warnings: list[str]
    missing: list[str]
    summary: PostmanPreviewSummary
