from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path


def _run_argv() -> list[str]:
    cli = shutil.which("tas-sync")
    if cli:
        return [cli, "run"]
    return [sys.executable, "-m", "apiripple.cli", "run"]


def install_os_schedule(interval_hours: int = 168) -> int:
    """Register a headless `tas-sync run` task (M5 schedule install)."""
    args = _run_argv()

    system = platform.system()
    if system == "Windows":
        task_name = "tas-sync-weekly"
        cmd = " ".join(f'"{a}"' if " " in a else a for a in args)
        subprocess.run(
            [
                "schtasks",
                "/Create",
                "/SC",
                "WEEKLY",
                "/TN",
                task_name,
                "/TR",
                cmd,
                "/F",
            ],
            check=True,
        )
        print(f"Scheduled Windows task {task_name}")
        return 0

    if system == "Darwin":
        plist = Path.home() / "Library/LaunchAgents/com.tas-sync.run.plist"
        plist.write_text(
            f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.tas-sync.run</string>
  <key>ProgramArguments</key><array>{"".join(f"<string>{a}</string>" for a in args)}</array>
  <key>StartInterval</key><integer>{max(3600, interval_hours * 3600)}</integer>
  <key>RunAtLoad</key><false/>
</dict></plist>""",
            encoding="utf-8",
        )
        print(f"Wrote launch agent {plist}")
        return 0

    unit = Path.home() / ".config/systemd/user/tas-sync-run.timer"
    unit.parent.mkdir(parents=True, exist_ok=True)
    service = Path.home() / ".config/systemd/user/tas-sync-run.service"
    service.write_text(
        "[Unit]\nDescription=tas-sync run\n\n[Service]\n"
        f"ExecStart={' '.join(args)}\n",
        encoding="utf-8",
    )
    unit.write_text(
        "[Unit]\nDescription=tas-sync weekly timer\n\n[Timer]\n"
        f"OnUnitActiveSec={max(1, interval_hours)}h\n\n[Install]\nWantedBy=timers.target\n",
        encoding="utf-8",
    )
    print(f"Wrote systemd user units under {unit.parent}")
    print("Enable with: systemctl --user enable --now tas-sync-run.timer")
    return 0
