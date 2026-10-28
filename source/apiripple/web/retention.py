from __future__ import annotations

from apiripple.config import get_settings
from apiripple.store.db import Store


def run_retention() -> None:
    settings = get_settings()
    store = Store(settings.db_path())
    days = max(1, int(settings.job_log_retention_days))
    modifier = f"-{days} days"
    with store.connect() as conn:
        conn.execute(
            "DELETE FROM job_logs WHERE ts < datetime('now', ?)",
            (modifier,),
        )
