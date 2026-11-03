#!/usr/bin/env python3
"""Launch a debug desktop binary under xvfb (Linux) and wait for sidecar /healthz."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop" / "src-tauri" / "target" / "debug" / "apiripple-desktop"


def main() -> int:
    binary = DESKTOP
    if sys.platform == "win32":
        binary = binary.with_suffix(".exe")
    if not binary.is_file():
        print(f"Desktop binary missing: {binary}", file=sys.stderr)
        return 1

    env = os.environ.copy()
    env.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")
    cmd = [str(binary)]
    if sys.platform == "linux":
        cmd = ["xvfb-run", "-a", *cmd]

    proc = subprocess.Popen(
        cmd,
        cwd=str(ROOT / "desktop"),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    url: str | None = None
    deadline = time.monotonic() + 120.0
    try:
        while time.monotonic() < deadline and proc.poll() is None:
            line = proc.stdout.readline() if proc.stdout else ""
            if not line:
                time.sleep(0.1)
                continue
            print(line, end="")
            match = re.search(r"APIRIPPLE_SHELL_URL\s+(\S+)", line)
            if match:
                url = match.group(1).strip()
                break
        if url is None:
            print("Timed out waiting for APIRIPPLE_SHELL_URL", file=sys.stderr)
            return 1
        health = url.rstrip("/") + "/healthz"
        for _ in range(30):
            try:
                if httpx.get(health, timeout=2.0).status_code == 200:
                    print(f"Bundle smoke OK: {health}")
                    return 0
            except httpx.HTTPError:
                time.sleep(1.0)
        print(f"Sidecar never became healthy at {health}", file=sys.stderr)
        return 1
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
