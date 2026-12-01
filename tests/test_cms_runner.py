"""The CMS runner: stream a child's NDJSON to a reporter, with cancel and timeout.

Driven by a fake "node" (this interpreter) running a fake tool script that emits canned
NDJSON, so the
tests never need the real aps-hydration checkout.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from apiripple.cms import runner
from apiripple.cms.runner import HydrationTool, HydrationToolError

FAKE_TOOL = r'''
import json, sys, time

def emit(obj):
    print(json.dumps({"v": 1, **obj}), flush=True)

mode = sys.argv[1] if len(sys.argv) > 1 else "ok"

if mode == "--version":
    print(json.dumps({"name": "aps-hydration", "version": "0.1.0",
                      "protocol": 1, "bundleSchema": 1}))
    sys.exit(0)
if mode == "--version-bad":
    print(json.dumps({"name": "aps-hydration", "version": "9", "protocol": 99}))
    sys.exit(0)

if mode == "ok":
    print("human log to stderr", file=sys.stderr, flush=True)
    emit({"event": "phase", "key": "produce", "index": 1, "count": 3, "label": "Reading"})
    emit({"event": "phase", "key": "verify", "index": 2, "count": 3, "label": "Verifying"})
    emit({"event": "log", "level": "warn", "message": "a warning"})
    emit({"event": "phase", "key": "stage", "index": 3, "count": 3, "label": "Staging"})
    emit({"event": "result", "ok": True, "mode": "preview", "bundle": {"runId": 7}})
    sys.exit(0)
if mode == "error":
    emit({"event": "phase", "key": "verify", "index": 1, "count": 3, "label": "Verifying"})
    emit({"event": "error", "ok": False, "code": "CMS_CHANGED_SINCE_PREVIEW",
          "message": "moved", "details": ["x"]})
    sys.exit(1)
if mode == "crash":
    emit({"event": "phase", "key": "produce", "index": 1, "count": 3, "label": "Reading"})
    print("boom", file=sys.stderr, flush=True)
    sys.exit(2)
if mode == "hang":
    emit({"event": "phase", "key": "produce", "index": 1, "count": 3, "label": "Reading"})
    time.sleep(30)
    sys.exit(0)
'''


class FakeReporter:
    def __init__(self, cancel_after: int | None = None) -> None:
        self.phases: list[str] = []
        self.logs: list[tuple[str, str]] = []
        self.cancel_after = cancel_after
        self._checks = 0

    def phase(self, key, *, index, count, label=None):
        self.phases.append(key)

    def log(self, level, message):
        self.logs.append((level, message))

    def check_cancel(self):
        self._checks += 1
        if self.cancel_after is not None and self._checks >= self.cancel_after:
            raise _Cancelled()


class _Cancelled(Exception):
    pass


@pytest.fixture
def fake_tool(tmp_path: Path) -> Path:
    p = tmp_path / "fake_tool.py"
    p.write_text(FAKE_TOOL, encoding="utf-8")
    return p


def _argv(fake_tool: Path, mode: str) -> list[str]:
    return [sys.executable, str(fake_tool), mode]


def test_run_forwards_phases_and_logs_then_returns_the_result(fake_tool: Path):
    rep = FakeReporter()
    out = runner.run(_argv(fake_tool, "ok"), env={}, reporter=rep, timeout_s=30)
    assert rep.phases == ["produce", "verify", "stage"]
    assert rep.logs == [("warn", "a warning")]
    assert out.result["event"] == "result"
    assert out.result["bundle"]["runId"] == 7


def test_a_tool_error_event_becomes_a_coded_exception(fake_tool: Path):
    with pytest.raises(HydrationToolError) as exc:
        runner.run(_argv(fake_tool, "error"), env={}, reporter=FakeReporter(), timeout_s=30)
    assert exc.value.code == "CMS_CHANGED_SINCE_PREVIEW"
    assert exc.value.details == ["x"]


def test_a_nonzero_exit_without_a_terminal_event_is_a_crash(fake_tool: Path):
    with pytest.raises(HydrationToolError) as exc:
        runner.run(_argv(fake_tool, "crash"), env={}, reporter=FakeReporter(), timeout_s=30)
    assert exc.value.code == "CMS_TOOL_CRASHED"
    assert any("boom" in d for d in exc.value.details)


def test_cancellation_propagates_and_stops_promptly(fake_tool: Path):
    rep = FakeReporter(cancel_after=1)
    started = time.monotonic()
    with pytest.raises(_Cancelled):
        runner.run(_argv(fake_tool, "hang"), env={}, reporter=rep, timeout_s=30)
    assert time.monotonic() - started < 15  # did not wait out the 30 s sleep


def test_timeout_terminates_the_tool(fake_tool: Path):
    started = time.monotonic()
    with pytest.raises(HydrationToolError) as exc:
        runner.run(_argv(fake_tool, "hang"), env={}, reporter=FakeReporter(), timeout_s=1)
    assert exc.value.code == "CMS_TOOL_TIMEOUT"
    assert time.monotonic() - started < 15


def test_handshake_accepts_a_matching_protocol(fake_tool: Path):
    info = runner.handshake(sys.executable, fake_tool)
    assert info["protocol"] == 1


def test_handshake_rejects_a_protocol_mismatch(tmp_path: Path):
    bad = tmp_path / "bad.py"
    # A tool whose --version reports a different protocol major.
    bad.write_text(
        'import json; print(json.dumps({"name":"aps-hydration","version":"9","protocol":99}))',
        encoding="utf-8",
    )
    with pytest.raises(HydrationToolError) as exc:
        runner.handshake(sys.executable, bad)
    assert exc.value.code == "CMS_TOOL_MISMATCH"


def test_find_node_prefers_a_configured_path(tmp_path: Path):
    exe = tmp_path / "node.exe"
    exe.write_text("", encoding="utf-8")
    assert runner.find_node(str(exe)) == str(exe)
    assert runner.find_node(str(tmp_path / "missing")) is None


def test_tool_env_carries_the_four_hydrate_variables(tmp_path: Path):
    tool = HydrationTool(
        node="node",
        cli=tmp_path / "cli.mjs",
        cms_path=tmp_path / "cms",
        tas_sync_db=tmp_path / "state.db",
        bundle_dir=tmp_path / "bundle",
        staging_dir=tmp_path / "staging",
    )
    env = tool.env()
    assert env["HYDRATE_CMS_PATH"] == str(tmp_path / "cms")
    assert env["HYDRATE_TAS_SYNC_DB"] == str(tmp_path / "state.db")
    assert env["HYDRATE_BUNDLE_DIR"] == str(tmp_path / "bundle")
    assert env["HYDRATE_STAGING_DIR"] == str(tmp_path / "staging")


def test_push_argv_includes_the_binding_flags(tmp_path: Path):
    tool = HydrationTool(
        node="node",
        cli=tmp_path / "cli.mjs",
        cms_path=tmp_path / "cms",
        tas_sync_db=tmp_path / "state.db",
        bundle_dir=tmp_path / "bundle",
        staging_dir=tmp_path / "staging",
    )
    argv = runner.push_argv(tool, expect_manifest="abc", expect_cms="def")
    assert "--apply" in argv
    assert argv[argv.index("--expect-manifest") + 1] == "abc"
    assert argv[argv.index("--expect-cms") + 1] == "def"
