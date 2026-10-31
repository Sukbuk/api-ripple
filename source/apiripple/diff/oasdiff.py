"""Optional contract analysis with the ``oasdiff`` command-line tool (v4 A5, doc 33 section 3).

oasdiff is never required. When it is missing, too old, slow, or its output cannot be read, the
caller gets a plain reason and keeps the built-in comparison; it must show "Contract analysis
unavailable", never "no changes".

How it is run:

- the binary is found in settings (``oasdiff_path``) or on ``PATH``, and its major version must
  be the one this adapter was written for;
- it is started with an argument list (no shell), a fresh empty working folder, a small
  environment, a timeout and an output cap;
- both specs are local copies, and a spec with an external ``$ref`` is not analysed at all, so
  oasdiff never gets the chance to fetch anything.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from apiripple.diff.engine import ChangeItem

SUPPORTED_MAJOR = 1
TIMEOUT_S = 30
MAX_OUTPUT_BYTES = 5 * 1024 * 1024
LEVEL_RISK = {3: "breaking", 2: "potential_breaking", 1: "non_breaking"}
_EXTERNAL_REF = re.compile(rb'\$ref["\']?\s*:\s*["\']?(?!#)[^"\'\s]')


@dataclass
class OasdiffResult:
    available: bool
    reason: str = ""
    version: str = ""
    # ``"METHOD /path" -> items``
    by_operation: dict[str, list[ChangeItem]] = field(default_factory=dict)


def find_binary(configured: str = "") -> str | None:
    if configured:
        return configured if Path(configured).is_file() else None
    return shutil.which("oasdiff")


def has_external_refs(body: bytes) -> bool:
    return bool(_EXTERNAL_REF.search(body))


def _version(binary: str) -> str:
    out = subprocess.run(
        [binary, "--version"], capture_output=True, text=True, timeout=10, check=False
    )
    match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", out.stdout + out.stderr)
    return match.group(0).lstrip("v") if match else ""


def parse_changelog(raw: str) -> dict[str, list[ChangeItem]]:
    """Map oasdiff's JSON changelog to change items, keyed by ``"METHOD /path"``."""
    data = json.loads(raw)
    if data is None:
        return {}
    if not isinstance(data, list):
        raise ValueError("oasdiff output is not a list")
    out: dict[str, list[ChangeItem]] = {}
    for entry in data:
        if not isinstance(entry, dict):
            continue
        method = str(entry.get("operation") or "").upper()
        path = str(entry.get("path") or "")
        level = int(entry.get("level") or 0)
        risk = LEVEL_RISK.get(level)
        if not method or not path or risk is None:
            continue
        rule = str(entry.get("id") or "unknown")
        out.setdefault(f"{method} {path}", []).append(
            ChangeItem(
                category="contract",
                path=f"contract.{rule}",
                message=str(entry.get("text") or rule),
                severity=risk,
                rule=f"oasdiff:{rule}",
                detector="oasdiff@1",
            )
        )
    return out


def analyse(
    base: bytes, revision: bytes, *, binary_path: str = "", filename: str = "spec"
) -> OasdiffResult:
    binary = find_binary(binary_path)
    if binary is None:
        return OasdiffResult(False, "oasdiff was not found. Install it or set oasdiff_path.")
    if has_external_refs(base) or has_external_refs(revision):
        return OasdiffResult(
            False, "The spec has external $ref entries, so it was not given to oasdiff."
        )
    try:
        version = _version(binary)
    except (OSError, subprocess.SubprocessError) as exc:
        return OasdiffResult(False, f"oasdiff could not be started: {str(exc)[:120]}")
    if not version or int(version.split(".")[0]) != SUPPORTED_MAJOR:
        return OasdiffResult(
            False,
            f"oasdiff {version or 'of unknown version'} is not supported; version "
            f"{SUPPORTED_MAJOR}.x is needed.",
            version,
        )
    with tempfile.TemporaryDirectory(prefix="apiripple-oasdiff-") as work:
        a, b = Path(work) / f"{filename}-base.yaml", Path(work) / f"{filename}-revision.yaml"
        a.write_bytes(base)
        b.write_bytes(revision)
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP")}
        try:
            proc = subprocess.run(
                [binary, "changelog", "--format", "json", str(a), str(b)],
                capture_output=True,
                timeout=TIMEOUT_S,
                cwd=work,
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return OasdiffResult(False, f"oasdiff took longer than {TIMEOUT_S} seconds.", version)
        except OSError as exc:
            return OasdiffResult(False, f"oasdiff could not be run: {str(exc)[:120]}", version)
    if proc.returncode != 0:
        return OasdiffResult(False, f"oasdiff failed (exit {proc.returncode}).", version)
    if len(proc.stdout) > MAX_OUTPUT_BYTES:
        return OasdiffResult(False, "oasdiff produced more output than the limit.", version)
    try:
        by_operation = parse_changelog(proc.stdout.decode("utf-8", errors="replace"))
    except (ValueError, TypeError) as exc:
        return OasdiffResult(False, f"oasdiff output could not be read: {str(exc)[:100]}", version)
    return OasdiffResult(True, "", version, by_operation)


def describe(result: OasdiffResult) -> dict[str, Any]:
    return {"available": result.available, "reason": result.reason, "version": result.version}
