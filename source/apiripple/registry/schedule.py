"""Validation for the three schedule shapes (docs/plan/v4/32 section 6)."""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.triggers.cron import CronTrigger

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
