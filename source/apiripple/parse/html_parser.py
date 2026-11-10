from __future__ import annotations

import re

from markdownify import markdownify as md
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from apiripple.discovery.toc import DiscoveredPage
from apiripple.identity.page_id import compute_page_id
from apiripple.parse.models import (
    CodeSample,
    CrossRef,
    HttpEndpoint,
    PageDocument,
    PageKind,
    Parameter,
    ResponseBody,
    SdkMember,
    StatusCode,
)
from apiripple.store.db import content_hash_bytes

_SDK_SECTION_IDS = frozenset(
    {
        "methods",
        "constructors",
        "properties",
        "fields",
        "inheritance",
        "enums",
        "classes",
    }
)
_GRAPHQL_SECTION_IDS = frozenset({"queries", "mutations", "scalars"})


def _text(node: Node | None) -> str:
    if node is None:
        return ""
    try:
        raw = node.text(separator=" ")
    except TypeError:
        raw = node.text(strip=True)
    text = re.sub(r"\s+", " ", (raw or "")).strip()
    # Keep words and inline code from merging (v6 P0.5, E7).
    text = re.sub(r"(\w)(`[^`]+`)", r"\1 \2", text)
    text = re.sub(r"(`[^`]+`)(\w)", r"\1 \2", text)
    return text


def _section_ids(root: HTMLParser) -> set[str]:
    ids: set[str] = set()
    for sec in root.css("section"):
        sid = sec.attributes.get("id", "")
        if sid:
            ids.add(sid)
    return ids


def _content_root(root: HTMLParser) -> Node | None:
    wrap = root.css_first("div.api-documentation")
    if wrap is None:
        return None
    for sec in wrap.css("section"):
        if sec.css_first("h1"):
            return sec
    return wrap


def _method_from_badge(badge: Node) -> str:
    classes = badge.attributes.get("class", "")
    for part in classes.split():
        if part.startswith("method-badge--"):
            return part.removeprefix("method-badge--").upper()
    return _text(badge).upper()


def _parse_resource_information(root: HTMLParser) -> dict[str, object]:
    result: dict[str, object] = {
        "method": "",
        "resource_url": "",
        "auth_context": "",
        "data_format": "",
        "scopes": [],
    }
    section = root.css_first("section#resource-information")
    if section is None:
        return result
    table = section.css_first("table")
    if table is None:
        return result
    scopes: list[str] = []
    for row in table.css("tr"):
        name_node = row.css_first("span.name")
        if name_node is None:
            continue
        label = _text(name_node).lower()
        cells = row.css("td")
        if len(cells) < 2:
            continue
        value_cell = cells[-1]
        if "method and uri" in label:
            badge = value_cell.css_first("div.method-badge")
            if badge is not None:
                result["method"] = _method_from_badge(badge)
            for cell in value_cell.css("span.display--table-cell"):
                txt = cell.text(strip=True)
                if txt.startswith("https://") or txt.startswith("http://"):
                    result["resource_url"] = txt
                elif txt.startswith("/") and not txt.startswith("//"):
                    result["resource_url"] = txt
        elif "authentication" in label:
            result["auth_context"] = _text(value_cell)
        elif "oauth scope" in label or "required oauth" in label:
            for code in value_cell.css("code"):
                for pre in code.css("span.pre"):
                    scope = pre.text(strip=True)
                    if scope and re.fullmatch(r"[a-z0-9:_-]+", scope, re.I):
                        scopes.append(scope)
        elif "data format" in label:
            result["data_format"] = _text(value_cell)
    result["scopes"] = list(dict.fromkeys(scopes))
    return result


def _table_parameters(table: Node | None) -> list[Parameter]:
    if table is None:
        return []
    params: list[Parameter] = []
    stack: list[tuple[int, str]] = []
    for row in table.css("tr"):
        classes = row.attributes.get("class", "")
        level_match = re.search(r"level--(\d+)", classes)
        level = int(level_match.group(1)) if level_match else 1
        name_node = row.css_first("span.name")
        if not name_node:
            continue
        name = _text(name_node)
        required = row.css_first("span.required") is not None
        type_node = row.css_first("div.type")
        param_type = _text(type_node)
        cells = row.css("td")
        from apiripple.render.escape import escape_md_cell

        description = escape_md_cell(_text(cells[-1]) if len(cells) > 1 else "")

        while stack and stack[-1][0] >= level:
            stack.pop()
        parent_path = stack[-1][1] if stack else ""
        param = Parameter(
            name=name,
            param_type=param_type,
            required=required,
            description=description,
            level=level,
            parent_path=parent_path,
        )
        params.append(param)
        stack.append((level, param.path))
    return params


def _body_structure_sections(root: HTMLParser) -> list[ResponseBody]:
    bodies: list[ResponseBody] = []
    for sec in root.css("section"):
        sid = sec.attributes.get("id", "")
        if sid != "body-structure" and not sid.startswith("body-structure-"):
            continue
        status = ""
        if sid.startswith("body-structure-") and sid != "body-structure":
            status = sid.removeprefix("body-structure-")
        bodies.append(
            ResponseBody(
                status_code=status,
                parameters=_table_parameters(sec.css_first("table")),
            )
        )
    return bodies


def _status_codes(root: HTMLParser) -> list[StatusCode]:
    section = root.css_first("section#http-status-code-summary")
    if section is None:
        section = root.css_first("section#response")
    if section is None:
        return []
    table = section.css_first("table")
    if table is None:
        return []
    codes: list[StatusCode] = []
    for row in table.css("tr"):
        cells = row.css("td")
        if len(cells) < 2:
            continue
        code_text = _text(cells[0])
        match = re.match(r"^(\d{3})\s*(.*)$", code_text)
        if not match:
            continue
        desc = (match.group(2) or _text(cells[1])).strip()
        codes.append(StatusCode(code=match.group(1), description=desc))
    return codes


def _code_samples(root: HTMLParser, scope: Node | None = None) -> list[CodeSample]:
    samples: list[CodeSample] = []
    container = scope if scope is not None else root.root
    if container is None:
        return samples
    for pre in container.css("pre"):
        content = pre.text()
        if not content.strip():
            continue
        lang = ""
        code = pre.css_first("code")
        if code:
            classes = code.attributes.get("class", "")
            for part in classes.split():
                if part.startswith("language-"):
                    lang = part.removeprefix("language-")
        samples.append(CodeSample(language=lang, content=content.strip()))
    return samples


def _is_http_endpoint(root: HTMLParser) -> bool:
    section = root.css_first("section#resource-information")
    return section is not None and section.css_first("div.method-badge") is not None


def _is_sdk_path(cdn_source: str) -> bool:
    lower = cdn_source.lower()
    return "sdk_reference" in lower or "/sdk-reference/" in lower


def _classify_kind(page: DiscoveredPage, root: HTMLParser) -> PageKind:
    if page.is_changelog:
        return PageKind.CHANGELOG

    if _is_http_endpoint(root):
        return PageKind.HTTP_REFERENCE

    ids = _section_ids(root)
    h1 = _text(root.css_first("h1")).lower()

    if _is_sdk_path(page.cdn_source) or ids & _SDK_SECTION_IDS:
        if "enumeration" in h1 or "/enumerations/" in page.cdn_source.lower():
            return PageKind.SDK_ENUM
        if ids & {"classes", "enums"} and "namespace" in h1:
            return PageKind.SDK_NAMESPACE
        if ids & {"methods", "constructors", "properties", "fields", "inheritance"}:
            return PageKind.SDK_CLASS
        if "namespace" in h1:
            return PageKind.SDK_NAMESPACE
        return PageKind.SDK_CLASS

    if page.source_id in ("mfgdataapi_v3", "fdxgraph_v1") and ids & _GRAPHQL_SECTION_IDS:
        return PageKind.GRAPHQL_TYPE
    if ids & _GRAPHQL_SECTION_IDS:
        return PageKind.GRAPHQL_TYPE

    return PageKind.GUIDE


def _ancestor_section_id(node: Node) -> str:
    current: Node | None = node
    while current is not None:
        if current.tag == "section":
            sid = current.attributes.get("id", "")
            if sid:
                return sid
        current = current.parent
    return ""


def _link_context(section_id: str) -> str:
    if section_id == "see-also":
        return "see_also"
    if section_id == "where-used":
        return "where_used"
    return "body"


def _extract_cross_refs(root: HTMLParser, content: Node | None) -> list[CrossRef]:
    refs: list[CrossRef] = []
    seen: set[tuple[str, str, str]] = set()
    search_root = content if content is not None else root.root
    if search_root is None:
        return refs
    for anchor in search_root.css("a"):
        href = anchor.attributes.get("href", "")
        if not href or href.startswith("#") or href.startswith("mailto:"):
            continue
        text = _text(anchor)
        sec_id = _ancestor_section_id(anchor)
        if href.startswith("/en/docs/"):
            ctx = _link_context(sec_id)
        elif href.startswith("http://") or href.startswith("https://"):
            ctx = "external"
        else:
            ctx = "relative"
        key = (href, text, ctx)
        if key in seen:
            continue
        seen.add(key)
        refs.append(CrossRef(href=href, text=text, context=ctx))
    return refs


def _extract_sdk_members(root: HTMLParser, kind: PageKind) -> list[SdkMember]:
    members: list[SdkMember] = []
    section_map = {
        "methods": "method",
        "constructors": "constructor",
        "properties": "property",
        "fields": "field",
    }
    for sec_id, member_type in section_map.items():
        section = root.css_first(f"section#{sec_id}")
        if section is None:
            continue
        for row in section.css("tr"):
            name_node = row.css_first("span.name") or row.css_first("dt")
            if name_node is None:
                continue
            name = _text(name_node)
            if not name:
                continue
            cells = row.css("td")
            desc = _text(cells[-1]) if cells else ""
            members.append(
                SdkMember(name=name, member_type=member_type, signature="", description=desc)
            )
    if kind == PageKind.SDK_ENUM:
        for row in root.css("tr"):
            name_node = row.css_first("span.name")
            if name_node is None:
                continue
            name = _text(name_node)
            if name and name not in {m.name for m in members}:
                members.append(SdkMember(name=name, member_type="enum_value"))
    return members


def _extract_sdk_namespace(root: HTMLParser) -> str:
    h1 = _text(root.css_first("h1"))
    if "namespace" in h1.lower():
        return h1.replace("Namespace:", "").replace("namespace", "").strip()
    return ""


def _endpoint_description(root: HTMLParser, content: Node | None) -> str:
    sec = root.css_first("section#resource-description")
    if sec is not None:
        return _text(sec.css_first("p"))
    if content is not None:
        for para in content.css("p"):
            text = _text(para)
            if text:
                return text
    return ""


def _normalize_prose_markdown(prose_md: str, title: str) -> str:
    prose_md = re.sub(r"\[+(#{1,6}\s+[^\]]+)\]\([^)]+\)", r"\1", prose_md)
    lines = prose_md.strip().splitlines()
    if lines and title:
        first = lines[0].lstrip("#").strip()
        if first.lower() == title.strip().lower():
            lines = lines[1:]
    return "\n".join(lines).strip()


def _build_http_endpoint(root: HTMLParser) -> HttpEndpoint:
    info = _parse_resource_information(root)
    bodies = _body_structure_sections(root)
    request_body: list[Parameter] = []
    response_bodies: list[ResponseBody] = []
    for body in bodies:
        if body.status_code in ("", "request") or body.status_code == "body-structure":
            request_body = body.parameters
        elif not body.status_code:
            request_body = body.parameters
        else:
            response_bodies.append(body)
    if not request_body:
        for body in bodies:
            if not body.status_code:
                request_body = body.parameters
                break

    content = _content_root(root)
    return HttpEndpoint(
        method=str(info.get("method") or ""),
        title=_text(root.css_first("h1")),
        description=_endpoint_description(root, content),
        resource_url=str(info.get("resource_url") or ""),
        auth_context=str(info.get("auth_context") or ""),
        data_format=str(info.get("data_format") or ""),
        scopes=list(info.get("scopes") or []),
        headers=_table_parameters(
            root.css_first("section#headers table")
            or root.css_first("section#headers + div table"),
        ),
        uri_parameters=_table_parameters(root.css_first("section#uri-parameters table")),
        body_parameters=request_body,
        response_bodies=response_bodies,
        status_codes=_status_codes(root),
        code_samples=_code_samples(root, content),
    )


def parse_html_page(page: DiscoveredPage, html: bytes) -> PageDocument:
    text = html.decode("utf-8", errors="replace")
    root = HTMLParser(text)
    digest = content_hash_bytes(html)
    content = _content_root(root)

    kind = _classify_kind(page, root)
    endpoint: HttpEndpoint | None = None
    sdk_members: list[SdkMember] = []
    sdk_namespace = ""

    if kind == PageKind.HTTP_REFERENCE:
        endpoint = _build_http_endpoint(root)
    elif kind in (PageKind.SDK_CLASS, PageKind.SDK_ENUM, PageKind.SDK_NAMESPACE):
        sdk_members = _extract_sdk_members(root, kind)
        sdk_namespace = _extract_sdk_namespace(root)

    prose_html = content.html if content is not None else text
    prose_md = md(prose_html, heading_style="ATX", strip=["script", "style"])
    prose_md = _normalize_prose_markdown(prose_md, page.display_name)
    cross_refs = _extract_cross_refs(root, content)

    return PageDocument(
        page_id=compute_page_id(page),
        source_id=page.source_id,
        api_name=page.api_name,
        api_title=page.api_title,
        doc_version=page.doc_version,
        display_name=page.display_name,
        url_path=page.url_path,
        cdn_source=page.cdn_source,
        portal_url=page.portal_url,
        breadcrumb=page.breadcrumb,
        kind=kind,
        endpoint=endpoint,
        sdk_members=sdk_members,
        sdk_namespace=sdk_namespace,
        cross_refs=cross_refs,
        prose_html=prose_html,
        prose_markdown=prose_md,
        content_hash=digest,
    )
