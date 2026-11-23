# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for APIRipple backend (onedir)."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)

# SPECPATH is the directory holding this spec (packaging/), so the repo root is one level up.
import os

ROOT = Path(SPECPATH).resolve().parent
SOURCE = ROOT / "source"
# Window (Tauri sidecar): no console window if double-clicked during support. Browser flavor keeps console=True.
_PYI_CONSOLE = os.environ.get("APIRIPPLE_PYINSTALLER_CONSOLE", "1") != "0"

block_cipher = None

datas = []
datas += collect_data_files("apiripple", includes=["**/*"])
datas += copy_metadata("apiripple")

binaries = []
binaries += collect_dynamic_libs("selectolax")

# Our own package in full: uvicorn imports "apiripple.web.app" by string, which analysis cannot see.
hiddenimports = (
    collect_submodules("apiripple")
    + collect_submodules("rdflib.plugins")
    + collect_submodules("selectolax")
    + collect_submodules("pptx")
    + [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    ]
)

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(SOURCE)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="apiripple",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=_PYI_CONSOLE,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="apiripple",
)
