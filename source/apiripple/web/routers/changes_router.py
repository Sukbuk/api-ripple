from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Response

from apiripple.config import get_settings
from apiripple.diff.text import unified_markdown_diff
from apiripple.store.db import Store
from apiripple.web.schemas import ChangesPage, ChangesSummary, PageVersionDiff, PageVersions

router = APIRouter(prefix="/api/changes", tags=["changes"])


@router.get("", response_model=ChangesPage)
def api_changes(
    limit: int = 50,
    offset: int = 0,
    run_id: int | None = None,
    from_run: int | None = None,
    to_run: int | None = None,
    change_type: str | None = None,
    source_id: str | None = None,
    severity: str | None = None,
    q: str | None = None,
    risk: str | None = None,
    since: str | None = None,
    include_baseline: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    return store.list_changes(
        limit=limit,
        offset=offset,
        run_id=run_id,
        from_run_id=from_run,
        to_run_id=to_run,
        change_type=change_type or None,
        source_id=source_id or None,
        severity=severity or None,
        q=q,
        risk=risk or None,
        since=since or None,
        include_baseline=include_baseline,
    )


@router.get("/legacy")
def api_changes_legacy(limit: int = 100) -> list[dict[str, Any]]:
    """Backward-compatible flat list (deprecated)."""
    settings = get_settings()
    store = Store(settings.db_path())
    page = store.list_changes(limit=limit, offset=0)
    return page["items"]


@router.get("/runs")
def api_change_runs(limit: int = 30) -> list[dict[str, Any]]:
    settings = get_settings()
    return Store(settings.db_path()).list_runs(limit)


@router.get("/summary", response_model=ChangesSummary)
def api_changes_summary(
    from_run: int | None = None,
    to_run: int | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    return store.summarize_changes(from_run_id=from_run, to_run_id=to_run)


@router.get("/versions", response_model=PageVersions)
def api_page_versions(page_id: str, limit: int = 50) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    versions = store.list_page_versions(page_id, limit=limit)
    return {"page_id": page_id, "versions": versions}


@router.get("/diff", response_model=PageVersionDiff)
def api_version_diff(
    page_id: str,
    from_version: int,
    to_version: int,
) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    before = store.get_page_version(page_id, from_version)
    after = store.get_page_version(page_id, to_version)
    if not before or not after:
        raise HTTPException(status_code=404, detail="One or both versions not found")
    md_before = before.get("markdown") or ""
    md_after = after.get("markdown") or ""
    return {
        "page_id": page_id,
        "from_version": from_version,
        "to_version": to_version,
        "unified_diff": unified_markdown_diff(md_before, md_after),
        "markdown_before": md_before,
        "markdown_after": md_after,
    }


@router.get("/digest/{run_id}")
def api_digest_export(run_id: int) -> Response:
    settings = get_settings()
    report = settings.resolved_data_dir() / "reports" / f"run-{run_id}.json"
    if not report.is_file():
        raise HTTPException(status_code=404, detail="Digest report not found for run")
    data = json.loads(report.read_text(encoding="utf-8"))
    return Response(
        content=json.dumps(data, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="run-{run_id}-digest.json"'},
    )
