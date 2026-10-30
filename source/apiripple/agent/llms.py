"""``llms.txt``, ``llms-full.txt`` and ``llms-changes.txt`` for one domain.

Derived only from stored documents and recorded changes, in a fixed order and with no clock, so
two runs on the same data give the same bytes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apiripple.agent import services
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store

FILES = ("llms.txt", "llms-full.txt", "llms-changes.txt")
CHANGE_LIMIT = 200


def _documents(store: Store, domain_id: str) -> list[dict[str, Any]]:
    rows = services.doc_rows(store, domain_id=domain_id)
    return sorted(rows, key=lambda r: (r["source_id"], r["display_name"] or "", r["page_id"]))


def _index(domain: dict[str, Any], docs: list[dict[str, Any]]) -> str:
    lines = [f"# {domain['display_name']}", ""]
    if domain.get("description"):
        lines += [f"> {domain['description']}", ""]
    source = None
    for row in docs:
        if row["source_id"] != source:
            source = row["source_id"]
            lines += [f"## {source}", ""]
        title = row["display_name"] or row["page_id"]
        link = row["portal_url"] or row["note_path"] or row["page_id"]
        lines.append(f"- [{title}]({link}): {row['kind'] or 'document'}")
    return "\n".join(lines).rstrip() + "\n"


def _full(domain: dict[str, Any], docs: list[dict[str, Any]]) -> str:
    parts = [f"# {domain['display_name']}\n"]
    for row in docs:
        title = row["display_name"] or row["page_id"]
        parts.append(f"\n---\n\n## {title}\n\nSource: {row['portal_url'] or row['page_id']}\n")
        parts.append("\n" + (row["markdown"] or "").strip() + "\n")
    return "".join(parts)


def _changes(store: Store, domain: dict[str, Any]) -> str:
    items: list[dict[str, Any]] = []
    for src in services.list_sources(store, domain["id"]):
        page = services.list_changes(store, limit=services.MAX_LIMIT, source_id=src["id"])
        items += page["items"]
    items.sort(key=lambda i: -i["id"])
    lines = [f"# {domain['display_name']}: recent changes", ""]
    for item in items[:CHANGE_LIMIT]:
        detail = item["detail"]
        risk = item.get("technical_risk") or detail.get("severity") or "unknown"
        title = item.get("display_name") or item["page_key"]
        where = item.get("portal_url") or item.get("note_path") or item["page_key"]
        lines.append(
            f"- run {item['run_id']} · {risk} · [{title}]({where}): {detail.get('message', '')}"
        )
    return "\n".join(lines).rstrip() + "\n"


def build_llms(store: Store, domain_id: str) -> dict[str, str]:
    domain = RegistryRepo(store).require_domain(domain_id)
    docs = _documents(store, domain_id)
    return {
        "llms.txt": _index(domain, docs),
        "llms-full.txt": _full(domain, docs),
        "llms-changes.txt": _changes(store, domain),
    }


def write_llms(store: Store, domain_id: str, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, text in build_llms(store, domain_id).items():
        path = out_dir / name
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written
