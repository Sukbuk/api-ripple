from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from tas_sync.config import get_settings
from tas_sync.run import run_sync

_scheduler: AsyncIOScheduler | None = None
_run_lock = asyncio.Lock()


@dataclass
class ScheduleState:
    mode: str = "interval"
    interval_minutes: int = 10080
    cron: str = "0 3 * * 1"
    enabled: bool = False


_state = ScheduleState()


def get_schedule_state() -> ScheduleState:
    return _state


def _job_runner() -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(_run_sync_locked())
        return
    loop.create_task(_run_sync_locked())


async def _run_sync_locked() -> None:
    if _run_lock.locked():
        return
    async with _run_lock:
        await run_sync()


def init_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    settings = get_settings()
    db_url = f"sqlite:///{settings.db_path().as_posix()}"
    _scheduler = AsyncIOScheduler(jobstores={"default": SQLAlchemyJobStore(url=db_url)})
    _scheduler.start()
    return _scheduler


def apply_schedule(state: ScheduleState) -> dict[str, Any]:
    global _state
    _state = state
    sched = init_scheduler()
    sched.remove_all_jobs()
    if not state.enabled:
        return {"enabled": False, "next_run_time": None}
    if state.mode == "cron":
        trigger = CronTrigger.from_crontab(state.cron)
    else:
        trigger = IntervalTrigger(minutes=max(1, state.interval_minutes))
    job = sched.add_job(_job_runner, trigger=trigger, id="tas-sync-run", replace_existing=True)
    next_run = job.next_run_time.isoformat() if job.next_run_time else None
    return {"enabled": True, "next_run_time": next_run}
