"""Claude Code CLI headless provider (corporate SSO session on PATH)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from apiripple.ai.providers.base import LLMResult

PRINT_INSTRUCTION = (
    "Use only the evidence in the stdin context. Follow the system instructions. "
    "Output Markdown only unless asked otherwise."
)


class ClaudeCliError(RuntimeError):
    pass


def _env_cli_path() -> str | None:
    raw = os.environ.get("APIRIPPLE_CLAUDE_CLI", "").strip()
    return raw or None


def _windows_candidate_paths() -> list[Path]:
    home = Path.home()
    return [
        home / "AppData" / "Local" / "Programs" / "claude" / "claude.exe",
        home / ".local" / "bin" / "claude.exe",
    ]


def resolve_claude_executable(explicit: str | None = None) -> str | None:
    if explicit and explicit.strip():
        path = Path(explicit.strip())
        if path.is_file():
            return str(path.resolve())
    env_path = _env_cli_path()
    if env_path and Path(env_path).is_file():
        return str(Path(env_path).resolve())
    found = shutil.which("claude")
    if found:
        return found
    for candidate in _windows_candidate_paths():
        if candidate.is_file():
            return str(candidate.resolve())
    return None


_PROBE_TTL_S = 300.0
_probe_cache: dict[str, tuple[float, dict[str, Any]]] = {}


def probe_claude_cli(explicit: str | None = None) -> dict[str, Any]:
    """Cached per executable: /api/system/health is polled, and `--version` can take seconds."""
    exe = resolve_claude_executable(explicit)
    if not exe:
        return {"available": False, "path": None, "version": None}
    cached = _probe_cache.get(exe)
    if cached and time.monotonic() - cached[0] < _PROBE_TTL_S:
        return dict(cached[1])
    result = _run_version_probe(exe)
    _probe_cache[exe] = (time.monotonic(), result)
    return dict(result)


def _run_version_probe(exe: str) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"available": False, "path": exe, "version": None}
    version = (completed.stdout or completed.stderr or "").strip() or None
    ok = completed.returncode == 0 and bool(version)
    return {"available": ok, "path": exe, "version": version}


class ClaudeCliProvider:
    provider_id = "claude_cli"

    def __init__(
        self,
        *,
        cli_path: str | None = None,
        model: str | None = None,
        timeout_s: float = 180.0,
    ) -> None:
        resolved = resolve_claude_executable(cli_path)
        if not resolved:
            raise ClaudeCliError("Claude Code CLI was not found on PATH")
        self._exe = resolved
        self.model = (model or "").strip() or None
        self._timeout = timeout_s

    def complete(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int,
        task_id: str = "",
    ) -> LLMResult:
        with tempfile.TemporaryDirectory(prefix="apiripple-ai-") as tmp:
            sys_file = Path(tmp) / "system.md"
            sys_file.write_text(system.strip(), encoding="utf-8")
            argv = [
                self._exe,
                "-p",
                PRINT_INSTRUCTION,
                "--output-format",
                "json",
                "--system-prompt-file",
                str(sys_file),
            ]
            if self.model:
                argv.extend(["--model", self.model])
            # max_tokens is advisory for CLI; omit unsupported flags rather than guess.
            try:
                completed = subprocess.run(
                    argv,
                    input=user,
                    capture_output=True,
                    text=True,
                    timeout=self._timeout,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except subprocess.TimeoutExpired as exc:
                raise ClaudeCliError(f"Claude CLI timed out after {self._timeout}s") from exc
            except OSError as exc:
                raise ClaudeCliError(f"Could not run Claude CLI: {exc}") from exc
        stdout = (completed.stdout or "").strip()
        stderr = (completed.stderr or "").strip()
        if not stdout:
            raise ClaudeCliError(stderr or "Claude CLI returned no output")
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise ClaudeCliError(f"Claude CLI did not return JSON: {stdout[:300]}") from exc
        result = payload.get("result")
        if not isinstance(result, str) or not result.strip():
            err = payload.get("result") or payload.get("error") or stderr
            raise ClaudeCliError(str(err or "Claude CLI returned an empty result"))
        usage_raw = payload.get("usage") or {}
        usage = {
            "input_tokens": usage_raw.get("input_tokens"),
            "output_tokens": usage_raw.get("output_tokens"),
            "task_id": task_id,
            "session_id": payload.get("session_id"),
        }
        model = self.model or str(payload.get("model") or "")
        return LLMResult(
            text=result.strip(),
            usage=usage,
            provider=self.provider_id,
            model=model,
        )
