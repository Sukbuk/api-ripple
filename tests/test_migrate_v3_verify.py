from __future__ import annotations

from pathlib import Path

from apiripple.migrate.verify import repair_metrics, vault_note_scan
from apiripple.store.db import Store
from apiripple.vault.regions import merge_with_existing


def test_vault_scan_counts_markers(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    aps = vault / "APS" / "API"
    aps.mkdir(parents=True)
    fm = {"page_id": "t:1", "cdn_source": "x"}
    body, _, _ = merge_with_existing(None, fm, "# Title\n\nbody")
    (aps / "Good.md").write_text(body, encoding="utf-8")
    (aps / "Legacy.md").write_text("# Legacy\n\nno markers\n", encoding="utf-8")
    scan = vault_note_scan(vault)
    assert scan["aps_notes"] == 2
    assert scan["missing_markers"] == 1
    assert scan["missing_page_id"] == 1


def test_repair_metrics_includes_db_counts(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.init_schema()
    vault = tmp_path / "vault"
    vault.mkdir()
    metrics = repair_metrics(store, vault)
    assert "note_index" in metrics
    assert "vault_manifest" in metrics
