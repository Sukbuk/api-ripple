from __future__ import annotations

import shutil
import tarfile
from datetime import datetime, timezone
from pathlib import Path

from apiripple.config import Settings
from apiripple.workspace import default_paths


def backup_workspace(settings: Settings, dest: Path | None = None) -> Path:
    paths = default_paths(settings)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = dest or (paths["data"] / "backups" / f"apiripple-backup-{stamp}.tar.gz")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "w:gz") as tar:
        for label, path in paths.items():
            if label == "staging" or not path.exists():
                continue
            tar.add(path, arcname=label)
    return archive


def restore_workspace(settings: Settings, archive: Path, *, merge: bool = False) -> None:
    if not archive.is_file():
        raise FileNotFoundError(archive)
    paths = default_paths(settings)
    root = paths["data"].parent
    if not merge:
        for key in ("config", "data", "vault"):
            p = paths[key]
            if p.exists():
                shutil.rmtree(p)
    root.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(path=root)
