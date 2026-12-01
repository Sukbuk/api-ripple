"""Control center API: preview and push the data bundle into the CMS, and read the history.

Every mutating route only enqueues a job; the work runs on the shared queue (apiripple.cms.jobs).
The preview to push binding (plan section 6) is enforced here, server-side, not in the browser. The
feature is off unless ``feature_cms_push`` is set.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from apiripple.cms import runner
from apiripple.cms.repo import CmsPipelineRepo
from apiripple.cms.runner import HydrationToolError
from apiripple.config import get_settings
from apiripple.features import cms_push_enabled
from apiripple.store.db import Store
from apiripple.web.jobs import enqueue_job, ensure_worker_started

router = APIRouter(prefix="/api/cms", tags=["cms"])


def _require_feature() -> None:
    if not cms_push_enabled():
        raise HTTPException(
            status_code=403, detail="The CMS push feature is off (feature_cms_push)."
        )


def _store() -> Store:
    return Store(get_settings().db_path())


def _cms_job_active(store: Store) -> bool:
    active = store.active_job()
    if active and str(active.get("kind", "")).startswith("cms_"):
        return True
    queued = store.list_jobs(50, status="queued")
    return any(str(j.get("kind", "")).startswith("cms_") for j in queued)


def _configured() -> bool:
    s = get_settings()
    return bool((s.hydration_repo_path or "").strip() and (s.cms_repo_path or "").strip())


@router.get("/status")
def cms_status(_: None = Depends(_require_feature)) -> dict[str, Any]:
    store = _store()
    repo = CmsPipelineRepo(store)
    return {
        "configured": _configured(),
        "busy": _cms_job_active(store),
        "lastPreview": repo.latest("preview"),
        "lastPush": repo.latest("push"),
    }


@router.get("/health")
def cms_health(_: None = Depends(_require_feature)) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    settings = get_settings()
    try:
        tool = runner.resolve_tool(settings)
        checks.append({"name": "configuration", "ok": True, "detail": str(tool.cli)})
        info = runner.handshake(tool.node, tool.cli)
        checks.append({
            "name": "tool",
            "ok": True,
            "detail": f"protocol {info.get('protocol')}, bundleSchema {info.get('bundleSchema')}",
        })
    except HydrationToolError as exc:
        checks.append({"name": "tool", "ok": False, "detail": f"{exc.code}: {exc}"})
    ok = all(c["ok"] for c in checks)
    return {"ok": ok, "checks": checks}


@router.post("/preview", status_code=201)
async def cms_preview(_: None = Depends(_require_feature)) -> dict[str, Any]:
    if not _configured():
        raise HTTPException(status_code=409, detail={"code": "CMS_NOT_CONFIGURED"})
    if _cms_job_active(_store()):
        raise HTTPException(status_code=409, detail={"code": "CMS_BUSY"})
    ensure_worker_started()
    try:
        return await enqueue_job("cms_preview", {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/preview/latest")
def cms_preview_latest(_: None = Depends(_require_feature)) -> dict[str, Any]:
    return {"preview": CmsPipelineRepo(_store()).latest("preview")}


class PushBody(BaseModel):
    acknowledge: bool = False


@router.post("/push", status_code=201)
async def cms_push(body: PushBody, _: None = Depends(_require_feature)) -> dict[str, Any]:
    if not _configured():
        raise HTTPException(status_code=409, detail={"code": "CMS_NOT_CONFIGURED"})
    store = _store()
    if _cms_job_active(store):
        raise HTTPException(status_code=409, detail={"code": "CMS_BUSY"})

    preview = CmsPipelineRepo(store).latest("preview")
    if not preview or preview.get("status") != "completed":
        raise HTTPException(status_code=409, detail={"code": "CMS_PREVIEW_STALE"})

    needs_ack = (preview.get("breaking_count") or 0) > 0 or (preview.get("unmapped_count") or 0) > 0
    if needs_ack and not body.acknowledge:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "CMS_ACK_REQUIRED",
                "breaking": preview.get("breaking_count"),
                "unmapped": preview.get("unmapped_count"),
            },
        )

    expect_cms = (preview.get("summary") or {}).get("cms", {}).get("fingerprint")
    params = {
        "expect_manifest": preview.get("manifest_sha256"),
        "expect_cms": expect_cms,
        "acknowledge": bool(body.acknowledge),
    }
    ensure_worker_started()
    try:
        return await enqueue_job("cms_push", params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inbox")
def cms_inbox(_: None = Depends(_require_feature)) -> dict[str, Any]:
    preview = CmsPipelineRepo(_store()).latest("preview")
    summary = (preview or {}).get("summary", {}) if preview else {}
    recon = summary.get("reconciliation", {})
    return {
        "unmapped": recon.get("unmapped", []),
        "missingRecord": recon.get("missingRecord", []),
        "unhydrated": recon.get("unhydrated", []),
        "breaking": summary.get("changes", {}).get("breaking", []),
        "suggestedMappings": summary.get("suggestedMappings", []),
        "generatedDirty": summary.get("cms", {}).get("generatedDirty"),
    }


@router.get("/history")
def cms_history(limit: int = 50, _: None = Depends(_require_feature)) -> dict[str, Any]:
    return {"history": CmsPipelineRepo(_store()).list(limit=limit)}
