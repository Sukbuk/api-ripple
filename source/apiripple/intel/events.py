"""Scheduled notification events: ``source.stale``, ``digest.weekly`` (33 section 8) and
``postman.collection_changed`` (37 section 11).

Both are plain events: a rule decides whether anyone is told. Each has a dedupe key so running the
check many times a day sends nothing twice.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from apiripple.notify.hub import emit_notification_event
from apiripple.registry.repo import RegistryRepo
from apiripple.registry.state import SourceStateRepo
from apiripple.store.db import Store

DEFAULT_STALE_HOURS = 72
DIGEST_DAYS = 7
DIGEST_TOP = 10


def _parse(stamp: str | None) -> datetime | None:
    if not stamp:
        return None
    try:
        parsed = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def check_stale_sources(
    store: Store, *, now: datetime | None = None, stale_after_hours: int = DEFAULT_STALE_HOURS
) -> list[str]:
    """Emit ``source.stale`` for each enabled source whose last success is too old.

    A source that has never succeeded is not stale (it is "never run" or failing, and the run
    status says so). Returns the ids that were newly reported.
    """
    moment = now or datetime.now(UTC)
    limit = moment - timedelta(hours=stale_after_hours)
    states = SourceStateRepo(store)
    reported: list[str] = []
    for source in RegistryRepo(store).list_sources():
        if not source.get("enabled"):
            continue
        last = states.get(source["id"]).get("last_success_at")
        when = _parse(last)
        if when is None or when >= limit:
            continue
        before = emit_count(store)
        emit_notification_event(
            store,
            "source.stale",
            {
                "source_id": source["id"],
                "last_success_at": last,
                "stale_after_hours": stale_after_hours,
                "message": f"{source['display_name']} has not synced successfully since {last}",
            },
            dedupe_key=f"stale:{source['id']}:{last}",
        )
        if emit_count(store) > before:
            reported.append(source["id"])
    return reported


def check_postman_collections(store: Store) -> list[int]:
    """Emit ``postman.collection_changed`` for each saved collection that has fallen behind.

    A collection is behind when a page in it changed after its last download, or was removed. The
    dedupe key holds the exact set of pages and versions, so it is reported once per state, and
    again only if something else changes. Downloading the collection clears it. Returns the ids
    that were newly reported.
    """
    from apiripple.postman.repo import PostmanRepo

    reported: list[int] = []
    for entry in PostmanRepo(store).attention():
        before = emit_count(store)
        parts = []
        if entry["changed"]:
            parts.append(f"{entry['changed']} changed")
        if entry["missing"]:
            parts.append(f"{entry['missing']} no longer in the documentation")
        emit_notification_event(
            store,
            "postman.collection_changed",
            {
                "collection_id": entry["id"],
                "name": entry["name"],
                "changed": entry["changed"],
                "missing": entry["missing"],
                "message": f"Postman collection '{entry['name']}': " + ", ".join(parts),
            },
            dedupe_key=f"postman:{entry['id']}:{entry['fingerprint']}",
        )
        if emit_count(store) > before:
            reported.append(entry["id"])
    return reported


def emit_count(store: Store) -> int:
    with store.connect() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM notify_events").fetchone()[0])


def weekly_digest_payload(store: Store, now: datetime) -> dict[str, Any]:
    since = (now - timedelta(days=DIGEST_DAYS)).replace(microsecond=0).isoformat()
    with store.connect() as conn:
        by_risk = {
            r["technical_risk"]: r["n"]
            for r in conn.execute(
                "SELECT c.technical_risk, COUNT(*) AS n FROM changes c "
                "JOIN runs r ON r.id = c.run_id WHERE r.started_at >= ? AND c.is_baseline = 0 "
                "GROUP BY c.technical_risk",
                (since,),
            )
        }
        top = [
            {
                "change_id": r["id"],
                "technical_risk": r["technical_risk"],
                "risk_basis": r["risk_basis"],
                "source_id": r["source_id"],
                "message": r["message"],
            }
            for r in conn.execute(
                "SELECT c.id, c.technical_risk, c.risk_basis, c.source_id, "
                "json_extract(c.detail_json, '$.message') AS message FROM changes c "
                "JOIN runs r ON r.id = c.run_id WHERE r.started_at >= ? AND c.is_baseline = 0 "
                "AND c.technical_risk IN ('breaking', 'potential_breaking') "
                "AND c.review_status IN ('new', 'saved') "
                "ORDER BY CASE c.technical_risk WHEN 'breaking' THEN 0 ELSE 1 END, c.id DESC "
                "LIMIT ?",
                (since, DIGEST_TOP),
            )
        ]
    return {
        "since": since,
        "total": sum(by_risk.values()),
        "by_risk": by_risk,
        "top": top,
        "message": f"{sum(by_risk.values())} changes in the last {DIGEST_DAYS} days",
    }


def emit_weekly_digest(store: Store, *, now: datetime | None = None) -> str | None:
    """Emit one ``digest.weekly`` per ISO week, only when something changed."""
    moment = now or datetime.now(UTC)
    payload = weekly_digest_payload(store, moment)
    if not payload["total"]:
        return None
    year, week, _ = moment.isocalendar()
    return emit_notification_event(
        store, "digest.weekly", payload, dedupe_key=f"digest:{year}-W{week:02d}"
    )


def run_intel_checks(store: Store, *, now: datetime | None = None) -> dict[str, Any]:
    """What the scheduler calls once a day."""
    return {
        "stale": check_stale_sources(store, now=now),
        "digest": emit_weekly_digest(store, now=now),
        "postman": check_postman_collections(store),
    }
