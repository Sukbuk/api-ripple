from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.brand import SCHEDULER_JOB_ID
from apiripple.web.scheduler import (
    ScheduleState,
    apply_schedule,
    get_schedule_state,
    init_scheduler,
    preview_schedule,
)

router = APIRouter(prefix="/api/schedule", tags=["schedule"])


class SchedulePayload(BaseModel):
    mode: str = "interval"
    interval_minutes: int = Field(default=10080, ge=1)
    cron: str = "0 3 * * 1"
    enabled: bool = False


@router.get("")
def api_get_schedule() -> dict[str, Any]:
    state = get_schedule_state()
    next_run = None
    sched = init_scheduler()
    job = sched.get_job(SCHEDULER_JOB_ID)
    if job and job.next_run_time:
        next_run = job.next_run_time.isoformat()
    return {
        "mode": state.mode,
        "interval_minutes": state.interval_minutes,
        "cron": state.cron,
        "enabled": state.enabled,
        "next_run_time": next_run,
    }


def _validate_schedule(state: ScheduleState) -> None:
    from apscheduler.triggers.cron import CronTrigger
    from apscheduler.triggers.interval import IntervalTrigger

    if state.mode == "cron":
        try:
            CronTrigger.from_crontab(state.cron)
        except Exception as exc:  # noqa: BLE001 — surface invalid cron to client
            raise HTTPException(status_code=400, detail=f"Invalid cron expression: {exc}") from exc
    else:
        if state.interval_minutes < 1:
            raise HTTPException(status_code=400, detail="interval_minutes must be at least 1")
        IntervalTrigger(minutes=state.interval_minutes)


@router.put("")
def api_put_schedule(payload: SchedulePayload) -> dict[str, Any]:
    state = ScheduleState(
        mode=payload.mode,
        interval_minutes=payload.interval_minutes,
        cron=payload.cron,
        enabled=payload.enabled,
    )
    _validate_schedule(state)
    return apply_schedule(state)


@router.get("/preview")
def api_schedule_preview(
    mode: str = "interval",
    cron: str | None = None,
    interval_minutes: int = 60,
) -> dict[str, Any]:
    if mode == "cron" and cron:
        try:
            from apscheduler.triggers.cron import CronTrigger

            CronTrigger.from_crontab(cron)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Invalid cron expression: {exc}") from exc
    return preview_schedule(cron=cron, mode=mode, interval_minutes=interval_minutes)
