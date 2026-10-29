from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path

import yaml

from apiripple.brand import LEGACY_REGION_MARKER, REGION_MARKER
from apiripple.pipeline.notes import NoteBatch
from apiripple.store.db import Store
from apiripple.vault.emit import SHARED_VAULT_TOPLEVEL
from apiripple.vault.indexer import index_note_file
from apiripple.vault.publish_backup import PublishBackup
from apiripple.vault.regions import merge_with_existing, parse_note, wrap_generated

Staged = NoteBatch | Path


class VaultAction(str, Enum):
    WRITE = "write"
    SKIP = "skip"
    ARCHIVE = "archive"
    MOVE = "move"
    CONFLICT = "conflict"


@dataclass
class VaultPlanItem:
    action: VaultAction
    note_path: str
    page_id: str | None = None
    detail: str = ""
    from_path: str | None = None


@dataclass
class VaultPlan:
    items: list[VaultPlanItem] = field(default_factory=list)
    # Staged note paths outside the scope the plan was built for (another source's folder).
    rejected: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.items:
            counts[item.action.value] = counts.get(item.action.value, 0) + 1
        return counts


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def archive_vault_rel(note_path: str) -> str:
    rel = note_path.replace("\\", "/")
    return f"_Archive/{rel}"


def _scope_prefixes(scope_prefix: str | None, aps_subdirs: set[str] | None) -> list[str] | None:
    """Folders a plan may touch: one source folder, a legacy set of APS folders, or all of APS."""
    if scope_prefix is not None:
        return [scope_prefix.strip("/") + "/"]
    if aps_subdirs is not None:
        return [f"APS/{name}/" for name in sorted(aps_subdirs)]
    return None


def _in_scope(rel: str, prefixes: list[str] | None) -> bool:
    if prefixes is None:
        return rel.startswith("APS/")
    return any(rel.startswith(p) for p in prefixes)


def _as_batch(staged: Staged) -> NoteBatch:
    return staged if isinstance(staged, NoteBatch) else NoteBatch.from_dir(staged)


def _staging_generated(staging_text: str) -> tuple[dict, str]:
    parsed = parse_note(staging_text)
    generated = parsed.generated
    if not generated and staging_text.startswith("---"):
        parts = staging_text.split("---", 2)
        generated = parts[2].strip() if len(parts) > 2 else staging_text
    return parsed.frontmatter, generated


def _read_note_text(path: Path) -> tuple[str | None, str | None]:
    if not path.is_file():
        return None, None
    try:
        return path.read_text(encoding="utf-8"), None
    except UnicodeDecodeError:
        return None, "invalid_encoding"


def _should_skip_existing_path(
    existing_text: str | None,
    staging_page_id: str,
    manifest_row: dict | None,
) -> bool:
    if manifest_row and manifest_row.get("owner") == "user":
        return True
    if not existing_text:
        return False
    if manifest_row and manifest_row.get("owner") == "tool":
        return False
    parsed = parse_note(existing_text)
    existing_pid = parsed.frontmatter.get("page_id")
    if not staging_page_id:
        return True
    if not existing_pid:
        fm = parsed.frontmatter
        if fm.get("cdn_source") or fm.get("portal_url") or fm.get("aps_api"):
            return False
        if staging_page_id:
            return False
        return True
    return str(existing_pid) != staging_page_id


def _candidate_notes(batch: NoteBatch, prefixes: list[str] | None, scoped: bool) -> list[str]:
    """Staged ``.md`` notes a plan considers. Unscoped (legacy) plans read ``APS/`` only; scoped
    plans read every note outside the shared run folders so strays can be rejected."""
    out: list[str] = []
    for rel in batch.paths():
        name = rel.rsplit("/", 1)[-1]
        if not rel.endswith(".md") or name.startswith("_"):
            continue
        top = rel.split("/", 1)[0]
        if top in SHARED_VAULT_TOPLEVEL:
            continue
        if not scoped and not rel.startswith("APS/"):
            continue
        out.append(rel)
    return out


def build_plan(
    staged: Staged,
    vault_dir: Path,
    store: Store,
    *,
    seen_page_ids: set[str],
    discovery_complete: bool,
    scope_source_ids: set[str] | None,
    aps_subdirs: set[str] | None = None,
    scope_prefix: str | None = None,
    confirmed_missing: set[str] | None = None,
) -> VaultPlan:
    """Plan writes and archives.

    ``scope_prefix`` (a source folder) confines the plan; a staged note outside it is recorded in
    ``plan.rejected`` and never written. ``confirmed_missing`` is the set of pages the caller has
    confirmed gone over two healthy discoveries; when given it alone decides what is archived.
    """
    batch = _as_batch(staged)
    prefixes = _scope_prefixes(scope_prefix, aps_subdirs)
    plan = VaultPlan()
    staged_paths: set[str] = set()

    for rel in _candidate_notes(batch, prefixes, scoped=scope_prefix is not None):
        if not _in_scope(rel, prefixes):
            if scope_prefix is not None:
                plan.rejected.append(rel)
            continue
        staged_paths.add(rel)
        staging_text = batch.get(rel)
        if staging_text is None:
            plan.items.append(VaultPlanItem(VaultAction.SKIP, rel, None, "missing_staging"))
            continue
        tool_fm, generated = _staging_generated(staging_text)
        page_id = str(tool_fm.get("page_id") or "")
        manifest_row = store.get_vault_manifest(rel)
        existing_path = vault_dir / rel
        existing_text, read_err = _read_note_text(existing_path)
        if read_err:
            plan.items.append(VaultPlanItem(VaultAction.SKIP, rel, page_id or None, read_err))
            continue
        if _should_skip_existing_path(existing_text, page_id, manifest_row):
            plan.items.append(VaultPlanItem(VaultAction.SKIP, rel, page_id or None, "user-owned"))
            continue

        if page_id:
            prior = store.get_vault_manifest_by_page_id(page_id)
            if prior and prior["note_path"] != rel:
                plan.items.append(
                    VaultPlanItem(
                        VaultAction.MOVE, rel, page_id, from_path=prior["note_path"]
                    )
                )

        _, _, conflict = merge_with_existing(existing_text, tool_fm, generated)
        action = VaultAction.CONFLICT if conflict else VaultAction.WRITE
        plan.items.append(VaultPlanItem(action, rel, page_id or None, action.value))

    if confirmed_missing is not None or discovery_complete:
        for row in store.list_tool_manifest_rows(scope_source_ids):
            pid = row.get("page_id")
            path = row["note_path"]
            if not pid or pid in seen_page_ids:
                continue
            if confirmed_missing is not None and pid not in confirmed_missing:
                continue
            if path in staged_paths or not _in_scope(path, prefixes):
                continue
            plan.items.append(
                VaultPlanItem(VaultAction.ARCHIVE, path, pid, "page not in discovery")
            )
    return plan


def _archive_note_content(existing_text: str, today: str) -> str:
    parsed = parse_note(existing_text)
    parsed.frontmatter["status"] = "removed"
    parsed.frontmatter["removed_at"] = today
    fm = yaml.safe_dump(parsed.frontmatter, sort_keys=False, allow_unicode=True)
    if parsed.has_markers:
        marker = LEGACY_REGION_MARKER if f"<!-- {LEGACY_REGION_MARKER}:begin" in existing_text.lower() else REGION_MARKER
        wrapped, _ = wrap_generated(parsed.generated or "", marker)
        user = f"\n\n{parsed.user_region}" if parsed.user_region else ""
        return f"---\n{fm}---\n\n{wrapped}{user}\n"
    body = parsed.generated or ""
    return f"---\n{fm}---\n\n{body}\n"


def apply_plan(
    plan: VaultPlan,
    staged: Staged,
    vault_dir: Path,
    store: Store,
    *,
    run_id: int | None = None,
    backup: PublishBackup | None = None,
) -> dict[str, int]:
    batch = _as_batch(staged)
    stats = {"writes": 0, "skips": 0, "archives": 0, "conflicts": 0, "moves": 0, "errors": 0}
    today = date.today().isoformat()

    for item in plan.items:
        try:
            if item.action == VaultAction.SKIP:
                stats["skips"] += 1
                continue

            if item.action == VaultAction.ARCHIVE:
                src = vault_dir / item.note_path
                if not src.is_file():
                    if backup:
                        backup.manifest(item.note_path)
                    store.delete_vault_manifest(item.note_path)
                    continue
                existing, read_err = _read_note_text(src)
                if read_err or existing is None:
                    stats["errors"] += 1
                    continue
                dest_rel = archive_vault_rel(item.note_path)
                dest = vault_dir / dest_rel
                if backup:
                    backup.file(item.note_path)
                    backup.file(dest_rel)
                    backup.manifest(item.note_path)
                    if item.page_id:
                        backup.status(item.page_id)
                out = _archive_note_content(existing, today)
                _atomic_write(dest, out)
                src.unlink()
                store.delete_vault_manifest(item.note_path)
                if item.page_id:
                    store.update_page_registry_status(item.page_id, "removed")
                stats["archives"] += 1
                continue

            if item.action not in (VaultAction.WRITE, VaultAction.CONFLICT, VaultAction.MOVE):
                continue

            staging_text = batch.get(item.note_path)
            if staging_text is None:
                continue

            tool_fm, generated = _staging_generated(staging_text)
            dest = vault_dir / item.note_path
            old_paths: list[str] = []
            if item.from_path and item.from_path != item.note_path:
                old_paths.append(item.from_path)
            if item.page_id:
                prior = store.get_vault_manifest_by_page_id(item.page_id)
                if prior and prior["note_path"] != item.note_path:
                    if prior["note_path"] not in old_paths:
                        old_paths.append(prior["note_path"])

            if backup:
                backup.file(item.note_path)
                backup.manifest(item.note_path)
                for old_path in old_paths:
                    backup.file(old_path)
                    backup.manifest(old_path)

            existing_text: str | None = None
            if dest.is_file():
                existing_text, read_err = _read_note_text(dest)
                if read_err:
                    stats["errors"] += 1
                    continue
            else:
                for old_path in old_paths:
                    old = vault_dir / old_path
                    if old.is_file():
                        existing_text, read_err = _read_note_text(old)
                        if read_err:
                            stats["errors"] += 1
                            existing_text = None
                            break
                        break

            content, sha, conflict = merge_with_existing(existing_text, tool_fm, generated)
            if conflict and existing_text:
                conflict_dir = vault_dir / "_Meta" / "Conflicts" / today
                safe_name = item.note_path.replace("/", "__")
                conflict_path = conflict_dir / safe_name
                conflict_dir.mkdir(parents=True, exist_ok=True)
                conflict_path.write_text(existing_text, encoding="utf-8")
                store.record_vault_conflict(
                    item.note_path,
                    page_id=item.page_id,
                    saved_path=conflict_path.relative_to(vault_dir).as_posix(),
                )
                stats["conflicts"] += 1

            _atomic_write(dest, content)
            store.upsert_vault_manifest(
                item.note_path,
                page_id=item.page_id,
                owner="tool",
                generated_sha=sha,
            )
            index_note_file(store, vault_dir, item.note_path)

            for old_path in old_paths:
                if old_path == item.note_path:
                    continue
                old_file = vault_dir / old_path
                if old_file.is_file():
                    old_file.unlink()
                    stats["moves"] += 1
                store.delete_vault_manifest(old_path)

            stats["writes"] += 1
        except OSError:
            if backup is not None:
                raise  # the sink rolls the whole source back
            stats["errors"] += 1

    return stats


def apply_shared_files(
    batch: NoteBatch, vault_dir: Path, *, backup: PublishBackup | None = None
) -> int:
    """Write run outputs that belong to no source (digests, dashboards, meta) file by file."""
    written = 0
    for rel in batch.paths():
        if rel.split("/", 1)[0] not in SHARED_VAULT_TOPLEVEL:
            continue
        if backup:
            backup.file(rel)
        _atomic_write(vault_dir / rel, batch.get(rel) or "")
        written += 1
    return written



