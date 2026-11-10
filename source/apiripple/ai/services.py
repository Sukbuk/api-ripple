"""Read-only AI drafting: never writes risk or database fields."""

from __future__ import annotations

import json
from typing import Any

from apiripple.agent import services as agent
from apiripple.ai.client import AnthropicClient
from apiripple.intel import customers as cust
from apiripple.intel import evidence as ev
from apiripple.intel import insight
from apiripple.intel.tiers import in_scope, tier_for_change
from apiripple.store.db import Store

_SYSTEM = (
    "You are a technical adoption assistant for API documentation changes. "
    "Use only the supplied evidence. Do not invent facts. Do not classify or change "
    "technical risk labels. Mark prose as draft. Cite change ids and note paths when given."
)


def _change_rows(store: Store, change_ids: list[int]) -> list[dict[str, Any]]:
    return insight._changes(store, change_ids)  # noqa: SLF001 — shared change loader


def _customer_blurb(store: Store, customer_id: str | None) -> str:
    if not customer_id:
        return ""
    customer = cust.get_customer(store, customer_id)
    if customer is None:
        return ""
    manifest = customer.get("manifest") or {}
    return (
        f"Customer: {customer['name']} (id {customer['id']}). "
        f"Manifest scope: {json.dumps(manifest, sort_keys=True)[:4000]}"
    )


def _evidence_bundle(store: Store, change_ids: list[int]) -> str:
    parts = [insight.observed_block(_change_rows(store, change_ids))]
    for cid in change_ids:
        bundle = ev.build_evidence(store, cid)
        if not bundle or not bundle.get("evidence_available"):
            continue
        diff = (bundle.get("unified_diff") or "").strip()
        if diff:
            parts.append(f"\n### Change #{cid} diff (excerpt)\n```\n{diff[:8000]}\n```")
    return "\n".join(parts)


def draft_brief_markdown(
    store: Store,
    *,
    change_ids: list[int],
    customer_id: str | None = None,
    title: str = "Change brief",
    client: AnthropicClient | None = None,
) -> dict[str, Any]:
    offline = insight.prepare_brief(store, change_ids=change_ids, title=title)
    client = client or AnthropicClient()
    user = (
        f"Title: {title}\n\n"
        f"{_customer_blurb(store, customer_id)}\n\n"
        "Evidence from the product (deterministic):\n"
        f"{_evidence_bundle(store, change_ids)}\n\n"
        "Write a meeting-ready brief in Markdown. Start with a short summary, then bullets "
        "grouped by theme. Prefix the document with a line: _Generated draft — verify against "
        "linked evidence._ Each bullet should reference a change id."
    )
    text, usage = client.complete(system=_SYSTEM, user=user)
    body = (
        "_Generated draft — verify against linked evidence._\n\n"
        f"{text.strip()}\n\n---\n\n## Source evidence\n\n{offline}"
    )
    return {
        "markdown": body,
        "generated_draft": True,
        "change_ids": change_ids,
        "usage": usage,
    }


def explain_change_markdown(
    store: Store,
    *,
    change_id: int,
    customer_id: str | None = None,
    client: AnthropicClient | None = None,
) -> dict[str, Any]:
    rows = _change_rows(store, [change_id])
    row = rows[0]
    manifest = None
    if customer_id:
        customer = cust.get_customer(store, customer_id)
        if customer is None:
            raise ValueError("Customer not found")
        manifest = customer.get("manifest") or {}
        row = {
            **row,
            "tier": tier_for_change(row, None, manifest),
            "affects_customer": in_scope(row, None, manifest),
        }
    client = client or AnthropicClient()
    bundle = ev.build_evidence(store, change_id) or {}
    record_keys = ("id", "technical_risk", "change_type", "detail", "portal_url")
    record_json = json.dumps({k: row.get(k) for k in record_keys}, default=str)
    user = (
        f"{_customer_blurb(store, customer_id)}\n\n"
        f"Change record:\n{record_json}\n\n"
        f"Evidence:\n{json.dumps(bundle, default=str)[:12000]}\n\n"
        "Explain what this change means for someone maintaining API integrations. "
        "Do not change or restate risk as a new classification; refer to the stored "
        "technical_risk label if needed."
    )
    text, usage = client.complete(system=_SYSTEM, user=user)
    return {
        "markdown": f"_Generated draft — verify against linked evidence._\n\n{text.strip()}",
        "change_id": change_id,
        "usage": usage,
    }


def ask_vault_markdown(
    store: Store,
    *,
    question: str,
    domain_id: str | None = None,
    source_id: str | None = None,
    limit: int = 8,
    client: AnthropicClient | None = None,
) -> dict[str, Any]:
    q = question.strip()
    if not q:
        raise ValueError("Question is required")
    hits = agent.search_docs(store, q, domain_id=domain_id, source_id=source_id, limit=limit)
    passages: list[str] = []
    citations: list[dict[str, Any]] = []
    for result in hits.get("results") or []:
        doc = agent.get_document(store, result["page_id"], max_chars=6000)
        if not doc:
            continue
        cite = doc.get("citations") or []
        if cite:
            citations.append(cite[0])
        passages.append(
            f"### {doc.get('title') or doc['page_id']} ({doc['page_id']})\n"
            f"Path: {(cite[0].get('note_path') if cite else '') or 'unknown'}\n\n"
            f"{(doc.get('markdown') or '')[:6000]}"
        )
    if not passages:
        return {
            "markdown": "_No matching vault passages were found for that question._",
            "citations": [],
            "usage": {},
        }
    client = client or AnthropicClient()
    user = (
        f"Question: {q}\n\nPassages from the synced vault:\n\n"
        + "\n\n".join(passages)
        + "\n\nAnswer using only these passages. End with a 'Sources' list of note_path values."
    )
    text, usage = client.complete(system=_SYSTEM, user=user, max_tokens=2048)
    return {
        "markdown": text.strip(),
        "citations": citations,
        "usage": usage,
    }
