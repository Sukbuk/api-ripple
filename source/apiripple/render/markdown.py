from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from apiripple.diff.engine import PageChangeSet
from apiripple.parse.models import PageDocument, PageKind
from apiripple.render.escape import escape_md_cell
from apiripple.render.obsidian import sanitize_tag_component


def _template_env() -> Environment:
    tpl_dir = Path(__file__).resolve().parent / "templates"
    env = Environment(
        loader=FileSystemLoader(str(tpl_dir)),
        autoescape=select_autoescape(enabled_extensions=()),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["esc"] = escape_md_cell
    return env


def _tags(doc: PageDocument) -> list[str]:
    tags = [
        f"aps/{sanitize_tag_component(doc.api_name)}",
        f"aps/{sanitize_tag_component(doc.source_id)}",
    ]
    if doc.kind == PageKind.HTTP_REFERENCE:
        tags.append("aps/reference/http")
        if doc.endpoint and doc.endpoint.method:
            tags.append(f"http/{doc.endpoint.method.lower()}")
    elif doc.kind == PageKind.CHANGELOG:
        tags.append("aps/change-history")
    elif doc.kind in (PageKind.SDK_CLASS, PageKind.SDK_ENUM, PageKind.SDK_NAMESPACE):
        tags.append("aps/reference/sdk")
    elif doc.kind == PageKind.GRAPHQL_TYPE:
        tags.append("aps/reference/graphql")
    else:
        tags.append("aps/guide")
    return tags


def render_page_markdown(
    doc: PageDocument,
    *,
    first_seen: str | None = None,
    last_changed: str | None = None,
) -> str:
    env = _template_env()
    template = env.get_template("page.md.j2")
    return template.render(
        doc=doc,
        tags=_tags(doc),
        first_seen=first_seen,
        last_changed=last_changed,
    )


def render_moc_markdown(api_title: str, api_slug: str, child_links: list[str]) -> str:
    env = _template_env()
    template = env.get_template("moc.md.j2")
    return template.render(
        api_title=api_title, api_slug=api_slug, child_links=sorted(set(child_links))
    )


def render_digest_markdown(
    run_date: date,
    run_id: int,
    page_changes: list[PageChangeSet],
    sdk_summary: dict[str, Any],
) -> str:
    env = _template_env()
    template = env.get_template("digest.md.j2")
    return template.render(
        run_date=run_date,
        run_id=run_id,
        page_changes=page_changes,
        sdk_summary=sdk_summary,
    )


def write_digest_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
