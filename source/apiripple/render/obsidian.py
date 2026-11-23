from __future__ import annotations

import html
import re
from urllib.parse import urljoin

from apiripple.parse.models import PageDocument

_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)]+)\)")
_ROOT_DOC_RE = re.compile(r"^/en/docs/")
_RELATIVE_PATH_RE = re.compile(r"^(?!https?://|mailto:|#)([^)]+)$")


def sanitize_tag_component(value: str) -> str:
    """Obsidian-safe tag segment: lowercase, dots → hyphens, allowed charset."""
    text = html.unescape(value or "").strip().lower()
    text = text.replace(".", "-")
    text = re.sub(r"[^a-z0-9/_-]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    return text or "unknown"


def rewrite_obsidian_prose(
    prose_md: str,
    *,
    portal_base_url: str,
    page_base_url: str,
    portal_url: str,
) -> str:
    """Rewrite APS portal paths and relative assets for Obsidian (PIPE-6)."""
    if not prose_md:
        return prose_md

    portal_root = portal_base_url.rstrip("/")
    page_root = page_base_url.rstrip("/")

    def portal_href(href: str) -> str:
        if _ROOT_DOC_RE.match(href):
            root = portal_root.rstrip("/")
            if root.endswith("/en/docs") and href.startswith("/en/docs"):
                return root + href[len("/en/docs") :]
            return f"{root}{href}"
        if href.startswith("/"):
            return urljoin(portal_root + "/", href.lstrip("/"))
        return href

    def abs_asset(path: str) -> str:
        if path.startswith(("http://", "https://", "data:")):
            return path
        if path.startswith("//"):
            return "https:" + path
        if path.startswith("/"):
            return urljoin(page_root + "/", path.lstrip("/"))
        base = portal_url.rstrip("/")
        if base:
            return urljoin(base + "/", path)
        return urljoin(page_root + "/", path)

    def rewrite_link(match: re.Match[str]) -> str:
        label, href = match.group(1), match.group(2).strip()
        if href.startswith("#") or href.startswith("mailto:"):
            return match.group(0)
        if _ROOT_DOC_RE.match(href) or (href.startswith("/") and not href.startswith("//")):
            return f"[{label}]({portal_href(href)})"
        if _RELATIVE_PATH_RE.match(href) and not href.startswith("#"):
            return f"[{label}]({abs_asset(href)})"
        return match.group(0)

    def rewrite_image(match: re.Match[str]) -> str:
        alt, src = match.group(1), match.group(2).strip()
        if src.startswith(("http://", "https://", "data:")):
            return match.group(0)
        return f"![{alt}]({abs_asset(src)})"

    out = _LINK_RE.sub(rewrite_link, prose_md)
    out = _IMG_RE.sub(rewrite_image, out)
    return out


def prepare_doc_for_obsidian(
    doc: PageDocument,
    *,
    portal_base_url: str,
    page_base_url: str,
) -> PageDocument:
    display = html.unescape(doc.display_name or "")
    prose = rewrite_obsidian_prose(
        doc.prose_markdown,
        portal_base_url=portal_base_url,
        page_base_url=page_base_url,
        portal_url=doc.portal_url,
    )
    if display == doc.display_name and prose == doc.prose_markdown:
        return doc
    return doc.model_copy(update={"display_name": display, "prose_markdown": prose})
