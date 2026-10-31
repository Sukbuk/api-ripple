#!/usr/bin/env python3
"""Build frozen backend and optional Tauri desktop bundle."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD_INFO = ROOT / "source" / "apiripple" / "build_info.json"
TAURI_DIR = ROOT / "desktop" / "src-tauri"
TAURI_CONF = TAURI_DIR / "tauri.conf.json"


def read_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def write_build_info(flavor: str, version: str) -> None:
    default_shell = "browser" if flavor == "browser" else "window"
    payload = {"version": version, "default_shell": default_shell, "flavor": flavor}
    BUILD_INFO.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def stamp_tauri_version(version: str) -> None:
    conf = json.loads(TAURI_CONF.read_text(encoding="utf-8"))
    conf["version"] = version
    TAURI_CONF.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")
    cargo = TAURI_DIR / "Cargo.toml"
    text = cargo.read_text(encoding="utf-8")
    text = re.sub(r'^version = ".*"$', f'version = "{version}"', text, flags=re.M)
    cargo.write_text(text, encoding="utf-8")


def build_web() -> None:
    subprocess.run(["npm", "run", "build"], cwd=ROOT / "web", check=True)


def run_pyinstaller() -> Path:
    dist = ROOT / "dist"
    work = ROOT / "build" / "pyinstaller"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--distpath",
            str(dist),
            "--workpath",
            str(work),
            str(ROOT / "packaging" / "apiripple.spec"),
        ],
        cwd=str(ROOT / "packaging"),
        check=True,
    )
    onedir = dist / "apiripple"
    if not (onedir / "apiripple.exe").is_file() and not (onedir / "apiripple").is_file():
        raise SystemExit(f"PyInstaller output missing under {onedir}")
    shutil.copy2(BUILD_INFO, onedir / "build_info.json")
    return onedir


def package_browser_archive(onedir: Path, version: str) -> Path:
    archive_base = DIST / f"apiripple-{version}-browser"
    if archive_base.exists():
        shutil.rmtree(archive_base)
    shutil.copytree(onedir, archive_base)
    if sys.platform == "win32":
        archive = shutil.make_archive(str(archive_base), "zip", root_dir=onedir.parent, base_dir=onedir.name)
        return Path(archive)
    archive = shutil.make_archive(str(archive_base), "gztar", root_dir=onedir.parent, base_dir=onedir.name)
    return Path(archive)


def stage_tauri_backend(onedir: Path) -> None:
    dest = TAURI_DIR / "resources" / "backend"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(onedir, dest)


def build_tauri() -> None:
    subprocess.run(
        ["cargo", "tauri", "build", "--manifest-path", str(TAURI_DIR / "Cargo.toml")],
        cwd=str(ROOT / "desktop"),
        check=True,
    )


def smoke_frozen_backend(onedir: Path) -> None:
    exe = onedir / ("apiripple.exe" if sys.platform == "win32" else "apiripple")
    proc = subprocess.Popen(
        [str(exe), "serve", "--headless", "--host", "127.0.0.1", "--port", "0", "--emit-ready"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.PIPE,
        text=True,
    )
    try:
        line = proc.stdout.readline() if proc.stdout else ""
        assert "APIRIPPLE_READY port=" in line, line
        port = int(line.strip().split("=")[-1])
        import httpx

        assert httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=5).status_code == 200
        if proc.stdin:
            proc.stdin.close()
        proc.wait(timeout=30)
        assert proc.returncode == 0
    finally:
        if proc.poll() is None:
            proc.kill()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--flavor", choices=["window", "browser"], default="window")
    parser.add_argument("--skip-web", action="store_true")
    parser.add_argument("--skip-smoke", action="store_true")
    args = parser.parse_args()
    version = read_version()
    write_build_info(args.flavor, version)
    if not args.skip_web:
        build_web()
    onedir = run_pyinstaller()
    if not args.skip_smoke:
        smoke_frozen_backend(onedir)
    if args.flavor == "browser":
        path = package_browser_archive(onedir, version)
        print(f"Browser archive: {path}")
        return
    stamp_tauri_version(version)
    stage_tauri_backend(onedir)
    build_tauri()


if __name__ == "__main__":
    main()
