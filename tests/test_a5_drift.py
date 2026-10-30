"""A5: docs-versus-spec drift for a domain."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from apiripple.config import load_sources
from apiripple.parse.models import HttpEndpoint, PageDocument, PageKind, Parameter
from apiripple.pipeline.sync_service import SyncService
from apiripple.registry.drift import (
    Operation,
    build_drift,
    compare,
    normalise_path,
    to_operation,
)
from apiripple.registry.importer import import_aps_sources
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store
from tests.helpers.net import Net, workspace
from tests.test_a5_openapi import BASE, HOSTS, SPEC_URL, spec_bytes


def op(
    method: str,
    path: str,
    source: str,
    uri: dict[str, bool] | None = None,
    body: dict[str, bool] | None = None,
) -> Operation:
    return Operation(
        method,
        normalise_path(path),
        source,
        f"{source}:{method}{path}",
        f"{method} {path}",
        uri or {},
        body or {},
    )


def test_path_templates_are_compared_without_their_names() -> None:
    for url in (
        "https://developer.api.autodesk.com/data/v1/projects/:projectId/items/",
        "/data/v1/projects/{project_id}/items",
        "/data/v1/projects/<id>/items?x=1",
    ):
        assert normalise_path(url) == "/data/v1/projects/{}/items"
    assert normalise_path("") == "/"


def test_operations_on_one_side_only_and_parameter_mismatches_are_reported() -> None:
    spec = [
        op("GET", "/items", "spec", uri={"limit": False, "q": False}),
        op("POST", "/items", "spec", body={"name": True}),
        op("DELETE", "/items/{id}", "spec"),
    ]
    docs = [
        op("GET", "https://api.example.com/v1/items", "docs", uri={"limit": True, "cursor": False}),
        op("POST", "https://api.example.com/v1/items", "docs", body={"name": True}),
        op("GET", "https://api.example.com/v1/legacy", "docs"),
    ]
    report = compare(spec, docs)
    assert report["counts"] == {
        "spec_operations": 3,
        "docs_operations": 3,
        "matched": 2,
        "spec_only": 1,
        "docs_only": 1,
        "mismatched": 1,
    }
    assert report["spec_only"][0]["operation"] == "DELETE /items/{}"
    assert report["docs_only"][0]["operation"] == "GET /v1/legacy"
    notes = report["mismatches"][0]["notes"]
    assert "parameter `q` is in the spec but not in the docs" in notes
    assert "parameter `cursor` is in the docs but not in the spec" in notes
    assert "parameter `limit` is optional in the spec and required in the docs" in notes


def test_an_ambiguous_suffix_is_not_guessed() -> None:
    spec = [op("GET", "/items", "spec")]
    docs = [op("GET", "/v1/items", "docs"), op("GET", "/v2/items", "docs")]
    assert compare(spec, docs)["counts"]["matched"] == 0


def test_a_page_without_an_endpoint_is_not_an_operation() -> None:
    doc = PageDocument(
        source_id="s",
        display_name="Guide",
        url_path="g",
        cdn_source="g",
        portal_url="",
        kind=PageKind.GUIDE,
    )
    assert to_operation("s", "s:g", doc) is None
    doc.endpoint = HttpEndpoint(
        method="get", resource_url="/a/:id", uri_parameters=[Parameter(name="ID", required=True)]
    )
    got = to_operation("s", "s:g", doc)
    assert got and got.key == "GET /a/{}" and got.uri == {"id": True}


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    settings = workspace(tmp_path, monkeypatch)
    store = Store(settings.db_path())
    store.init_schema()
    import_aps_sources(store, load_sources(settings))
    return settings, store


def test_a_domain_without_both_kinds_says_so_instead_of_reporting_no_drift(env) -> None:
    _, store = env
    repo = RegistryRepo(store)
    repo.create_source(
        "spec_only", "aps", "Spec only", "openapi", "Spec only", allowed_hosts=HOSTS, enabled=True
    )
    report = build_drift(store, "aps")
    assert report["applicable"] is False
    assert "has no documentation source" in report["reason"] and report["spec_sources"] == [
        "spec_only"
    ]


@pytest.mark.asyncio
async def test_a_synced_spec_is_compared_with_a_synced_docs_page(env) -> None:
    settings, store = env
    repo = RegistryRepo(store)
    repo.create_source(
        "items_spec",
        "aps",
        "Items spec",
        "openapi",
        "Items spec",
        allowed_hosts=HOSTS,
        enabled=True,
    )
    repo.add_target("items_spec", "spec", SPEC_URL)
    page_url = "https://docs.example.com/items"
    repo.create_source(
        "items_docs",
        "aps",
        "Items docs",
        "url_list",
        "Items docs",
        allowed_hosts=["docs.example.com"],
        enabled=True,
    )
    repo.add_target("items_docs", "page", page_url)
    net = Net()
    net.serve(SPEC_URL, spec_bytes(BASE))
    net.serve(
        page_url,
        "<html><head><title>Items</title></head><body><main><h1>Items</h1>"
        + "<p>text</p>" * 60
        + "</main></body></html>",
        ctype="text/html",
    )
    client = net.client(settings)
    try:
        assert await SyncService().run(settings=settings, fetch_client=client) == 0
    finally:
        await client.aclose()
    report = build_drift(store, "aps")
    assert report["applicable"] is True
    # The text page has no endpoint, so the three spec operations have no documentation.
    assert report["counts"]["spec_operations"] == 3 and report["counts"]["spec_only"] == 3
    assert report["counts"]["docs_operations"] == 0 and report["mismatches"] == []
