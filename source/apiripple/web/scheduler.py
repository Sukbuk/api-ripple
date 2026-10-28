from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from apiripple.brand import SCHEDULER_JOB_ID
from apiripple.config import get_settings
from apiripple.run import run_sync
from apiripple.store.db import Store
from apiripple.web.jobs import enqueue_job

_scheduler: AsyncIOScheduler | None = None
_run_lock = asyncio.Lock()
APP_STATE_KEY = "schedule"


@dataclass
class ScheduleState:
    mode: str = "interval"
    interval_minutes: int = 10080
    cron: str = "0 3 * * 1"
    enabled: bool = False
    last_fired_at: str | None = None


def _store() -> Store:
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    return store


def load_schedule_state() -> ScheduleState:
    store = _store()
    raw = store.get_app_state(APP_STATE_KEY)
    if not isinstance(raw, dict):
        return ScheduleState()
    return ScheduleState(
        mode=str(raw.get("mode", "interval")),
        interval_minutes=int(raw.get("interval_minutes", 10080)),
        cron=str(raw.get("cron", "0 3 * * 1")),
        enabled=bool(raw.get("enabled", False)),
        last_fired_at=str(raw.get("last_fired_at")) if raw.get("last_fired_at") else None,
    )


def persist_schedule_state(state: ScheduleState) -> None:
    store = _store()
    store.set_app_state(APP_STATE_KEY, asdict(state))


def get_schedule_state() -> ScheduleState:
    return load_schedule_state()


async def _job_runner() -> None:
    await _enqueue_sync_job()


async def _enqueue_sync_job() -> None:
    from apiripple.store.db import utc_now_iso

    state = load_schedule_state()
    state.last_fired_at = utc_now_iso()
    persist_schedule_state(state)
    await enqueue_job("sync", {})


async def _run_sync_locked() -> None:
    if _run_lock.locked():
        return
    async with _run_lock:
        await run_sync()


def shutdown_scheduler() -> None:
    """Stop APScheduler and release the SQLite job store (safe for tests and app shutdown)."""
    global _scheduler
    if _scheduler is None:
        return
    try:
        if _scheduler.running:
            _scheduler.shutdown(wait=False)
    except Exception:  # noqa: BLE001
        pass
    _scheduler = None


def _parse_utc(iso: str) -> datetime | None:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None


def catch_up_schedule_if_due() -> None:
    """Enqueue one sync when the server was down past the interval (PLAT-5)."""
    state = load_schedule_state()
    if not state.enabled or not state.last_fired_at:
        return
    last = _parse_utc(state.last_fired_at)
    if last is None:
        return
    now = datetime.now(timezone.utc)
    if state.mode == "interval":
        due = last + timedelta(minutes=max(1, state.interval_minutes))
        if now < due:
            return
    else:
        trigger = CronTrigger.from_crontab(state.cron)
        nxt = trigger.get_next_fire_time(None, last)
        if nxt is None or now < nxt:
            return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(_enqueue_sync_job())


def init_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    settings = get_settings()
    db_url = f"sqlite:///{settings.db_path().as_posix()}"
    _scheduler = AsyncIOScheduler(jobstores={"default": SQLAlchemyJobStore(url=db_url)})
    try:
        asyncio.get_running_loop()
        _scheduler.start()
    except RuntimeError:
        pass
    state = load_schedule_state()
    if state.enabled:
        apply_schedule(state, persist=False)
    return _scheduler


def apply_schedule(state: ScheduleState, persist: bool = True) -> dict[str, Any]:
    if persist:
        persist_schedule_state(state)
    sched = init_scheduler()
    sched.remove_all_jobs()
    if not state.enabled:
        return {"enabled": False, "next_run_time": None}
    if state.mode == "cron":
        trigger = CronTrigger.from_crontab(state.cron)
    else:
        trigger = IntervalTrigger(minutes=max(1, state.interval_minutes))
    job = sched.add_job(_job_runner, trigger=trigger, id=SCHEDULER_JOB_ID, replace_existing=True)
    next_run = job.next_run_time.isoformat() if job.next_run_time else None
    return {"enabled": True, "next_run_time": next_run}


def preview_schedule(cron: str | None = None, mode: str = "cron", interval_minutes: int = 60) -> dict[str, Any]:
    from datetime import datetime, timezone

    times: list[str] = []
    if mode == "cron" and cron:
        trigger = CronTrigger.from_crontab(cron)
        now = datetime.now(timezone.utc)
        prev = None
        for _ in range(5):
            nxt = trigger.get_next_fire_time(prev, now)
            if nxt is None:
                break
            times.append(nxt.isoformat())
            prev = nxt
        return {"mode": mode, "cron": cron, "description": f"Cron: {cron}", "next_runs": times}
    trigger = IntervalTrigger(minutes=max(1, interval_minutes))
    now = datetime.now(timezone.utc)
    prev = None
    for _ in range(5):
        nxt = trigger.get_next_fire_time(prev, now)
        if nxt is None:
            break
        times.append(nxt.isoformat())
        prev = nxt
    return {
        "mode": "interval",
        "interval_minutes": interval_minutes,
        "description": f"Every {interval_minutes} minute(s)",
        "next_runs": times,
    }
