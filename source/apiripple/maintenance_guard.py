from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from apiripple.config import Settings, get_settings

GUARD_MESSAGE = (
    "reparse/migrate are blocked until M2 repair lands. "
    "Back up data/state.db and vault/, then use `apiripple migrate v3` when available."
)


def _backup_path(settings: Settings) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return settings.resolved_data_dir() / "backups" / f"pre-maintenance-{stamp}.db"


def require_fresh_db_backup(settings: Settings | None = None) -> None:
    """PIPE-1 containment: refuse destructive maintenance without a recent backup."""
    settings = settings or get_settings()
    db = settings.db_path()
    if not db.is_file():
        return
    dest = _backup_path(settings)
    if dest.is_file():
        age_s = datetime.now(timezone.utc).timestamp() - dest.stat().st_mtime
        if age_s < 3600:
            return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(db, dest)


def block_until_m2_repair() -> None:
    raise SystemExit(f"Refusing to run: {GUARD_MESSAGE}")
