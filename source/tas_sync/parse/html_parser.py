from __future__ import annotations

import re
from typing import Iterable

from markdownify import markdownify as md
from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from tas_sync.discovery.toc import DiscoveredPage
from tas_sync.parse.models import (
    CodeSample,
    HttpEndpoint,
    PageDocument,
    PageKind,
    Parameter,
    StatusCode,
)
from tas_sync.store.db import content_hash_bytes


def _text(node: Node | None) -> str:
    if node is None:
        return ""
    return re.sub(r"\s+", " ", node.text(strip=True))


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
        description = _text(cells[-1]) if len(cells) > 1 else ""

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
        if not re.match(r"^\d{3}", code_text):
            continue
        codes.append(StatusCode(code=code_text.split()[0], description=_text(cells[1])))
    return codes


def _code_samples(root: HTMLParser) -> list[CodeSample]:
    samples: list[CodeSample] = []
    for pre in root.css("pre"):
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


def _scopes(root: HTMLParser) -> list[str]:
    scopes: list[str] = []
    for row in root.css("tr"):
        name = row.css_first("span.name")
        if name and _text(name).lower() == "scope":
            desc = row.css("td")
            if len(desc) > 1:
                text = _text(desc[-1])
                scopes.extend(re.findall(r"[a-z0-9:_-]+", text))
    return list(dict.fromkeys(scopes))


def _resource_url(root: HTMLParser) -> str:
    for pre in root.css("pre, code"):
        text = pre.text(strip=True)
        if text.startswith("/") or text.startswith("https://"):
            return text.strip()
    return ""


def _method(root: HTMLParser) -> str:
    for badge in root.css("div.method-badge"):
        classes = badge.attributes.get("class", "")
        for part in classes.split():
            if part.startswith("method-badge--"):
                return part.removeprefix("method-badge--").upper()
    return ""


def _is_http_reference(root: HTMLParser) -> bool:
    return root.css_first("div.api-documentation") is not None


def parse_html_page(page: DiscoveredPage, html: bytes) -> PageDocument:
    text = html.decode("utf-8", errors="replace")
    root = HTMLParser(text)
    digest = content_hash_bytes(html)

    kind = PageKind.PROSE
    endpoint: HttpEndpoint | None = None

    if page.is_changelog:
        kind = PageKind.CHANGELOG
    elif _is_http_reference(root):
        kind = PageKind.HTTP_REFERENCE
        endpoint = HttpEndpoint(
            method=_method(root),
            title=_text(root.css_first("h1")),
            resource_url=_resource_url(root),
            scopes=_scopes(root),
            headers=_table_parameters(
                root.css_first("section#headers table")
                or root.css_first("section#headers + div table"),
            ),
            uri_parameters=_table_parameters(root.css_first("section#uri-parameters table")),
            body_parameters=_table_parameters(root.css_first("section#body-structure table")),
            status_codes=_status_codes(root),
            code_samples=_code_samples(root),
        )

    prose_md = md(text, heading_style="ATX", strip=["script", "style"])
    return PageDocument(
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
        prose_html=text,
        prose_markdown=prose_md,
        content_hash=digest,
    )
