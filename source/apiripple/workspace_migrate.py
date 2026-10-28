"""Move the default workspace from the legacy ``tas-sync`` directory (plan v4 BR-9).

Until the user runs ``apiripple workspace migrate --apply`` the legacy directory
keeps being used read-write, so upgrading never strands existing data. The move
is copy, then verify, then rename the original aside; nothing is deleted.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from apiripple.brand import APP_SLUG, LEGACY_CLI


def _platform_root(name: str, author: str | bool) -> Path:
    try:
        import platformdirs

        return Path(platformdirs.user_data_dir(name, appauthor=author))
    except ImportError:
        return Path.home() / ".local" / "share" / name


def new_root() -> Path:
    return _platform_root(APP_SLUG, False)


def legacy_root() -> Path:
    return _platform_root(LEGACY_CLI, "tas")  # legacy-brand


def pending() -> bool:
    """True while only the legacy default workspace exists."""
    old, new = legacy_root(), new_root()
    return old.is_dir() and not new.exists()


@dataclass
class Inventory:
    files: int = 0
    bytes: int = 0
    by_top_dir: dict[str, int] = field(default_factory=dict)


def inventory(root: Path) -> Inventory:
    inv = Inventory()
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            p = Path(dirpath) / name
            try:
                size = p.stat().st_size
            except OSError:
                continue
            inv.files += 1
            inv.bytes += size
            rel = p.relative_to(root)
            top = rel.parts[0] if len(rel.parts) > 1 else "."
            inv.by_top_dir[top] = inv.by_top_dir.get(top, 0) + 1
    return inv


@dataclass
class MigrationReport:
    source: str
    target: str
    applied: bool
    before: Inventory
    after: Inventory | None = None
    original_kept_at: str | None = None
    warnings: list[str] = field(default_factory=list)
    ok: bool = True

    def as_dict(self) -> dict:
        return asdict(self)


def _db_ok(path: Path) -> bool:
    db = path / "data" / "state.db"
    if not db.is_file():
        return True
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        return con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        con.close()


def migrate(
    *, apply: bool, source: Path | None = None, target: Path | None = None
) -> MigrationReport:
    src = source or legacy_root()
    dst = target or new_root()
    if not src.is_dir():
        raise FileNotFoundError(f"No legacy workspace at {src}")
    if dst.exists() and any(dst.iterdir()):
        raise FileExistsError(f"Target workspace already exists and is not empty: {dst}")

    report = MigrationReport(str(src), str(dst), applied=False, before=inventory(src))
    for cfg in (src / "config" / "settings.yaml",):
        if cfg.is_file() and str(src) in cfg.read_text(encoding="utf-8", errors="ignore"):
            report.warnings.append(
                f"{cfg} contains absolute paths under {src}; update them after the move."
            )
    if not apply:
        return report

    shutil.copytree(src, dst, dirs_exist_ok=True)
    report.after = inventory(dst)
    same = (report.after.files, report.after.bytes) == (report.before.files, report.before.bytes)
    report.ok = same and _db_ok(dst)
    if not report.ok:
        report.warnings.append(
            "Verification failed (file count, size or database integrity differ); "
            f"the original at {src} is untouched. Remove {dst} and retry."
        )
        return report
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    kept = src.with_name(f"{src.name}.migrated-{stamp}")
    src.rename(kept)
    report.original_kept_at = str(kept)
    report.applied = True
    return report
