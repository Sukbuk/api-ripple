"""A5: the openapi connector: parsing, native rules, the pipeline, oasdiff and the exit criteria."""

from __future__ import annotations

import copy
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from apiripple.config import Settings, load_sources
from apiripple.diff import oasdiff
from apiripple.parse.openapi import SpecError, load_spec, parse_spec
from apiripple.pipeline.sync_service import SyncService
from apiripple.registry.importer import import_aps_sources
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store
from tests.helpers.net import Net, workspace

SPEC_URL = "https://api.example.com/openapi.yaml"
HOSTS = ["api.example.com"]

BASE: dict[str, Any] = {
    "openapi": "3.0.3",
    "info": {"title": "Items API", "version": "1.0.0"},
    "security": [{"oauth": ["items:read"]}],
    "paths": {
        "/items": {
            "get": {
                "tags": ["items"],
                "summary": "List items",
                "parameters": [
                    {"name": "limit", "in": "query", "schema": {"type": "integer"}},
                    {"name": "q", "in": "query", "schema": {"type": "string"}},
                ],
                "responses": {
                    "200": {
                        "description": "OK",
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ItemList"}
                            }
                        },
                    },
                    "401": {"description": "Unauthorised"},
                },
            },
            "post": {
                "tags": ["items"],
                "summary": "Create an item",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/NewItem"}}
                    },
                },
                "responses": {"201": {"description": "Created"}},
            },
        },
        "/items/{id}": {
            "parameters": [
                {"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}
            ],
            "get": {
                "tags": ["items"],
                "summary": "Get an item",
                "responses": {"200": {"description": "OK"}},
            },
        },
    },
    "components": {
        "schemas": {
            "NewItem": {
                "type": "object",
                "required": ["name"],
                "properties": {
                    "name": {"type": "string"},
                    "price": {"type": "number"},
                    "parent": {"$ref": "#/components/schemas/Node"},
                },
            },
            "Node": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "child": {"$ref": "#/components/schemas/Node"},
                },
            },
            "ItemList": {
                "type": "object",
                "properties": {
                    "items": {"type": "array", "items": {"$ref": "#/components/schemas/Item"}},
                    "total": {"type": "integer"},
                },
            },
            "Item": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "name": {"type": "string"}},
            },
        }
    },
}


def spec_bytes(spec: dict[str, Any], *, fmt: str = "yaml", sort: bool = True) -> bytes:
    if fmt == "json":
        return json.dumps(spec, sort_keys=sort).encode()
    return yaml.safe_dump(spec, sort_keys=sort).encode()


def variant(edit: Any) -> dict[str, Any]:
    spec = copy.deepcopy(BASE)
    edit(spec)
    return spec


# -- parser ----------------------------------------------------------------------------------


def parsed(spec: dict[str, Any] = BASE) -> Any:
    return parse_spec(spec_bytes(spec), source_id="s", spec_url=SPEC_URL)


def test_one_document_per_operation_keyed_by_method_and_path() -> None:
    docs = {d.display_name: d for d in parsed().documents}
    assert sorted(docs) == ["GET /items", "GET /items/{id}", "POST /items"]
    get = docs["GET /items"].endpoint
    assert get.method == "GET" and get.resource_url == "/items"
    assert [p.name for p in get.uri_parameters] == ["limit", "q"]
    assert docs["GET /items"].breadcrumb == ["items", "GET /items"]
    assert [s.code for s in get.status_codes] == ["200", "401"]
    assert get.scopes == ["items:read"] and get.auth_context == "oauth"


def test_path_level_parameters_apply_and_refs_are_flattened_with_nesting() -> None:
    docs = {d.display_name: d for d in parsed().documents}
    assert [(p.name, p.required) for p in docs["GET /items/{id}"].endpoint.uri_parameters] == [
        ("id", True)
    ]
    body = {p.path: p for p in docs["POST /items"].endpoint.body_parameters}
    assert body["name"].required and body["price"].param_type == "number"
    assert "parent.id" in body  # a $ref inside the body is followed, with its path
    response = docs["GET /items"].endpoint.response_bodies[0].parameters
    assert {p.path for p in response} >= {"items", "total", "items.id", "items.name"}


def test_recursive_references_stop_instead_of_looping() -> None:
    body = {
        p.path
        for p in {d.display_name: d for d in parsed().documents}[
            "POST /items"
        ].endpoint.body_parameters
    }
    assert not any(path.count("child") > 12 for path in body)
    assert "parent.child" in body


def test_external_references_are_not_followed_and_are_reported() -> None:
    spec = variant(
        lambda s: s["paths"]["/items"]["get"]["responses"]["200"]["content"][
            "application/json"
        ].update(schema={"$ref": "https://evil.example/schema.json#/X"})
    )
    result = parsed(spec)
    assert any("External reference not followed" in w for w in result.warnings)


def test_swagger_2_and_garbage_are_refused_with_a_reason() -> None:
    with pytest.raises(SpecError, match="Swagger 2.0 is not supported"):
        load_spec(yaml.safe_dump({"swagger": "2.0", "paths": {}}).encode())
    with pytest.raises(SpecError, match="Unsupported or missing OpenAPI version"):
        load_spec(b'{"openapi": "4.0.0", "paths": {}}')
    with pytest.raises(SpecError, match="not valid JSON or YAML"):
        load_spec(b"{ not: [valid")
    with pytest.raises(SpecError, match="no paths"):
        load_spec(b'{"openapi": "3.1.0"}')
    with pytest.raises(SpecError, match="larger than"):
        load_spec(b" " * (10 * 1024 * 1024 + 1))


def test_openapi_31_type_lists_and_json_input() -> None:
    spec = variant(lambda s: s.update(openapi="3.1.0"))
    spec["components"]["schemas"]["Item"]["properties"]["note"] = {"type": ["string", "null"]}
    doc = parse_spec(spec_bytes(spec, fmt="json"), source_id="s", spec_url=SPEC_URL)
    types = {
        p.name: p.param_type
        for d in doc.documents
        for r in d.endpoint.response_bodies
        for p in r.parameters
    }
    assert types["note"] == "string/null"


def test_reordering_keys_changes_nothing() -> None:
    a = {d.display_name: d.content_hash for d in parsed().documents}
    unsorted = parse_spec(spec_bytes(BASE, sort=False), source_id="s", spec_url=SPEC_URL)
    reordered = parse_spec(
        spec_bytes(BASE, fmt="json", sort=True), source_id="s", spec_url=SPEC_URL
    )
    assert {d.display_name: d.content_hash for d in unsorted.documents} == a
    assert {d.display_name: d.content_hash for d in reordered.documents} == a


# -- the pipeline ----------------------------------------------------------------------------


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Settings, Net, Store]:
    settings = workspace(tmp_path, monkeypatch)
    store = Store(settings.db_path())
    store.init_schema()
    import_aps_sources(store, load_sources(settings))
    repo = RegistryRepo(store)
    repo.create_source(
        "items_api",
        "aps",
        "Items API",
        "openapi",
        "Items API",
        allowed_hosts=HOSTS,
        enabled=True,
    )
    repo.add_target("items_api", "spec", SPEC_URL)
    return settings, Net(), store


async def sync(settings: Settings, net: Net, **kw: Any) -> int:
    client = net.client(settings)
    try:
        return await SyncService().run(settings=settings, fetch_client=client, **kw)
    finally:
        await client.aclose()


def changes(store: Store) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute("SELECT change_type, detail_json FROM changes ORDER BY id").fetchall()
    return [{"category": r["change_type"], **json.loads(r["detail_json"])} for r in rows]


def last_summary(store: Store) -> dict[str, Any]:
    with store.connect() as conn:
        row = conn.execute(
            "SELECT status, summary_json FROM runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return {"status": row["status"], **json.loads(row["summary_json"])}


def notes(settings: Settings) -> dict[str, str]:
    root = settings.resolved_vault_dir() / "APS" / "Items API"
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in root.rglob("*.md")
    }


@pytest.mark.asyncio
async def test_a_spec_becomes_one_note_per_operation(env) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    assert await sync(settings, net) == 0
    found = notes(settings)
    assert len(found) == 3 and any("List items" in text for text in found.values())
    run = last_summary(store)
    assert run["status"] == "success" and run["published"] is True
    assert {c["rule"] for c in changes(store)} == {"openapi:operation-added"}


@pytest.mark.asyncio
async def test_a_reordered_spec_produces_zero_changes_and_no_new_versions(env) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE, sort=True))
    assert await sync(settings, net) == 0
    first = notes(settings)
    before = len(changes(store))
    with store.connect() as conn:
        versions = conn.execute("SELECT COUNT(*) FROM page_versions").fetchone()[0]
    net.serve(SPEC_URL, spec_bytes(BASE, fmt="json", sort=False))  # same spec, other shape
    assert await sync(settings, net) == 0
    assert len(changes(store)) == before
    with store.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM page_versions").fetchone()[0] == versions
    assert notes(settings) == first


@pytest.mark.asyncio
async def test_an_unchanged_spec_is_answered_with_304_and_notes_stay(env) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    first = notes(settings)
    assert await sync(settings, net) == 0
    run = last_summary(store)
    assert run["status"] == "success" and len(notes(settings)) == 3 == len(first)
    with store.connect() as conn:
        row = conn.execute(
            "SELECT pages_total, pages_not_modified FROM runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert (row["pages_total"], row["pages_not_modified"]) == (3, 3)


@pytest.mark.asyncio
async def test_an_added_required_parameter_is_exactly_one_potential_breaking(env) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    start = len(changes(store))

    def add(s: dict[str, Any]) -> None:
        s["paths"]["/items"]["get"]["parameters"].append(
            {"name": "tenant", "in": "query", "required": True, "schema": {"type": "string"}}
        )

    net.serve(SPEC_URL, spec_bytes(variant(add)))
    await sync(settings, net)
    new = changes(store)[start:]
    assert [(c["severity"], c["rule"]) for c in new] == [
        ("potential_breaking", "openapi:param-required-added")
    ]
    assert new[0]["detector"] == "openapi-native@1"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("edit", "severity", "rule"),
    [
        (
            lambda s: s["paths"]["/items"]["get"]["parameters"].append(
                {"name": "x", "in": "query", "schema": {"type": "string"}}
            ),
            "non_breaking",
            "openapi:param-optional-added",
        ),
        (
            lambda s: s["paths"]["/items"]["get"]["parameters"].pop(),
            "breaking",
            "openapi:param-removed",
        ),
        (
            lambda s: s["paths"]["/items"]["get"]["parameters"][0]["schema"].update(type="string"),
            "breaking",
            "openapi:param-type-changed",
        ),
        (
            lambda s: s["paths"]["/items"]["get"]["parameters"][1].update(required=True),
            "potential_breaking",
            "openapi:param-became-required",
        ),
        (
            lambda s: s["components"]["schemas"]["Item"]["properties"].pop("name"),
            "breaking",
            "openapi:response-field-removed",
        ),
        (
            lambda s: s["components"]["schemas"]["Item"]["properties"].update(
                extra={"type": "string"}
            ),
            "non_breaking",
            "openapi:response-field-added",
        ),
        (
            lambda s: s["paths"]["/items"]["get"]["responses"].pop("401"),
            "potential_breaking",
            "openapi:status-removed",
        ),
        (
            lambda s: s.update(security=[{"oauth": ["items:read", "items:write"]}]),
            "potential_breaking",
            "openapi:scope-added",
        ),
    ],
)
async def test_each_native_rule_labels_what_it_can_prove(env, edit, severity, rule) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    start = len(changes(store))
    net.serve(SPEC_URL, spec_bytes(variant(edit)))
    await sync(settings, net)
    got = {(c["severity"], c["rule"]) for c in changes(store)[start:]}
    assert (severity, rule) in got
    assert all(r.startswith("openapi:") for _, r in got)


@pytest.mark.asyncio
async def test_a_wording_change_is_docs_and_never_breaking(env) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    start = len(changes(store))
    net.serve(
        SPEC_URL,
        spec_bytes(
            variant(lambda s: s["paths"]["/items"]["get"].update(description="Now with words"))
        ),
    )
    await sync(settings, net)
    assert {c["severity"] for c in changes(store)[start:]} == {"docs"}


@pytest.mark.asyncio
async def test_a_removed_operation_is_archived_only_after_two_healthy_reads(env) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    smaller = variant(lambda s: s["paths"].pop("/items/{id}"))
    net.serve(SPEC_URL, spec_bytes(smaller))
    await sync(settings, net)
    assert len(notes(settings)) == 3  # flagged, not removed
    net.serve(SPEC_URL, spec_bytes(smaller, fmt="json"))
    await sync(settings, net)
    assert len([n for n in notes(settings)]) == 2


@pytest.mark.asyncio
async def test_a_bad_spec_publishes_nothing_and_says_why(env) -> None:
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    before = notes(settings)
    net.serve(SPEC_URL, yaml.safe_dump({"swagger": "2.0", "paths": {}}))
    assert await sync(settings, net) == 1
    run = last_summary(store)
    assert run["status"] == "failed" and "Swagger 2.0 is not supported" in " ".join(run["errors"])
    assert notes(settings) == before


@pytest.mark.asyncio
async def test_syncing_a_non_aps_domain_makes_no_request_to_autodesk_or_github(env) -> None:
    settings, net, store = env
    settings.aps_sdk_tracking = True  # the hook is on, but there is no APS source to run it for
    RegistryRepo(store).update_domain("aps", 1, {"enabled": True})
    with store.connect() as conn:
        conn.execute("UPDATE sources SET enabled = 1")
    net.serve(SPEC_URL, spec_bytes(BASE))
    assert await sync(settings, net) == 0
    assert net.hosts() == {"api.example.com"}
    forbidden = ("autodesk.com", "github.com", "githubusercontent.com", "npmjs.org")
    assert not any(h.endswith(forbidden) for h in net.hosts())


@pytest.mark.asyncio
async def test_reparse_leaves_non_html_sources_alone(env) -> None:
    from apiripple.pipeline.reparse import reparse_all

    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    assert reparse_all(settings, dry_run=True) == 0
    with store.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] == 3


# -- oasdiff (optional) --------------------------------------------------------------------------


def fake_oasdiff(
    tmp_path: Path, *, version: str = "v1.10.0", output: str = "[]", exit_code: int = 0
) -> str:
    script = tmp_path / "fake_oasdiff.py"
    script.write_text(
        "import sys\n"
        "if '--version' in sys.argv:\n"
        f"    print('oasdiff version {version}'); sys.exit(0)\n"
        f"sys.stdout.write({output!r}); sys.exit({exit_code})\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        launcher = tmp_path / "oasdiff.bat"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        launcher = tmp_path / "oasdiff"
        launcher.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8"
        )
        launcher.chmod(launcher.stat().st_mode | stat.S_IEXEC)
    return str(launcher)


def oas_json(operation: str, path: str, *, level: int, rule: str, text: str) -> str:
    return json.dumps(
        [{"id": rule, "text": text, "level": level, "operation": operation, "path": path}]
    )


def enable_oasdiff(store: Store, binary: str) -> None:
    repo = RegistryRepo(store)
    src = repo.require_source("items_api")
    repo.update_source(
        "items_api",
        src["revision"],
        {"adapter_config": {"use_oasdiff": True, "oasdiff_path": binary}},
    )


def add_required(s: dict[str, Any]) -> None:
    s["paths"]["/items"]["get"]["parameters"].append(
        {"name": "tenant", "in": "query", "required": True, "schema": {"type": "string"}}
    )


@pytest.mark.asyncio
async def test_oasdiff_classification_replaces_the_native_one_for_that_operation(
    env, tmp_path
) -> None:
    settings, net, store = env
    binary = fake_oasdiff(
        tmp_path,
        output=oas_json(
            "GET",
            "/items",
            level=3,
            rule="new-required-request-parameter",
            text="added required tenant",
        ),
    )
    enable_oasdiff(store, binary)
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    start = len(changes(store))
    net.serve(SPEC_URL, spec_bytes(variant(add_required)))
    await sync(settings, net)
    new = [c for c in changes(store)[start:] if c["category"] != "description"]
    assert [(c["severity"], c["rule"], c["detector"]) for c in new] == [
        ("breaking", "oasdiff:new-required-request-parameter", "oasdiff@1")
    ]
    assert "Contract analysis unavailable" not in " ".join(last_summary(store)["notices"])


@pytest.mark.asyncio
async def test_without_oasdiff_the_run_says_analysis_is_unavailable_never_no_changes(
    env, tmp_path
) -> None:
    settings, net, store = env
    enable_oasdiff(store, str(tmp_path / "missing" / "oasdiff"))
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    net.serve(SPEC_URL, spec_bytes(variant(add_required)))
    await sync(settings, net)
    run = last_summary(store)
    assert any("Contract analysis unavailable" in n and "not found" in n for n in run["notices"])
    # The screens read the same notices, so the page cannot say "no changes" in silence.
    from apiripple.registry.overview import list_runs

    assert any(
        "Contract analysis unavailable" in n for n in list_runs(store, "items_api")[0]["notices"]
    )
    # The built-in comparison still reported the change.
    assert ("potential_breaking", "openapi:param-required-added") in {
        (c["severity"], c["rule"]) for c in changes(store)
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kwargs", "fragment"),
    [
        ({"version": "v2.0.0"}, "not supported"),
        ({"exit_code": 3}, "failed (exit 3)"),
        ({"output": "not json"}, "could not be read"),
    ],
)
async def test_a_wrong_failing_or_garbled_oasdiff_falls_back_with_a_notice(
    env, tmp_path, kwargs, fragment
) -> None:
    settings, net, store = env
    enable_oasdiff(store, fake_oasdiff(tmp_path, **kwargs))
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)
    net.serve(SPEC_URL, spec_bytes(variant(add_required)))
    await sync(settings, net)
    notices = " ".join(last_summary(store)["notices"])
    assert "Contract analysis unavailable" in notices and fragment in notices
    assert ("potential_breaking", "openapi:param-required-added") in {
        (c["severity"], c["rule"]) for c in changes(store)
    }


def test_a_spec_with_external_refs_is_never_given_to_oasdiff(tmp_path) -> None:
    binary = fake_oasdiff(tmp_path, output="[]")
    bad = b'{"openapi":"3.0.0","paths":{"/a":{"get":{"responses":{"200":{"$ref":"https://x.test/r.json"}}}}}}'
    result = oasdiff.analyse(b"{}", bad, binary_path=binary)
    assert not result.available and "external $ref" in result.reason
    assert oasdiff.analyse(b"{}", b"{}", binary_path=binary).available


def test_oasdiff_levels_map_to_risk_and_unknown_levels_are_dropped() -> None:
    raw = json.dumps(
        [
            {"id": "a", "text": "t", "level": 3, "operation": "get", "path": "/x"},
            {"id": "b", "text": "t", "level": 2, "operation": "GET", "path": "/x"},
            {"id": "c", "text": "t", "level": 1, "operation": "POST", "path": "/x"},
            {"id": "d", "text": "t", "level": 0, "operation": "POST", "path": "/x"},
        ]
    )
    got = oasdiff.parse_changelog(raw)
    assert [i.severity for i in got["GET /x"]] == ["breaking", "potential_breaking"]
    assert [i.severity for i in got["POST /x"]] == ["non_breaking"]
    assert oasdiff.parse_changelog("null") == {}


# -- preview ---------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_wizard_preview_reads_a_spec_and_counts_operations(tmp_path, monkeypatch) -> None:
    from apiripple.registry.preview import preview_source

    settings = workspace(tmp_path, monkeypatch)
    net = Net()
    net.serve(SPEC_URL, spec_bytes(BASE))
    result = await preview_source(
        settings,
        adapter="openapi",
        adapter_config={},
        targets=[{"role": "spec", "url": SPEC_URL}],
        allowed_hosts=HOSTS,
        transport=net.transport(),
    )
    assert result.ok and result.candidates == 3 and "GET /items" in result.samples
    swagger = Net()
    swagger.serve(SPEC_URL, yaml.safe_dump({"swagger": "2.0", "paths": {}}))
    bad = await preview_source(
        settings,
        adapter="openapi",
        adapter_config={},
        targets=[{"role": "spec", "url": SPEC_URL}],
        allowed_hosts=HOSTS,
        transport=swagger.transport(),
    )
    assert not bad.ok and any("Swagger 2.0" in i for i in bad.issues)
