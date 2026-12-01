"""Run the aps-hydration CLI and stream its NDJSON protocol to a job reporter.

The protocol is defined in the aps-hydration repo's ``docs/plan/05-control-center.md``
section 5: the
tool writes one JSON object per line to stdout, each carrying ``v`` (the protocol version). A run
emits ``phase`` and ``log`` events, then exactly one terminal event, ``result`` or ``error``. Human
logging goes to the tool's stderr and is captured here only for diagnostics.

This is the subprocess pattern the codebase did not have: streaming (``Popen`` with per-line
forwarding) and cooperative cancellation (terminate the process tree when the job is cancelled). It
otherwise follows ``diff/oasdiff.py``: locate the binary, probe its version, pass a minimal
environment, apply a timeout, and return a structured result rather than raising for expected
failures. Destination paths come only from settings; nothing here accepts a caller path.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

# The event-envelope protocol major this adapter understands. Must match the tool's `--version`.
SUPPORTED_PROTOCOL = 1
HANDSHAKE_TIMEOUT_S = 15
DEFAULT_TIMEOUT_S = 600
_STDERR_TAIL_LINES = 40

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
if sys.platform == "win32":
    # A new process group so the whole tree can be killed on cancel; no console window.
    _CREATE_FLAGS = _CREATE_NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    _POPEN_KW: dict[str, Any] = {"creationflags": _CREATE_FLAGS}
else:
    _POPEN_KW = {"start_new_session": True}


class HydrationToolError(Exception):
    """An expected, reportable failure. ``code`` is a stable machine-readable tag."""

    def __init__(self, code: str, message: str, details: list[str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.details = details or []


class Reporter(Protocol):
    def phase(self, key: str, *, index: int, count: int, label: str | None = ...) -> None: ...
    def log(self, level: str, message: str) -> None: ...
    def check_cancel(self) -> None: ...


@dataclass
class HydrationTool:
    """Everything needed to invoke the tool, all from server-side settings."""

    node: str
    cli: Path
    cms_path: Path
    tas_sync_db: Path
    bundle_dir: Path
    staging_dir: Path

    def env(self) -> dict[str, str]:
        """A minimal environment plus the four variables the tool reads (plan section 5)."""
        passthrough = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "USERPROFILE")
        env = {k: v for k, v in os.environ.items() if k in passthrough}
        env["HYDRATE_CMS_PATH"] = str(self.cms_path)
        env["HYDRATE_TAS_SYNC_DB"] = str(self.tas_sync_db)
        env["HYDRATE_BUNDLE_DIR"] = str(self.bundle_dir)
        env["HYDRATE_STAGING_DIR"] = str(self.staging_dir)
        return env


@dataclass
class HydrationRun:
    """A preview or push outcome: the tool's terminal ``result`` payload and the logs seen."""

    result: dict[str, Any]
    logs: list[dict[str, str]] = field(default_factory=list)


def find_node(configured: str = "") -> str | None:
    if configured:
        return configured if Path(configured).is_file() else None
    return shutil.which("node")


def resolve_tool(settings: Any) -> HydrationTool:
    """Build the tool invocation from settings alone, or raise a coded, reportable error.

    Working directories live under the tas-sync data dir, never in either managed repo.
    """
    hydration = (getattr(settings, "hydration_repo_path", "") or "").strip()
    cms = (getattr(settings, "cms_repo_path", "") or "").strip()
    if not hydration or not cms:
        raise HydrationToolError(
            "CMS_NOT_CONFIGURED",
            "Set hydration_repo_path and cms_repo_path in Settings before pushing.",
        )
    cli = Path(hydration) / "src" / "cli.mjs"
    if not cli.is_file():
        raise HydrationToolError(
            "CMS_NOT_CONFIGURED", f"No aps-hydration CLI at {cli}"
        )
    node = find_node(getattr(settings, "node_path", "") or "")
    if node is None:
        raise HydrationToolError(
            "CMS_TOOL_MISSING",
            "Node was not found. Install Node 22.5+ or set node_path in Settings.",
        )
    work = settings.resolved_data_dir() / "cms"
    bundle_dir = work / "bundle"
    staging_dir = work / "staging"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    staging_dir.mkdir(parents=True, exist_ok=True)
    return HydrationTool(
        node=node,
        cli=cli,
        cms_path=Path(cms),
        tas_sync_db=settings.db_path(),
        bundle_dir=bundle_dir,
        staging_dir=staging_dir,
    )


def handshake(node: str, cli: Path, *, timeout_s: int = HANDSHAKE_TIMEOUT_S) -> dict[str, Any]:
    """Confirm the tool is present and speaks a protocol major this adapter understands.

    Raises HydrationToolError with a specific code on a mismatch, for the health panel to explain.
    """
    try:
        proc = subprocess.run(
            [node, str(cli), "--version", "--json"],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
            creationflags=_CREATE_NO_WINDOW,
        )
    except FileNotFoundError as exc:
        raise HydrationToolError("CMS_TOOL_MISSING", f"Could not run Node: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise HydrationToolError(
            "CMS_TOOL_TIMEOUT", "The tool did not respond to --version"
        ) from exc
    if proc.returncode != 0:
        raise HydrationToolError(
            "CMS_TOOL_MISMATCH",
            f"The tool exited {proc.returncode} on --version",
            [proc.stderr.strip()[:400]] if proc.stderr else [],
        )
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise HydrationToolError("CMS_TOOL_MISMATCH", "The tool's --version was not JSON") from exc
    if int(info.get("protocol", -1)) != SUPPORTED_PROTOCOL:
        raise HydrationToolError(
            "CMS_TOOL_MISMATCH",
            f"The tool speaks protocol {info.get('protocol')}, this build needs "
            f"{SUPPORTED_PROTOCOL}",
            [f"tool version {info.get('version')}"],
        )
    return info


def preview_argv(tool: HydrationTool) -> list[str]:
    """Produce, verify and stage, writing nothing in the CMS."""
    return [tool.node, str(tool.cli), "cycle", "--events", "ndjson", "--out", str(tool.bundle_dir)]


def push_argv(
    tool: HydrationTool, *, expect_manifest: str | None, expect_cms: str | None
) -> list[str]:
    """Apply a previously produced bundle, bound to the preview by the two expect hashes."""
    argv = [
        tool.node,
        str(tool.cli),
        "import",
        "--apply",
        "--bundle",
        str(tool.bundle_dir),
        "--events",
        "ndjson",
    ]
    if expect_manifest:
        argv += ["--expect-manifest", expect_manifest]
    if expect_cms:
        argv += ["--expect-cms", expect_cms]
    return argv


def run(
    argv: list[str],
    *,
    env: dict[str, str],
    reporter: Reporter,
    timeout_s: int = DEFAULT_TIMEOUT_S,
) -> HydrationRun:
    """Spawn the tool, forward its events to the reporter, and return the terminal result.

    Raises HydrationToolError on a tool ``error`` event, a non-zero exit with no terminal
    timeout. Re-raises the reporter's cancellation after terminating the process tree.
    """
    start = time.monotonic()
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        env=env,
        **_POPEN_KW,
    )

    lines: queue.Queue[tuple[str, str | None]] = queue.Queue()
    _pump(proc.stdout, "out", lines)
    stderr_tail: list[str] = []
    _pump(proc.stderr, "err", lines, sink=stderr_tail)

    terminal: dict[str, Any] | None = None
    logs: list[dict[str, str]] = []
    open_streams = 2

    try:
        while open_streams > 0:
            try:
                stream, line = lines.get(timeout=0.2)
            except queue.Empty:
                reporter.check_cancel()
                if time.monotonic() - start > timeout_s:
                    _terminate_tree(proc)
                    raise HydrationToolError(
                        "CMS_TOOL_TIMEOUT", f"The tool ran longer than {timeout_s} seconds"
                    ) from None
                continue
            if line is None:
                open_streams -= 1
                continue
            if stream == "err":
                continue
            reporter.check_cancel()
            event = _parse_event(line)
            if event is None:
                continue
            kind = event.get("event")
            if kind == "phase":
                reporter.phase(
                    str(event.get("key", "")),
                    index=int(event.get("index", 0)),
                    count=int(event.get("count", 1)),
                    label=event.get("label"),
                )
            elif kind == "log":
                entry = {
                    "level": str(event.get("level", "info")),
                    "message": str(event.get("message", "")),
                }
                logs.append(entry)
                reporter.log(entry["level"], entry["message"])
            elif kind in ("result", "error"):
                terminal = event
    except BaseException:
        _terminate_tree(proc)
        raise

    proc.wait()

    if terminal is not None and terminal.get("event") == "error":
        raise HydrationToolError(
            str(terminal.get("code", "ERROR")),
            str(terminal.get("message", "The tool reported an error")),
            [str(d) for d in terminal.get("details", [])],
        )
    if terminal is None:
        raise HydrationToolError(
            "CMS_TOOL_CRASHED",
            f"The tool exited {proc.returncode} without a result",
            stderr_tail[-_STDERR_TAIL_LINES:],
        )
    return HydrationRun(result=terminal, logs=logs)


def _pump(
    stream: Any, name: str, out: queue.Queue, sink: list[str] | None = None
) -> threading.Thread:
    """Read a pipe line by line on a daemon thread, posting to the queue; a None line ends it."""

    def worker() -> None:
        try:
            for line in stream:
                if sink is not None:
                    sink.append(line.rstrip("\n"))
                    if len(sink) > _STDERR_TAIL_LINES * 2:
                        del sink[:_STDERR_TAIL_LINES]
                out.put((name, line))
        finally:
            out.put((name, None))

    t = threading.Thread(target=worker, name=f"hydration-{name}", daemon=True)
    t.start()
    return t


def _parse_event(line: str) -> dict[str, Any] | None:
    line = line.strip()
    if not line:
        return None
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _terminate_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                check=False,
                creationflags=_CREATE_NO_WINDOW,
            )
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
