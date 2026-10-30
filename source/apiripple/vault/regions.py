from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

import yaml

from apiripple.brand import LEGACY_REGION_MARKER, REGION_MARKER

REGION_VERSION = 2
# Readers accept both marker names permanently (BR-7); writers use the new one.
BEGIN_RE = re.compile(
    r"<!--\s*(?:" + REGION_MARKER + "|" + re.escape(LEGACY_REGION_MARKER) + r"):begin"
    r"\s+v=(\d+)\s+sha=([a-f0-9]+)\s*-->",
    re.IGNORECASE,
)
END_MARKER = f"<!-- {REGION_MARKER}:end -->"
_END_MARKERS = (END_MARKER, f"<!-- {LEGACY_REGION_MARKER}:end -->")


def _find_end(text: str, start: int) -> tuple[int, int]:
    """Index and length of the first end marker at or after ``start`` (-1 if none)."""
    best = (-1, 0)
    for marker in _END_MARKERS:
        idx = text.find(marker, start)
        if idx >= 0 and (best[0] < 0 or idx < best[0]):
            best = (idx, len(marker))
    return best


TOOL_FRONTMATTER_KEYS = frozenset(
    {
        "aps_api",
        "page_id",
        "source_id",
        "api_title",
        "doc_version",
        "page_kind",
        "display_name",
        "portal_url",
        "cdn_source",
        "content_hash",
        "first_seen",
        "last_changed",
        "http_method",
        "endpoint_path",
        "scopes",
        "tags",
        "status",
        "removed_at",
    }
)


@dataclass
class ParsedNote:
    frontmatter: dict
    generated: str
    user_region: str
    generated_sha: str | None
    has_markers: bool
    frontmatter_error: str | None = None


def _split_frontmatter(text: str) -> tuple[dict, str, str | None]:
    if not text.startswith("---"):
        return {}, text, None
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text, None
    try:
        fm = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        return {}, parts[2].lstrip("\n"), f"Invalid YAML frontmatter: {exc}"
    if not isinstance(fm, dict):
        fm = {}
    return fm, parts[2].lstrip("\n"), None


def _generated_sha(body: str) -> str:
    return hashlib.sha256(body.strip().encode("utf-8")).hexdigest()[:12]


def parse_note(text: str) -> ParsedNote:
    fm, body, fm_error = _split_frontmatter(text)
    match = BEGIN_RE.search(body)
    if not match:
        return ParsedNote(
            frontmatter=fm,
            generated=body.strip(),
            user_region="",
            generated_sha=None,
            has_markers=False,
            frontmatter_error=fm_error,
        )
    begin_end = match.end()
    end_idx, end_len = _find_end(body, begin_end)
    if end_idx < 0:
        generated = body[begin_end:].strip()
        user = ""
    else:
        generated = body[begin_end:end_idx].strip()
        user = body[end_idx + end_len :].strip()
    return ParsedNote(
        frontmatter=fm,
        generated=generated,
        user_region=user,
        generated_sha=match.group(2),
        has_markers=True,
        frontmatter_error=fm_error,
    )


def merge_frontmatter(tool_fm: dict, existing_fm: dict) -> dict:
    merged = dict(existing_fm)
    for key, value in tool_fm.items():
        if key == "tags":
            tool_tags = value if isinstance(value, list) else []
            user_tags = existing_fm.get("tags") if isinstance(existing_fm.get("tags"), list) else []
            seen = set()
            out: list[str] = []
            for tag in list(tool_tags) + list(user_tags):
                if tag not in seen:
                    seen.add(tag)
                    out.append(tag)
            merged["tags"] = out
        elif key in TOOL_FRONTMATTER_KEYS:
            merged[key] = value
    return merged


def wrap_generated(generated: str, marker: str = REGION_MARKER) -> tuple[str, str]:
    sha = _generated_sha(generated)
    wrapped = (
        f"<!-- {marker}:begin v={REGION_VERSION} sha={sha} -->\n"
        f"{generated.strip()}\n"
        f"<!-- {marker}:end -->"
    )
    return wrapped, sha


def compose_note(tool_fm: dict, generated: str, user_region: str) -> tuple[str, str]:
    wrapped, sha = wrap_generated(generated)
    fm_yaml = yaml.safe_dump(merge_frontmatter(tool_fm, {}), sort_keys=False, allow_unicode=True)
    user_block = f"\n\n{user_region.strip()}" if user_region.strip() else ""
    return f"---\n{fm_yaml}---\n\n{wrapped}{user_block}\n", sha


def generated_char_range(full_text: str) -> dict[str, int] | None:
    """Character offsets in full note text for the generated region (inclusive start, exclusive end)."""  # noqa: E501
    match = BEGIN_RE.search(full_text)
    if not match:
        return None
    start = match.start()
    end_idx, end_len = _find_end(full_text, match.end())
    end = end_idx + end_len if end_idx >= 0 else len(full_text)
    return {"start": start, "end": end}


def merge_with_existing(
    existing_text: str | None,
    tool_fm: dict,
    new_generated: str,
) -> tuple[str, str, bool]:
    """Return (full markdown, generated_sha, conflict_detected)."""
    if not existing_text:
        content, sha = compose_note(tool_fm, new_generated, "")
        return content, sha, False

    parsed = parse_note(existing_text)
    conflict = bool(parsed.frontmatter_error)
    if parsed.has_markers and parsed.generated_sha:
        actual_sha = _generated_sha(parsed.generated)
        if actual_sha != parsed.generated_sha:
            conflict = True

    merged_fm = merge_frontmatter(tool_fm, parsed.frontmatter)
    fm_yaml = yaml.safe_dump(merged_fm, sort_keys=False, allow_unicode=True)
    user_block = f"\n\n{parsed.user_region.strip()}" if parsed.user_region.strip() else ""

    def _build(marker: str) -> tuple[str, str]:
        wrapped, sha = wrap_generated(new_generated, marker)
        return f"---\n{fm_yaml}---\n\n{wrapped}{user_block}\n", sha

    content, sha = _build(REGION_MARKER)
    # Never produce a rename-only diff: if the note is unchanged under its old
    # marker name, keep that name and return the existing bytes (BR-7).
    if parsed.has_markers and f"<!-- {LEGACY_REGION_MARKER}:begin" in existing_text.lower():
        legacy_content, legacy_sha = _build(LEGACY_REGION_MARKER)
        if legacy_content == existing_text:
            return legacy_content, legacy_sha, conflict
    return content, sha, conflict
