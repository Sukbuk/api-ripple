"""A3: per-source runs, locks, publish isolation, the quality gate and missing confirmation."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest

from apiripple.adapters.base import SourceContext
from apiripple.adapters.registry import get_adapter
from apiripple.config import Settings
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy, FetchPolicyError
from apiripple.pipeline.notes import NoteBatch, UnsafeNotePath
from apiripple.pipeline.source_run import (
    RunOptions,
    evaluate_gate,
    redact,
    run_source,
)
from apiripple.pipeline.sync_service import SyncService
from apiripple.registry.policy import CEILINGS, effective_policy
from apiripple.registry.repo import RegistryRepo
from apiripple.registry.spec import load_source_spec
from apiripple.registry.state import SourceStateRepo
from apiripple.sinks.base import PublishScope, PublishScopeError
from apiripple.sinks.registry import default_sink
from apiripple.store.db import Store
from apiripple.sync_lock import (
    SourceBusyError,
    active_source_locks,
    release_source_lock,
    try_acquire_source_lock,
)
from tests.golden.harness import load_manifest
from tests.helpers.golden_env import corpus_settings

ACC = "golden_acc"
DATA = "fdxgraph_v1"
ACC_ROOT = "APS/Autodesk Construction Cloud APIs"
DATA_ROOT = "APS/Data Exchange GraphQL"
TESTS = Path(__file__).resolve().parent


class Upstream:
    """A mock CDN whose TOCs and pages can be changed between runs."""

    def __init__(self) -> None:
        manifest = load_manifest()
        self.etag = 'W/"a3"'
        self.html = {
            suffix: (TESTS / rel).read_bytes()
            for suffix, rel in manifest["html_by_cdn_suffix"].items()
        }
        self.toc: dict[str, dict[str, Any] | None] = {
            s["id"]: json.loads((TESTS / s["toc"]).read_text(encoding="utf-8"))
            for s in manifest["sources"]
        }
        self.fail_pages: set[str] = set()
        self.changed_pages: set[str] = set()
        # TOCs served once, before ``toc``; pages under ``stale_prefix`` 404.
        self.toc_queue: dict[str, list[dict[str, Any]]] = {}
        self.stale_prefix = "build-0"

    def drop_page(self, source_id: str, suffix: str) -> None:
        toc = self.toc[source_id]
        assert toc is not None

        def prune(node: dict[str, Any]) -> None:
            kept = [c for c in node.get("children") or []]
            node["children"] = [c for c in kept if not str(c.get("source", "")).endswith(suffix)]
            for child in node["children"]:
                prune(child)

        prune(toc)

    def transport(self) -> httpx.MockTransport:
        async def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path.endswith(".json"):
                source_id = path.rsplit("/", 1)[-1].removesuffix(".json")
                queued = self.toc_queue.get(source_id)
                if queued:
                    return httpx.Response(200, content=json.dumps(queued.pop(0)).encode("utf-8"))
                toc = self.toc.get(source_id)
                if toc is None:
                    return httpx.Response(503)
                return httpx.Response(200, content=json.dumps(toc).encode("utf-8"))
            if self.stale_prefix in path:
                return httpx.Response(404, text="moved")
            for suffix, body in self.html.items():
                if suffix not in path:
                    continue
                if suffix in self.fail_pages:
                    return httpx.Response(500, text="upstream error")
                if suffix in self.changed_pages:
                    return httpx.Response(
                        200,
                        content=body + b"\n<p>Changed upstream.</p>",
                        headers={"etag": 'W/"changed"'},
                    )
                if request.headers.get("if-none-match") == self.etag:
                    return httpx.Response(304, headers={"etag": self.etag})
                return httpx.Response(200, content=body, headers={"etag": self.etag})
            return httpx.Response(404, text="unmocked")

        return httpx.MockTransport(handler)

    def client(self, settings: Settings) -> FetchClient:
        return FetchClient(
            user_agent=settings.user_agent,
            policy=FetchPolicy.unrestricted_for_tests(),
            max_concurrency=4,
            requests_per_second=200.0,
            max_retries=0,
            transport=self.transport(),
        )


def tree_hashes(vault: Path, root: str) -> dict[str, str]:
    base = vault / root
    if not base.is_dir():
        return {}
    return {
        p.relative_to(vault).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(base.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Settings, Upstream]:
    return corpus_settings(tmp_path, monkeypatch), Upstream()


async def sync(settings: Settings, up: Upstream, **kwargs: Any) -> int:
    client = up.client(settings)
    try:
        return await SyncService().run(settings=settings, fetch_client=client, **kwargs)
    finally:
        await client.aclose()


def runs(settings: Settings) -> list[dict[str, Any]]:
    with Store(settings.db_path()).connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM runs ORDER BY id")]


# -- A3.1: per-source runs, snapshot, locks ---------------------------------------------------


@pytest.mark.asyncio
async def test_each_source_is_its_own_run_with_a_config_snapshot(env) -> None:
    settings, up = env
    assert await sync(settings, up, trigger="scheduled") == 0
    rows = runs(settings)
    assert sorted(r["source_id"] for r in rows) == sorted([ACC, DATA])
    for row in rows:
        assert row["trigger"] == "scheduled"
        assert row["adapter_version"] == get_adapter("aps_toc").version
        snap = json.loads(row["config_json"])
        assert snap["source"]["id"] == row["source_id"]
        assert snap["source"]["vault_root"].startswith("APS/")
        assert snap["policy"]["success_threshold"]["origin"] == "global"
        assert json.loads(row["summary_json"])["published"] is True
    state = SourceStateRepo(Store(settings.db_path())).get(ACC)
    assert state["last_run_id"] and state["last_publish_at"] and state["last_success_at"]


def test_config_snapshot_redacts_credentials() -> None:
    assert redact({"a": {"api_token": "x", "keep": 1}, "b": [{"password": "p"}]}) == {
        "a": {"api_token": "***", "keep": 1},
        "b": [{"password": "***"}],
    }


@pytest.mark.asyncio
async def test_second_run_of_a_busy_source_is_refused_with_the_active_run(env) -> None:
    settings, up = env
    store = Store(settings.db_path())
    store.init_schema()
    assert await sync(settings, up) == 0
    ok, _ = try_acquire_source_lock(store, ACC, os.getpid(), "other")
    assert ok
    from apiripple.sync_lock import update_source_lock

    update_source_lock(store, ACC, "other", run_id=77)
    client = up.client(settings)
    try:
        with pytest.raises(SourceBusyError) as err:
            await run_source(store, settings, ACC, RunOptions(fetch_client=client))
        assert err.value.active_run_id == 77 and err.value.code == "SOURCE_BUSY"
        # The other source is unaffected, and the busy one is skipped rather than failing the batch.
        code = await SyncService().run(settings=settings, fetch_client=client)
        assert code == 0
    finally:
        await client.aclose()
        release_source_lock(store, ACC, "other")
    assert ACC not in active_source_locks(store)


@pytest.mark.asyncio
async def test_lock_is_released_after_a_failed_run(env) -> None:
    settings, up = env
    up.toc[ACC] = None
    assert await sync(settings, up, source_filter=[ACC]) == 1
    assert active_source_locks(Store(settings.db_path())) == {}


@pytest.mark.asyncio
async def test_disabled_domain_or_source_is_not_run(env) -> None:
    settings, up = env
    store = Store(settings.db_path())
    store.init_schema()
    assert await sync(settings, up) == 0
    repo = RegistryRepo(store)
    repo.update_source(DATA, repo.require_source(DATA)["revision"], {"enabled": False})
    before = len(runs(settings))
    assert await sync(settings, up) == 0
    new = runs(settings)[before:]
    assert [r["source_id"] for r in new] == [ACC]
    assert await sync(settings, up, source_filter=[DATA]) == 1  # nothing eligible


# -- A3.2: per-source publish, no staging -------------------------------------------------------


@pytest.mark.asyncio
async def test_no_staging_folder_is_created_or_needed(env) -> None:
    settings, up = env
    assert await sync(settings, up) == 0
    staging = settings.resolved_staging_dir()
    assert [p for p in staging.rglob("*") if p.is_file() and p.name != ".apiripple-owned"] == []
    assert not (settings.resolved_vault_dir() / ".tas-sync-staging").exists()
    with pytest.raises(ImportError):
        from apiripple.vault.emit import atomic_swap_staging  # noqa: F401
    with pytest.raises(ImportError):
        from apiripple.vault.emit import merge_managed_vault  # noqa: F401


@pytest.mark.asyncio
async def test_publish_failure_in_one_source_leaves_the_other_hash_identical(
    env, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, up = env
    vault = settings.resolved_vault_dir()
    assert await sync(settings, up) == 0
    # Give A two notes to rewrite, then make the second write fail.
    acc_notes = [p for p in (vault / ACC_ROOT).rglob("*.md")]
    assert len(acc_notes) == 3
    for gone in acc_notes[:2]:
        gone.unlink()
    acc_before = tree_hashes(vault, ACC_ROOT)
    data_before = tree_hashes(vault, DATA_ROOT)

    import apiripple.vault.writer as writer

    real = writer._atomic_write
    calls = {"n": 0}

    def flaky(path: Path, content: str) -> None:
        if ACC_ROOT.split("/")[1] in path.as_posix():
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("disk full (injected)")
        real(path, content)

    monkeypatch.setattr(writer, "_atomic_write", flaky)
    code = await sync(settings, up)
    assert code == 1
    assert tree_hashes(vault, DATA_ROOT) == data_before
    assert tree_hashes(vault, ACC_ROOT) == acc_before  # rolled back, including the first write
    by_source = {r["source_id"]: r for r in runs(settings)[-2:]}
    assert by_source[ACC]["status"] == "failed"
    assert "rolled back" in json.loads(by_source[ACC]["summary_json"])["gate"]
    assert by_source[DATA]["status"] == "success"
    latest = sorted((settings.resolved_data_dir() / "backups" / "publish" / ACC).iterdir())[-1]
    touched = latest / "touched.json"
    assert json.loads(touched.read_text(encoding="utf-8"))["outcome"] == "rolled_back"

    # With the fault gone the same source heals on the next run.
    monkeypatch.setattr(writer, "_atomic_write", real)
    assert await sync(settings, up) == 0
    assert len(tree_hashes(vault, ACC_ROOT)) == 3


@pytest.mark.asyncio
async def test_below_threshold_run_leaves_the_subtree_byte_identical(env) -> None:
    settings, up = env
    vault = settings.resolved_vault_dir()
    assert await sync(settings, up) == 0
    acc_before = tree_hashes(vault, ACC_ROOT)
    up.fail_pages = {"getting-started.html", "2025-10.html"}
    up.changed_pages = {"assets-batch-create-POST-v2.html"}  # would be written if published
    assert await sync(settings, up, source_filter=[ACC]) == 1
    assert tree_hashes(vault, ACC_ROOT) == acc_before
    last = runs(settings)[-1]
    summary = json.loads(last["summary_json"])
    assert last["status"] == "failed" and summary["published"] is False
    assert "below" in summary["gate"]
    # Once upstream recovers the change is published.
    up.fail_pages = set()
    assert await sync(settings, up, source_filter=[ACC]) == 0
    assert tree_hashes(vault, ACC_ROOT) != acc_before


@pytest.mark.asyncio
async def test_registry_decides_the_folder_not_the_config_title(env) -> None:
    """A source whose subfolder differs from its title writes there, and scoped runs agree."""
    settings, up = env
    store = Store(settings.db_path())
    store.init_schema()
    from apiripple.config import load_sources
    from apiripple.registry.importer import import_aps_sources

    import_aps_sources(store, load_sources(settings))
    repo = RegistryRepo(store)
    repo.create_source(
        "extra_v1",
        "aps",
        "Extra APIs",
        "aps_toc",
        "Renamed Folder",
        adapter_config=repo.require_source(DATA)["adapter_config"],
        allowed_hosts=repo.require_source(DATA)["allowed_hosts"],
        enabled=True,
    )
    repo.add_target("extra_v1", "toc", "https://cdn.example.com/bPlouYTd/extra_v1.json")
    up.toc["extra_v1"] = up.toc[DATA]
    assert await sync(settings, up, source_filter=["extra_v1"]) == 0
    vault = settings.resolved_vault_dir()
    assert tree_hashes(vault, "APS/Renamed Folder")
    assert not (vault / DATA_ROOT).exists()
    pages = store.source_page_states("extra_v1")
    assert pages and all(pid.startswith("extra_v1:") for pid in pages)


def test_sink_rejects_notes_outside_the_source_folder(tmp_path: Path) -> None:
    store = Store(tmp_path / "s.db")
    store.init_schema()
    vault = tmp_path / "vault"
    vault.mkdir()
    batch = NoteBatch()
    batch.put("APS/Mine/ok.md", "---\npage_id: a:1\n---\n\n# ok\n")
    batch.put("APS/Theirs/stray.md", "---\npage_id: b:1\n---\n\n# stray\n")
    with pytest.raises(PublishScopeError):
        default_sink().plan(
            batch,
            vault,
            store,
            PublishScope("a", "APS/Mine"),
            seen_ids={"a:1"},
            confirmed_missing=set(),
        )
    assert not any(vault.rglob("*.md"))


def test_note_paths_cannot_escape_the_vault() -> None:
    batch = NoteBatch()
    for bad in ("../x.md", "/abs.md", "a/../../x.md", "C:/x.md", ""):
        with pytest.raises(UnsafeNotePath):
            batch.put(bad, "x")


def test_sink_keeps_user_files_other_sources_and_history(tmp_path: Path) -> None:
    store = Store(tmp_path / "s.db")
    store.init_schema()
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / "notes.md").write_text("user", encoding="utf-8")
    (vault / "APS" / "API A").mkdir(parents=True)
    (vault / "APS" / "API A" / "keep.md").write_text("stay", encoding="utf-8")
    (vault / "_Changes").mkdir()
    (vault / "_Changes" / "2026-01-01 Digest.md").write_text("history", encoding="utf-8")
    batch = NoteBatch()
    batch.put("APS/API B/new.md", "---\npage_id: b:1\n---\n\n# new\n")
    batch.put("_Changes/2026-01-02 Digest.md", "new run")
    sink = default_sink()
    scope = PublishScope("b", "APS/API B")
    plan = sink.plan(batch, vault, store, scope, seen_ids={"b:1"}, confirmed_missing=set())
    result = sink.apply(
        plan, batch, vault, store, scope, run_id=1, backup_root=tmp_path / "bk" / "run-00000001"
    )
    assert result.shared_written == 1
    assert (vault / ".obsidian").is_dir()
    assert (vault / "notes.md").read_text(encoding="utf-8") == "user"
    assert (vault / "APS" / "API A" / "keep.md").read_text(encoding="utf-8") == "stay"
    assert (vault / "_Changes" / "2026-01-01 Digest.md").read_text(encoding="utf-8") == "history"
    assert (vault / "_Changes" / "2026-01-02 Digest.md").read_text(encoding="utf-8") == "new run"
    assert (vault / "APS" / "API B" / "new.md").is_file()


@pytest.mark.asyncio
async def test_a_page_that_moved_is_found_again_through_the_run_client(env) -> None:
    """A 404 re-reads the TOC with the run's own client and retries at the new path."""
    settings, up = env
    stale = json.loads(json.dumps(up.toc[ACC]).replace("build-1", up.stale_prefix))
    up.toc_queue[ACC] = [stale]
    assert await sync(settings, up, source_filter=[ACC]) == 0
    last = runs(settings)[-1]
    assert (last["pages_ok"], last["pages_failed"]) == (3, 0)
    assert len(tree_hashes(settings.resolved_vault_dir(), ACC_ROOT)) == 3


# -- A3.3: missing-document confirmation --------------------------------------------------------


def _archived(vault: Path) -> list[str]:
    base = vault / "_Archive"
    return sorted(p.name for p in base.rglob("*.md")) if base.is_dir() else []


@pytest.mark.asyncio
async def test_a_missing_page_is_archived_only_after_two_healthy_discoveries(env) -> None:
    settings, up = env
    vault = settings.resolved_vault_dir()
    store = Store(settings.db_path())
    assert await sync(settings, up, source_filter=[ACC]) == 0
    gone = vault / ACC_ROOT / "Developer's Guide" / "Getting Started.md"
    assert gone.is_file()

    up.drop_page(ACC, "getting-started.html")
    assert await sync(settings, up, source_filter=[ACC]) == 0
    assert gone.is_file() and _archived(vault) == []  # flagged, not removed
    flagged = store.source_page_states(ACC)
    assert sum(v is not None for v in flagged.values()) == 1

    assert await sync(settings, up, source_filter=[ACC]) == 0
    assert not gone.exists()
    assert _archived(vault) == ["Getting Started.md"]
    assert "status: removed" in next((vault / "_Archive").rglob("Getting Started.md")).read_text(
        encoding="utf-8"
    )


@pytest.mark.asyncio
async def test_failed_discovery_between_runs_never_removes_and_restarts_confirmation(env) -> None:
    settings, up = env
    vault = settings.resolved_vault_dir()
    store = Store(settings.db_path())
    assert await sync(settings, up, source_filter=[ACC]) == 0
    original = up.toc[ACC]
    up.drop_page(ACC, "getting-started.html")
    assert await sync(settings, up, source_filter=[ACC]) == 0  # flagged

    up.toc[ACC] = None  # the TOC is down
    assert await sync(settings, up, source_filter=[ACC]) == 1
    assert _archived(vault) == []
    assert all(v is None for v in store.source_page_states(ACC).values())  # confirmation reset
    assert SourceStateRepo(store).get(ACC)["consecutive_healthy_discoveries"] == 0

    up.toc[ACC] = original
    up.drop_page(ACC, "getting-started.html")
    assert await sync(settings, up, source_filter=[ACC]) == 0
    assert _archived(vault) == []  # flagged again, still not removed
    assert await sync(settings, up, source_filter=[ACC]) == 0
    assert _archived(vault) == ["Getting Started.md"]


@pytest.mark.asyncio
async def test_a_page_that_comes_back_is_unflagged(env) -> None:
    settings, up = env
    store = Store(settings.db_path())
    assert await sync(settings, up, source_filter=[ACC]) == 0
    original = json.loads(json.dumps(up.toc[ACC]))
    up.drop_page(ACC, "getting-started.html")
    assert await sync(settings, up, source_filter=[ACC]) == 0
    assert any(v is not None for v in store.source_page_states(ACC).values())
    up.toc[ACC] = original
    assert await sync(settings, up, source_filter=[ACC]) == 0
    assert all(v is None for v in store.source_page_states(ACC).values())
    assert _archived(settings.resolved_vault_dir()) == []


@pytest.mark.asyncio
async def test_a_scoped_run_neither_flags_nor_archives(env) -> None:
    from apiripple.sources.scope import SourceScope

    settings, up = env
    store = Store(settings.db_path())
    assert await sync(settings, up, source_filter=[ACC]) == 0
    scope = SourceScope(mode="pages", page_url_paths=["assets-batch-create-POST-v2"])
    for _ in range(3):
        await sync(settings, up, source_filter=[ACC], sync_scope=scope)
    assert all(v is None for v in store.source_page_states(ACC).values())
    assert _archived(settings.resolved_vault_dir()) == []


# -- gate, policy, adapter contract ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "publish", "fragment"),
    [
        ({}, True, ""),
        ({"cancelled": True}, False, "cancelled"),
        ({"discovery_healthy": False}, False, "incomplete"),
        ({"discovered": 0, "usable": 0, "ratio": 0.0}, False, "no documents"),
        ({"discovered": 0, "usable": 0, "ratio": 0.0, "empty_ok": True}, True, ""),
        ({"usable": 0, "ratio": 0.0}, False, "fetched"),
        ({"ratio": 0.5}, False, "below"),
        ({"discovered": 10, "max_documents": 5}, False, "limit"),
    ],
)
def test_quality_gate(kwargs: dict[str, Any], publish: bool, fragment: str) -> None:
    base: dict[str, Any] = {
        "discovery_healthy": True,
        "discovered": 10,
        "usable": 10,
        "ratio": 1.0,
        "threshold": 0.95,
        "empty_ok": False,
        "max_documents": 100,
        "cancelled": False,
    }
    gate = evaluate_gate(**{**base, **kwargs})
    assert gate.publish is publish and fragment in gate.reason


def test_effective_policy_layers_origins_and_ceilings(tmp_path: Path) -> None:
    store = Store(tmp_path / "s.db")
    store.init_schema()
    repo = RegistryRepo(store)
    repo.create_domain("d", "D", "D")
    repo.update_domain("d", 1, {"defaults": {"requests_per_second": 3, "max_retries": 9}})
    repo.create_source(
        "s", "d", "S", "aps_toc", "S",
        policy={"max_retries": 1, "max_concurrency": 999, "success_threshold": "bad"},
    )
    settings = Settings(config_dir=tmp_path, data_dir=tmp_path, vault_dir=tmp_path)
    policy = effective_policy(load_source_spec(repo, "s"), settings)
    assert (policy["max_retries"].value, policy["max_retries"].origin) == (1, "source")
    rps = policy["requests_per_second"]
    assert (rps.value, rps.origin) == (3.0, "domain")
    assert policy["success_threshold"].origin == "global"  # invalid source value is ignored
    assert policy["max_concurrency"].value == CEILINGS["max_concurrency"]
    assert policy["max_concurrency"].clamped is True


@pytest.mark.asyncio
async def test_aps_adapter_policy_only_allows_consented_hosts(env) -> None:
    settings, up = env
    store = Store(settings.db_path())
    store.init_schema()
    assert await sync(settings, up) == 0
    spec = load_source_spec(RegistryRepo(store), ACC)
    adapter = get_adapter("aps_toc")
    policy = adapter.fetch_policy(spec)
    policy.check("https://cdn.example.com/bPlouYTd/x.html")
    for url in ("https://evil.test/x", "http://127.0.0.1/x", "https://developer.api.autodesk.com/x"):
        with pytest.raises(FetchPolicyError):
            policy.check(url)
    assert adapter.validate(spec) == []
    broken = load_source_spec(RegistryRepo(store), ACC)
    object.__setattr__(broken, "allowed_hosts", ())
    assert any(i.field == "allowed_hosts" for i in adapter.validate(broken))
    assert adapter.stable_key is not None and adapter.capabilities.max_targets > 1


@pytest.mark.asyncio
async def test_aps_adapter_resolves_targets_and_never_bypasses_the_run_client(env) -> None:
    settings, up = env
    store = Store(settings.db_path())
    store.init_schema()
    assert await sync(settings, up) == 0
    spec = load_source_spec(RegistryRepo(store), ACC)
    client = up.client(settings)
    try:
        ctx = SourceContext(spec=spec, settings=settings, client=client)
        adapter = get_adapter("aps_toc")
        resolved = adapter.resolve(ctx)
        assert [r.url for r in resolved] == [f"https://cdn.example.com/bPlouYTd/{ACC}.json"]
        found = await adapter.discover(ctx, resolved)
        assert found.healthy and len(found.artifacts) == 3
        page = found.artifacts[0]
        assert (await adapter.refresh(ctx, page)).cdn_source == page.cdn_source
        up.toc[ACC] = None
        broken = await adapter.discover(ctx, resolved)
        assert not broken.healthy and broken.artifacts == []
    finally:
        await client.aclose()


# -- cross-process liveness (the lock and lease checks depend on it) -------------------------------


def test_pid_alive_sees_processes_that_are_not_our_children() -> None:
    """On Windows ``os.kill(pid, 0)`` raises for a non-child, which made every other process look
    dead and let two syncs (or two schedulers) run at once."""
    import subprocess
    import sys
    import time

    from apiripple.sync_lock import _pid_alive

    assert _pid_alive(os.getpid())
    assert not _pid_alive(0) and not _pid_alive(999_999_999)
    spawn = (
        "import subprocess, sys;"
        "d = subprocess.DEVNULL;"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],"
        " stdin=d, stdout=d, stderr=d);"
        "print(p.pid)"
    )
    grandchild = int(
        subprocess.run([sys.executable, "-c", spawn], capture_output=True, text=True, check=True)
        .stdout.strip()
    )
    try:
        assert _pid_alive(grandchild)
    finally:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/PID", str(grandchild)], capture_output=True)
        else:
            os.kill(grandchild, 9)
    for _ in range(40):
        if not _pid_alive(grandchild):
            break
        time.sleep(0.05)
    assert not _pid_alive(grandchild)
