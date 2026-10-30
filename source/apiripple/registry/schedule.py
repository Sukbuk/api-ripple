"""Validation for the three schedule shapes (docs/plan/v4/32 section 6)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.base import BaseTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from apiripple.registry.repo import RegistryError

MIN_INTERVAL_MINUTES = 15


def _int_in(value: Any, low: int, high: int | None = None) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value >= low
        and (high is None or value <= high)
    )


def validate_schedule(schedule: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a normalized schedule, or raise ``RegistryError``. ``None`` means inherit."""
    if schedule is None:
        return None
    mode = schedule.get("mode")
    out: dict[str, Any] = {"mode": mode}
    if mode == "disabled":
        pass
    elif mode == "interval":
        minutes = schedule.get("minutes")
        if not _int_in(minutes, MIN_INTERVAL_MINUTES):
            raise RegistryError(f"Interval must be at least {MIN_INTERVAL_MINUTES} minutes")
        out["minutes"] = minutes
    elif mode == "cron":
        expr = str(schedule.get("expr") or "").strip()
        tz = str(schedule.get("tz") or "UTC")
        try:
            zone = ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise RegistryError(f"Unknown time zone: {tz}") from exc
        if len(expr.split()) != 5:
            raise RegistryError("Cron expression needs 5 fields")
        try:
            CronTrigger.from_crontab(expr, timezone=zone)
        except ValueError as exc:
            raise RegistryError(f"Invalid cron expression: {exc}") from exc
        out.update(expr=expr, tz=tz)
    else:
        raise RegistryError("Schedule mode must be disabled, interval or cron")
    for key in ("jitter_s", "misfire_grace_s"):
        if schedule.get(key) is not None:
            if not _int_in(schedule[key], 0, 3600):
                raise RegistryError(f"{key} must be between 0 and 3600")
            out[key] = schedule[key]
    return out


# -- effective schedule, triggers and previews (A3) ---------------------------------------------

DEFAULT_MISFIRE_GRACE_S = 3600


@dataclass(frozen=True)
class EffectiveSchedule:
    """``schedule`` is ``None`` when the source does not run on a timer."""

    schedule: dict[str, Any] | None
    origin: str  # "source" | "domain" | "global" | "none"


def resolve_schedule(
    source: dict[str, Any] | None,
    domain: dict[str, Any] | None,
    global_schedule: dict[str, Any] | None,
) -> EffectiveSchedule:
    """``source.schedule ?? domain.schedule ?? global``. ``{"mode": "disabled"}`` is a value,
    so a source can switch itself off without inheriting."""
    for origin, schedule in (("source", source), ("domain", domain), ("global", global_schedule)):
        if schedule is not None:
            if schedule.get("mode") == "disabled":
                return EffectiveSchedule(None, origin)
            return EffectiveSchedule(schedule, origin)
    return EffectiveSchedule(None, "none")


def build_trigger(schedule: dict[str, Any]) -> BaseTrigger:
    jitter = schedule.get("jitter_s") or None
    if schedule["mode"] == "interval":
        return IntervalTrigger(
            minutes=max(1, int(schedule["minutes"])), jitter=jitter, timezone=UTC
        )
    zone = ZoneInfo(schedule.get("tz") or "UTC")
    minute, hour, day, month, weekday = str(schedule["expr"]).split()
    return CronTrigger(
        minute=minute,
        hour=hour,
        day=day,
        month=month,
        day_of_week=weekday,
        timezone=zone,
        jitter=jitter,
    )


def misfire_grace_s(schedule: dict[str, Any]) -> int:
    value = schedule.get("misfire_grace_s")
    return int(value) if value is not None else DEFAULT_MISFIRE_GRACE_S


def preview_fire_times(
    schedule: dict[str, Any], count: int = 3, *, now: datetime | None = None
) -> list[dict[str, str]]:
    """The next fire times, in UTC and in the schedule's own time zone with its UTC offset."""
    now = now or datetime.now(UTC)
    trigger = build_trigger({**schedule, "jitter_s": 0})
    zone = ZoneInfo(schedule.get("tz") or "UTC") if schedule["mode"] == "cron" else UTC
    out: list[dict[str, str]] = []
    previous: datetime | None = None
    for _ in range(max(1, min(count, 10))):
        nxt = trigger.get_next_fire_time(previous, previous or now)
        if nxt is None:
            break
        local = nxt.astimezone(zone)
        offset = local.strftime("%z")
        out.append(
            {
                "at_utc": nxt.astimezone(UTC).isoformat(),
                "at_local": local.isoformat(),
                "utc_offset": f"{offset[:3]}:{offset[3:]}",
            }
        )
        previous = nxt
    return out


def next_fire_after(schedule: dict[str, Any], last: datetime) -> datetime | None:
    """When the schedule next fires after ``last`` (used to catch up after downtime)."""
    if schedule["mode"] == "interval":
        return last + timedelta(minutes=max(1, int(schedule["minutes"])))
    return build_trigger({**schedule, "jitter_s": 0}).get_next_fire_time(None, last)
