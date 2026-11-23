"""A read-only Model Context Protocol server, written as plain JSON-RPC 2.0 (no extra dependency).

``handle_message`` takes one decoded message and returns the response, or ``None`` for a
notification. The stdio loop and ``POST /mcp`` both call it, so they answer alike. Tools only call
``apiripple.agent.services``; none of them writes.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from apiripple import __version__
from apiripple.agent import ai_prompts, services
from apiripple.store.db import Store

PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "apiripple"

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602

StoreFactory = Callable[[], Store]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict[str, Any]
    run: Callable[[Store, dict[str, Any]], Any]


def _schema(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": props,
        "required": required or [],
        "additionalProperties": False,
    }


_STR = {"type": "string"}
_LIMIT = {"type": "integer", "minimum": 1, "maximum": services.MAX_LIMIT}


def _need(args: dict[str, Any], key: str) -> Any:
    value = args.get(key)
    if value in (None, ""):
        raise ValueError(f"{key} is required")
    return value


def _found(value: Any, what: str) -> Any:
    if value is None:
        raise ValueError(f"{what} was not found")
    return value


TOOLS: tuple[Tool, ...] = (
    Tool(
        "search_docs",
        "Search stored documents by title, path or content. Returns citations.",
        _schema({"query": _STR, "domain_id": _STR, "source_id": _STR, "limit": _LIMIT}, ["query"]),
        lambda s, a: services.search_docs(
            s,
            str(_need(a, "query")),
            domain_id=a.get("domain_id"),
            source_id=a.get("source_id"),
            limit=a.get("limit", 10),
        ),
    ),
    Tool(
        "get_document",
        "Read the current Markdown of one document by page id.",
        _schema({"page_id": _STR, "max_chars": {"type": "integer", "minimum": 1}}, ["page_id"]),
        lambda s, a: _found(
            services.get_document(s, str(_need(a, "page_id")), max_chars=a.get("max_chars", 20000)),
            "The document",
        ),
    ),
    Tool(
        "get_endpoint",
        "Find HTTP endpoints by path (and optionally method): scopes, parameters, status codes.",
        _schema({"path": _STR, "method": _STR, "domain_id": _STR}, ["path"]),
        lambda s, a: services.get_endpoint(
            s, str(_need(a, "path")), method=a.get("method"), domain_id=a.get("domain_id")
        ),
    ),
    Tool(
        "list_domains",
        "List the domains in the registry.",
        _schema({}),
        lambda s, a: {"items": services.list_domains(s)},
    ),
    Tool(
        "list_sources",
        "List sources, optionally for one domain.",
        _schema({"domain_id": _STR}),
        lambda s, a: {"items": services.list_sources(s, a.get("domain_id"))},
    ),
    Tool(
        "list_changes",
        "List recorded changes with their detail, newest first. Risk and evidence fields are "
        "included when the store has them.",
        _schema(
            {
                "limit": _LIMIT,
                "offset": {"type": "integer", "minimum": 0},
                "run_id": {"type": "integer"},
                "change_type": _STR,
                "source_id": _STR,
                "severity": _STR,
                "q": _STR,
                "risk": {
                    "type": "string",
                    "enum": [
                        "breaking",
                        "potential_breaking",
                        "non_breaking",
                        "docs_only",
                        "unknown",
                    ],
                },
                "since": {
                    "type": "string",
                    "description": "ISO date; only changes from runs started on or after it",
                },
            }
        ),
        lambda s, a: services.list_changes(
            s,
            limit=a.get("limit", 20),
            offset=a.get("offset", 0),
            run_id=a.get("run_id"),
            change_type=a.get("change_type"),
            source_id=a.get("source_id"),
            severity=a.get("severity"),
            q=a.get("q"),
            risk=a.get("risk"),
            since=a.get("since"),
        ),
    ),
    Tool(
        "diff_document",
        "Unified Markdown diff between two versions of a document (default: the last two).",
        _schema(
            {
                "page_id": _STR,
                "from_version": {"type": "integer", "minimum": 1},
                "to_version": {"type": "integer", "minimum": 1},
            },
            ["page_id"],
        ),
        lambda s, a: _found(
            services.diff_document(
                s,
                str(_need(a, "page_id")),
                from_version=a.get("from_version"),
                to_version=a.get("to_version"),
            ),
            "The versions",
        ),
    ),
    Tool(
        "find_by_scope",
        "Find endpoints that require an OAuth scope.",
        _schema({"scope": _STR, "domain_id": _STR, "limit": _LIMIT}, ["scope"]),
        lambda s, a: services.find_by_scope(
            s, str(_need(a, "scope")), domain_id=a.get("domain_id"), limit=a.get("limit", 20)
        ),
    ),
    Tool(
        "build_postman_collection",
        "Build a Postman collection and environment (JSON) from HTTP endpoint page ids. Read-only:"
        " nothing is saved. Get page ids from search_docs or get_endpoint.",
        _schema(
            {
                "page_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": services.MAX_POSTMAN_PAGES,
                },
                "name": _STR,
                "auth": {"type": "string", "enum": ["auto", "2lo", "3lo", "bearer_only"]},
                "folder_strategy": {
                    "type": "string",
                    "enum": ["by_api_resource", "by_api", "flat"],
                },
                "chain_ids": {"type": "boolean"},
            },
            ["page_ids", "name"],
        ),
        lambda s, a: services.build_postman_collection(
            s,
            _need(a, "page_ids") if isinstance(a.get("page_ids"), list) else [],
            name=str(_need(a, "name")),
            auth=a.get("auth", "auto"),
            folder_strategy=a.get("folder_strategy", "by_api_resource"),
            chain_ids=bool(a.get("chain_ids", False)),
        ),
    ),
    Tool(
        "resolve_url",
        "Map a portal URL or endpoint URL to the stored documents that describe it.",
        _schema({"url": _STR}, ["url"]),
        lambda s, a: services.resolve_url(s, str(_need(a, "url"))),
    ),
)
_BY_NAME = {t.name: t for t in TOOLS}


def tool_descriptors() -> list[dict[str, Any]]:
    return [
        {
            "name": t.name,
            "description": t.description,
            "inputSchema": t.schema,
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        }
        for t in TOOLS
    ]


def _error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _validate(schema: dict[str, Any], args: dict[str, Any]) -> str | None:
    props = schema["properties"]
    for key in schema["required"]:
        if args.get(key) in (None, ""):
            return f"{key} is required"
    for key, value in args.items():
        if key not in props:
            return f"unknown argument {key}"
        kind = props[key]["type"]
        if kind == "integer" and (isinstance(value, bool) or not isinstance(value, int)):
            return f"{key} must be an integer"
        if kind == "string" and not isinstance(value, str):
            return f"{key} must be a string"
    return None


def call_tool(name: str, args: dict[str, Any], store: Store) -> dict[str, Any]:
    tool = _BY_NAME[name]
    problem = _validate(tool.schema, args)
    try:
        if problem:
            raise ValueError(problem)
        data = tool.run(store, args)
    except ValueError as exc:
        return {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    return {
        "content": [{"type": "text", "text": json.dumps(data, sort_keys=True, default=str)}],
        "structuredContent": data,
        "isError": False,
    }


def handle_message(message: Any, store_factory: StoreFactory) -> dict[str, Any] | None:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, INVALID_REQUEST, "Not a JSON-RPC 2.0 request")
    method, msg_id = message.get("method"), message.get("id")
    params = message.get("params") or {}
    if "id" not in message:
        return None  # a notification, such as notifications/initialized
    if not isinstance(method, str) or not isinstance(params, dict):
        return _error(msg_id, INVALID_REQUEST, "Invalid request")
    if method == "initialize":
        result: dict[str, Any] = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {
                "tools": {"listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": {"name": SERVER_NAME, "version": __version__},
            "instructions": "Read-only access to API documentation and its change history.",
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tool_descriptors()}
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in _BY_NAME or not isinstance(args, dict):
            return _error(msg_id, INVALID_PARAMS, f"Unknown tool or bad arguments: {name}")
        result = call_tool(name, args, store_factory())
    elif method == "prompts/list":
        result = {"prompts": ai_prompts.prompt_catalog()}
    elif method == "prompts/get":
        prompt_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(prompt_name, str) or not isinstance(arguments, dict):
            return _error(msg_id, INVALID_PARAMS, "prompt name and arguments are required")
        try:
            rendered = ai_prompts.render_prompt(prompt_name, arguments)
        except ValueError as exc:
            return _error(msg_id, INVALID_PARAMS, str(exc))
        messages = [
            {"role": "user", "content": {"type": "text", "text": rendered["user"]}},
        ]
        result = {
            "description": f"APIRipple task {rendered['task_id']}",
            "messages": messages,
            "_meta": {"system": rendered["system"], "task_id": rendered["task_id"]},
        }
    else:
        return _error(msg_id, METHOD_NOT_FOUND, f"Method not found: {method}")
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def handle_payload(payload: Any, store_factory: StoreFactory) -> Any:
    """One message or a batch. Returns ``None`` when there is nothing to send back."""
    if isinstance(payload, list):
        if not payload:
            return _error(None, INVALID_REQUEST, "Empty batch")
        replies = [r for r in (handle_message(m, store_factory) for m in payload) if r]
        return replies or None
    return handle_message(payload, store_factory)
