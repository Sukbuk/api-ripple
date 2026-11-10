from __future__ import annotations

import asyncio
import json
import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn

READY_PREFIX = "APIRIPPLE_READY port="


def parse_ready_line(line: str) -> int | None:
    line = line.strip()
    if not line.startswith(READY_PREFIX):
        return None
    try:
        return int(line[len(READY_PREFIX) :].strip())
    except ValueError:
        return None


def _emit_ready(port: int) -> None:
    out = sys.stdout
    if out is None:
        return
    out.write(f"{READY_PREFIX}{port}\n")
    out.flush()


def _stdin_eof_watch(server: uvicorn.Server) -> None:
    if sys.stdin is None:
        return
    try:
        sys.stdin.read()
    except OSError:
        pass
    server.should_exit = True



def _wait_healthz(host: str, port: int, *, timeout_s: float = 30.0) -> bool:
    url = f"http://{host}:{port}/healthz"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            response = httpx.get(url, timeout=0.5)
            if response.status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    return False


def run_uvicorn_server(
    *,
    bind: str,
    port: int,
    headless: bool,
    exit_on_stdin_eof: bool = False,
    parent_pid: int | None = None,
    emit_ready: bool = False,
) -> None:
    """Run the dashboard API. When ``port`` is 0, bind an ephemeral loopback port."""
    sock: socket.socket | None = None
    actual_port = port
    if port == 0:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((bind, 0))
        actual_port = int(sock.getsockname()[1])

    config = uvicorn.Config(
        "apiripple.web.app:app",
        host=bind,
        port=actual_port,
        reload=False,
        log_level="info" if not headless else "warning",
    )
    server = uvicorn.Server(config)

    from apiripple.sync_lock import pid_alive

    if parent_pid is not None and (parent_pid <= 0 or not pid_alive(parent_pid)):
        return

    if exit_on_stdin_eof:
        threading.Thread(target=_stdin_eof_watch, args=(server,), daemon=True).start()

    async def _serve() -> None:
        if parent_pid is not None:

            async def _parent_watch_async() -> None:
                from apiripple.sync_lock import pid_alive

                while not server.should_exit:
                    if parent_pid <= 0 or not pid_alive(parent_pid):
                        server.should_exit = True
                        return
                    await asyncio.sleep(0.2)

            asyncio.create_task(_parent_watch_async())

        if emit_ready:

            async def _ready_after_start() -> None:
                loop = asyncio.get_running_loop()
                ok = await loop.run_in_executor(
                    None, lambda: _wait_healthz(bind, actual_port)
                )
                if ok:
                    _emit_ready(actual_port)

            asyncio.create_task(_ready_after_start())
        if sock is not None:
            await server.serve(sockets=[sock])
        else:
            await server.serve()

    asyncio.run(_serve())


def load_build_info() -> dict[str, str]:
    """Read packaged ``build_info.json`` (written at release build time)."""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "build_info.json")
    here = Path(__file__).resolve().parent
    candidates.append(here / "build_info.json")
    for path in candidates:
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
    return {"default_shell": "window", "version": "0.1.0"}
