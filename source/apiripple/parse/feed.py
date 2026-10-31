"""RSS 2.0, Atom and GitHub release feeds to one changelog document per entry (``feed`` connector).

XML with a DOCTYPE or entity declaration is refused: that is how entity-expansion attacks are
written, and no real feed needs either.
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup
from markdownify import markdownify

from apiripple.discovery.toc import DiscoveredPage
from apiripple.parse.models import PageDocument, PageKind

MAX_FEED_BYTES = 5 * 1024 * 1024
MAX_ENTRIES = 200


class FeedError(ValueError):
    pass


@dataclass
class FeedEntry:
    entry_id: str
    title: str
    link: str
    published: str
    body_markdown: str


@dataclass
class ParsedFeed:
    title: str
    entries: list[FeedEntry] = field(default_factory=list)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(node: ET.Element, *names: str) -> str:
    for child in node:
        if _local(child.tag) in names and (child.text or "").strip():
            return child.text.strip()  # type: ignore[union-attr]
    return ""


def _link(node: ET.Element) -> str:
    for child in node:
        if _local(child.tag) == "link":
            href = child.attrib.get("href")
            if href and child.attrib.get("rel", "alternate") == "alternate":
                return href
            if (child.text or "").strip():
                return child.text.strip()  # type: ignore[union-attr]
    return ""


def _iso(raw: str) -> str:
    if not raw:
        return ""
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).isoformat()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(raw).isoformat()
    except (TypeError, ValueError):
        return raw


def _markdown(html_or_text: str) -> str:
    if "<" in html_or_text:
        soup = BeautifulSoup(html_or_text, "html.parser")
        for tag in soup(["script", "style", "iframe"]):
            tag.decompose()
        html_or_text = markdownify(str(soup), heading_style="ATX")
    return re.sub(r"\n{3,}", "\n\n", html_or_text).strip()


def parse_feed(body: bytes) -> ParsedFeed:
    if len(body) > MAX_FEED_BYTES:
        raise FeedError("The feed is larger than 5 MB")
    head = body[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in body[:65536].lower():
        raise FeedError("The feed contains a DOCTYPE or entity declaration and was not read")
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise FeedError(f"The feed is not valid XML: {exc}") from exc
    feed = ParsedFeed(title=_text(root, "title") or _text(next(iter(root), root), "title"))
    for node in root.iter():
        if _local(node.tag) not in ("item", "entry"):
            continue
        title = _text(node, "title")
        if not title:
            continue
        link = _link(node)
        published = _iso(_text(node, "pubDate", "published", "updated", "date"))
        content = _text(node, "encoded", "content", "description", "summary")
        entry_id = _text(node, "guid", "id") or link or title
        feed.entries.append(FeedEntry(entry_id, title, link, published, _markdown(content)))
        if len(feed.entries) >= MAX_ENTRIES:
            break
    if not feed.entries and _local(root.tag) not in ("rss", "feed", "RDF"):
        raise FeedError("This is XML, but not an RSS or Atom feed")
    return feed


def entry_document(
    entry: FeedEntry, *, source_id: str, feed_url: str, feed_title: str, page: DiscoveredPage
) -> PageDocument:
    prose = entry.body_markdown
    if entry.published:
        prose = f"Published {entry.published}\n\n{prose}".strip()
    doc = PageDocument(
        source_id=source_id,
        api_name=page.api_name,
        api_title=feed_title,
        display_name=entry.title[:120],
        url_path=page.url_path,
        cdn_source=page.cdn_source,
        portal_url=entry.link or feed_url,
        breadcrumb=[],
        kind=PageKind.CHANGELOG,
        prose_markdown=prose,
    )
    doc.content_hash = (
        "sha256:"
        + hashlib.sha256(
            f"{entry.title}\n{entry.published}\n{entry.body_markdown}".encode()
        ).hexdigest()
    )
    return doc
