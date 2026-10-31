"""Measure change intelligence against the frozen labelled events (33 section 10).

``python -m apiripple.intel.metrics tests/fixtures/intel`` prints the numbers and exits 1 when
any falls below ``baseline.json``. Events are written to a throwaway database, twice, so the
duplicate count is real: a second pass must add no rows.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from apiripple.intel import watchlists as wl
from apiripple.store.db import Store, page_key


def _load(folder: Path) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, float]]:
    data = json.loads((folder / "events.json").read_text(encoding="utf-8"))
    baseline = json.loads((folder / "baseline.json").read_text(encoding="utf-8"))
    return data["watchlist"], data["events"], baseline


def measure(folder: Path) -> dict[str, Any]:
    rules, events, _baseline = _load(folder)
    for event in events:
        if event["labels"]["a"] != event["labels"]["b"]:
            raise ValueError(f"Labellers disagree on event {event['id']}")
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "intel.db")
        store.init_schema()
        run_id = store.start_run(trigger="metrics")
        keys: dict[int, str] = {}
        for event in events:
            key = page_key(event["source_id"], f"{event['id']}:{event['page']}")
            keys[event["id"]] = key
            store.upsert_page(
                key,
                source_id=event["source_id"],
                cdn_source=f"{event['id']}",
                portal_url=f"https://example.test/{event['id']}",
                display_name=event["page"],
                etag=None,
                last_modified=None,
                content_hash="x",
                content_changed=True,
                page_id=f"p{event['id']}",
            )

        def record_all() -> dict[int, int | None]:
            return {
                e["id"]: store.record_change(
                    run_id,
                    keys[e["id"]],
                    e["change_type"],
                    e["detail"],
                    source_id=e["source_id"],
                )
                for e in events
            }

        first = record_all()
        second = record_all()
        with store.connect() as conn:
            stored = {
                r["id"]: r["technical_risk"]
                for r in conn.execute("SELECT id, technical_risk FROM changes")
            }
        correct = 0
        false_breaking = 0
        for event in events:
            got = stored[first[event["id"]]]
            correct += got == event["expected_risk"]
            false_breaking += got == "breaking" and event["expected_risk"] != "breaking"
        duplicates = sum(1 for v in second.values() if v is not None)

        clean = wl.clean_rules(rules)
        matched = wl.matching_change_ids(store, clean, [int(i) for i in first.values() if i])
        tp = sum(1 for e in events if e["relevant"] and first[e["id"]] in matched)
        fp = sum(1 for e in events if not e["relevant"] and first[e["id"]] in matched)
        fn = sum(1 for e in events if e["relevant"] and first[e["id"]] not in matched)
    return {
        "events": len(events),
        "accuracy": correct / len(events),
        "false_breaking": false_breaking,
        "duplicates": duplicates,
        "precision": tp / (tp + fp) if tp + fp else 1.0,
        "recall": tp / (tp + fn) if tp + fn else 1.0,
    }


def check(result: dict[str, Any], baseline: dict[str, float]) -> list[str]:
    failures = []
    if result["accuracy"] < baseline["min_accuracy"]:
        failures.append(f"accuracy {result['accuracy']:.3f} < {baseline['min_accuracy']}")
    if result["false_breaking"] > baseline["max_false_breaking"]:
        failures.append(f"false breaking {result['false_breaking']}")
    if result["duplicates"] > baseline["max_duplicates"]:
        failures.append(f"duplicates {result['duplicates']}")
    if result["precision"] < baseline["min_precision"]:
        failures.append(f"precision {result['precision']:.3f}")
    if result["recall"] < baseline["min_recall"]:
        failures.append(f"recall {result['recall']:.3f}")
    return failures


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    folder = Path(args[0] if args else "tests/fixtures/intel")
    result = measure(folder)
    for name, value in result.items():
        print(f"{name}: {value:.3f}" if isinstance(value, float) else f"{name}: {value}")
    failures = check(result, _load(folder)[2])
    for line in failures:
        print(f"FAIL {line}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
