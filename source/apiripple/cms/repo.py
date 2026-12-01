"""Persistence for the pipeline control center's preview and push history (the audit log)."""

from __future__ import annotations

import json
from typing import Any

from apiripple.store.db import Store, utc_now_iso


class CmsPipelineRepo:
    def __init__(self, store: Store) -> None:
        self.store = store

    def record(
        self,
        *,
        kind: str,
        status: str,
        started_at: str,
        finished_at: str | None = None,
        job_id: int | None = None,
        bundle_run_id: int | None = None,
        manifest_sha256: str | None = None,
        cms_fingerprint_before: str | None = None,
        cms_fingerprint_after: str | None = None,
        files_added: int = 0,
        files_changed: int = 0,
        breaking_count: int = 0,
        unmapped_count: int = 0,
        acknowledged: bool = False,
        summary: dict[str, Any] | None = None,
        pr_markdown: str = "",
        actor: str = "ui",
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> int:
        with self.store.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO cms_pipeline (
                    job_id, kind, status, started_at, finished_at, bundle_run_id, manifest_sha256,
                    cms_fingerprint_before, cms_fingerprint_after, files_added, files_changed,
                    breaking_count, unmapped_count, acknowledged, summary_json, pr_markdown, actor,
                    error_code, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    kind,
                    status,
                    started_at,
                    finished_at,
                    bundle_run_id,
                    manifest_sha256,
                    cms_fingerprint_before,
                    cms_fingerprint_after,
                    files_added,
                    files_changed,
                    breaking_count,
                    unmapped_count,
                    1 if acknowledged else 0,
                    json.dumps(summary or {}),
                    pr_markdown,
                    actor,
                    error_code,
                    error_message,
                ),
            )
            return int(cur.lastrowid)

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.store.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cms_pipeline ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [self._row(r) for r in rows]

    def latest(self, kind: str | None = None) -> dict[str, Any] | None:
        with self.store.connect() as conn:
            if kind is None:
                row = conn.execute(
                    "SELECT * FROM cms_pipeline ORDER BY id DESC LIMIT 1"
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM cms_pipeline WHERE kind = ? ORDER BY id DESC LIMIT 1", (kind,)
                ).fetchone()
        return self._row(row) if row else None

    @staticmethod
    def _row(row: Any) -> dict[str, Any]:
        d = dict(row)
        d["summary"] = json.loads(d.pop("summary_json", None) or "{}")
        d["acknowledged"] = bool(d.get("acknowledged"))
        return d


def now_iso() -> str:
    return utc_now_iso()
