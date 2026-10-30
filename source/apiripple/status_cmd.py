from __future__ import annotations

import json

from apiripple.config import get_settings
from apiripple.health.sync_health import compute_sync_health
from apiripple.store.db import Store
from apiripple.web.scheduler import load_schedule_state


def collect_status(*, json_out: bool = False) -> int:
    from apiripple.cli_remote import api_base_url, remote_request

    if api_base_url():
        response = remote_request("GET", "/api/system/health")
        response.raise_for_status()
        health = response.json()
        jobs = remote_request("GET", "/api/jobs/active").json()
        payload = {
            "sync_health": health.get("sync_health") or health,
            "active_job": jobs.get("job"),
            "remote": True,
            "api_url": api_base_url(),
        }
        if json_out:
            print(json.dumps(payload, indent=2, default=str))
        else:
            sh = payload["sync_health"]
            state = sh.get("state") if isinstance(sh, dict) else "unknown"
            print(f"Health (remote): {state}")
            if payload["active_job"]:
                job = payload["active_job"]
                print(f"Job #{job['id']} {job['kind']} ({job['status']})")
        return 0

    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    health = compute_sync_health(store, active_job=store.active_job())
    schedule = load_schedule_state()
    active = store.active_job()
    queued = store.queued_job_count()
    payload = {
        "sync_health": health,
        "schedule": {
            "enabled": schedule.enabled,
            "mode": schedule.mode,
            "last_fired_at": schedule.last_fired_at,
        },
        "active_job": active,
        "queued_jobs": queued,
        "vault_dir": str(settings.resolved_vault_dir()),
        "data_dir": str(settings.resolved_data_dir()),
    }
    if json_out:
        print(json.dumps(payload, indent=2, default=str))
    else:
        print(f"Health: {health.get('state')} — {health.get('message', '')}")
        print(f"Vault: {payload['vault_dir']}")
        if active:
            print(f"Job #{active['id']} {active['kind']} ({active['status']})")
        if queued:
            print(f"Queued jobs: {queued}")
    return 0
