"""Backup and rollback for one source's publish (v4 A3).

Before the sink touches a vault file, a manifest row or a page status it records the prior state
here, first touch only. If apply fails, ``rollback`` puts every touched file, manifest row and
status back, so a failed publish leaves the source's folder as it was. Other sources are never
in the backup because the plan never reaches them.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from apiripple.store.db import Store


class PublishBackup:
    def __init__(self, vault_dir: Path, store: Store, root: Path) -> None:
        self.vault_dir = vault_dir
        self.store = store
        self.root = root
        self._files: dict[str, bool] = {}
        self._manifest: dict[str, dict[str, Any] | None] = {}
        self._status: dict[str, str | None] = {}

    def file(self, rel: str) -> None:
        if rel in self._files:
            return
        src = self.vault_dir / rel
        existed = src.is_file()
        self._files[rel] = existed
        if existed:
            dest = self.root / "files" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

    def manifest(self, rel: str) -> None:
        if rel not in self._manifest:
            self._manifest[rel] = self.store.get_vault_manifest(rel)

    def status(self, page_id: str) -> None:
        if page_id not in self._status:
            self._status[page_id] = self.store.page_registry_status(page_id)

    @property
    def touched(self) -> list[str]:
        return sorted(self._files)

    def rollback(self) -> dict[str, int]:
        from apiripple.vault.indexer import index_note_file

        restored = removed = 0
        for rel, existed in self._files.items():
            target = self.vault_dir / rel
            if existed:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.root / "files" / rel, target)
                index_note_file(self.store, self.vault_dir, rel)
                restored += 1
            elif target.is_file():
                target.unlink()
                self.store.delete_note_index(rel)
                removed += 1
        for rel, row in self._manifest.items():
            if row is None:
                self.store.delete_vault_manifest(rel)
            else:
                self.store.upsert_vault_manifest(
                    rel,
                    page_id=row.get("page_id"),
                    owner=row["owner"],
                    generated_sha=row.get("generated_sha"),
                )
        for page_id, status in self._status.items():
            if status is not None:
                self.store.update_page_registry_status(page_id, status)
        self._write_note("rolled_back")
        return {"restored": restored, "removed": removed}

    def commit(self, *, keep: int = 3) -> None:
        self._write_note("applied")
        self.prune(keep=keep)

    def _write_note(self, outcome: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "touched.json").write_text(
            json.dumps({"outcome": outcome, "files": self.touched}, indent=2), encoding="utf-8"
        )

    def prune(self, *, keep: int) -> None:
        siblings = sorted(p for p in self.root.parent.iterdir() if p.is_dir())
        for old in siblings[: max(0, len(siblings) - keep)]:
            shutil.rmtree(old, ignore_errors=True)
