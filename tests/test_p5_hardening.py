from __future__ import annotations

import os
from pathlib import Path

import networkx as nx

from apiripple.config import Settings
from apiripple.ontology.export import export_graphml
from apiripple.ontology.project import GraphBuilder
from apiripple.parse.models import HttpEndpoint, PageDocument, PageKind, Parameter
from apiripple.store.db import Store
from apiripple.sync_lock import release_sync_lock, try_acquire_sync_lock
from apiripple.vault.emit import MANAGED_VAULT_TOPLEVEL, merge_managed_vault, vault_relative_path


def test_nested_parameter_parent_not_clobbered() -> None:
    builder = GraphBuilder(index={})
    params = [
        Parameter(name="A", param_type="object", parent_path=""),
        Parameter(name="b", param_type="string", parent_path="A"),
        Parameter(name="C", param_type="string", parent_path="A"),
    ]
    parent_eid = "ep:test"
    builder._project_parameters(parent_eid, "pk", params, "query")
    has_field = [e for e in builder.edges.values() if e[0] == "HAS_FIELD"]
    assert len(has_field) == 2
    assert len({e[1] for e in has_field}) == 1


def test_merge_managed_vault_preserves_obsidian(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    (vault / ".obsidian").mkdir()
    (vault / "notes.md").write_text("user", encoding="utf-8")
    staging.mkdir()
    (staging / "APS" / "api").mkdir(parents=True)
    (staging / "APS" / "api" / "page.md").write_text("synced", encoding="utf-8")
    merge_managed_vault(staging, vault)
    assert (vault / ".obsidian").is_dir()
    assert (vault / "notes.md").read_text(encoding="utf-8") == "user"
    assert (vault / "APS" / "api" / "page.md").read_text(encoding="utf-8") == "synced"


def test_vault_path_strips_dotdot() -> None:
    doc = PageDocument(
        source_id="s",
        api_name="a",
        api_title="API",
        display_name="..evil..",
        url_path="/x",
        kind=PageKind.GUIDE,
        breadcrumb=["..", "ok"],
        portal_url="https://example.com/",
        cdn_source="c",
        content_hash="h",
        endpoint=None,
    )
    rel = vault_relative_path(doc)
    assert ".." not in rel.parts


def test_export_graphml_reads_back(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    store = Store(data / "state.db")
    store.init_schema()
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO entities (id, entity_type, label, page_key, props_json, first_seen, last_changed) "
            "VALUES ('e1', 'Api', 'My API', NULL, '{\"extra\": \"x\"}', 't', 't')"
        )
    out = tmp_path / "g.graphml"
    settings = Settings(data_dir=data)
    export_graphml(out, settings=settings)
    g = nx.read_graphml(out)
    assert "e1" in g.nodes


def test_sync_lock_acquire_release(tmp_path: Path) -> None:
    store = Store(tmp_path / "t.db")
    store.init_schema()
    ok, _ = try_acquire_sync_lock(store, os.getpid())
    assert ok
    ok2, msg = try_acquire_sync_lock(store, 999_999)
    assert not ok2
    assert msg
    release_sync_lock(store, os.getpid())
    ok3, _ = try_acquire_sync_lock(store, os.getpid())
    assert ok3


def test_managed_dirs_constant() -> None:
    assert "APS" in MANAGED_VAULT_TOPLEVEL
