"""A9: Postman collection builder: storage and HTTP API (docs/plan/v4/37-postman-collections.md)."""

from __future__ import annotations

import json
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from apiripple.config import get_settings
from apiripple.parse.models import CodeSample, Parameter
from apiripple.postman.repo import PostmanRepo
from apiripple.store.db import Store
from tests.test_a9_postman import doc
from tests.test_openapi_v1 import _client

APS = "https://developer.api.autodesk.com"


class World:
    """A workspace with a few synced pages, and a way to move them on."""

    def __init__(self) -> None:
        self.store = Store(get_settings().db_path())
        self.run_id = self.store.start_run()
        self.versions: dict[str, int] = {}

    def add(self, model: dict[str, Any], *, kind: str = "http_reference") -> str:
        page_id = model["page_id"]
        self.versions[page_id] = self.versions.get(page_id, 0) + 1
        n = self.versions[page_id]
        self.store.record_page_version(
            page_id=page_id,
            page_key=f"pk-{page_id}",
            source_id=model["source_id"],
            content_hash=f"sha256:{page_id}:{n}",
            parser_version="2.0.0",
            model_json=model,
            normalized_hash=f"norm:{page_id}:{n}",
            run_id=self.run_id,
            markdown="# x",
            render_version="2.0.0",
            note_path=f"APS/{page_id}.md",
            kind=kind,
        )
        return page_id

    def remove(self, page_id: str) -> None:
        with self.store.connect() as conn:
            conn.execute(
                "UPDATE page_registry SET status = 'removed' WHERE page_id = ?", (page_id,)
            )


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    with _client(tmp_path, monkeypatch) as c:
        yield c


def seeded() -> World:
    world = World()
    world.add(
        doc(
            "list-items",
            uri=[Parameter(name="projectId", required=True)],
            scopes=("data:read",),
        )
    )
    world.add(
        doc(
            "create-item",
            method="POST",
            url=APS + "/data/v1/projects/{projectId}/items",
            body=[Parameter(name="name", param_type="string")],
            scopes=("data:write",),
            samples=[CodeSample(content='{"id": "1"}')],
        )
    )
    world.add(
        doc("get-token", method="POST", url=APS + "/authentication/v2/token", auth="app only")
    )
    guide = doc("a-guide")
    guide["kind"] = "guide"
    world.add(guide, kind="guide")
    return world


def spec(*page_ids: str, name: str = "Mine", **extra: Any) -> dict[str, Any]:
    return {"name": name, "items": [{"page_id": p} for p in page_ids], **extra}


# -- catalogue --------------------------------------------------------------------------------


def test_catalogue_lists_only_http_endpoints_and_filters(client: TestClient) -> None:
    seeded()
    everything = client.get("/api/postman/endpoints").json()
    assert everything["total"] == 3
    assert {i["page_id"] for i in everything["items"]} == {"list-items", "create-item", "get-token"}
    row = next(i for i in everything["items"] if i["page_id"] == "create-item")
    assert row["method"] == "POST" and row["scopes"] == ["data:write"]
    assert row["path"].endswith("/projects/{projectId}/items") and row["api_title"]

    def ids(**params: Any) -> set[str]:
        return {
            i["page_id"]
            for i in client.get("/api/postman/endpoints", params=params).json()["items"]
        }

    assert ids(method="post") == {"create-item", "get-token"}
    assert ids(auth="app only") == {"get-token"}
    assert ids(q="TOKEN") == {"get-token"}
    assert ids(q="projects/{projectid}") == {"list-items", "create-item"}
    assert ids(source_id="dm_v1") == {"list-items", "create-item", "get-token"}
    assert ids(source_id="nope") == set()
    assert ids(q="100%") == set()  # a LIKE wildcard is data, not a pattern


def test_catalogue_pages_and_leaves_out_removed_pages(client: TestClient) -> None:
    world = seeded()
    page = client.get("/api/postman/endpoints", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 1 and page["offset"] == 2
    world.remove("get-token")
    assert client.get("/api/postman/endpoints").json()["total"] == 2
    assert client.get("/api/postman/endpoints", params={"limit": 0}).status_code == 422


# -- definitions ------------------------------------------------------------------------------


def test_create_read_list_replace_delete(client: TestClient) -> None:
    seeded()
    created = client.post(
        "/api/postman/collections",
        json=spec(
            "list-items",
            "create-item",
            description="For the team",
            folder_strategy="by_api",
            variables=[{"name": "projectId", "value": "b.123"}],
        ),
    )
    assert created.status_code == 201
    body = created.json()
    cid = body["id"]
    assert body["name"] == "Mine" and body["folder_strategy"] == "by_api"
    assert [i["page_id"] for i in body["items"]] == ["list-items", "create-item"]
    assert body["variables"][0]["value"] == "b.123"
    assert body["pages"]["list-items"]["method"] == "GET"
    assert all(i["state"] == "ok" for i in body["items"])

    listed = client.get("/api/postman/collections").json()["items"]
    assert [(c["name"], c["items"], c["changed"], c["missing"]) for c in listed] == [
        ("Mine", 2, 0, 0)
    ]

    replaced = client.put(
        f"/api/postman/collections/{cid}",
        json=spec("create-item", "get-token", name="Renamed", auth="2lo"),
    )
    assert replaced.status_code == 200
    assert replaced.json()["name"] == "Renamed" and replaced.json()["auth"] == "2lo"
    assert [i["page_id"] for i in replaced.json()["items"]] == ["create-item", "get-token"]

    assert client.delete(f"/api/postman/collections/{cid}").status_code == 204
    assert client.get(f"/api/postman/collections/{cid}").status_code == 404
    assert client.delete(f"/api/postman/collections/{cid}").status_code == 404
    assert client.put(f"/api/postman/collections/{cid}", json=spec("get-token")).status_code == 404


def test_a_name_is_unique_ignoring_case_on_create_and_replace(client: TestClient) -> None:
    seeded()
    first = client.post("/api/postman/collections", json=spec("list-items", name="Alpha")).json()[
        "id"
    ]
    assert (
        client.post("/api/postman/collections", json=spec("list-items", name="ALPHA")).status_code
        == 409
    )
    other = client.post("/api/postman/collections", json=spec("list-items", name="Beta")).json()[
        "id"
    ]
    assert (
        client.put(
            f"/api/postman/collections/{other}", json=spec("list-items", name="alpha")
        ).status_code
        == 409
    )
    assert (
        client.put(
            f"/api/postman/collections/{first}", json=spec("list-items", name="alpha")
        ).status_code
        == 200
    )


def test_bad_definitions_are_refused_with_a_reason(client: TestClient) -> None:
    seeded()
    secret = client.post(
        "/api/postman/collections",
        json=spec("list-items", variables=[{"name": "client_secret", "value": "hunter2"}]),
    )
    assert secret.status_code == 422 and "hunter2" not in secret.text
    assert (
        client.post("/api/postman/collections", json=spec("list-items", "list-items")).status_code
        == 422
    )
    assert (
        client.post("/api/postman/collections", json={"name": "  ", "items": []}).status_code == 422
    )
    too_many = {"name": "Big", "items": [{"page_id": f"p{i}"} for i in range(1001)]}
    assert client.post("/api/postman/collections", json=too_many).status_code == 422
    assert client.get("/api/postman/collections").json()["items"] == []


def test_secret_values_are_not_stored(client: TestClient) -> None:
    seeded()
    client.post(
        "/api/postman/collections",
        json=spec("list-items", variables=[{"name": "client_id", "value": "abc"}]),
    )
    with Store(get_settings().db_path()).connect() as conn:
        stored = conn.execute("SELECT settings_json FROM postman_collections").fetchone()[0]
    assert json.loads(stored)["variables"] == [
        {"name": "client_id", "value": "abc", "secret": False, "description": "", "rename_to": None}
    ]


# -- preview and export -----------------------------------------------------------------------


def test_preview_builds_without_saving(client: TestClient) -> None:
    seeded()
    out = client.post(
        "/api/postman/preview", json={"spec": spec("list-items", "create-item", "get-token")}
    )
    assert out.status_code == 200
    body = out.json()
    assert body["summary"]["requests"] == 3 and body["summary"]["auth_mode"] == "mixed"
    assert body["collection"]["info"]["name"] == "Mine"
    assert {v["key"] for v in body["environment"]["values"]} >= {
        "base_url",
        "client_id",
        "projectId",
    }
    assert any("both user" in w for w in body["warnings"])
    assert body["summary"]["variables"][0]["name"] == "base_url"
    assert client.get("/api/postman/collections").json()["items"] == []


def test_preview_reports_a_build_problem_and_missing_pages(client: TestClient) -> None:
    seeded()
    empty = client.post("/api/postman/preview", json={"spec": spec("nope")})
    assert empty.status_code == 422
    assert empty.json()["detail"]["problems"] == ["Select at least one HTTP endpoint"]
    clash = client.post(
        "/api/postman/preview",
        json={
            "spec": spec(
                "list-items",
                variables=[
                    {"name": "client_id", "rename_to": "client_secret"},
                ],
            )
        },
    )
    assert clash.status_code == 422 and "would both be named" in clash.json()["detail"]["message"]
    some = client.post("/api/postman/preview", json={"spec": spec("list-items", "nope")}).json()
    assert some["missing"] == ["nope"]


def test_export_downloads_each_part_and_the_zip(client: TestClient) -> None:
    seeded()
    cid = client.post(
        "/api/postman/collections", json=spec("list-items", "create-item", name="Team items")
    ).json()["id"]
    url = f"/api/postman/collections/{cid}/export"

    zipped = client.get(url)
    assert zipped.status_code == 200 and zipped.headers["content-type"] == "application/zip"
    assert 'filename="team-items.postman.zip"' in zipped.headers["content-disposition"]
    archive = zipfile.ZipFile(BytesIO(zipped.content))
    assert archive.namelist() == [
        "team-items.postman_collection.json",
        "team-items.postman_environment.json",
    ]

    collection = client.get(url, params={"part": "collection"})
    assert (
        'filename="team-items.postman_collection.json"' in collection.headers["content-disposition"]
    )
    assert collection.json() == json.loads(archive.read(archive.namelist()[0]))
    environment = client.get(url, params={"part": "environment"}).json()
    assert environment["_postman_variable_scope"] == "environment"
    assert client.get(url, params={"part": "bogus"}).status_code == 422

    # Same selection, same bytes, and the ids come from the saved collection.
    assert client.get(url).content == zipped.content
    preview = client.post(
        "/api/postman/preview",
        json={"spec": spec("list-items", "create-item", name="Team items"), "collection_id": cid},
    ).json()
    assert preview["collection"] == collection.json()


def test_export_failures_do_not_mark_anything_exported(client: TestClient) -> None:
    world = seeded()
    cid = client.post("/api/postman/collections", json=spec("get-token")).json()["id"]
    world.remove("get-token")
    assert client.get(f"/api/postman/collections/{cid}/export").status_code == 422
    assert (
        client.get(f"/api/postman/collections/{cid}/export", params={"part": "zip"}).status_code
        == 422
    )
    assert client.get("/api/postman/collections").json()["items"][0]["missing"] == 1
    assert client.get("/api/postman/collections/999/export").status_code == 404


def test_changed_and_missing_are_reported_after_a_resync(client: TestClient) -> None:
    world = seeded()
    cid = client.post(
        "/api/postman/collections", json=spec("list-items", "create-item", "get-token")
    ).json()["id"]
    url = f"/api/postman/collections/{cid}"

    def states() -> dict[str, str]:
        return {i["page_id"]: i["state"] for i in client.get(url).json()["items"]}

    assert states() == {"list-items": "ok", "create-item": "ok", "get-token": "ok"}
    assert client.get(url + "/export").status_code == 200
    assert client.get(url).json()["last_exported_at"] is not None
    assert set(states().values()) == {"ok"}

    world.add(doc("list-items", uri=[Parameter(name="projectId"), Parameter(name="cursor")]))
    world.remove("get-token")
    assert states() == {"list-items": "changed", "create-item": "ok", "get-token": "missing"}
    row = client.get("/api/postman/collections").json()["items"][0]
    assert (row["changed"], row["missing"]) == (1, 1)

    # Exporting again leaves out the missing page, says so, and clears "changed".
    out = client.get(url + "/export", params={"part": "collection"})
    assert out.status_code == 200 and out.headers["x-postman-warnings"] != "0"
    assert states()["list-items"] == "ok" and states()["get-token"] == "missing"

    # An edit keeps the version an unchanged page was exported at.
    world.add(
        doc("create-item", method="POST", body=[Parameter(name="name"), Parameter(name="tag")])
    )
    assert states()["create-item"] == "changed"
    client.put(url, json=spec("create-item", "list-items", name="Mine"))
    assert states() == {"create-item": "changed", "list-items": "ok"}


def test_a_page_never_exported_is_not_reported_as_changed(client: TestClient) -> None:
    world = seeded()
    cid = client.post("/api/postman/collections", json=spec("list-items")).json()["id"]
    world.add(doc("list-items", uri=[Parameter(name="projectId"), Parameter(name="cursor")]))
    assert client.get(f"/api/postman/collections/{cid}").json()["items"][0]["state"] == "ok"


# -- the v1 alias and the schema --------------------------------------------------------------


def test_v1_alias_and_openapi_schema_cover_the_routes(client: TestClient) -> None:
    seeded()
    assert client.get("/api/v1/postman/endpoints").json()["total"] == 3
    assert client.post("/api/v1/postman/collections", json=spec("list-items")).status_code == 201
    assert len(client.get("/api/v1/postman/collections").json()["items"]) == 1
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/postman/endpoints",
        "/api/postman/collections",
        "/api/postman/collections/{collection_id}",
        "/api/postman/collections/{collection_id}/export",
        "/api/postman/preview",
        "/api/v1/postman/preview",
    ):
        assert path in paths, path


def test_the_migration_is_applied_once_and_is_safe_to_rerun(tmp_path: Path) -> None:
    store = Store(tmp_path / "t.db")
    store.init_schema()
    store.init_schema()
    with store.connect() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        applied = [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY 1")]
    assert {"postman_collections", "postman_collection_items"} <= tables
    assert applied.count(9) == 1


# -- pages stored before the export-only fields existed -----------------------------------------


def test_an_unchanged_page_gains_the_export_only_fields_but_nothing_else_is_rewritten(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / "t.db")
    store.init_schema()
    run_id = store.start_run()
    old = doc("op", url="/items", server_urls=[], request_example="")
    new = json.loads(json.dumps(old))
    new["endpoint"]["server_urls"] = ["https://api.example.com/v1"]
    new["endpoint"]["uri_parameters"] = [
        {**p, "location": "path"} for p in new["endpoint"]["uri_parameters"]
    ]

    def record(model: dict[str, Any]) -> int | None:
        return store.record_page_version(
            page_id="op",
            page_key="pk-op",
            source_id="dm_v1",
            content_hash="sha256:same",
            parser_version="2.0.0",
            model_json=model,
            normalized_hash="norm-same",  # the hash ignores the export-only fields
            run_id=run_id,
            markdown="# x",
            render_version="2.0.0",
            note_path="APS/op.md",
            kind="http_reference",
        )

    assert record(old) is not None
    assert record(new) is None  # unchanged: no new version
    assert PostmanRepo(store).documents(["op"])["op"]["endpoint"]["server_urls"] == [
        "https://api.example.com/v1"
    ]

    # A real difference under the same normalized hash is not written by this path.
    other = json.loads(json.dumps(new))
    other["display_name"] = "Something else"
    assert record(other) is None
    assert PostmanRepo(store).documents(["op"])["op"]["display_name"] != "Something else"


def test_pass_ids_setting_is_saved_previewed_and_exported(client: TestClient) -> None:
    world = World()
    world.add(
        doc(
            "hubs",
            url=APS + "/project/v1/hubs",
            samples=[CodeSample(content='{"data": [{"id": "b.1"}]}')],
        )
    )
    world.add(doc("projects", url=APS + "/project/v1/hubs/{hubId}/projects"))
    body = spec("hubs", "projects", chain_ids=True)
    created = client.post("/api/postman/collections", json=body).json()
    assert created["chain_ids"] is True
    cid = created["id"]
    preview = client.post("/api/postman/preview", json={"spec": body, "collection_id": cid}).json()
    assert preview["summary"]["chained"] == [{"request": "GET hubs", "variable": "hubId"}]
    exported = client.get(f"/api/postman/collections/{cid}/export", params={"part": "collection"})
    assert "pm.environment.set" in exported.text
    off = client.put(f"/api/postman/collections/{cid}", json=spec("hubs", "projects")).json()
    assert off["chain_ids"] is False
    assert (
        "pm.environment.set"
        not in client.get(
            f"/api/postman/collections/{cid}/export", params={"part": "collection"}
        ).text
    )


# -- the notification event ---------------------------------------------------------------------


def test_a_collection_that_fell_behind_is_reported_once_per_state(client: TestClient) -> None:
    from apiripple.intel.events import check_postman_collections, run_intel_checks

    world = seeded()
    cid = client.post(
        "/api/postman/collections", json=spec("list-items", "create-item", name="Team")
    ).json()["id"]
    url = f"/api/postman/collections/{cid}"
    assert check_postman_collections(world.store) == []  # nothing exported, nothing to report
    assert client.get(url + "/export").status_code == 200
    assert check_postman_collections(world.store) == []  # up to date

    world.add(doc("list-items", uri=[Parameter(name="projectId"), Parameter(name="cursor")]))
    assert check_postman_collections(world.store) == [cid]
    assert check_postman_collections(world.store) == []  # same state: not sent again
    assert run_intel_checks(world.store)["postman"] == []

    with world.store.connect() as conn:
        rows = conn.execute(
            "SELECT payload_json FROM notify_events WHERE event_type = 'postman.collection_changed'"
        ).fetchall()
    assert len(rows) == 1
    payload = json.loads(rows[0][0])
    assert payload["collection_id"] == cid and payload["changed"] == 1 and payload["missing"] == 0
    assert "1 changed" in payload["message"] and "Team" in payload["message"]

    world.remove("create-item")  # a different state: reported again
    assert check_postman_collections(world.store) == [cid]

    assert client.get(url + "/export").status_code == 200  # the download catches up on the change
    # One page is still gone, which is a new state (no longer "1 changed"): reported once.
    assert check_postman_collections(world.store) == [cid]
    assert check_postman_collections(world.store) == []
    client.put(url, json=spec("list-items", name="Team"))  # dropping the missing page clears it
    assert check_postman_collections(world.store) == []
    world.add(doc("list-items", uri=[Parameter(name="projectId")]))  # changes again later
    assert check_postman_collections(world.store) == [cid]


# -- the MCP tool -------------------------------------------------------------------------------


def test_the_mcp_tool_builds_a_collection_saves_nothing_and_explains_bad_input(
    client: TestClient,
) -> None:
    from apiripple.agent.mcp import handle_message

    world = seeded()

    def call(arguments: dict[str, Any]) -> dict[str, Any]:
        reply = handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "build_postman_collection", "arguments": arguments},
            },
            lambda: world.store,
        )
        assert reply is not None
        return reply["result"]

    ok = call({"page_ids": ["list-items", "create-item"], "name": "Agent", "chain_ids": True})
    assert ok["isError"] is False
    data = ok["structuredContent"]
    assert data["collection"]["info"]["name"] == "Agent"
    assert data["summary"]["requests"] == 2 and "variables" not in data["summary"]
    assert data["environment"]["_postman_variable_scope"] == "environment"
    assert client.get("/api/postman/collections").json()["items"] == []  # read-only

    def message(arguments: dict[str, Any]) -> str:
        result = call(arguments)
        assert result["isError"] is True
        return result["content"][0]["text"]

    assert "1 to 100" in message({"page_ids": [], "name": "x"})
    assert "at least one" in message({"page_ids": ["nope"], "name": "x"})
    assert message({"page_ids": ["list-items"], "name": "x", "auth": "weird"})
    assert "page id strings" in message({"page_ids": [1], "name": "x"})
    assert "name is required" in message({"page_ids": ["list-items"]})
