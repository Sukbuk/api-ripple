"""OpenAPI 3.0 and 3.1 to one ``PageDocument`` per operation (v4 A5).

- JSON or YAML, read with safe loaders and size caps.
- Swagger 2.0 is refused with a message that says what to do.
- Only local ``#/...`` references are followed, with a depth cap and cycle detection; an external
  reference is left as a named type and reported as a warning, never fetched.
- The document is normalised: parameters, responses, scopes and status codes are sorted, so a
  spec whose keys were merely re-ordered produces the same hash and no change.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import yaml

from apiripple.parse.models import (
    HttpEndpoint,
    PageDocument,
    PageKind,
    Parameter,
    ResponseBody,
    StatusCode,
    strip_enrichment,
)

MAX_SPEC_BYTES = 10 * 1024 * 1024
MAX_NODES = 400_000
MAX_REF_DEPTH = 10
MAX_PARAMS_PER_SCHEMA = 400
METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")


class SpecError(ValueError):
    """The file cannot be read as an OpenAPI 3 document. The message says why."""


@dataclass
class ParsedSpec:
    title: str
    version: str
    documents: list[PageDocument] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _count_nodes(value: Any) -> int:
    stack, n = [value], 0
    while stack:
        item = stack.pop()
        n += 1
        if n > MAX_NODES:
            raise SpecError(f"The spec is too large to read safely (over {MAX_NODES} nodes)")
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return n


def load_spec(body: bytes) -> dict[str, Any]:
    if len(body) > MAX_SPEC_BYTES:
        raise SpecError(f"The spec is larger than {MAX_SPEC_BYTES // (1024 * 1024)} MB")
    text = body.decode("utf-8-sig", errors="replace")
    try:
        data = json.loads(text) if text.lstrip().startswith(("{", "[")) else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise SpecError(f"The file is not valid JSON or YAML: {str(exc).splitlines()[0]}") from exc
    if not isinstance(data, dict):
        raise SpecError("The file does not contain an OpenAPI object")
    _count_nodes(data)
    if "swagger" in data:
        raise SpecError(
            f"Swagger {data.get('swagger')} is not supported. Convert it to OpenAPI 3.0 or 3.1 first."  # noqa: E501
        )
    version = str(data.get("openapi", ""))
    if not version.startswith(("3.0", "3.1")):
        raise SpecError(f"Unsupported or missing OpenAPI version: {version or 'none'}")
    if not isinstance(data.get("paths"), dict):
        raise SpecError("The spec has no paths")
    return data


class _Resolver:
    def __init__(self, spec: dict[str, Any], warnings: list[str]) -> None:
        self.spec = spec
        self.warnings = warnings

    def deref(self, node: Any, stack: tuple[str, ...] = ()) -> tuple[Any, tuple[str, ...]]:
        """Follow ``$ref`` chains. A cycle or a deep chain stops with the node left as a name."""
        while isinstance(node, dict) and "$ref" in node:
            ref = str(node["$ref"])
            if not ref.startswith("#/"):
                self.warnings.append(f"External reference not followed: {ref}")
                return {"type": ref.rsplit("/", 1)[-1] or "external"}, stack
            if ref in stack or len(stack) >= MAX_REF_DEPTH:
                return {"type": ref.rsplit("/", 1)[-1], "x-recursive": True}, stack
            target: Any = self.spec
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                if not isinstance(target, dict) or part not in target:
                    self.warnings.append(f"Unresolved reference: {ref}")
                    return {"type": ref.rsplit("/", 1)[-1]}, stack
                target = target[part]
            node, stack = target, (*stack, ref)
        return node, stack


def _type_of(schema: dict[str, Any]) -> str:
    kind = schema.get("type")
    if isinstance(kind, list):  # 3.1: ["string", "null"]
        kind = "/".join(str(k) for k in kind)
    fmt = schema.get("format")
    if kind == "array":
        items = schema.get("items") if isinstance(schema.get("items"), dict) else {}
        inner = items.get("type") or ("object" if items.get("properties") else "any")
        return f"array<{inner}>"
    if "enum" in schema and isinstance(schema["enum"], list):
        base = str(kind or "string")
        return f"{base} enum({', '.join(str(e) for e in schema['enum'][:8])})"
    if not kind:
        for key in ("oneOf", "anyOf"):
            if key in schema:
                return key
        return "object" if "properties" in schema or "allOf" in schema else "any"
    return f"{kind} ({fmt})" if fmt else str(kind)


def flatten(
    resolver: _Resolver,
    schema: Any,
    *,
    parent: str = "",
    level: int = 1,
    stack: tuple[str, ...] = (),
    out: list[Parameter] | None = None,
) -> list[Parameter]:
    out = [] if out is None else out
    if len(out) >= MAX_PARAMS_PER_SCHEMA:
        return out
    schema, stack = resolver.deref(schema, stack)
    if not isinstance(schema, dict):
        return out
    merged = dict(schema)
    required = set(schema.get("required") or [])
    props = dict(schema.get("properties") or {})
    for part in schema.get("allOf") or []:
        part, part_stack = resolver.deref(part, stack)
        if isinstance(part, dict):
            props.update(part.get("properties") or {})
            required |= set(part.get("required") or [])
            for k in ("type", "description"):
                merged.setdefault(k, part.get(k))
    if schema.get("type") == "array" and isinstance(schema.get("items"), dict) and not props:
        items, stack = resolver.deref(schema["items"], stack)
        if isinstance(items, dict) and items.get("properties"):
            return flatten(resolver, items, parent=parent, level=level, stack=stack, out=out)
    for name in sorted(props):
        child, child_stack = resolver.deref(props[name], stack)
        if not isinstance(child, dict):
            continue
        out.append(
            Parameter(
                name=name,
                param_type=_type_of(child),
                required=name in required,
                description=str(child.get("description") or "").strip(),
                level=level,
                parent_path=parent,
            )
        )
        if len(out) >= MAX_PARAMS_PER_SCHEMA:
            resolver.warnings.append(
                "A schema has more fields than the limit; the rest are not listed"
            )
            break
        if child.get("x-recursive"):
            continue
        has_children = child.get("properties") or child.get("allOf")
        is_array_of_objects = child.get("type") == "array" and isinstance(child.get("items"), dict)
        if has_children or is_array_of_objects:
            path = f"{parent}.{name}" if parent else name
            flatten(resolver, child, parent=path, level=level + 1, stack=child_stack, out=out)
    return out


def _json_schema(resolver: _Resolver, content: Any) -> Any:
    content, _ = resolver.deref(content)
    if not isinstance(content, dict):
        return None
    for media in ("application/json", "application/*+json"):
        if media in content and isinstance(content[media], dict):
            return content[media].get("schema")
    for media, body in content.items():
        if "json" in str(media) and isinstance(body, dict):
            return body.get("schema")
    return None


def _server_urls(
    spec: dict[str, Any], item_servers: Any, op: dict[str, Any], spec_url: str
) -> list[str]:
    """Absolute server URLs: the operation's, else the path's, else the document's."""
    for servers in (op.get("servers"), item_servers, spec.get("servers")):
        if isinstance(servers, list) and servers:
            urls = [
                urljoin(spec_url, str(s["url"]).strip()).rstrip("/")
                for s in servers
                if isinstance(s, dict) and s.get("url")
            ]
            return [u for u in urls if u.startswith(("http://", "https://"))]
    return []


def _request_example(resolver: _Resolver, content: dict[str, Any]) -> str:
    """The first JSON request example as text, or an empty string."""
    for media in sorted(content, key=lambda m: ("json" not in str(m), str(m))):
        body, _ = resolver.deref(content[media])
        if not isinstance(body, dict):
            continue
        example: Any = body.get("example")
        if example is None and isinstance(body.get("examples"), dict) and body["examples"]:
            first, _ = resolver.deref(next(iter(body["examples"].values())))
            example = first.get("value") if isinstance(first, dict) else None
        if example is None:
            continue
        if isinstance(example, str):
            return example
        try:
            return json.dumps(example, indent=2, sort_keys=True)
        except (TypeError, ValueError):
            return ""
    return ""


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "api"


def _sorted(params: list[Parameter]) -> list[Parameter]:
    return sorted(params, key=lambda p: (p.path, p.param_type))


def _scopes(spec: dict[str, Any], op: dict[str, Any]) -> tuple[list[str], list[str]]:
    security = op.get("security", spec.get("security")) or []
    schemes: set[str] = set()
    scopes: set[str] = set()
    for requirement in security if isinstance(security, list) else []:
        if isinstance(requirement, dict):
            for scheme, values in requirement.items():
                schemes.add(str(scheme))
                scopes.update(str(v) for v in (values or []))
    return sorted(schemes), sorted(scopes)


def _operation_document(
    resolver: _Resolver,
    spec: dict[str, Any],
    *,
    source_id: str,
    spec_url: str,
    path: str,
    method: str,
    op: dict[str, Any],
    path_params: list[Any],
    item_servers: Any = None,
) -> PageDocument:
    method_up = method.upper()
    headers: list[Parameter] = []
    uri: list[Parameter] = []
    declared: dict[tuple[str, str], Any] = {}
    for raw in [*path_params, *(op.get("parameters") or [])]:
        param, _ = resolver.deref(raw)
        if isinstance(param, dict) and param.get("name"):
            declared[(str(param.get("in")), str(param["name"]))] = param  # operation overrides path
    for (where, name), param in declared.items():
        schema, _ = resolver.deref(param.get("schema") or {})
        item = Parameter(
            name=name,
            param_type=_type_of(schema if isinstance(schema, dict) else {}),
            required=bool(param.get("required")) or where == "path",
            description=(
                (f"({where}) " if where != "header" else "")
                + str(param.get("description") or "").strip()
            ).strip(),
            location=where if where in ("path", "query", "header", "cookie") else "",
        )
        (headers if where in ("header", "cookie") else uri).append(item)

    body_params: list[Parameter] = []
    req, _ = resolver.deref(op.get("requestBody") or {})
    content_types: list[str] = []
    request_example = ""
    if isinstance(req, dict):
        request_example = _request_example(resolver, req.get("content") or {})
        content_types = sorted((req.get("content") or {}).keys())
        schema = _json_schema(resolver, req.get("content") or {})
        if schema is not None:
            body_params = flatten(resolver, schema)
            if req.get("required"):
                body_params.insert(
                    0, Parameter(name="(body)", param_type="object", required=True, level=1)
                )

    responses: list[ResponseBody] = []
    statuses: list[StatusCode] = []
    for code, raw in sorted((op.get("responses") or {}).items(), key=lambda kv: str(kv[0])):
        resp, _ = resolver.deref(raw)
        if not isinstance(resp, dict):
            continue
        statuses.append(
            StatusCode(code=str(code), description=str(resp.get("description") or "").strip())
        )
        schema = _json_schema(resolver, resp.get("content") or {})
        if schema is not None:
            responses.append(
                ResponseBody(status_code=str(code), parameters=_sorted(flatten(resolver, schema)))
            )

    schemes, scopes = _scopes(spec, op)
    summary = str(op.get("summary") or op.get("operationId") or "").strip()
    description = str(op.get("description") or "").strip()
    tags = op.get("tags") or ["default"]
    tag = str(tags[0])
    info = spec.get("info") or {}
    title = str(info.get("title") or "API")
    display = f"{method_up} {path}"
    pointer = "/paths/" + path.replace("~", "~0").replace("/", "~1") + "/" + method
    prose = description
    if op.get("deprecated"):
        prose = ("**Deprecated.** " + prose).strip()

    endpoint = HttpEndpoint(
        method=method_up,
        title=summary or display,
        description=description,
        resource_url=path,
        auth_context=", ".join(schemes),
        data_format=", ".join(content_types),
        scopes=scopes,
        headers=_sorted(headers),
        uri_parameters=_sorted(uri),
        body_parameters=_sorted(body_params),
        response_bodies=responses,
        status_codes=sorted(statuses, key=lambda s: s.code),
        server_urls=_server_urls(spec, item_servers, op, spec_url),
        request_example=request_example,
    )
    doc = PageDocument(
        source_id=source_id,
        api_name=_slug(title),
        api_title=title,
        doc_version=str(info.get("version") or ""),
        display_name=display,
        url_path=f"{method} {path}",
        cdn_source=f"{spec_url}#{display}",
        portal_url=f"{spec_url}#{pointer}",
        breadcrumb=[tag, display],
        kind=PageKind.HTTP_REFERENCE,
        endpoint=endpoint,
        prose_markdown=prose,
    )
    doc.content_hash = (
        "sha256:"
        + hashlib.sha256(
            json.dumps(
                strip_enrichment(
                    doc.model_dump(mode="json", exclude={"page_id", "content_hash", "prose_html"})
                ),
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
    )
    return doc


def parse_spec(body: bytes, *, source_id: str, spec_url: str) -> ParsedSpec:
    spec = load_spec(body)
    warnings: list[str] = []
    resolver = _Resolver(spec, warnings)
    info = spec.get("info") or {}
    parsed = ParsedSpec(
        title=str(info.get("title") or "API"),
        version=str(info.get("version") or ""),
        warnings=warnings,
    )
    for path in sorted(spec["paths"]):
        item, _ = resolver.deref(spec["paths"][path])
        if not isinstance(item, dict):
            continue
        shared = list(item.get("parameters") or [])
        for method in METHODS:
            op = item.get(method)
            if isinstance(op, dict):
                parsed.documents.append(
                    _operation_document(
                        resolver,
                        spec,
                        source_id=source_id,
                        spec_url=spec_url,
                        path=str(path),
                        method=method,
                        op=op,
                        path_params=shared,
                        item_servers=item.get("servers"),
                    )
                )
    parsed.warnings = sorted(set(warnings))
    return parsed
