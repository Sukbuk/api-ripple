"""One ``PageDocument`` becomes one Postman item: URL, parameters, headers, body, examples."""

from __future__ import annotations

import json
import re
import shlex
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from apiripple.parse.models import HttpEndpoint, PageDocument, Parameter
from apiripple.postman import auth as auth_mod
from apiripple.postman.ids import FAMILY, WITHOUT, concept
from apiripple.postman.variables import Context

DEFAULT_ORIGIN = "https://developer.api.autodesk.com"
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
_TEMPLATE_RE = re.compile(r"\{([^{}/]+)\}")
_LOCATION_PREFIX = re.compile(r"^\((?:path|query|header|cookie)\)\s*")
_DATA_FLAGS = ("-d", "--data", "--data-raw", "--data-binary", "--data-ascii", "--data-urlencode")


def origin_of(doc: PageDocument) -> str | None:
    """Scheme and host the endpoint says it lives on, or None when it does not say."""
    ep = doc.endpoint
    if ep is None:
        return None
    for candidate in (ep.resource_url, *ep.server_urls):
        parts = urlsplit(candidate or "")
        if parts.scheme in ("http", "https") and parts.netloc:
            return f"{parts.scheme}://{parts.netloc}"
    return None


def _origin_variable(origin: str | None, primary: str, ctx: Context) -> str:
    """Name of the variable that holds ``origin``; the primary origin is ``base_url``."""
    if origin is None or origin == primary:
        return "base_url"
    host = re.sub(r"[^a-z0-9]+", "_", urlsplit(origin).netloc.lower()).strip("_")
    name = f"base_url_{host}"
    ctx.define(name, value=origin, description=f"Base URL {origin}")
    return name


def _split_path(doc: PageDocument) -> tuple[str, list[str]]:
    """(origin or "", path segments) from the resource URL and, for a bare path, the server."""
    ep = doc.endpoint
    assert ep is not None
    parts = urlsplit(ep.resource_url.strip())
    prefix: list[str] = []
    if parts.scheme in ("http", "https") and parts.netloc:
        path = parts.path
    else:
        path = ep.resource_url.split("?", 1)[0]
        if ep.server_urls:
            prefix = [s for s in urlsplit(ep.server_urls[0]).path.split("/") if s]
    segments = prefix + [s for s in path.split("/") if s]
    return (origin_of(doc) or ""), segments


def _clean(description: str) -> str:
    return _LOCATION_PREFIX.sub("", description or "").strip()


def _location(param: Parameter, template_names: set[str]) -> str:
    if param.location in ("path", "query"):
        return param.location
    return "path" if param.name in template_names else "query"


def _url(doc: PageDocument, ctx: Context, primary: str) -> tuple[dict[str, Any], int]:
    ep = doc.endpoint
    assert ep is not None
    origin, segments = _split_path(doc)
    if not origin:
        ctx.warn(
            "Some endpoints do not say which server they use; they use {{base_url}} "
            f"({primary})"
        )
    host_var = _origin_variable(origin or None, primary, ctx)
    ctx.use(host_var)
    template_names = {m for seg in segments for m in _TEMPLATE_RE.findall(seg)}
    documented = {p.name: p for p in ep.uri_parameters if _location(p, template_names) == "path"}

    path: list[str] = []
    variables: list[dict[str, str]] = []
    for seg in segments:
        whole = re.fullmatch(r"\{([^{}/]+)\}", seg)
        if whole:
            raw = whole.group(1)
            described = _clean(documented.get(raw, Parameter(name="")).description)
            if concept(raw) in FAMILY:
                name = ctx.id_variable(raw, described)
            else:
                name = ctx.path_variable(raw, described)
            ctx.use(name)
            path.append(f":{whole.group(1)}")
            if not any(v["key"] == whole.group(1) for v in variables):
                desc = _clean(documented.get(whole.group(1), Parameter(name="")).description)
                variables.append(
                    {"key": whole.group(1), "value": ctx.ref(name), "description": desc}
                )
        elif _TEMPLATE_RE.search(seg):  # part of a segment, such as b.{account_id}

            def inline(m: re.Match[str], seg: str = seg) -> str:
                raw = m.group(1)
                if concept(raw) in FAMILY:
                    # The segment already spells the prefix ("b.{account_id}"): use the bare ID.
                    after_prefix = seg[: m.start()].endswith("b.")
                    name = ctx.id_variable(raw, form=WITHOUT if after_prefix else None)
                else:
                    name = ctx.path_variable(raw)
                ctx.use(name)
                return ctx.ref(name)

            path.append(_TEMPLATE_RE.sub(inline, seg))
        else:
            path.append(seg)

    query: list[dict[str, Any]] = []
    for p in ep.uri_parameters:
        if _location(p, template_names) != "query":
            continue
        entry: dict[str, Any] = {"key": p.name, "value": ""}
        if _clean(p.description):
            entry["description"] = _clean(p.description)
        if not p.required:
            entry["disabled"] = True
        query.append(entry)

    host = "{{" + ctx.n(host_var) + "}}"
    raw = host + ("/" + "/".join(path) if path else "")
    enabled = "&".join(q["key"] + "=" for q in query if not q.get("disabled"))
    if enabled:
        raw += "?" + enabled
    url: dict[str, Any] = {"raw": raw, "host": [host], "path": path}
    if query:
        url["query"] = query
    if variables:
        url["variable"] = variables
    return url, len(path)


# -- body ------------------------------------------------------------------------------------


def _curl_payload(ep: HttpEndpoint) -> str | None:
    """The data argument of the first curl sample; headers, and so any token, are never read."""
    for sample in ep.code_samples:
        text = sample.content.strip()
        if not text.startswith("curl"):
            continue
        try:
            words = shlex.split(text.replace("\\\r\n", " ").replace("\\\n", " "), posix=True)
        except ValueError:
            continue
        for i, word in enumerate(words[:-1]):
            if word in _DATA_FLAGS and not words[i + 1].startswith("@"):
                return words[i + 1]
            for flag in ("--data=", "--data-raw="):
                if word.startswith(flag):
                    return word[len(flag) :]
    return None


def _placeholder(param_type: str) -> Any:
    t = param_type.lower()
    if t.startswith("array"):
        return []
    if t.startswith(("int", "number", "float", "double", "long")):
        return 0
    if t.startswith("bool"):
        return False
    if t.startswith("object"):
        return {}
    return ""


def skeleton(params: list[Parameter]) -> Any:
    """A JSON body shaped like the documented fields, filled with typed placeholders."""
    fields = [p for p in params if p.name and p.name != "(body)"]
    if not fields:
        return None
    parents = {p.parent_path for p in fields if p.parent_path}
    nodes: dict[str, Any] = {}
    for p in fields:
        if p.path in parents:
            nodes[p.path] = [{}] if p.param_type.lower().startswith("array") else {}
        else:
            nodes[p.path] = _placeholder(p.param_type)
    root: dict[str, Any] = {}
    for p in fields:
        container: Any = nodes.get(p.parent_path) if p.parent_path else root
        if isinstance(container, list):
            container = container[0]
        if not isinstance(container, dict):
            container = root
        container[p.name] = nodes[p.path]
    return root


def _is_form(ep: HttpEndpoint) -> bool:
    fmt = ep.data_format.lower()
    return "urlencoded" in fmt or ("form" in fmt and "multipart" not in fmt)


def _content_type(ep: HttpEndpoint) -> str:
    fmt = ep.data_format.lower()
    if "octet-stream" in fmt:
        return "application/octet-stream"
    if "multipart" in fmt:
        return "multipart/form-data"
    if _is_form(ep):
        return "application/x-www-form-urlencoded"
    first = next((t.strip() for t in fmt.split(",") if "/" in t), "")
    return first or "application/json"


def _body(ep: HttpEndpoint, ctx: Context) -> dict[str, Any] | None:
    """Order: the spec's own example, a curl sample's data, then a skeleton of the fields."""
    fields = [p for p in ep.body_parameters if p.name and p.name != "(body)"]
    ctype = _content_type(ep)
    if ctype == "application/octet-stream":
        return {"mode": "file", "file": {}}
    if ctype == "multipart/form-data":
        top = [p for p in fields if not p.parent_path]
        if not top:
            return None
        return {
            "mode": "formdata",
            "formdata": [
                {
                    "key": p.name,
                    "value": "",
                    "type": "text",
                    **({"disabled": True} if not p.required else {}),
                }
                for p in top
            ],
        }
    payload = ep.request_example.strip() or None
    if payload is None:
        data = _curl_payload(ep)
        if data is not None:
            data = data.strip()
            try:
                json.loads(data)
                payload = data
            except ValueError:
                if _is_form(ep) and "=" in data:
                    pairs = parse_qsl(data, keep_blank_values=True)
                    return {
                        "mode": "urlencoded",
                        "urlencoded": [{"key": k, "value": v} for k, v in pairs],
                    }
                if not fields:  # not JSON, and nothing else to build from: keep the sample text
                    ctx.warn("A curl sample's body is not valid JSON and was kept as text")
                    return {"mode": "raw", "raw": data}
    if _is_form(ep):
        top = [p for p in fields if not p.parent_path]
        if top:
            return {
                "mode": "urlencoded",
                "urlencoded": [
                    {"key": p.name, "value": "", **({"disabled": True} if not p.required else {})}
                    for p in top
                ],
            }
        return None
    if payload is not None:
        try:
            payload = json.dumps(json.loads(payload), indent=2, ensure_ascii=False)
        except ValueError:
            pass
    else:
        shaped = skeleton(fields)
        if shaped is None:
            if ep.body_parameters:  # only a "(body)" marker: the body exists but has no fields
                payload = "{}"
            else:
                return None
        else:
            payload = json.dumps(shaped, indent=2, ensure_ascii=False)
    return {"mode": "raw", "raw": payload, "options": {"raw": {"language": "json"}}}


# -- headers, description, examples -----------------------------------------------------------


def _headers(ep: HttpEndpoint, body: dict[str, Any] | None, ctx: Context) -> list[dict[str, Any]]:
    headers: list[dict[str, Any]] = []
    documented_ct = False
    for h in ep.headers:
        name = h.name.strip()
        low = name.lower()
        if not name or low == "authorization":
            continue
        if low == "content-type":
            documented_ct = True
            continue
        entry: dict[str, Any] = {"key": name, "value": "", "type": "text"}
        if low == "x-ads-region":
            entry["value"] = ctx.use("region", value="US", description="APS region: US or EMEA")
        if _clean(h.description):
            entry["description"] = _clean(h.description)
        if low == "x-user-id" or not h.required:
            entry["disabled"] = True
        headers.append(entry)
    if body is not None and body["mode"] in ("raw", "urlencoded"):
        headers.insert(0, {"key": "Content-Type", "value": _content_type(ep), "type": "text"})
    elif documented_ct and body is not None:
        headers.insert(0, {"key": "Content-Type", "value": _content_type(ep), "type": "text"})
    return headers


def _description(doc: PageDocument) -> str:
    ep = doc.endpoint
    assert ep is not None
    parts = [ep.description.strip() or doc.display_name]
    facts = []
    if ep.auth_context:
        facts.append(f"**Authentication:** {ep.auth_context}")
    if ep.scopes:
        facts.append("**Scopes:** " + ", ".join(f"`{s}`" for s in ep.scopes))
    if facts:
        parts.append("  \n".join(facts))
    if doc.portal_url:
        parts.append(f"[Documentation]({doc.portal_url})")
    return "\n\n".join(parts)


def _example(ep: HttpEndpoint, request: dict[str, Any]) -> list[dict[str, Any]]:
    """One saved response, from the first JSON sample that is not a curl command."""
    for sample in ep.code_samples:
        text = sample.content.strip()
        if not text or text.startswith("curl"):
            continue
        try:
            parsed = json.loads(text)
        except ValueError:
            continue
        status = next((s for s in ep.status_codes if s.code.startswith("2")), None)
        code = int(status.code) if status and status.code.isdigit() else 200
        return [
            {
                "name": f"{code} example",
                "originalRequest": json.loads(json.dumps(request)),
                "status": status.description if status and status.description else "OK",
                "code": code,
                "_postman_previewlanguage": "json",
                "header": [{"key": "Content-Type", "value": "application/json"}],
                "body": json.dumps(parsed, indent=2, ensure_ascii=False),
            }
        ]
    return []


def method_of(doc: PageDocument) -> str:
    ep = doc.endpoint
    method = (ep.method if ep else "").strip().upper()
    if method not in METHODS:
        first = doc.display_name.split(" ", 1)[0].upper()
        method = first if first in METHODS else ""
    return method


def build_item(
    doc: PageDocument, ctx: Context, primary: str, plan: auth_mod.AuthPlan, name: str
) -> dict[str, Any]:
    """The Postman request item for ``doc``. The caller has checked it is an HTTP endpoint."""
    ep = doc.endpoint
    assert ep is not None
    url, _ = _url(doc, ctx, primary)
    body = _body(ep, ctx)
    request: dict[str, Any] = {
        "method": method_of(doc),
        "header": _headers(ep, body, ctx),
        "url": url,
        "description": _description(doc),
    }
    if body is not None:
        request["body"] = body
    context = auth_mod.normalize_context(ep.auth_context)
    if context == auth_mod.NONE:
        request["auth"] = {"type": "noauth"}
    elif plan.mode == "mixed" and context == auth_mod.USER:
        request["auth"] = auth_mod.oauth2_block(ctx.n)
    item: dict[str, Any] = {"name": name, "request": request}
    response = _example(ep, request)
    item["response"] = response
    return item
