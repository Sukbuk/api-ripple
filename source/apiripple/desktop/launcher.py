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
    return here.parents[3]


def run_desktop(*, shell: str | None = None) -> None:
    chosen = resolve_shell(shell)
    if chosen == "browser":
        from apiripple.cli import serve_cmd

        serve_cmd(open_browser=True, headless=False)
        return
    _run_tauri_dev()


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
    cargo = shutil.which("cargo")
    if cargo is None:
        console.print("[yellow]cargo not found[/yellow] — opening in the default browser.")
        from apiripple.cli import serve_cmd

        serve_cmd(open_browser=True, headless=False)
        return
    env = os.environ.copy()
    sidecar = shutil.which("python") or sys.executable
    env.setdefault(
        "APIRIPPLE_SIDECAR_CMD",
        f"{sidecar} -m apiripple.cli",
    )
    try:
        subprocess.run(
            [cargo, "tauri", "dev", "--manifest-path", str(manifest.parent / "Cargo.toml")],
            cwd=str(root / "desktop"),
            env=env,
            check=False,
        )
    except OSError as exc:
        console.print(f"[red]Failed to start Tauri dev[/red]: {exc}")
        raise SystemExit(1) from exc
