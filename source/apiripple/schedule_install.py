"""Keep ``apiripple serve --headless`` running at login or boot (v4 D-8).

The OS no longer runs ``apiripple run`` on its own timer: the scheduler inside ``serve`` owns
every schedule. This module only makes sure that process is alive. ``uninstall --legacy`` removes
the units the old installer wrote (BR-12).
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS_TASK = "APIRipple"
LAUNCHD_LABEL = "com.apiripple.serve"
SYSTEMD_UNIT = "apiripple.service"

# Written by the pre-v4 installer.
LEGACY_WINDOWS_TASK = "tas-sync-weekly"  # legacy-brand
LEGACY_LAUNCHD = "com.tas-sync.run.plist"  # legacy-brand
LEGACY_SYSTEMD = ("tas-sync-run.timer", "tas-sync-run.service")  # legacy-brand


def serve_argv() -> list[str]:
    cli = shutil.which("apiripple") or shutil.which("tas-sync")  # legacy-brand
    if cli:
        return [cli, "serve", "--headless"]
    return [sys.executable, "-m", "apiripple.cli", "serve", "--headless"]


def _quote(arg: str) -> str:
    return f'"{arg}"' if " " in arg else arg


def windows_create_args(argv: list[str]) -> list[str]:
    command = " ".join(_quote(a) for a in argv)
    return ["schtasks", "/Create", "/SC", "ONLOGON", "/TN", WINDOWS_TASK, "/TR", command, "/F"]


def render_launchd(argv: list[str]) -> str:
    items = "".join(f"<string>{a}</string>" for a in argv)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LAUNCHD_LABEL}</string>
  <key>ProgramArguments</key><array>{items}</array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict></plist>
"""


def render_systemd(argv: list[str]) -> str:
    return (
        "[Unit]\nDescription=APIRipple\nAfter=network-online.target\n\n"
        f"[Service]\nExecStart={' '.join(_quote(a) for a in argv)}\n"
        "Restart=on-failure\nRestartSec=15\n\n"
        "[Install]\nWantedBy=default.target\n"
    )


def _run(args: list[str], *, check: bool = False) -> bool:
    try:
        subprocess.run(args, check=check, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        return False
    return True


def install_service(system: str | None = None) -> int:
    system = system or platform.system()
    argv = serve_argv()
    if system == "Windows":
        subprocess.run(windows_create_args(argv), check=True)
        print(f"Scheduled Windows task {WINDOWS_TASK}: runs `apiripple serve --headless` at logon")
        return 0
    if system == "Darwin":
        plist = Path.home() / "Library/LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
        plist.parent.mkdir(parents=True, exist_ok=True)
        plist.write_text(render_launchd(argv), encoding="utf-8")
        print(f"Wrote launch agent {plist}")
        print(f"Load it with: launchctl load {plist}")
        return 0
    unit = Path.home() / ".config/systemd/user" / SYSTEMD_UNIT
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(render_systemd(argv), encoding="utf-8")
    print(f"Wrote {unit}")
    print(f"Enable with: systemctl --user enable --now {SYSTEMD_UNIT}")
    return 0


def uninstall_service(*, legacy: bool = False, system: str | None = None) -> int:
    """Remove the current units, or with ``legacy`` the ones the old installer wrote."""
    system = system or platform.system()
    removed: list[str] = []
    if system == "Windows":
        name = LEGACY_WINDOWS_TASK if legacy else WINDOWS_TASK
        if _run(["schtasks", "/Delete", "/TN", name, "/F"], check=True):
            removed.append(name)
    elif system == "Darwin":
        plist_name = LEGACY_LAUNCHD if legacy else f"{LAUNCHD_LABEL}.plist"
        plist = Path.home() / "Library/LaunchAgents" / plist_name
        if plist.is_file():
            _run(["launchctl", "unload", str(plist)])
            plist.unlink()
            removed.append(str(plist))
    else:
        base = Path.home() / ".config/systemd/user"
        names = LEGACY_SYSTEMD if legacy else (SYSTEMD_UNIT,)
        for name in names:
            path = base / name
            if path.is_file():
                _run(["systemctl", "--user", "disable", "--now", name])
                path.unlink()
                removed.append(str(path))
    print("Removed: " + ", ".join(removed) if removed else "Nothing to remove")
    return 0
