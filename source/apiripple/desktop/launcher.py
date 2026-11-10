"""Desktop entry (Tauri shell in dev; browser fallback)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from rich.console import Console

from apiripple.desktop.shell import resolve_shell

console = Console()


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    return here.parents[2]


def run_desktop(*, shell: str | None = None) -> None:
    chosen = resolve_shell(shell)
    if chosen == "browser":
        from apiripple.cli import serve_cmd

        serve_cmd(open_browser=True, headless=False)
        return
    _run_tauri_dev()


def tauri_cli() -> list[str] | None:
    cargo = shutil.which("cargo")
    if cargo is None:
        return None
    if shutil.which("cargo-tauri"):
        return [cargo, "tauri"]
    npx = shutil.which("npx")
    if npx is None:
        return None
    return [npx, "--yes", "@tauri-apps/cli@^2"]


def _run_tauri_dev() -> None:
    root = _repo_root()
    manifest = root / "desktop" / "src-tauri" / "Cargo.toml"
    if not manifest.is_file():
        console.print(
            "[yellow]Tauri project missing[/yellow] — falling back to browser. "
            "Run from a source checkout with desktop/src-tauri present."
        )
        from apiripple.cli import serve_cmd

        serve_cmd(open_browser=True, headless=False)
        return
    tauri = tauri_cli()
    if tauri is None:
        console.print(
            "[yellow]cargo or the Tauri CLI not found[/yellow] — opening in the default browser."
        )
        from apiripple.cli import serve_cmd

        serve_cmd(open_browser=True, headless=False)
        return
    env = os.environ.copy()
    env.setdefault("APIRIPPLE_SIDECAR_CMD", f'"{sys.executable}" -m apiripple.cli')
    # No tauri.dev.conf.json here: its devUrl makes `tauri dev` wait for Vite forever.
    # The shell spawns this interpreter as the sidecar and shows the built bundle.
    cmd = [*tauri, "dev"]
    try:
        subprocess.run(cmd, cwd=str(root / "desktop"), env=env, check=False)
    except OSError as exc:
        console.print(f"[red]Failed to start Tauri dev[/red]: {exc}")
        raise SystemExit(1) from exc
