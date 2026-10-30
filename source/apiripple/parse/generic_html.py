"""Readable text from an ordinary web page (the ``url_list`` connector).

It keeps the title, headings, paragraphs, lists, tables and code, and drops navigation, scripts
and forms. Boilerplate removal is a visible setting (``ignore_selectors``), not a hidden rule.
A page that yields almost no text is reported as probably built by JavaScript.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from markdownify import markdownify

from apiripple.discovery.toc import DiscoveredPage
from apiripple.parse.models import CrossRef, PageDocument, PageKind

DROP_TAGS = ("script", "style", "noscript", "template", "iframe", "svg", "form", "nav", "footer")
MIN_TEXT_CHARS = 200
_SPA_ROOTS = ("root", "app", "__next", "__nuxt")


@dataclass
class GenericParse:
    document: PageDocument
    notices: list[str] = field(default_factory=list)


def _clean_markdown(text: str) -> str:
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def parse_generic(
    page: DiscoveredPage, body: bytes, *, source_title: str, ignore_selectors: list[str]
) -> GenericParse:
    soup = BeautifulSoup(body.decode("utf-8", errors="replace"), "html.parser")
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    for tag in soup.find_all(DROP_TAGS):
        tag.decompose()
    for selector in ignore_selectors:
        try:
            for node in soup.select(selector):
                node.decompose()
        except Exception:  # noqa: BLE001 - an invalid selector must not stop the run
            continue
    main = soup.find("main") or soup.find("article") or soup.body or soup
    h1 = main.find("h1")
    heading = h1.get_text(" ", strip=True) if h1 else ""
    title = heading or title or urlsplit(page.cdn_source).path.strip("/") or page.cdn_source
    links = [
        CrossRef(href=a["href"], text=a.get_text(" ", strip=True)[:120], context="body")
        for a in main.find_all("a", href=True)
        if str(a["href"]).startswith(("http://", "https://", "/"))
    ][:50]
    markdown = _clean_markdown(markdownify(str(main), heading_style="ATX", strip=["img"]))
    text_chars = len(re.sub(r"\s+", "", markdown))

    notices: list[str] = []
    spa_shell = any(soup.find(id=i) for i in _SPA_ROOTS) and text_chars < 3 * MIN_TEXT_CHARS
    if text_chars < MIN_TEXT_CHARS or spa_shell:
        notices.append(
            f"{page.cdn_source} has very little readable text and may be built by JavaScript; "
            "the page as a browser shows it can differ from what was read."
        )

    doc = PageDocument(
        source_id=page.source_id,
        api_name=page.api_name,
        api_title=source_title,
        display_name=title[:120],
        url_path=page.url_path,
        cdn_source=page.cdn_source,
        portal_url=page.portal_url,
        breadcrumb=[],
        kind=PageKind.GUIDE,
        cross_refs=links,
        prose_markdown=markdown,
    )
    doc.content_hash = "sha256:" + hashlib.sha256(f"{title}\n{markdown}".encode()).hexdigest()
    return GenericParse(doc, notices)
