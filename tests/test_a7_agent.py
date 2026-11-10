"""A7: the read-only MCP server and the llms.txt files."""

from __future__ import annotations

import asyncio
import copy
import io
import json
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

import apiripple.web.scheduler as sched
from apiripple.agent import services
from apiripple.agent.llms import FILES, build_llms
from apiripple.agent.mcp import PROTOCOL_VERSION, TOOLS, handle_message, handle_payload
from apiripple.agent.stdio import serve_stdio
from apiripple.config import clear_settings_cache, get_settings, load_sources
from apiripple.path_safety import PATH_MARKER
from apiripple.pipeline.sync_service import SyncService
from apiripple.registry.importer import import_aps_sources
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store
from apiripple.web.app import app
from tests.helpers.net import Net

SPEC_URL = "https://api.example.com/openapi.yaml"

SPEC: dict[str, Any] = {
    "openapi": "3.0.3",
    "info": {"title": "Items API", "version": "1.0.0"},
    "security": [{"oauth": ["items:read"]}],
    "paths": {
        "/items": {
            "get": {
                "summary": "List items",
                "responses": {"200": {"description": "OK"}},
            },
            "post": {
                "summary": "Create an item",
                "responses": {"201": {"description": "Created"}},
            },
        }
    },
}


async def _sync(net: Net) -> None:
    settings = get_settings()
    client = net.client(settings)
    try:
        await SyncService().run(settings=settings, fetch_client=client)
    finally:
        await client.aclose()


@pytest.fixture
def seeded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """A workspace with one OpenAPI source synced twice; the second spec adds an OAuth scope."""
    data, cfg = tmp_path / "data", tmp_path / "config"
    vault = data / "vault"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com/en/docs",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    sched.shutdown_scheduler()
    settings = get_settings()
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
        allowed_hosts=["api.example.com"],
        enabled=True,
    )
    repo.add_target("items_api", "spec", SPEC_URL)
    net = Net()
    net.serve(SPEC_URL, yaml.safe_dump(SPEC, sort_keys=True))
    asyncio.run(_sync(net))
    changed = copy.deepcopy(SPEC)
    changed["security"] = [{"oauth": ["items:read", "items:write"]}]
    net.serve(SPEC_URL, yaml.safe_dump(changed, sort_keys=True))
    asyncio.run(_sync(net))
    with TestClient(app) as c:
        yield c
    sched.shutdown_scheduler()
    clear_settings_cache()


def _store() -> Store:
    return Store(get_settings().db_path())


def _call(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    reply = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args or {}},
        },
        _store,
    )
    assert reply is not None
    return reply["result"]


def test_initialize_and_tools_list_describe_ten_read_only_tools() -> None:
    init = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, _store)
    assert init is not None and init["result"]["protocolVersion"] == PROTOCOL_VERSION
    listing = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, _store)
    assert listing is not None
    tools = listing["result"]["tools"]
    assert {t["name"] for t in tools} == {
        "search_docs",
        "get_document",
        "get_endpoint",
        "list_domains",
        "list_sources",
        "list_changes",
        "diff_document",
        "find_by_scope",
        "build_postman_collection",
        "resolve_url",
    }
    for tool in tools:
        assert tool["inputSchema"]["type"] == "object" and tool["description"]
        assert tool["annotations"]["readOnlyHint"] is True
        assert set(tool["inputSchema"]["required"]) <= set(tool["inputSchema"]["properties"])
    assert len(TOOLS) == 10
    assert handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}, _store) is None
    unknown = handle_message({"jsonrpc": "2.0", "id": 3, "method": "nope"}, _store)
    assert unknown is not None and unknown["error"]["code"] == -32601


def test_tool_errors_are_results_not_crashes(seeded: TestClient) -> None:
    missing = _call("get_document", {"page_id": "nope"})
    assert missing["isError"] is True
    bad = _call("search_docs", {})
    assert bad["isError"] is True and "query is required" in bad["content"][0]["text"]
    extra = _call("list_domains", {"x": 1})
    assert extra["isError"] is True
    capped = _call("list_changes", {"limit": "many"})
    assert capped["isError"] is True


def test_mcp_results_equal_rest_results(seeded: TestClient) -> None:
    c = seeded
    domains = _call("list_domains")["structuredContent"]["items"]
    assert domains == c.get("/api/registry/domains").json() and domains
    sources = _call("list_sources")["structuredContent"]["items"]
    assert sources == c.get("/api/registry/sources").json()
    in_domain = _call("list_sources", {"domain_id": "aps"})["structuredContent"]["items"]
    assert in_domain == c.get("/api/registry/domains/aps/sources").json()
    changes = _call("list_changes", {"limit": 50})["structuredContent"]
    rest = c.get("/api/changes", params={"limit": 50}).json()
    assert changes["items"] == rest["items"] and changes["total"] == rest["total"] > 0
    assert len(changes["citations"]) == len(changes["items"])
    first = changes["items"][0]  # the A6 risk and evidence fields reach agents unchanged
    assert {"technical_risk", "risk_basis", "before_version_id", "review_status"} <= set(first)
    # The text content is the same JSON as the structured content.
    result = _call("list_changes", {"limit": 50})
    assert json.loads(result["content"][0]["text"]) == result["structuredContent"]


def test_http_endpoint_matches_the_function_and_lists_tools(seeded: TestClient) -> None:
    body = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "list_domains", "arguments": {}},
    }
    res = seeded.post("/mcp", json=body)
    assert res.status_code == 200
    assert res.json() == handle_message(body, _store)
    notify = seeded.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert notify.status_code == 202
    assert (
        seeded.post("/mcp", content=b"{", headers={"content-type": "application/json"}).json()[
            "error"
        ]["code"]
        == -32700
    )
    assert (
        seeded.post("/mcp", content=b"x", headers={"content-type": "text/plain"}).status_code == 415
    )


def test_http_endpoint_needs_the_token_when_auth_is_on(
    seeded: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TAS_DISABLE_API_AUTH")
    monkeypatch.setenv("TAS_API_TOKEN", "secret-token")
    from apiripple.web.security import reset_api_token_for_tests

    reset_api_token_for_tests()
    msg = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    assert seeded.post("/mcp", json=msg).status_code == 401
    ok = seeded.post("/mcp", json=msg, headers={"Authorization": "Bearer secret-token"})
    assert ok.status_code == 200
    reset_api_token_for_tests()


def test_stdio_loop_answers_line_by_line(seeded: TestClient) -> None:
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "ping"},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    stdin = io.StringIO("\n".join(json.dumps(m) for m in lines) + "\nnot json\n")
    out = io.StringIO()
    serve_stdio(_store, stdin, out)
    replies = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [r["id"] for r in replies] == [1, 2, None]
    assert replies[2]["error"]["code"] == -32700


def _fingerprint(settings: Any) -> tuple[Any, ...]:
    store = Store(settings.db_path())
    tables = ("changes", "page_versions", "page_registry", "runs", "documents", "pages", "sources")
    with store.connect() as conn:
        counts = tuple(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables)
    files = tuple(
        (p.relative_to(settings.resolved_vault_dir()).as_posix(), p.read_bytes())
        for p in sorted(settings.resolved_vault_dir().rglob("*"))
        if p.is_file()
    )
    return counts, files, settings.db_path().read_bytes()


def test_no_tool_changes_the_database_or_the_vault(seeded: TestClient) -> None:
    page_id = services.search_docs(_store(), "Items")["results"][0]["page_id"]
    before = _fingerprint(get_settings())
    calls = {
        "search_docs": {"query": "items"},
        "get_document": {"page_id": page_id},
        "get_endpoint": {"path": "/items"},
        "list_domains": {},
        "list_sources": {},
        "list_changes": {},
        "diff_document": {"page_id": page_id},
        "find_by_scope": {"scope": "items:write"},
        "resolve_url": {"url": "https://api.example.com/items"},
        "build_postman_collection": {"page_ids": [page_id], "name": "Agent"},
    }
    assert set(calls) == {t.name for t in TOOLS}
    for name, args in calls.items():
        assert _call(name, args)["isError"] is False, name
    assert _fingerprint(get_settings()) == before


def test_scripted_session_answers_what_changed_in_the_oauth_scopes(seeded: TestClient) -> None:
    hits = _call("find_by_scope", {"scope": "items:write"})["structuredContent"]
    assert {h["method"] for h in hits["results"]} == {"GET", "POST"}
    first = hits["results"][0]
    assert first["citation"]["portal_url"] and first["citation"]["note_path"]
    assert first["citation"]["version_no"] == 2
    diff = _call("diff_document", {"page_id": first["page_id"]})["structuredContent"]
    assert diff["evidence_available"] is True
    assert (diff["from_version"], diff["to_version"]) == (1, 2)
    assert "items:write" in diff["unified_diff"]
    assert diff["citations"][0]["page_id"] == first["page_id"]
    changes = _call("list_changes", {"q": "Items"})["structuredContent"]
    scope_changes = [i for i in changes["items"] if "items:write" in json.dumps(i["detail"])]
    assert scope_changes
    cited = {c["change_id"] for c in changes["citations"]}
    assert {i["id"] for i in scope_changes} <= cited


def test_other_lookups_cite_their_source(seeded: TestClient) -> None:
    found = _call("search_docs", {"query": "Create an item"})["structuredContent"]
    assert found["results"] and found["citations"][0]["note_path"]
    page_id = found["results"][0]["page_id"]
    doc = _call("get_document", {"page_id": page_id, "max_chars": 20})["structuredContent"]
    assert doc["truncated"] is True and len(doc["markdown"]) == 20
    endpoint = _call("get_endpoint", {"path": "/items", "method": "post"})["structuredContent"]
    assert [r["method"] for r in endpoint["results"]] == ["POST"]
    resolved = _call("resolve_url", {"url": found["results"][0]["citation"]["portal_url"]})
    assert page_id in {r["page_id"] for r in resolved["structuredContent"]["results"]}


def test_llms_files_are_deterministic_and_cite_documents(
    seeded: TestClient, tmp_path: Path
) -> None:
    one = build_llms(_store(), "aps")
    two = build_llms(_store(), "aps")
    assert one == two and set(one) == set(FILES)
    assert "[GET /items](https://api.example.com/" in one["llms.txt"]
    assert "items:write" in one["llms-full.txt"]
    assert one["llms-changes.txt"].count("\n- run ") >= 1
    for name in FILES:
        res = seeded.get(f"/api/registry/domains/aps/{name}")
        assert res.status_code == 200 and res.text == one[name]
    assert seeded.get("/api/registry/domains/nope/llms.txt").status_code == 404
    from apiripple.agent.llms import write_llms

    out = tmp_path / "out"
    first = {p.name: p.read_bytes() for p in write_llms(_store(), "aps", out)}
    second = {p.name: p.read_bytes() for p in write_llms(_store(), "aps", out)}
    assert first == second


def test_no_tool_opens_a_socket_and_no_llm_client_is_imported(
    seeded: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_a: Any, **_k: Any) -> None:
        raise AssertionError("a tool opened a network connection")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    for t in TOOLS:
        args = {"query": "x", "page_id": "x", "path": "/", "scope": "x", "url": "x"}
        keep = {k: v for k, v in args.items() if k in t.schema["properties"]}
        assert "isError" in _call(t.name, keep)
    assert handle_payload([{"jsonrpc": "2.0", "id": 1, "method": "ping"}], _store)
    build_llms(_store(), "aps")
    import sys

    for client in ("anthropic", "openai", "google.generativeai", "litellm", "langchain"):
        assert client not in sys.modules
