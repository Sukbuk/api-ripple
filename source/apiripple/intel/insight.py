"""Insight notes and briefs (33 section 7).

An insight is a vault note with two owners. The block between the apiripple markers holds the
observed facts and is rewritten from the stored changes. Everything outside it belongs to the
author and is never touched: ``refresh_insight`` replaces only the marked block.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from apiripple.intel import customers as cust
from apiripple.intel.risk import RISK_LABELS
from apiripple.intel.tiers import humanize_change_line, in_scope, tier_for_change
from apiripple.store.db import Store
from apiripple.vault.regions import BEGIN_RE, _find_end, wrap_generated
from apiripple.web.vault_paths import resolve_vault_path

_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_CHANGES = 100


class InsightError(ValueError):
    pass


def _changes(store: Store, change_ids: list[int]) -> list[dict[str, Any]]:
    if not change_ids or len(change_ids) > MAX_CHANGES:
        raise InsightError(f"Pick between 1 and {MAX_CHANGES} changes")
    marks = ",".join("?" for _ in change_ids)
    with store.connect() as conn:
        rows = conn.execute(
            f"""
            SELECT c.id, c.run_id, c.page_key, c.change_type, c.detail_json, c.source_id,
                   c.technical_risk, c.risk_basis, c.detector, c.entity_ref,
                   c.before_version_id, c.after_version_id, p.display_name, p.portal_url,
                   vb.version_no AS before_no, va.version_no AS after_no
            FROM changes c
            LEFT JOIN pages p ON p.page_key = c.page_key
            LEFT JOIN page_versions vb ON vb.id = c.before_version_id
            LEFT JOIN page_versions va ON va.id = c.after_version_id
            WHERE c.id IN ({marks}) ORDER BY c.id
            """,
            change_ids,
        ).fetchall()
    if len(rows) != len(set(change_ids)):
        raise InsightError("One or more changes were not found")
    out = []
    for row in rows:
        item = dict(row)
        item["detail"] = json.loads(item.pop("detail_json") or "{}")
        out.append(item)
    return out


def observed_block(changes: list[dict[str, Any]]) -> str:
    """The tool-owned facts. Deterministic for the same stored changes."""
    lines = ["## Observed"]
    for c in changes:
        d = c["detail"]
        label = RISK_LABELS.get(c["technical_risk"], "Unclassified")
        title = c.get("display_name") or c["page_key"]
        lines.append(f"- **{label}**: {title}: {d.get('message') or c['change_type']}")
        if c["before_no"] and c["after_no"]:
            evidence = f"version {c['before_no']} to {c['after_no']}"
        else:
            evidence = "Evidence unavailable"
        basis = c["risk_basis"] or "no rule"
        link = f" · [source]({c['portal_url']})" if c.get("portal_url") else ""
        lines.append(f"  - Evidence: {evidence} · detector {c['detector']} · {basis}{link}")
    return "\n".join(lines)


def _frontmatter(changes: list[dict[str, Any]], author: str) -> str:
    fm = {
        "type": "insight",
        "status": "draft",
        "author": author,
        "changes": [c["id"] for c in changes],
        "sources": sorted({c["source_id"] for c in changes if c["source_id"]}),
        "source_urls": sorted({c["portal_url"] for c in changes if c.get("portal_url")}),
        "tags": [],
    }
    return "---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True) + "---\n"


def _domain_folder(store: Store, changes: list[dict[str, Any]]) -> str | None:
    sources = [c["source_id"] for c in changes if c["source_id"]]
    if not sources:
        return None
    with store.connect() as conn:
        row = conn.execute(
            "SELECT d.vault_folder FROM sources s JOIN domains d ON d.id = s.domain_id "
            "WHERE s.id = ?",
            (sources[0],),
        ).fetchone()
    return row["vault_folder"] if row else None


def create_insight(
    store: Store,
    vault: Path,
    *,
    change_ids: list[int],
    title: str,
    author: str = "",
    domain_folder: str | None = None,
    today: str | None = None,
) -> dict[str, Any]:
    title = title.strip()
    if not title or len(title) > 120 or _BAD_NAME.search(title):
        raise InsightError("Title is required, at most 120 characters, with no path characters")
    changes = _changes(store, change_ids)
    folder = domain_folder or _domain_folder(store, changes) or "Insights"
    day = today or datetime.now(UTC).strftime("%Y-%m-%d")
    rel = f"{folder}/_Insights/{day} {title}.md".replace("\\", "/")
    target = resolve_vault_path(vault, rel)
    if target.exists():
        raise InsightError("An insight with that title and date already exists")
    wrapped, _sha = wrap_generated(observed_block(changes))
    body = f"{_frontmatter(changes, author)}\n{wrapped}\n\n## Interpretation\n\n## Follow-up\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
    marks = ",".join("?" for _ in change_ids)
    with store.connect() as conn:
        conn.execute(
            f"UPDATE changes SET insight_note = ? WHERE id IN ({marks})", (rel, *change_ids)
        )
    return {"path": rel, "change_ids": change_ids, "status": "draft"}


def refresh_insight(store: Store, vault: Path, rel: str) -> bool:
    """Rewrite only the marked block from the stored changes. Returns whether bytes changed."""
    target = resolve_vault_path(vault, rel)
    text = target.read_text(encoding="utf-8")
    match = BEGIN_RE.search(text)
    if not match:
        raise InsightError("The note has no tool-owned block")
    end_idx, end_len = _find_end(text, match.end())
    if end_idx < 0:
        raise InsightError("The tool-owned block is not closed")
    fm = yaml.safe_load(text.split("---", 2)[1]) or {}
    ids = [int(i) for i in fm.get("changes") or []]
    wrapped, _ = wrap_generated(observed_block(_changes(store, ids)))
    new_text = text[: match.start()] + wrapped + text[end_idx + end_len :]
    if new_text == text:
        return False
    target.write_text(new_text, encoding="utf-8")
    return True


def prepare_brief(
    store: Store,
    *,
    change_ids: list[int],
    insight_paths: list[str] | None = None,
    vault: Path | None = None,
    title: str = "Change brief",
) -> str:
    """One Markdown file from picked changes and insights. Offline; no customer data is added."""
    changes = _changes(store, change_ids)
    parts = [f"# {title.strip() or 'Change brief'}", "", observed_block(changes), ""]
    if insight_paths and vault is not None:
        parts.append("## Insights")
        for rel in insight_paths[:20]:
            text = resolve_vault_path(vault, rel).read_text(encoding="utf-8")
            parts += ["", f"### {Path(rel).stem}", "", text.split("---", 2)[-1].strip()]
    parts += [
        "",
        "_Reviewed means the author checked the source and the wording. It is not approval "
        "or verification of customer impact._",
        "",
    ]
    return "\n".join(parts)


def _customer_changes(
    store: Store, customer: dict[str, Any], since_iso: str | None
) -> list[dict[str, Any]]:
    clauses = ["c.is_baseline = 0"]
    params: list[Any] = []
    sources = customer.get("source_ids") or []
    if sources:
        marks = ",".join("?" for _ in sources)
        clauses.append(f"c.source_id IN ({marks})")
        params.extend(sources)
    if since_iso:
        clauses.append("r.started_at >= ?")
        params.append(since_iso)
    where = " AND ".join(clauses)
    with store.connect() as conn:
        rows = conn.execute(
            f"""
            SELECT c.id, c.run_id, c.page_key, c.change_type, c.detail_json, c.source_id,
                   c.operation, c.technical_risk, c.risk_basis, c.detector, c.entity_ref,
                   c.before_version_id, c.after_version_id, p.display_name, p.portal_url, p.page_id,
                   vb.version_no AS before_no, va.version_no AS after_no, r.started_at AS run_at
            FROM changes c
            JOIN runs r ON r.id = c.run_id
            LEFT JOIN pages p ON p.page_key = c.page_key
            LEFT JOIN page_versions vb ON vb.id = c.before_version_id
            LEFT JOIN page_versions va ON va.id = c.after_version_id
            WHERE {where}
            ORDER BY r.started_at DESC, c.id DESC
            LIMIT 500
            """,
            params,
        ).fetchall()
    manifest = customer.get("manifest") or {}
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["detail"] = json.loads(item.pop("detail_json") or "{}")
        if manifest and not in_scope(item, None, manifest):
            continue
        item["tier"] = tier_for_change(item, None, manifest)
        if item["tier"] == "background":
            continue
        out.append(item)
    return out


def prepare_customer_brief(
    store: Store,
    customer_id: str,
    since_iso: str | None,
    title: str = "Customer brief",
) -> str:
    """One-page summary for a customer manifest since a date, with citations."""
    customer = cust.get_customer(store, customer_id)
    if customer is None:
        raise InsightError("Customer not found")
    changes = _customer_changes(store, customer, since_iso)
    heading = title.strip() or "Customer brief"
    since_line = since_iso or "the beginning"
    parts = [
        f"# {heading}",
        "",
        f"_Customer **{customer['name']}** · changes since {since_line}_",
        "",
    ]
    if not changes:
        parts.append("_No material changes in this window._")
        parts.append("")
        return "\n".join(parts)

    by_source: dict[str, list[dict[str, Any]]] = {}
    for row in changes:
        by_source.setdefault(str(row.get("source_id") or "unknown"), []).append(row)

    for source_id in sorted(by_source):
        parts.append(f"## {source_id}")
        for row in by_source[source_id]:
            line = humanize_change_line(row)
            portal = row.get("portal_url") or ""
            evidence = (
                f"versions {row['before_no']}→{row['after_no']}"
                if row.get("before_no") and row.get("after_no")
                else "evidence unavailable"
            )
            link = f" · [source]({portal})" if portal else ""
            parts.append(f"- {line} (change #{row['id']}, {evidence}){link}")
        parts.append("")

    parts.extend(
        [
            "_Each line links to the stored change row and source URL. Reviewed means the author "
            "checked the source and the wording; it is not approval or verification of customer "
            "impact._",
            "",
        ]
    )
    return "\n".join(parts)
