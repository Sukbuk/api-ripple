"""v6 PR3: customer CRUD and Postman manifest import."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.config import get_settings
from apiripple.intel import customers as cust
from apiripple.store.db import Store

router = APIRouter(prefix="/api/customers", tags=["customers"])


def _store() -> Store:
    store = Store(get_settings().db_path())
    store.init_schema()
    return store


def _bad(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


class CustomerBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_ids: list[str] = Field(default_factory=list, max_length=100)
    manifest: dict[str, Any] = Field(default_factory=dict)


class CustomerPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    source_ids: list[str] | None = Field(default=None, max_length=100)
    manifest: dict[str, Any] | None = None


class PostmanImportBody(BaseModel):
    collection_id: int = Field(ge=1)


@router.get("")
def api_list_customers() -> dict[str, Any]:
    return {"items": cust.list_customers(_store())}


@router.post("", status_code=201)
def api_create_customer(body: CustomerBody) -> dict[str, Any]:
    try:
        return cust.create_customer(
            _store(), body.name, source_ids=body.source_ids, manifest=body.manifest
        )
    except cust.CustomerError as exc:
        raise _bad(exc) from exc


@router.get("/{customer_id}")
def api_get_customer(customer_id: str) -> dict[str, Any]:
    found = cust.get_customer(_store(), customer_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return found


@router.patch("/{customer_id}")
def api_update_customer(customer_id: str, body: CustomerPatch) -> dict[str, Any]:
    try:
        found = cust.update_customer(
            _store(),
            customer_id,
            name=body.name,
            source_ids=body.source_ids,
            manifest=body.manifest,
        )
    except cust.CustomerError as exc:
        raise _bad(exc) from exc
    if found is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return found


@router.delete("/{customer_id}", status_code=204)
def api_delete_customer(customer_id: str) -> None:
    if not cust.delete_customer(_store(), customer_id):
        raise HTTPException(status_code=404, detail="Customer not found")


@router.post("/{customer_id}/import-postman")
def api_import_postman(customer_id: str, body: PostmanImportBody) -> dict[str, Any]:
    try:
        return cust.import_manifest_from_postman(_store(), customer_id, body.collection_id)
    except cust.CustomerError as exc:
        raise _bad(exc) from exc
