"""The one scheduler (v4 A3). APScheduler lives inside ``apiripple serve`` and nowhere else.

Jobs are held in memory and rebuilt from SQLite on start, one per source, id ``source:<id>``.
The schedule a source runs on is ``source ?? domain ?? global``. Editing a source touches only
that source's job. A lease in ``app_state`` keeps a second ``serve`` on the same database from
starting a second scheduler.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from apiripple.config import get_settings
from apiripple.registry.repo import RegistryRepo
from apiripple.registry.schedule import (
    EffectiveSchedule,
    build_trigger,
    misfire_grace_s,
    next_fire_after,
    resolve_schedule,
)
from apiripple.store.db import Store, utc_now_iso
from apiripple.web.jobs import enqueue_job

log = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None
_signatures: dict[str, str] = {}
_lease_token: str | None = None
APP_STATE_KEY = "schedule"
DEFAULT_WEEKLY_SCHEDULE_CRON = "0 3 * * 0"
LAST_FIRE_KEY = "schedule_last_fire"
LEASE_KEY = "scheduler_lease"
LEASE_JOB_ID = "scheduler:lease"
LEASE_SECONDS = 90
JOB_PREFIX = "source:"


@dataclass
class ScheduleState:
    """The global schedule: what a source with no schedule of its own (and no domain one) uses."""

    mode: str = "interval"
    interval_minutes: int = 10080
    cron: str = "0 3 * * 1"
    enabled: bool = False
    last_fired_at: str | None = None


def _store() -> Store:
    store = Store(get_settings().db_path())
    store.init_schema()
    return store


def load_schedule_state() -> ScheduleState:
    raw = _store().get_app_state(APP_STATE_KEY)
    if not isinstance(raw, dict):
        seed = get_settings().schedule_cron.strip()
        if seed:
            return ScheduleState(mode="cron", cron=seed, enabled=True)
        return ScheduleState()
    return ScheduleState(
        mode=str(raw.get("mode", "interval")),
        interval_minutes=int(raw.get("interval_minutes", 10080)),
        cron=str(raw.get("cron", "0 3 * * 1")),
        enabled=bool(raw.get("enabled", False)),
        last_fired_at=str(raw.get("last_fired_at")) if raw.get("last_fired_at") else None,
    )


def persist_schedule_state(state: ScheduleState) -> None:
    _store().set_app_state(APP_STATE_KEY, asdict(state))


def seed_default_schedule_on_store(store: Store) -> None:
    """Persist the default weekly cron when ``store`` has no global schedule yet."""
    raw = store.get_app_state(APP_STATE_KEY)
    if isinstance(raw, dict):
        return
    seed = get_settings().schedule_cron.strip() or DEFAULT_WEEKLY_SCHEDULE_CRON
    store.set_app_state(
        APP_STATE_KEY,
        asdict(ScheduleState(mode="cron", cron=seed, enabled=True)),
    )


def seed_default_schedule_if_empty() -> None:
    """Persist the default weekly cron when the database has no global schedule yet."""
    seed_default_schedule_on_store(_store())


def get_schedule_state() -> ScheduleState:
    return load_schedule_state()


def _global_tz() -> str:
    """The zone the global cron is read in: the setting, else this machine's zone."""
    configured = get_settings().schedule_tz.strip()
    if configured:
        return configured
    try:
        from tzlocal import get_localzone_name

        return get_localzone_name() or "UTC"
    except Exception:  # noqa: BLE001
        return "UTC"


def global_schedule(state: ScheduleState) -> dict[str, Any] | None:
    """The global state as a schedule value; ``None`` when it is off."""
    if not state.enabled:
        return None
    if state.mode == "cron":
        return {"mode": "cron", "expr": state.cron, "tz": _global_tz()}
    return {"mode": "interval", "minutes": max(1, state.interval_minutes)}


# -- what should be scheduled (pure function of SQLite) ----------------------------------------


def effective_schedules(store: Store | None = None) -> dict[str, EffectiveSchedule]:
    """Effective schedule per eligible source (domain and source enabled, neither archived)."""
    store = store or _store()
    repo = RegistryRepo(store)
    domains = {d["id"]: d for d in repo.list_domains()}
    glob = global_schedule(load_schedule_state())
    out: dict[str, EffectiveSchedule] = {}
    for src in repo.list_sources():
        domain = domains.get(src["domain_id"])
        if domain is None or not domain["enabled"] or not src["enabled"]:
            continue
        out[src["id"]] = resolve_schedule(src["schedule"], domain["schedule"], glob)
    return out


def _signature(schedule: dict[str, Any]) -> str:
    return json.dumps(schedule, sort_keys=True)


# -- the job a timer fires ----------------------------------------------------------------------


def _last_fires(store: Store) -> dict[str, str]:
    raw = store.get_app_state(LAST_FIRE_KEY)
    return dict(raw) if isinstance(raw, dict) else {}


async def _fire(source_id: str) -> None:
    """Queue one run for the source. A source that is already queued or running is skipped."""
    store = _store()
    fires = _last_fires(store)
    fires[source_id] = utc_now_iso()
    store.set_app_state(LAST_FIRE_KEY, fires)
    state = load_schedule_state()
    state.last_fired_at = fires[source_id]
    persist_schedule_state(state)
    from apiripple.sync_lock import SourceBusyError

    try:
        await enqueue_job("sync", {"sources": [source_id], "trigger": "scheduled"})
    except SourceBusyError as exc:
        log.info("Scheduled run of %s skipped: %s", source_id, exc)


def _job_id(source_id: str) -> str:
    return JOB_PREFIX + source_id


# -- lease: exactly one scheduler per database --------------------------------------------------


def _lease_live(lease: Any) -> bool:
    if not isinstance(lease, dict):
        return False
    pid = int(lease.get("pid") or 0)
    if pid and pid != os.getpid():
        from apiripple.sync_lock import _pid_alive

        if not _pid_alive(pid):
            return False
    beat = lease.get("heartbeat_at")
    if not beat:
        return False
    try:
        age = datetime.now(UTC) - datetime.fromisoformat(str(beat).replace("Z", "+00:00"))
    except ValueError:
        return False
    return age.total_seconds() < LEASE_SECONDS


def _take_lease(store: Store) -> bool:
    global _lease_token
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT value_json FROM app_state WHERE key = ?", (LEASE_KEY,)
        ).fetchone()
        held = json.loads(row["value_json"]) if row else None
        if _lease_live(held) and held.get("token") != _lease_token:
            return False
        _lease_token = _lease_token or uuid.uuid4().hex
        payload = {
            "pid": os.getpid(),
            "host": socket.gethostname(),
            "token": _lease_token,
            "heartbeat_at": utc_now_iso(),
        }
        conn.execute(
            """
            INSERT INTO app_state (key, value_json, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json,
                updated_at = excluded.updated_at
            """,
            (LEASE_KEY, json.dumps(payload), utc_now_iso()),
        )
    return True


def _release_lease(store: Store) -> None:
    global _lease_token
    held = store.get_app_state(LEASE_KEY)
    if isinstance(held, dict) and held.get("token") == _lease_token:
        store.delete_app_state(LEASE_KEY)
    _lease_token = None


def owns_scheduler() -> bool:
    return _scheduler is not None and _lease_token is not None


def _heartbeat() -> None:
    store = _store()
    if not _take_lease(store):
        log.warning("Scheduler lease lost; stopping timers in this process")
        if _scheduler is not None:
            for job in _scheduler.get_jobs():
                if job.id.startswith(JOB_PREFIX):
                    _scheduler.remove_job(job.id)
            _signatures.clear()


# -- lifecycle ----------------------------------------------------------------------------------


def shutdown_scheduler() -> None:
    """Stop APScheduler and give up the lease (safe for tests and app shutdown)."""
    global _scheduler
    if _scheduler is not None:
        try:
            if _scheduler.running:
                _scheduler.shutdown(wait=False)
        except Exception:  # noqa: BLE001
            pass
        _scheduler = None
    _signatures.clear()
    try:
        _release_lease(_store())
    except Exception:  # noqa: BLE001
        pass


INTEL_JOB_ID = "maintenance:intel"


def _intel_checks() -> None:
    """Daily: report stale sources and, once a week, the digest."""
    from apiripple.intel.events import run_intel_checks

    try:
        run_intel_checks(_store())
    except Exception:  # a failed check must never stop the scheduler
        log.exception("Intel checks failed")


def init_scheduler() -> AsyncIOScheduler:
    """Create the scheduler, take the lease and rebuild jobs from SQLite. Idempotent."""
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    _scheduler = AsyncIOScheduler(timezone=UTC)
    try:
        asyncio.get_running_loop()
        _scheduler.start()
    except RuntimeError:
        pass
    store = _store()
    if _take_lease(store):
        _scheduler.add_job(
            _heartbeat,
            "interval",
            seconds=LEASE_SECONDS // 3,
            id=LEASE_JOB_ID,
            replace_existing=True,
        )
        _scheduler.add_job(
            _intel_checks,
            "interval",
            hours=24,
            next_run_time=datetime.now(UTC) + timedelta(minutes=2),
            id=INTEL_JOB_ID,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        rebuild_jobs()
    else:
        held = store.get_app_state(LEASE_KEY) or {}
        log.warning(
            "Another scheduler owns this database (pid %s on %s); this process will not schedule",
            held.get("pid"),
            held.get("host"),
        )
    return _scheduler


def rebuild_jobs() -> dict[str, Any]:
    """Make the in-memory jobs match SQLite. Unchanged jobs are left alone, so their next fire
    time survives; only a source whose effective schedule changed is touched."""
    sched = init_scheduler()
    if not owns_scheduler():
        return {"owner": False, "jobs": 0}
    desired = {
        _job_id(sid): eff for sid, eff in effective_schedules().items() if eff.schedule is not None
    }
    for job in sched.get_jobs():
        if job.id.startswith(JOB_PREFIX) and job.id not in desired:
            sched.remove_job(job.id)
            _signatures.pop(job.id, None)
    for job_id, eff in desired.items():
        assert eff.schedule is not None
        signature = _signature(eff.schedule)
        if _signatures.get(job_id) == signature and sched.get_job(job_id) is not None:
            continue
        sched.add_job(
            _fire,
            trigger=build_trigger(eff.schedule),
            args=[job_id.removeprefix(JOB_PREFIX)],
            id=job_id,
            replace_existing=True,
            misfire_grace_time=misfire_grace_s(eff.schedule),
            coalesce=True,
            max_instances=1,
        )
        _signatures[job_id] = signature
    return {"owner": True, "jobs": len(desired)}


def reschedule_source(source_id: str) -> None:
    """Re-read one source's effective schedule and update only its job."""
    sched = init_scheduler()
    if not owns_scheduler():
        return
    job_id = _job_id(source_id)
    eff = effective_schedules().get(source_id)
    if eff is None or eff.schedule is None:
        if sched.get_job(job_id) is not None:
            sched.remove_job(job_id)
        _signatures.pop(job_id, None)
        return
    signature = _signature(eff.schedule)
    if _signatures.get(job_id) == signature and sched.get_job(job_id) is not None:
        return
    rebuild_jobs()


def _next_run(job: Any) -> datetime | None:
    nxt = getattr(job, "next_run_time", None)
    if nxt is None and getattr(job, "trigger", None) is not None:
        nxt = job.trigger.get_next_fire_time(None, datetime.now(UTC))
    return nxt


def scheduled_jobs() -> list[dict[str, Any]]:
    """Source jobs with their effective schedule, origin and next run, for the API and health."""
    sched = init_scheduler()
    out: list[dict[str, Any]] = []
    for source_id, eff in sorted(effective_schedules().items()):
        job = sched.get_job(_job_id(source_id))
        nxt = _next_run(job) if job is not None else None
        out.append(
            {
                "source_id": source_id,
                "schedule": eff.schedule,
                "origin": eff.origin,
                "next_run_time": nxt.isoformat() if nxt else None,
            }
        )
    return out


def next_run_time() -> str | None:
    """The earliest next fire across all source jobs."""
    times = [j["next_run_time"] for j in scheduled_jobs() if j["next_run_time"]]
    return min(times) if times else None


def apply_schedule(state: ScheduleState, persist: bool = True) -> dict[str, Any]:
    """Save the global schedule and rebuild the jobs that inherit it."""
    if persist:
        persist_schedule_state(state)
    rebuild_jobs()
    return {"enabled": state.enabled, "next_run_time": next_run_time()}


# -- catch-up after downtime ---------------------------------------------------------------------


def catch_up_schedule_if_due() -> list[str]:
    """Queue one run for each source whose timer came due while the server was down (PLAT-5)."""
    store = _store()
    fires = _last_fires(store)
    now = datetime.now(UTC)
    due: list[str] = []
    for source_id, eff in effective_schedules(store).items():
        last_raw = fires.get(source_id)
        if eff.schedule is None or not last_raw:
            continue
        try:
            last = datetime.fromisoformat(last_raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        nxt = next_fire_after(eff.schedule, last)
        if nxt is not None and nxt <= now:
            due.append(source_id)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return []
    for source_id in due:
        loop.create_task(_fire(source_id))
    return due


def preview_schedule(
    cron: str | None = None, mode: str = "cron", interval_minutes: int = 60
) -> dict[str, Any]:
    from apiripple.registry.schedule import preview_fire_times

    if mode == "cron" and cron:
        schedule: dict[str, Any] = {"mode": "cron", "expr": cron, "tz": _global_tz()}
        description = f"Cron: {cron}"
    else:
        schedule = {"mode": "interval", "minutes": max(1, interval_minutes)}
        description = f"Every {interval_minutes} minute(s)"
    times = preview_fire_times(schedule, 5)
    out: dict[str, Any] = {
        "mode": schedule["mode"],
        "description": description,
        "next_runs": [t["at_utc"] for t in times],
        "fire_times": times,
    }
    if mode == "cron":
        out["cron"] = cron
    else:
        out["interval_minutes"] = interval_minutes
    return out
