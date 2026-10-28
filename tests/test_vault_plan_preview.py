from __future__ import annotations

from pathlib import Path

from apiripple.vault.plan_preview import print_staging_plan


def test_print_staging_plan_empty(tmp_path: Path, capsys) -> None:
    staging = tmp_path / "staging"
    vault = tmp_path / "vault"
    print_staging_plan(staging, vault)
    out = capsys.readouterr().out
    assert "No staging output" in out


def test_print_staging_plan_counts(tmp_path: Path, capsys) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "APS" / "note.md").parent.mkdir(parents=True)
    (staging / "APS" / "note.md").write_text("# hi", encoding="utf-8")
    vault = tmp_path / "vault"
    print_staging_plan(staging, vault, limit=5)
    out = capsys.readouterr().out
    assert "Markdown files" in out
    assert "APS/note.md" in out
