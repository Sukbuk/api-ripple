from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from apiripple.serve_runtime import READY_PREFIX, parse_ready_line
from tests.helpers.golden_env import corpus_settings


def test_parse_ready_line() -> None:
    assert parse_ready_line(f"{READY_PREFIX}8765") == 8765
    assert parse_ready_line("noise") is None


def _sidecar_cmd(extra: list[str]) -> tuple[list[str], dict[str, str], Path]:
    root = Path(__file__).resolve().parents[1]
    return (
        [
            sys.executable,
            "-m",
            "apiripple.cli",
            "serve",
            "--host",
            "127.0.0.1",
            *extra,
        ],
        os.environ.copy(),
        root,
    )


def _apply_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = corpus_settings(tmp_path, monkeypatch)
    monkeypatch.setenv("APIRIPPLE_CONFIG_DIR", str(settings.config_dir))
    monkeypatch.setenv("APIRIPPLE_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("APIRIPPLE_VAULT_DIR", str(settings.vault_dir))
    monkeypatch.setenv("APIRIPPLE_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("APIRIPPLE_UI_BIND_HOST", "127.0.0.1")


def test_serve_emit_ready_on_ephemeral_port(tmp_path, monkeypatch) -> None:
    _apply_workspace(tmp_path, monkeypatch)
    cmd, env, cwd = _sidecar_cmd(
        [
            "--port",
            "0",
            "--headless",
            "--emit-ready",
            "--exit-on-stdin-eof",
        ]
    )
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.PIPE,
        text=True,
    )
    try:
        line = ""
        deadline = time.monotonic() + 45.0
        while time.monotonic() < deadline:
            chunk = proc.stdout.readline() if proc.stdout else ""
            if chunk:
                line = chunk.strip()
                port = parse_ready_line(line)
                if port:
                    response = httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=2.0)
                    assert response.status_code == 200
                    proc.stdin.close()
                    proc.wait(timeout=20)
                    assert proc.returncode == 0
                    return
            if proc.poll() is not None:
                break
            time.sleep(0.05)
        stderr = proc.stderr.read() if proc.stderr else ""
        pytest.fail(f"no READY line; stdout={line!r} stderr={stderr!r} code={proc.returncode}")
    finally:
        if proc.poll() is None:
            proc.kill()


def test_parent_pid_watch_exits(tmp_path, monkeypatch) -> None:
    _apply_workspace(tmp_path, monkeypatch)
    cmd, env, cwd = _sidecar_cmd(
        [
            "--port",
            "0",
            "--headless",
            "--parent-pid",
            "0",
        ]
    )
    proc = subprocess.Popen(cmd, cwd=str(cwd), env=env)
    try:
        proc.wait(timeout=15)
        assert proc.returncode == 0
    finally:
        if proc.poll() is None:
            proc.kill()
