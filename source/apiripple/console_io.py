"""Rich console setup for CLI commands (Windows legacy code pages)."""

from __future__ import annotations

import sys

from rich.console import Console

_console: Console | None = None


def ensure_utf8_stdio() -> None:
    """Reconfigure stdout/stderr so Rich can print Unicode on cp437 consoles."""
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def cli_console() -> Console:
    global _console
    if _console is None:
        ensure_utf8_stdio()
        _console = Console(legacy_windows=False)
    return _console