"""Fake Claude Code CLI for tests (prints JSON like ``claude -p --output-format json``)."""

from __future__ import annotations

import json
import sys


def main() -> None:
    if "--version" in sys.argv:
        sys.stdout.write("fake-claude 1.0\n")
        return
    if "-p" in sys.argv or "--print" in sys.argv:
        _ = sys.stdin.read()
        payload = {
            "type": "result",
            "subtype": "success",
            "result": "Summary for the team.",
            "usage": {"input_tokens": 3, "output_tokens": 7},
            "model": "test-model",
        }
        sys.stdout.write(json.dumps(payload))
        return
    sys.stderr.write("unknown invocation\n")
    sys.exit(1)


if __name__ == "__main__":
    main()
