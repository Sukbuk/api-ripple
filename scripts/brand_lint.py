#!/usr/bin/env python3
"""Fail if the previous product name leaks into source, web code, scripts, docker or the README.

Plan v4 BR-2 verify. Allowed: files listed in ALLOW_FILES (compatibility shims that must name
the old identifiers), and any line that has the marker ``legacy-brand`` on it or within the two
lines before it. Docs under docs/ and tests are history and are not scanned.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "legacy-brand"
PATTERN = re.compile(r"tas[-_ ]sync|\bTAS_[A-Z]|X-TAS|tas\.local|\.tas-sync|tassync", re.IGNORECASE)

SCAN = (
    "source/",
    "web/src/",
    "web/e2e/",
    "web/index.html",
    "scripts/",
    "docker/",
    "README.md",
    "justfile",
    "pyproject.toml",
    ".env-example",
)
SKIP_PARTS = ("/static/", "/vendor/", "/__pycache__/", "requirements-freeze.txt", "egg-info")
ALLOW_FILES = {
    "source/apiripple/brand.py",  # names every legacy identifier once
    "source/apiripple/envvars.py",  # reads TAS_* by prefix
    "source/tas_sync/__init__.py",  # the deprecated import shim
    "web/src/brand.ts",  # legacy storage keys
    "web/src/migrateStorage.test.ts",
    # OS scheduler units are replaced by the single in-process scheduler in A2 (D-8, BR-12).
    "source/apiripple/schedule_install.py",
    "scripts/brand_lint.py",
}


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode()
    return [f for f in out.split("\0") if f]


def main() -> int:
    problems: list[str] = []
    for rel in tracked_files():
        skipped = any(s in f"/{rel}" for s in SKIP_PARTS)
        if not rel.startswith(SCAN) or rel in ALLOW_FILES or skipped:
            continue
        path = ROOT / rel
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for i, line in enumerate(lines):
            if not PATTERN.search(line):
                continue
            if MARKER in line or any(MARKER in lines[j] for j in range(max(0, i - 2), i)):
                continue
            problems.append(f"{rel}:{i + 1}: {line.strip()[:120]}")
    if problems:
        print(f"brand-lint: {len(problems)} unmarked legacy-name reference(s):")
        print("\n".join(problems))
        print(f"Rename them, or mark a deliberate compatibility line with '{MARKER}'.")
        return 1
    print("brand-lint: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
