"""T2: dry-run and apply backlog reclassification for ``changes.is_baseline``."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from apiripple.intel.evidence import feed_evidence_sql
from apiripple.store.db import Store


def _feed_evidence_on_changes() -> str:
    return feed_evidence_sql().replace("c.", "changes.")

_MIGRATIONS = Path(__file__).resolve().parents[1] / "store" / "migrations"


def _migration_011_body() -> str:
    text = (_MIGRATIONS / "011_baseline_artifacts.sql").read_text(encoding="utf-8")
    parts = [
        piece.strip()
        for piece in text.split(";")
        if piece.strip().startswith("UPDATE changes SET is_baseline = 1")
    ]
    if not parts:
        raise FileNotFoundError("011_baseline_artifacts.sql missing UPDATE block")
    return ";\n".join(f"{p};" for p in parts)


@dataclass
class ReclassifyReport:
    before_baseline: int
    before_visible: int
    after_baseline: int
    after_visible: int
    flagged: dict[str, int] = field(default_factory=dict)
    dry_run: bool = True
    backup_path: Path | None = None


def _counts(conn: Any) -> tuple[int, int]:
    total = int(conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0])
    baseline = int(conn.execute("SELECT COUNT(*) FROM changes WHERE is_baseline = 1").fetchone()[0])
    return baseline, total - baseline


def _count_rule(conn: Any, where_extra: str, params: tuple[Any, ...] = ()) -> int:
    sql = f"SELECT COUNT(*) FROM changes WHERE is_baseline = 0 AND ({where_extra})"
    return int(conn.execute(sql, params).fetchone()[0])


def _rule_sql() -> dict[str, str]:
    ev = _feed_evidence_on_changes()
    return {
        "origin_tool_parser": (
            "json_extract(detail_json, '$.origin') IN ('tool', 'parser_upgrade')"
        ),
        "reparse_runs": "run_id IN (SELECT id FROM runs WHERE kind = 'reparse')",
        "legacy_unclassified": (
            "technical_risk = 'unknown' AND fingerprint IS NULL "
            "AND json_extract(detail_json, '$.origin') IS NULL"
        ),
        "prose_without_evidence": (
            f"LOWER(json_extract(detail_json, '$.message')) LIKE '%prose section%' "
            f"AND NOT {ev}"
        ),
        "parser_bump_runs_no_evidence": (
            f"(run_id IN (11, 15, 19) OR (run_id >= 46 AND run_id <= 60)) AND NOT {ev}"
        ),
    }


def _apply_011(conn: Any) -> int:
    before = int(conn.execute("SELECT COUNT(*) FROM changes WHERE is_baseline = 1").fetchone()[0])
    conn.executescript(_migration_011_body())
    after = int(conn.execute("SELECT COUNT(*) FROM changes WHERE is_baseline = 1").fetchone()[0])
    return after - before


def _combined_where(rules: dict[str, str]) -> str:
    return " OR ".join(f"({sql})" for sql in rules.values())


def reclassify(
    store: Store,
    *,
    dry_run: bool = True,
    backup: bool = True,
    backup_dest: Path | None = None,
) -> ReclassifyReport:
    """Flag artifact rows as baseline (reversible: ``UPDATE changes SET is_baseline = 0``)."""
    rules = _rule_sql()
    report = ReclassifyReport(0, 0, 0, 0, dry_run=dry_run)

    with store.connect() as conn:
        report.before_baseline, report.before_visible = _counts(conn)
        for name, where in rules.items():
            report.flagged[name] = _count_rule(conn, where)

        if dry_run:
            would_flag = _count_rule(conn, _combined_where(rules))
            report.flagged["combined_unique"] = would_flag
            report.after_baseline = report.before_baseline + would_flag
            report.after_visible = report.before_visible - would_flag
            report.flagged["migration_011_estimate"] = _count_rule(
                conn,
                "technical_risk = 'unknown' AND change_type = 'page' "
                "AND json_extract(detail_json, '$.message') = 'New page discovered'",
            )
            return report

    backup_path: Path | None = None
    if backup:
        from apiripple.backup import backup_workspace
        from apiripple.config import get_settings

        backup_path = backup_workspace(get_settings(), backup_dest)

    with store.connect() as conn:
        report.before_baseline, report.before_visible = _counts(conn)
        conn.execute(
            "UPDATE changes SET is_baseline = 1 WHERE is_baseline = 0 "
            f"AND ({_combined_where(rules)})"
        )
        flagged_011 = _apply_011(conn)
        report.flagged["migration_011_applied"] = flagged_011
        report.after_baseline, report.after_visible = _counts(conn)

    report.backup_path = backup_path
    return report


def format_report(report: ReclassifyReport) -> str:
    lines = [
        f"Baseline rows: {report.before_baseline} → {report.after_baseline}",
        f"Visible (non-baseline): {report.before_visible} → {report.after_visible}",
    ]
    for rule, count in sorted(report.flagged.items()):
        lines.append(f"  {rule}: {count}")
    if report.backup_path:
        lines.append(f"Backup: {report.backup_path}")
    if report.dry_run:
        lines.append("Dry run only — pass --apply to write changes.")
    return "\n".join(lines)
