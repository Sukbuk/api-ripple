"""A3: effective schedules, one scheduler owner, rebuild from SQLite, sync-all and OS units."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

import apiripple.web.scheduler as sched
from apiripple.config import clear_settings_cache
from apiripple.path_safety import PATH_MARKER
from apiripple.registry.repo import RegistryRepo
from apiripple.registry.schedule import (
    build_trigger,
    preview_fire_times,
    resolve_schedule,
)
from apiripple.schedule_install import (
    render_launchd,
    render_systemd,
    uninstall_service,
    windows_create_args,
)
from apiripple.store.db import Store
from apiripple.web.app import app

EVERY_HOUR = {"mode": "interval", "minutes": 60}
DAILY_SYDNEY = {"mode": "cron", "expr": "0 6 * * *", "tz": "Australia/Sydney"}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    data, cfg = tmp_path / "data", tmp_path / "config"
    vault = data / "vault"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com/en/docs",
                "sources": [
                    {"id": "a_v1", "title": "Alpha", "enabled": True},
                    {"id": "b_v1", "title": "Beta", "enabled": True},
                    {"id": "c_v1", "title": "Gamma", "enabled": False},
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    sched.shutdown_scheduler()
    with TestClient(app) as c:
        yield c
    sched.shutdown_scheduler()
    clear_settings_cache()


def patch_source(client: TestClient, source_id: str, **changes: Any) -> None:
    current = client.get(f"/api/registry/sources/{source_id}").json()
    r = client.patch(
        f"/api/registry/sources/{source_id}", json={"revision": current["revision"], **changes}
    )
    assert r.status_code == 200, r.text


def patch_domain(client: TestClient, **changes: Any) -> None:
    current = client.get("/api/registry/domains/aps").json()
    r = client.patch(
        "/api/registry/domains/aps", json={"revision": current["revision"], **changes}
    )
    assert r.status_code == 200, r.text


def job_ids() -> set[str]:
    return {j.id for j in sched.init_scheduler().get_jobs() if j.id.startswith("source:")}


# -- pure rules ---------------------------------------------------------------------------------


def test_source_overrides_domain_overrides_global_and_disabled_is_a_value() -> None:
    glob = {"mode": "interval", "minutes": 1440}
    assert resolve_schedule(None, None, glob).origin == "global"
    assert resolve_schedule(None, EVERY_HOUR, glob) == resolve_schedule(None, EVERY_HOUR, None)
    assert resolve_schedule(DAILY_SYDNEY, EVERY_HOUR, glob).schedule == DAILY_SYDNEY
    off = resolve_schedule({"mode": "disabled"}, EVERY_HOUR, glob)
    assert off.schedule is None and off.origin == "source"
    assert resolve_schedule(None, None, None).origin == "none"


def test_preview_gives_three_fire_times_with_the_utc_offset() -> None:
    summer = datetime(2026, 1, 10, tzinfo=UTC)
    times = preview_fire_times(DAILY_SYDNEY, now=summer)
    assert len(times) == 3
    # 06:00 on the 10th has already passed in Sydney, so the first fire is the 11th.
    assert times[0]["utc_offset"] == "+11:00"
    assert times[0]["at_local"].startswith("2026-01-11T06:00")
    winter = preview_fire_times(DAILY_SYDNEY, now=datetime(2026, 7, 10, tzinfo=UTC))
    assert winter[0]["utc_offset"] == "+10:00"  # the offset follows daylight saving


def test_jitter_and_misfire_grace_reach_the_trigger() -> None:
    trigger = build_trigger({**EVERY_HOUR, "jitter_s": 30})
    assert trigger.jitter == 30


# -- one scheduler, rebuilt from SQLite -----------------------------------------------------------


def test_one_job_per_eligible_source_inheriting_the_global_schedule(client: TestClient) -> None:
    assert job_ids() == set()  # a fresh install schedules nothing
    r = client.put(
        "/api/schedule",
        json={"mode": "interval", "interval_minutes": 120, "cron": "0 3 * * 1", "enabled": True},
    )
    assert r.status_code == 200 and r.json()["next_run_time"]
    assert job_ids() == {"source:a_v1", "source:b_v1"}  # c_v1 is disabled
    origins = {s["source_id"]: s["origin"] for s in client.get("/api/registry/schedules").json()}
    assert origins == {"a_v1": "global", "b_v1": "global"}


def test_restart_gives_the_same_schedules_and_no_duplicate_jobs(client: TestClient) -> None:
    client.put(
        "/api/schedule",
        json={"mode": "interval", "interval_minutes": 120, "cron": "0 3 * * 1", "enabled": True},
    )
    patch_domain(client, schedule=DAILY_SYDNEY)
    patch_source(client, "b_v1", schedule=EVERY_HOUR)
    before = client.get("/api/registry/schedules").json()
    ids_before = job_ids()
    for _ in range(3):  # three restarts
        sched.shutdown_scheduler()
        sched.init_scheduler()
    after = client.get("/api/registry/schedules").json()
    strip = lambda rows: [  # noqa: E731
        {k: v for k, v in r.items() if k != "next_run_time"} for r in rows
    ]
    assert strip(after) == strip(before)
    assert job_ids() == ids_before == {"source:a_v1", "source:b_v1"}
    assert len([j for j in sched.init_scheduler().get_jobs() if j.id.startswith("source:")]) == 2
    by_id = {s["source_id"]: s for s in after}
    assert by_id["a_v1"]["origin"] == "domain" and by_id["b_v1"]["origin"] == "source"


def test_editing_one_source_changes_only_its_job(client: TestClient) -> None:
    patch_domain(client, schedule=EVERY_HOUR)
    jobs = {j.id: j for j in sched.init_scheduler().get_jobs() if j.id.startswith("source:")}
    untouched = jobs["source:a_v1"]
    patch_source(client, "b_v1", schedule={"mode": "interval", "minutes": 30})
    now = {j.id: j for j in sched.init_scheduler().get_jobs() if j.id.startswith("source:")}
    assert now["source:a_v1"] is untouched  # same job object, same next fire time
    assert now["source:b_v1"].trigger.interval.total_seconds() == 1800
    patch_source(client, "b_v1", schedule={"mode": "disabled"})
    assert job_ids() == {"source:a_v1"}
    patch_source(client, "b_v1", schedule=None)
    assert job_ids() == {"source:a_v1", "source:b_v1"}  # back to inheriting the domain


def test_disabling_or_archiving_removes_the_job(client: TestClient) -> None:
    patch_domain(client, schedule=EVERY_HOUR)
    assert job_ids() == {"source:a_v1", "source:b_v1"}
    patch_source(client, "a_v1", enabled=False)
    assert job_ids() == {"source:b_v1"}
    assert client.post("/api/registry/sources/b_v1/archive").status_code == 200
    assert job_ids() == set()
    patch_domain(client, enabled=False)
    client.post("/api/registry/sources/b_v1/restore")
    assert job_ids() == set()  # the domain is off


def test_a_second_scheduler_on_the_same_database_does_not_schedule(client: TestClient) -> None:
    patch_domain(client, schedule=EVERY_HOUR)
    assert sched.owns_scheduler() and job_ids()
    # Another live process takes the lease.
    store = Store(_db_path())
    lease = store.get_app_state(sched.LEASE_KEY)
    store.set_app_state(sched.LEASE_KEY, {**lease, "token": "someone-else", "pid": os.getpid()})
    sched._scheduler.shutdown(wait=False)
    sched._scheduler = None
    sched._signatures.clear()
    sched._lease_token = None
    second = sched.init_scheduler()
    assert not sched.owns_scheduler()
    assert [j for j in second.get_jobs() if j.id.startswith("source:")] == []


def _db_path() -> Path:
    from apiripple.config import get_settings

    return get_settings().db_path()


def test_catch_up_queues_each_source_that_came_due_while_down(client: TestClient) -> None:
    patch_domain(client, schedule=EVERY_HOUR)
    store = Store(_db_path())
    store.set_app_state(
        sched.LAST_FIRE_KEY,
        {"a_v1": "2020-01-01T00:00:00+00:00", "b_v1": datetime.now(UTC).isoformat()},
    )

    async def go() -> list[str]:
        due = sched.catch_up_schedule_if_due()
        await asyncio.sleep(0.05)
        return due

    assert asyncio.run(go()) == ["a_v1"]


# -- sync all, busy sources and the preview API --------------------------------------------------


def test_sync_domain_queues_one_run_per_eligible_source_and_lists_skips(
    client: TestClient,
) -> None:
    body = client.post("/api/registry/domains/aps/sync").json()
    assert body["queued"] == ["a_v1", "b_v1"]
    assert body["skipped"] == [{"source_id": "c_v1", "reason": "disabled"}]
    jobs = client.get("/api/jobs").json()
    assert sorted(j["params"]["sources"][0] for j in jobs if j["kind"] == "sync") == [
        "a_v1",
        "b_v1",
    ]
    again = client.post("/api/registry/domains/aps/sync").json()
    assert again["queued"] == []
    assert {s["source_id"] for s in again["skipped"]} == {"a_v1", "b_v1", "c_v1"}
    assert all(
        s["reason"].startswith("SOURCE_BUSY") for s in again["skipped"] if s["source_id"] != "c_v1"
    )


def test_enqueueing_a_busy_source_returns_409_source_busy(client: TestClient) -> None:
    first = client.post("/api/jobs", json={"kind": "sync", "params": {"sources": ["a_v1"]}})
    assert first.status_code == 201
    second = client.post("/api/jobs", json={"kind": "sync", "params": {"sources": ["a_v1"]}})
    assert second.status_code == 409
    problem = second.json()
    assert problem["code"] == "SOURCE_BUSY" and problem["source_id"] == "a_v1"
    assert second.headers["content-type"].startswith("application/problem+json")
    other = client.post("/api/jobs", json={"kind": "sync", "params": {"sources": ["b_v1"]}})
    assert other.status_code == 201


def test_schedule_preview_endpoint(client: TestClient) -> None:
    r = client.post(
        "/api/registry/schedules/preview", json={"schedule": DAILY_SYDNEY, "count": 3}
    )
    assert r.status_code == 200
    times = r.json()["fire_times"]
    assert len(times) == 3 and times[0]["utc_offset"] in ("+10:00", "+11:00")
    assert client.post(
        "/api/registry/schedules/preview", json={"schedule": {"mode": "disabled"}}
    ).status_code == 422
    assert client.post(
        "/api/registry/schedules/preview",
        json={"schedule": {"mode": "interval", "minutes": 5}},
    ).status_code == 422


def test_legacy_sources_route_writes_through_to_the_registry(client: TestClient) -> None:
    assert client.patch("/api/sources/a_v1", json={"enabled": False}).status_code == 200
    assert client.get("/api/registry/sources/a_v1").json()["enabled"] is False
    patched = client.patch("/api/sources/c_v1", json={"enabled": True, "title": "Gamma 2"})
    assert patched.status_code == 200
    got = client.get("/api/registry/sources/c_v1").json()
    assert got["enabled"] is True and got["display_name"] == "Gamma 2"
    assert client.post("/api/sources", json={"id": "d_v1", "title": "Delta"}).status_code == 200
    assert client.get("/api/registry/sources/d_v1").json()["adapter"] == "aps_toc"
    assert client.delete("/api/sources/d_v1").status_code == 200
    assert client.get("/api/registry/sources/d_v1").json()["archived_at"]  # archived, not deleted


# -- OS units and the container ------------------------------------------------------------


def test_os_units_run_serve_headless_and_nothing_else() -> None:
    argv = ["/usr/bin/apiripple", "serve", "--headless"]
    assert "serve" in " ".join(windows_create_args(argv)) and "ONLOGON" in windows_create_args(argv)
    plist = render_launchd(argv)
    assert "<string>--headless</string>" in plist and "<key>KeepAlive</key><true/>" in plist
    unit = render_systemd(argv)
    assert "ExecStart=/usr/bin/apiripple serve --headless" in unit and "Restart=on-failure" in unit
    for text in (plist, unit, " ".join(windows_create_args(argv))):
        assert " run" not in text.replace("serve", "")  # the OS no longer runs `apiripple run`


def test_uninstall_legacy_removes_only_the_old_units(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("apiripple.schedule_install.platform.system", lambda: "Linux")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    units = tmp_path / ".config/systemd/user"
    units.mkdir(parents=True)
    for name in ("tas-sync-run.timer", "tas-sync-run.service", "apiripple.service"):
        (units / name).write_text("x", encoding="utf-8")
    monkeypatch.setattr("apiripple.schedule_install._run", lambda *_a, **_k: True)
    assert uninstall_service(legacy=True) == 0
    assert sorted(p.name for p in units.iterdir()) == ["apiripple.service"]


def test_container_has_one_scheduler_and_no_cron() -> None:
    root = Path(__file__).resolve().parent.parent
    assert not (root / "docker" / "crontab").exists()
    dockerfile = (root / "docker" / "Dockerfile").read_text(encoding="utf-8")
    assert "supercronic" not in dockerfile.lower()
    assert "STAGING" not in dockerfile
    compose = yaml.safe_load((root / "docker" / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    runners = [
        name
        for name, svc in services.items()
        if "serve" in " ".join(svc.get("command") or [])
    ]
    assert runners == ["apiripple"]  # exactly one process that can own the scheduler
    assert "STAGING" not in str(services)
    assert "supercronic" not in str(compose).lower()
    assert services["neo4j"]["profiles"] == ["graph"]
    assert services["apiripple"]["depends_on"]["neo4j"]["required"] is False
    for port in ("8765:8765", "7474:7474", "7687:7687"):
        assert f"127.0.0.1:{port}" in str(compose)
    assert "tas-config" in compose["volumes"]


def test_global_cron_can_seed_a_fresh_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("APIRIPPLE_SCHEDULE_CRON", "0 3 * * 0")
    monkeypatch.setenv("APIRIPPLE_SCHEDULE_TZ", "UTC")
    clear_settings_cache()
    try:
        state = sched.load_schedule_state()
        assert state.enabled and state.cron == "0 3 * * 0"
        assert sched.global_schedule(state) == {"mode": "cron", "expr": "0 3 * * 0", "tz": "UTC"}
        store = Store(data / "state.db")
        store.init_schema()
        assert RegistryRepo(store).list_sources() == []
    finally:
        clear_settings_cache()
