from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path

import yaml

from apiripple.brand import LEGACY_REGION_MARKER, REGION_MARKER
from apiripple.store.db import Store
from apiripple.vault.emit import MANAGED_VAULT_TOPLEVEL, _merge_tree_files
from apiripple.vault.indexer import index_note_file
from apiripple.vault.regions import merge_with_existing, parse_note, wrap_generated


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


def _in_aps_scope(rel: str, aps_subdirs: set[str] | None) -> bool:
    if aps_subdirs is None:
        return True
    if not rel.startswith("APS/"):
        return False
    parts = rel.split("/")
    return len(parts) > 1 and parts[1] in aps_subdirs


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


def build_plan(
    staging_dir: Path,
    vault_dir: Path,
    store: Store,
    *,
    seen_page_ids: set[str],
    discovery_complete: bool,
    scope_source_ids: set[str] | None,
    aps_subdirs: set[str] | None,
) -> VaultPlan:
    plan = VaultPlan()
    staged_paths: set[str] = set()
    staging_aps = staging_dir / "APS"
    if not staging_aps.is_dir():
        staging_aps = None

    if staging_aps is not None:
        for src in staging_aps.rglob("*.md"):
            if src.name.startswith("_"):
                continue
            rel = src.relative_to(staging_dir).as_posix()
            if not _in_aps_scope(rel, aps_subdirs):
                continue
            staged_paths.add(rel)
            staging_text, staging_err = _read_note_text(src)
            if staging_err or staging_text is None:
                plan.items.append(
                    VaultPlanItem(VaultAction.SKIP, rel, None, staging_err or "missing_staging")
                )
                continue
            tool_fm, generated = _staging_generated(staging_text)
            page_id = str(tool_fm.get("page_id") or "")
            manifest_row = store.get_vault_manifest(rel)
            existing_path = vault_dir / rel
            existing_text, read_err = _read_note_text(existing_path)
            if read_err:
                plan.items.append(
                    VaultPlanItem(VaultAction.SKIP, rel, page_id or None, read_err)
                )
                continue
            if _should_skip_existing_path(existing_text, page_id, manifest_row):
                plan.items.append(
                    VaultPlanItem(VaultAction.SKIP, rel, page_id or None, "user-owned")
                )
                continue

            if page_id:
                prior = store.get_vault_manifest_by_page_id(page_id)
                if prior and prior["note_path"] != rel:
                    plan.items.append(
                        VaultPlanItem(
                            VaultAction.MOVE,
                            rel,
                            page_id,
                            from_path=prior["note_path"],
                        )
                    )

            _, _, conflict = merge_with_existing(existing_text, tool_fm, generated)
            action = VaultAction.CONFLICT if conflict else VaultAction.WRITE
            plan.items.append(VaultPlanItem(action, rel, page_id or None, action.value))

    if discovery_complete:
        for row in store.list_tool_manifest_rows(scope_source_ids):
            pid = row.get("page_id")
            path = row["note_path"]
            if not pid or pid in seen_page_ids:
                continue
            if path in staged_paths:
                continue
            if not _in_aps_scope(path, aps_subdirs):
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
    staging_dir: Path,
    vault_dir: Path,
    store: Store,
    *,
    run_id: int | None = None,
) -> dict[str, int]:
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
                    store.delete_vault_manifest(item.note_path)
                    continue
                existing, read_err = _read_note_text(src)
                if read_err or existing is None:
                    stats["errors"] += 1
                    continue
                dest = vault_dir / archive_vault_rel(item.note_path)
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

            staging_file = staging_dir / item.note_path
            if not staging_file.is_file():
                continue

            staging_text, staging_err = _read_note_text(staging_file)
            if staging_err or staging_text is None:
                stats["errors"] += 1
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
            stats["errors"] += 1

    return stats


def apply_staging_to_vault(
    staging_dir: Path,
    vault_dir: Path,
    store: Store,
    *,
    seen_page_ids: set[str],
    discovery_complete: bool,
    scope_source_ids: set[str] | None,
    aps_subdirs: set[str] | None,
    run_id: int | None = None,
    plan_only: bool = False,
) -> VaultPlan:
    """Merge staging into vault using manifest-aware APS writes."""
    vault_dir.mkdir(parents=True, exist_ok=True)
    for name in MANAGED_VAULT_TOPLEVEL:
        src = staging_dir / name
        if not src.is_dir():
            continue
        dest = vault_dir / name
        if name == "APS":
            continue
        if name == "_Changes":
            _merge_tree_files(src, dest)
        else:
            _merge_tree_files(src, dest)

    plan = build_plan(
        staging_dir,
        vault_dir,
        store,
        seen_page_ids=seen_page_ids,
        discovery_complete=discovery_complete,
        scope_source_ids=scope_source_ids,
        aps_subdirs=aps_subdirs,
    )
    if plan_only:
        return plan
    apply_plan(plan, staging_dir, vault_dir, store, run_id=run_id)
    return plan
