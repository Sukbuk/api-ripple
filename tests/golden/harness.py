from __future__ import annotations

import json
import re
from pathlib import Path

GOLDEN_ROOT = Path(__file__).resolve().parent
FIXTURES_ROOT = GOLDEN_ROOT.parent / "fixtures"
MANIFEST_PATH = GOLDEN_ROOT / "corpus_manifest.json"

_VOLATILE_FM = re.compile(
    r"^(first_seen|last_changed|content_hash|cdn_source|page_id):\s*",
    re.MULTILINE,
)
_DIGEST_LINE = re.compile(r"^\d{4}-\d{2}-\d{2} Weekly Digest\.md$")


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def normalize_vault_note(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        if _VOLATILE_FM.match(line):
            continue
        lines.append(line)
    return "\n".join(lines).strip() + "\n"


def collect_aps_notes(vault_dir: Path) -> dict[str, str]:
    aps = vault_dir / "APS"
    if not aps.is_dir():
        return {}
    out: dict[str, str] = {}
    for path in sorted(aps.rglob("*.md")):
        if path.name.startswith("_"):
            continue
        rel = path.relative_to(vault_dir).as_posix()
        out[rel] = normalize_vault_note(path.read_text(encoding="utf-8"))
    return out


def golden_vault_dir() -> Path:
    return GOLDEN_ROOT / "vault"


def write_golden(notes: dict[str, str]) -> None:
    base = golden_vault_dir()
    for rel, body in notes.items():
        dest = base / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")


def assert_matches_golden(notes: dict[str, str]) -> None:
    base = golden_vault_dir()
    expected_paths = {
        p.relative_to(base).as_posix() for p in base.rglob("*.md") if not p.name.startswith("_")
    }
    actual_paths = set(notes.keys())
    assert actual_paths == expected_paths, (
        f"path set mismatch\nextra={actual_paths - expected_paths}\nmissing={expected_paths - actual_paths}"  # noqa: E501
    )
    for rel, body in notes.items():
        golden = (base / rel).read_text(encoding="utf-8")
        assert body == golden, f"content mismatch for {rel}"
