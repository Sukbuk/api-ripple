from __future__ import annotations

from pathlib import Path

import yaml

from apiripple.store.db import Store
from apiripple.vault.regions import END_MARKER, merge_with_existing, parse_note
from apiripple.vault.writer import (
    VaultAction,
    apply_plan,
    apply_staging_to_vault,
    build_plan,
)


def _store(tmp_path: Path) -> Store:
    db = Store(tmp_path / "state.db")
    db.init_schema()
    return db


def _note(page_id: str, body: str, user: str = "") -> str:
    fm = {"page_id": page_id, "aps_api": "Test API", "display_name": "Demo"}
    content, _, _ = merge_with_existing(None, fm, body)
    if user:
        content = content.rstrip() + f"\n\n{user}\n"
    return content


def test_user_region_survives_three_syncs(tmp_path: Path) -> None:
    store = _store(tmp_path)
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    staging.mkdir()
    rel = "APS/Test API/Demo.md"
    pid = "test_v1:demo"
    user_block = "## Notes\n\nMy note survives."
    vault_note = vault / rel
    vault_note.parent.mkdir(parents=True)
    vault_note.write_text(_note(pid, "# Demo\n\ngenerated v1", user_block), encoding="utf-8")
    store.upsert_vault_manifest(rel, page_id=pid, owner="tool", generated_sha="abc")

    for version in ("v2", "v3", "v4"):
        staging.mkdir(exist_ok=True)
        (staging / "APS" / "Test API").mkdir(parents=True, exist_ok=True)
        staging_text = _note(pid, f"# Demo\n\ngenerated {version}", "")
        (staging / rel).write_text(staging_text, encoding="utf-8")
        plan = build_plan(
            staging,
            vault,
            store,
            seen_page_ids={pid},
            discovery_complete=False,
            scope_source_ids=None,
            aps_subdirs=None,
        )
        apply_plan(plan, staging, vault, store)
        parsed = parse_note(vault_note.read_text(encoding="utf-8"))
        assert user_block.strip() in parsed.user_region
        assert version in parsed.generated


def test_user_owned_aps_file_untouched(tmp_path: Path) -> None:
    store = _store(tmp_path)
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    staging.mkdir()
    user_rel = "APS/Test API/User.md"
    (vault / "APS" / "Test API").mkdir(parents=True)
    original = "# User doc\n\nhand written\n"
    (vault / user_rel).write_text(original, encoding="utf-8")

    tool_rel = "APS/Test API/Tool.md"
    (staging / "APS" / "Test API").mkdir(parents=True)
    (staging / tool_rel).write_text(
        _note("test_v1:tool", "# Tool\n\nfrom sync", ""),
        encoding="utf-8",
    )
    plan = build_plan(
        staging,
        vault,
        store,
        seen_page_ids={"test_v1:tool"},
        discovery_complete=False,
        scope_source_ids=None,
        aps_subdirs=None,
    )
    apply_plan(plan, staging, vault, store)
    assert (vault / user_rel).read_text(encoding="utf-8") == original


def test_generated_drift_creates_conflict(tmp_path: Path) -> None:
    store = _store(tmp_path)
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    staging.mkdir()
    rel = "APS/Test API/Demo.md"
    pid = "test_v1:demo"
    vault_note = vault / rel
    vault_note.parent.mkdir(parents=True)
    base = _note(pid, "# Demo\n\noriginal", "")
    parsed = parse_note(base)
    tampered = base.replace(parsed.generated, "# Demo\n\nedited in obsidian")
    vault_note.write_text(tampered, encoding="utf-8")
    store.upsert_vault_manifest(rel, page_id=pid, owner="tool", generated_sha=parsed.generated_sha)

    (staging / "APS" / "Test API").mkdir(parents=True)
    (staging / rel).write_text(_note(pid, "# Demo\n\nfrom tool", ""), encoding="utf-8")
    plan = build_plan(
        staging,
        vault,
        store,
        seen_page_ids={pid},
        discovery_complete=False,
        scope_source_ids=None,
        aps_subdirs=None,
    )
    assert any(i.action == VaultAction.CONFLICT for i in plan.items)
    apply_plan(plan, staging, vault, store)
    conflicts = list((vault / "_Meta" / "Conflicts").rglob("*"))
    assert conflicts
    with store.connect() as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM vault_conflicts").fetchone()
    assert row["n"] == 1
    restored = parse_note(vault_note.read_text(encoding="utf-8"))
    assert "from tool" in restored.generated


def test_archive_when_discovery_complete(tmp_path: Path) -> None:
    store = _store(tmp_path)
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    staging.mkdir()
    rel = "APS/Test API/Gone.md"
    pid = "test_v1:gone"
    (vault / "APS" / "Test API").mkdir(parents=True)
    (vault / rel).write_text(_note(pid, "# Gone\n\nold", ""), encoding="utf-8")
    store.upsert_vault_manifest(rel, page_id=pid, owner="tool", generated_sha="x")
    with store.connect() as conn:
        conn.execute(
            """
            INSERT INTO page_registry (
                page_id, page_key, source_id, note_path, kind, status,
                current_version_id, first_seen_run, last_seen_run, last_changed_run, updated_at
            ) VALUES (?, 'k', 'test_v1', ?, 'http', 'active', NULL, 1, 1, 1, 't')
            """,
            (pid, rel),
        )

    plan = build_plan(
        staging,
        vault,
        store,
        seen_page_ids=set(),
        discovery_complete=True,
        scope_source_ids={"test_v1"},
        aps_subdirs=None,
    )
    assert any(i.action == VaultAction.ARCHIVE for i in plan.items)
    apply_plan(plan, staging, vault, store)
    assert not (vault / rel).exists()
    archived = vault / "_Archive" / rel
    assert archived.is_file()
    fm = yaml.safe_load(archived.read_text(encoding="utf-8").split("---", 2)[1])
    assert fm.get("status") == "removed"


def test_plan_preview_matches_apply(tmp_path: Path) -> None:
    store = _store(tmp_path)
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    staging.mkdir()
    rel = "APS/Test API/Demo.md"
    pid = "test_v1:demo"
    (staging / "APS" / "Test API").mkdir(parents=True)
    (staging / rel).write_text(_note(pid, "# Demo\n\nbody", ""), encoding="utf-8")

    preview = apply_staging_to_vault(
        staging,
        vault,
        store,
        seen_page_ids={pid},
        discovery_complete=False,
        scope_source_ids=None,
        aps_subdirs=None,
        plan_only=True,
    )
    expected = preview.summary()
    apply_staging_to_vault(
        staging,
        vault,
        store,
        seen_page_ids={pid},
        discovery_complete=False,
        scope_source_ids=None,
        aps_subdirs=None,
        plan_only=False,
    )
    staging2 = tmp_path / "staging2"
    staging2.mkdir()
    (staging2 / "APS" / "Test API").mkdir(parents=True)
    (staging2 / rel).write_text(_note(pid, "# Demo\n\nbody", ""), encoding="utf-8")
    second = build_plan(
        staging2,
        vault,
        store,
        seen_page_ids={pid},
        discovery_complete=False,
        scope_source_ids=None,
        aps_subdirs=None,
    )
    assert second.summary().get("write", 0) == expected.get("write", 0)
