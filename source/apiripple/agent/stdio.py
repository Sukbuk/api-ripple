"""MCP over stdio: one JSON message per line in, one per line out."""

from __future__ import annotations

import json
from typing import TextIO

from apiripple.agent.mcp import PARSE_ERROR, StoreFactory, _error, handle_payload


def serve_stdio(store_factory: StoreFactory, stdin: TextIO, stdout: TextIO) -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            reply = _error(None, PARSE_ERROR, "Parse error")
        else:
            reply = handle_payload(payload, store_factory)
        if reply is not None:
            stdout.write(json.dumps(reply, separators=(",", ":")) + "\n")
            stdout.flush()
