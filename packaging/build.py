#!/usr/bin/env python3
"""Build frozen backend and optional Tauri desktop bundle."""

from __future__ import annotations

import argparse
import json
import os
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
TAURI_RELEASE_CONF = TAURI_DIR / "tauri.release.conf.json"


def read_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def write_build_info(flavor: str, version: str) -> None:
    default_shell = "browser" if flavor == "browser" else "window"
    payload = {"version": version, "default_shell": default_shell, "flavor": flavor}
    BUILD_INFO.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def pep440_to_tauri(version: str) -> str:
    raw = version.strip()
    if "a" in raw and "-alpha." not in raw:
        head, _, tail = raw.partition("a")
        if head.count(".") == 2 and tail.isdigit():
            return f"{head}-alpha.{tail}"
    if "b" in raw and "-beta." not in raw:
        head, _, tail = raw.partition("b")
        if head.count(".") == 2 and tail.isdigit():
            return f"{head}-beta.{tail}"
    return raw


def stamp_tauri_version(version: str) -> None:
    semver = pep440_to_tauri(version)
    conf = json.loads(TAURI_CONF.read_text(encoding="utf-8"))
    conf["version"] = semver
    TAURI_CONF.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")
    cargo = TAURI_DIR / "Cargo.toml"
    text = cargo.read_text(encoding="utf-8")
    text = re.sub(r'^version = ".*"$', f'version = "{semver}"', text, count=1, flags=re.M)
    cargo.write_text(text, encoding="utf-8")


def _require_tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise SystemExit(f"{name} not found on PATH")
    return path


def python_for_build() -> str:
    """Prefer the repo `.venv` so `pip install -e \".[packaging]\"` is picked up."""
    if sys.platform == "win32":
        candidate = ROOT / ".venv" / "Scripts" / "python.exe"
    else:
        candidate = ROOT / ".venv" / "bin" / "python"
    if candidate.is_file():
        return str(candidate)
    return sys.executable


def ensure_pyinstaller(python: str) -> None:
    probe = subprocess.run(
        [python, "-m", "PyInstaller", "--version"],
        capture_output=True,
        text=True,
    )
    if probe.returncode == 0:
        return
    raise SystemExit(
        "PyInstaller is not installed for the Python used to build.\n"
        f"  Python tried: {python}\n"
        "  From the repo root, activate `.venv` and run:\n"
        '    pip install -e ".[packaging]"\n'
        "  Then re-run:\n"
        "    python packaging/build.py --flavor window"
    )


def build_web() -> None:
    subprocess.run([_require_tool("npm"), "run", "build"], cwd=ROOT / "web", check=True)


def run_pyinstaller(*, windowed_backend: bool = False) -> Path:
    python = python_for_build()
    ensure_pyinstaller(python)
    dist = ROOT / "dist"
    work = ROOT / "build" / "pyinstaller"
    env = os.environ.copy()
    if windowed_backend:
        env["APIRIPPLE_PYINSTALLER_CONSOLE"] = "0"
    subprocess.run(
        [
            python,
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
        env=env,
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
    readme = dest / "README.txt"  # tracked placeholder; keep it across restages
    note = readme.read_text(encoding="utf-8") if readme.is_file() else None
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(onedir, dest)
    if note is not None:
        readme.write_text(note, encoding="utf-8")
    adhoc_sign_macos_binaries(dest)


def adhoc_sign_macos_binaries(root: Path) -> None:
    if sys.platform != "darwin":
        return
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix in {".py", ".pyc", ".txt", ".yaml", ".json", ".md", ".sql", ".j2"}:
            continue
        try:
            subprocess.run(
                ["codesign", "-s", "-", "--force", str(path)],
                check=False,
                capture_output=True,
            )
        except OSError:
            return


def tauri_cli() -> list[str]:
    if shutil.which("cargo-tauri"):
        return [_require_tool("cargo"), "tauri"]
    return [_require_tool("npx"), "--yes", "@tauri-apps/cli@^2"]


def build_tauri() -> None:
    subprocess.run(
        [*tauri_cli(), "build", "--config", str(TAURI_RELEASE_CONF)],
        cwd=str(ROOT / "desktop"),
        check=True,
    )


def smoke_frozen_backend(onedir: Path) -> None:
    exe = onedir / ("apiripple.exe" if sys.platform == "win32" else "apiripple")
    proc = subprocess.Popen(
        [
            str(exe),
            "serve",
            "--headless",
            "--host",
            "127.0.0.1",
            "--port",
            "0",
            "--emit-ready",
            "--exit-on-stdin-eof",
        ],
        stdout=subprocess.PIPE,
        stdin=subprocess.PIPE,
        text=True,
    )
    try:
        line = proc.stdout.readline() if proc.stdout else ""
        if "APIRIPPLE_READY port=" not in line:
            raise SystemExit(f"frozen backend gave no READY line: {line!r}")
        port = int(line.strip().split("=")[-1])
        import httpx

        base = f"http://127.0.0.1:{port}"
        if httpx.get(f"{base}/healthz", timeout=5).status_code != 200:
            raise SystemExit("frozen backend /healthz failed")
        index = httpx.get(f"{base}/", timeout=5)
        if index.status_code != 200 or "<html" not in index.text.lower():
            raise SystemExit("frozen backend / did not serve index.html (web bundle missing?)")
        if proc.stdin:
            proc.stdin.close()
        proc.wait(timeout=30)
        if proc.returncode != 0:
            raise SystemExit(f"frozen backend exit code {proc.returncode} after stdin EOF")
        print(f"Frozen backend smoke passed on port {port}")
    finally:
        if proc.poll() is None:
            proc.kill()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--flavor", choices=["window", "browser"], default="window")
    parser.add_argument("--skip-web", action="store_true")
    parser.add_argument("--skip-smoke", action="store_true")
    parser.add_argument(
        "--no-bundle",
        action="store_true",
        help="window flavor: stage the backend and stamp versions, but leave bundling to tauri-action",
    )
    args = parser.parse_args()
    version = read_version()
    write_build_info(args.flavor, version)
    if not args.skip_web:
        build_web()
    onedir = run_pyinstaller(windowed_backend=args.flavor == "window")
    if not args.skip_smoke:
        smoke_frozen_backend(onedir)
    if args.flavor == "browser":
        path = package_browser_archive(onedir, version)
        print(f"Browser archive: {path}")
        return
    if os.environ.get("CI") == "true" or os.environ.get("GITHUB_ACTIONS") == "true":
        stamp_tauri_version(version)
    stage_tauri_backend(onedir)
    if not args.no_bundle:
        build_tauri()


if __name__ == "__main__":
    main()
