"""Keep ``apiripple serve --headless`` running at login or boot (v4 D-8)."""

from __future__ import annotations

import getpass
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from apiripple import envvars
from apiripple.config import get_settings
from apiripple.workspace import default_paths

WINDOWS_TASK = "APIRipple"
WINDOWS_SYSTEM_TASK = "APIRippleSystem"
LAUNCHD_LABEL = "com.apiripple.serve"
LAUNCHD_DAEMON_LABEL = "com.apiripple.serve.system"
SYSTEMD_UNIT = "apiripple.service"
SYSTEMD_SYSTEM_UNIT = "apiripple.service"

LEGACY_WINDOWS_TASK = "tas-sync-weekly"  # legacy-brand
LEGACY_LAUNCHD = "com.tas-sync.run.plist"  # legacy-brand
LEGACY_SYSTEMD = ("tas-sync-run.timer", "tas-sync-run.service")  # legacy-brand


def serve_argv() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "serve", "--headless"]
    cli = shutil.which("apiripple") or shutil.which("tas-sync")  # legacy-brand
    if cli:
        return [cli, "serve", "--headless"]
    return [sys.executable, "-m", "apiripple.cli", "serve", "--headless"]


def service_env_lines() -> list[str]:
    settings = get_settings()
    paths = default_paths(settings)
    lines = [
        f"APIRIPPLE_CONFIG_DIR={paths['config']}",
        f"APIRIPPLE_DATA_DIR={paths['data']}",
        f"APIRIPPLE_VAULT_DIR={paths['vault']}",
        f"APIRIPPLE_STAGING_DIR={paths['staging']}",
    ]
    token = envvars.get("API_TOKEN").strip()
    if token:
        lines.append(f"APIRIPPLE_API_TOKEN={token}")
    return lines


def _quote(arg: str) -> str:
    return f'"{arg}"' if " " in arg else arg


def windows_create_args(argv: list[str], *, on_start: bool = False) -> list[str]:
    command = " ".join(_quote(a) for a in argv)
    schedule = "ONSTART" if on_start else "ONLOGON"
    task = WINDOWS_SYSTEM_TASK if on_start else WINDOWS_TASK
    return ["schtasks", "/Create", "/SC", schedule, "/TN", task, "/TR", command, "/F"]


def render_launchd(argv: list[str], *, daemon: bool = False) -> str:
    label = LAUNCHD_DAEMON_LABEL if daemon else LAUNCHD_LABEL
    items = "".join(f"<string>{a}</string>" for a in argv)
    env_pairs = "".join(
        f"<key>{key}</key><string>{value}</string>"
        for key, value in (line.split("=", 1) for line in service_env_lines())
    )
    env_block = (
        f"<key>EnvironmentVariables</key><dict>{env_pairs}</dict>" if env_pairs else ""
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{label}</string>
  <key>ProgramArguments</key><array>{items}</array>
  {env_block}
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict></plist>
"""


def render_systemd(argv: list[str], *, system: bool = False, user: str | None = None) -> str:
    env_block = "\n".join(f"Environment={line}" for line in service_env_lines())
    user_line = f"User={user}\n" if user else ""
    wanted = "multi-user.target" if system else "default.target"
    return (
        "[Unit]\nDescription=APIRipple\nAfter=network-online.target\n\n"
        f"[Service]\n{user_line}{env_block}\n"
        f"ExecStart={' '.join(_quote(a) for a in argv)}\n"
        "Restart=on-failure\nRestartSec=15\n\n"
        f"[Install]\nWantedBy={wanted}\n"
    )


def _run(args: list[str], *, check: bool = False) -> bool:
    try:
        subprocess.run(args, check=check, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        return False
    return True


def install_service(*, system: bool = False, run_as_user: str | None = None) -> int:
    os_name = platform.system()
    argv = serve_argv()
    user = run_as_user or getpass.getuser()
    if os_name == "Windows":
        subprocess.run(windows_create_args(argv, on_start=system), check=True)
        name = WINDOWS_SYSTEM_TASK if system else WINDOWS_TASK
        print(f"Scheduled Windows task {name}")
        return 0
    if os_name == "Darwin":
        if system:
            plist = Path("/Library/LaunchDaemons") / f"{LAUNCHD_DAEMON_LABEL}.plist"
            print(
                f"Wrote system daemon {plist} "
                f"(load with sudo launchctl bootstrap system {plist})"
            )
        else:
            plist = Path.home() / "Library/LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
            print(f"Wrote launch agent {plist}")
            print(f"Load it with: launchctl load {plist}")
        plist.parent.mkdir(parents=True, exist_ok=True)
        plist.write_text(render_launchd(argv, daemon=system), encoding="utf-8")
        return 0
    if system:
        unit = Path("/etc/systemd/system") / SYSTEMD_SYSTEM_UNIT
        print(f"Wrote {unit} (enable with sudo systemctl enable --now {SYSTEMD_SYSTEM_UNIT})")
    else:
        unit = Path.home() / ".config/systemd/user" / SYSTEMD_UNIT
        print(f"Enable with: systemctl --user enable --now {SYSTEMD_UNIT}")
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(
        render_systemd(argv, system=system, user=user if system else None),
        encoding="utf-8",
    )
    return 0


def uninstall_service(*, legacy: bool = False, system: bool = False) -> int:
    os_name = platform.system()
    removed: list[str] = []
    if os_name == "Windows":
        names = [LEGACY_WINDOWS_TASK] if legacy else [WINDOWS_TASK]
        if system and not legacy:
            names.append(WINDOWS_SYSTEM_TASK)
        for name in names:
            if _run(["schtasks", "/Delete", "/TN", name, "/F"], check=True):
                removed.append(name)
    elif os_name == "Darwin":
        if legacy:
            plist = Path.home() / "Library/LaunchAgents" / LEGACY_LAUNCHD
        elif system:
            plist = Path("/Library/LaunchDaemons") / f"{LAUNCHD_DAEMON_LABEL}.plist"
        else:
            plist = Path.home() / "Library/LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
        if plist.is_file():
            _run(["launchctl", "unload", str(plist)])
            plist.unlink()
            removed.append(str(plist))
    else:
        if legacy:
            names = LEGACY_SYSTEMD
            base = Path.home() / ".config/systemd/user"
        elif system:
            names = (SYSTEMD_SYSTEM_UNIT,)
            base = Path("/etc/systemd/system")
        else:
            names = (SYSTEMD_UNIT,)
            base = Path.home() / ".config/systemd/user"
        for name in names:
            path = base / name
            if path.is_file():
                if system:
                    _run(["systemctl", "disable", "--now", name])
                else:
                    _run(["systemctl", "--user", "disable", "--now", name])
                path.unlink()
                removed.append(str(path))
    print("Removed: " + ", ".join(removed) if removed else "Nothing to remove")
    return 0
