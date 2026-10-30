from __future__ import annotations

from pathlib import Path

from apiripple import envvars
from apiripple.brand import APP_SLUG, LEGACY_OWNED_MARKER, OWNED_MARKER

PATH_MARKER = OWNED_MARKER
PATH_FIELDS = frozenset({"config_dir", "data_dir", "vault_dir", "staging_dir"})


def _resolve_path(value: str | Path) -> Path:
    raw = Path(value).expanduser()
    try:
        return raw.resolve()
    except OSError:
        return raw.absolute()


def _paths_overlap(a: Path, b: Path) -> bool:
    if a == b:
        return True
    try:
        a.relative_to(b)
        return True
    except ValueError:
        pass
    try:
        b.relative_to(a)
        return True
    except ValueError:
        return False


def _has_marker(path: Path) -> bool:
    return (path / OWNED_MARKER).is_file() or (path / LEGACY_OWNED_MARKER).is_file()


def _dir_allowed(path: Path) -> bool:
    if not path.exists():
        return True
    if not path.is_dir():
        return False
    entries = [p for p in path.iterdir() if p.name not in (".", "..")]
    if not entries:
        return True
    return _has_marker(path)


def ensure_path_owned(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if not _has_marker(path):
        (path / OWNED_MARKER).write_text(f"{APP_SLUG}\n", encoding="utf-8")


def validate_path_field(name: str, value: str, *, all_paths: dict[str, str]) -> None:
    if name not in PATH_FIELDS:
        return
    path = _resolve_path(value)
    if not _dir_allowed(path):
        raise ValueError(
            f"{name} must be empty or contain a {PATH_MARKER} marker file "
            f"(tool-owned directory); got {path}"
        )
    for other_name, other_val in all_paths.items():
        if other_name == name or other_name not in PATH_FIELDS:
            continue
        other = _resolve_path(other_val)
        if _paths_overlap(path, other):
            raise ValueError(f"{name} must not overlap {other_name} ({path} vs {other})")


def validate_path_updates(updates: dict[str, str]) -> None:
    combined = {k: str(v) for k, v in updates.items() if k in PATH_FIELDS}
    for key, val in combined.items():
        validate_path_field(key, val, all_paths=combined)


def env_disables_path_checks() -> bool:
    return envvars.get("DISABLE_PATH_CHECKS").strip() in ("1", "true", "yes")
