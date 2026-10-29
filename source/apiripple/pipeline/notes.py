"""In-memory set of rendered files for one source run.

Replaces the shared ``.tas-sync-staging`` folder (v4 A3): nothing is written to disk until the
sink applies a plan, and a batch only ever holds one source's files plus shared run outputs.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath


class UnsafeNotePath(ValueError):
    pass


def clean_rel(rel: str) -> str:
    """A vault-relative POSIX path with no traversal, or ``UnsafeNotePath``."""
    posix = rel.replace("\\", "/")
    path = PurePosixPath(posix)
    if path.is_absolute() or not path.parts or any(p in ("", ".", "..") for p in path.parts):
        raise UnsafeNotePath(f"Unsafe vault path: {rel!r}")
    if ":" in path.parts[0]:
        raise UnsafeNotePath(f"Unsafe vault path: {rel!r}")
    return path.as_posix()


class NoteBatch:
    def __init__(self) -> None:
        self._files: dict[str, str] = {}

    def put(self, rel: str, text: str) -> str:
        key = clean_rel(rel)
        self._files[key] = text
        return key

    def get(self, rel: str) -> str | None:
        return self._files.get(rel)

    def paths(self, prefix: str = "") -> list[str]:
        return sorted(p for p in self._files if p.startswith(prefix))

    def __len__(self) -> int:
        return len(self._files)

    def __contains__(self, rel: object) -> bool:
        return rel in self._files

    @classmethod
    def from_dir(cls, root: Path) -> NoteBatch:
        """Load a folder of files (tests and previews); unreadable files are skipped."""
        batch = cls()
        if not root.is_dir():
            return batch
        for path in sorted(root.rglob("*")):
            if path.is_file():
                try:
                    batch.put(path.relative_to(root).as_posix(), path.read_text(encoding="utf-8"))
                except (UnicodeDecodeError, UnsafeNotePath):
                    continue
        return batch
