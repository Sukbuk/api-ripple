"""Page discovery for Web pages sources (ROADMAP §11, decision D-23).

Reads the links inside the pages a domain already tracks, from the raw HTML that sync stored,
and keeps the ones inside the domain's fence as suggestions for a person to accept or dismiss.
It never makes a network request and never changes a source on its own.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator
from selectolax.lexbor import LexborHTMLParser

from apiripple.config import Settings
from apiripple.registry.repo import ConflictError, RegistryRepo
from apiripple.registry.urls import UnsafeUrlError, canonicalize_url, host_allowed, host_of
from apiripple.store.db import Store, page_key, utc_now_iso

MAX_NEW_CEILING = 100
MAX_OPEN = 100
MAX_LINKS_PER_PAGE = 2000
MAX_URL_LEN = 2048
LABEL_LEN = 120
SEEN_FROM_KEEP = 3
_HTML_SUFFIXES = frozenset({".html", ".htm", ".shtml", ".xhtml", ".php", ".asp", ".aspx", ".jsp"})
_FILE_SUFFIX = re.compile(r"\.[a-z][a-z0-9]{0,4}")
_SKIP_SCHEMES = ("#", "mailto:", "javascript:", "tel:", "data:")


class DiscoverySettings(BaseModel):
    """Per-domain switch and bounds, stored in ``domains.discovery_json``."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    include_prefixes: list[str] = Field(default_factory=list, max_length=20)
    exclude_prefixes: list[str] = Field(default_factory=list, max_length=20)
    max_new_per_scan: int = Field(default=25, ge=1, le=MAX_NEW_CEILING)

    @field_validator("include_prefixes", "exclude_prefixes")
    @classmethod
    def _path_prefixes(cls, value: list[str]) -> list[str]:
        out: set[str] = set()
        for raw in value:
            prefix = raw.strip()
            if not prefix:
                continue
            if not prefix.startswith("/") or len(prefix) > 200 or re.search(r"\s", prefix):
                raise ValueError("Each prefix is a URL path starting with '/', without spaces")
            out.add(prefix)
        return sorted(out)


@dataclass(frozen=True)
class Fence:
    """Where one source may grow: a host it already uses and a path prefix on it."""

    source_id: str
    host: str
    prefix: str


@dataclass
class ScanReport:
    scanned_at: str
    sources: int = 0
    pages_scanned: int = 0
    pages_missing_raw: int = 0
    links_seen: int = 0
    out_of_bounds: int = 0
    already_known: int = 0
    new_suggestions: int = 0
    refreshed: int = 0
    capped: int = 0
    open_total: int = 0


@dataclass
class _Hit:
    url: str
    canonical: str
    label: str = ""
    from_pages: set[str] = field(default_factory=set)
    by_source: dict[str, int] = field(default_factory=dict)

    def row(self) -> dict[str, Any]:
        source_id = min(self.by_source, key=lambda s: (-self.by_source[s], s))
        return {
            "source_id": source_id,
            "url": self.url,
            "url_canonical": self.canonical,
            "label": self.label,
            "inlinks": len(self.from_pages),
            "seen_from": sorted(self.from_pages)[:SEEN_FROM_KEEP],
        }


def settings_of(domain: dict[str, Any]) -> DiscoverySettings:
    return DiscoverySettings.model_validate(domain.get("discovery") or {})


def _folder_segments(path: str) -> list[str]:
    folder = path if path.endswith("/") else path[: path.rfind("/") + 1]
    return [s for s in folder.split("/") if s]


def common_folder(paths: list[str]) -> str:
    """Deepest folder shared by every path: ``/docs/a/x`` and ``/docs/b/`` give ``/docs/``."""
    if not paths:
        return "/"
    common = _folder_segments(paths[0])
    for path in paths[1:]:
        segs = _folder_segments(path)
        n = 0
        while n < min(len(common), len(segs)) and common[n] == segs[n]:
            n += 1
        common = common[:n]
    return "/" + "".join(f"{s}/" for s in common)


def derive_fence(source_id: str, page_urls: list[str]) -> list[Fence]:
    by_host: dict[str, list[str]] = {}
    for url in page_urls:
        parts = urlsplit(url)
        by_host.setdefault(host_of(url), []).append(parts.path or "/")
    return [Fence(source_id, host, common_folder(paths)) for host, paths in sorted(by_host.items())]


def extract_links(html: bytes, base_url: str) -> list[tuple[str, str]]:
    """Every ``<a href>`` in the page, nav and footer included, resolved against the page URL."""
    tree = LexborHTMLParser(html.decode("utf-8", errors="replace"))
    base = base_url
    base_node = tree.css_first("base[href]")
    if base_node is not None:
        declared = urljoin(base_url, (base_node.attributes.get("href") or "").strip())
        if urlsplit(declared).scheme in ("http", "https"):
            base = declared
    out: list[tuple[str, str]] = []
    for node in tree.css("a[href]"):
        href = (node.attributes.get("href") or "").strip()
        if not href or href.lower().startswith(_SKIP_SCHEMES):
            continue
        text = " ".join(node.text(separator=" ", strip=True).split())[:LABEL_LEN]
        out.append((urljoin(base, href), text))
        if len(out) >= MAX_LINKS_PER_PAGE:
            break
    return out


def normalize_link(url: str) -> tuple[str, str] | None:
    """``(url, canonical)`` without query or fragment, or ``None`` when it cannot be a page."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or len(url) > MAX_URL_LEN:
        return None
    suffix = PurePosixPath(parts.path).suffix.lower()
    if _FILE_SUFFIX.fullmatch(suffix) and suffix not in _HTML_SUFFIXES:
        return None
    clean = urlunsplit((parts.scheme, parts.netloc, parts.path or "/", "", ""))
    try:
        return clean, canonicalize_url(clean)
    except (UnsafeUrlError, ValueError):
        return None


def in_bounds(
    canonical: str, allowed_hosts: list[str], fences: list[Fence], cfg: DiscoverySettings
) -> bool:
    host = host_of(canonical)
    path = urlsplit(canonical).path or "/"
    if not host_allowed(host, allowed_hosts):
        return False
    if any(path.startswith(p) for p in cfg.exclude_prefixes):
        return False
    if cfg.include_prefixes:
        return any(path.startswith(p) for p in cfg.include_prefixes)
    return any(f.host == host and path.startswith(f.prefix) for f in fences)


def _raw_file(raw_dir: Path, content_hash: str | None) -> Path | None:
    if not content_hash:
        return None
    digest = content_hash.removeprefix("sha256:")
    path = raw_dir / digest[:2] / f"{digest}.html"
    return path if path.is_file() else None


def _page_targets(repo: RegistryRepo, source_id: str) -> list[dict[str, Any]]:
    return [t for t in repo.list_targets(source_id) if t["role"] == "page" and t["enabled"]]


def _web_sources(repo: RegistryRepo, domain_id: str) -> list[dict[str, Any]]:
    return [s for s in repo.list_sources(domain_id=domain_id) if s["adapter"] == "url_list"]


def domain_fence(repo: RegistryRepo, domain_id: str) -> list[Fence]:
    """The default fence of every Web pages source in the domain, for display."""
    out: list[Fence] = []
    for src in _web_sources(repo, domain_id):
        out.extend(derive_fence(src["id"], [t["url"] for t in _page_targets(repo, src["id"])]))
    return out


def scan_after_sync(store: Store, settings: Settings, domain_id: str) -> str | None:
    """Scan once a Web pages source has synced; the notice for its run, or ``None`` when off.

    A failed scan is reported in the notice and never fails the run.
    """
    from apiripple.features import discovery_enabled

    if not discovery_enabled(settings):
        return None
    domain = RegistryRepo(store).get_domain(domain_id)
    if not domain or not settings_of(domain).enabled:
        return None
    try:
        report = scan_domain(store, settings, domain_id)
    except Exception as exc:  # noqa: BLE001 - discovery must never fail a sync
        return f"Page discovery failed: {str(exc)[:200]}"
    if not report.new_suggestions:
        return None
    plural = "" if report.new_suggestions == 1 else "s"
    return f"Page discovery: {report.new_suggestions} new page{plural} suggested for review"


def scan_domain(store: Store, settings: Settings, domain_id: str) -> ScanReport:
    """Suggest pages linked from the domain's tracked Web pages, inside its fence."""
    repo = RegistryRepo(store)
    domain = repo.require_domain(domain_id)
    cfg = settings_of(domain)
    if not cfg.enabled:
        raise ConflictError("Page discovery is off for this domain")
    report = ScanReport(scanned_at=utc_now_iso())
    known = {
        t["url_canonical"]
        for src in repo.list_sources(domain_id=domain_id)
        for t in repo.list_targets(src["id"])
    }
    statuses = repo.candidate_statuses(domain_id)
    raw_dir = settings.raw_html_dir()
    hits: dict[str, _Hit] = {}

    for src in _web_sources(repo, domain_id):
        report.sources += 1
        pages = _page_targets(repo, src["id"])
        fences = derive_fence(src["id"], [t["url"] for t in pages])
        for target in pages:
            row = store.get_page(page_key(src["id"], target["url"]))
            raw = _raw_file(raw_dir, row["content_hash"] if row else None)
            if raw is None:
                report.pages_missing_raw += 1
                continue
            report.pages_scanned += 1
            labels: dict[str, str] = {}
            linked: dict[str, str] = {}
            for href, text in extract_links(raw.read_bytes(), target["url"]):
                norm = normalize_link(href)
                if norm is None:
                    continue
                linked.setdefault(norm[1], norm[0])
                labels.setdefault(norm[1], text)
                if text and not labels[norm[1]]:
                    labels[norm[1]] = text
            for canonical, text in labels.items():
                report.links_seen += 1
                if not in_bounds(canonical, src["allowed_hosts"], fences, cfg):
                    report.out_of_bounds += 1
                    continue
                if canonical in known or statuses.get(canonical) in ("accepted", "dismissed"):
                    report.already_known += 1
                    continue
                hit = hits.setdefault(canonical, _Hit(url=linked[canonical], canonical=canonical))
                hit.from_pages.add(target["url"])
                hit.by_source[src["id"]] = hit.by_source.get(src["id"], 0) + 1
                if text and not hit.label:
                    hit.label = text

    open_now = {c for c, s in statuses.items() if s == "open"}
    refreshed = [hits[c] for c in sorted(hits) if c in open_now]
    fresh = sorted(
        (h for c, h in hits.items() if c not in open_now),
        key=lambda h: (-len(h.from_pages), h.canonical),
    )
    room = max(0, min(cfg.max_new_per_scan, MAX_OPEN - len(open_now)))
    added = fresh[:room]
    report.refreshed = len(refreshed)
    report.new_suggestions = len(added)
    report.capped = len(fresh) - len(added)
    report.open_total = len(open_now) + len(added)
    repo.record_scan(domain_id, [h.row() for h in (*refreshed, *added)], asdict(report))
    return report
