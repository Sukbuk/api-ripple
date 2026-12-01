"""One source's run, start to finish (v4 doc 32 section 5).

lock -> config snapshot -> resolve -> discover -> fetch and parse -> quality gate -> plan -> apply
-> missing-document confirmation. Everything here is scoped to one source: its lock, its run row,
its folder in the vault. A failure in one source cannot reach another source's files.
"""

from __future__ import annotations

import asyncio
import os
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from rich.console import Console

from apiripple.adapters.base import BundleResult, Discovery, SourceContext
from apiripple.adapters.registry import get_adapter
from apiripple.config import Settings
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.client import FetchClient
from apiripple.identity.page_id import assign_page_ids
from apiripple.intel.digest import build_tiered_digest
from apiripple.pipeline.constants import PARSER_VERSION, RENDER_VERSION
from apiripple.pipeline.ingest import ingest_bundle, reuse_stored_pages
from apiripple.pipeline.missing import decide_missing
from apiripple.pipeline.notes import NoteBatch
from apiripple.pipeline.page import PageContext
from apiripple.pipeline.page import process_page as _process_page
from apiripple.pipeline.stats import RunStats
from apiripple.registry.policy import EffectiveValue, effective_policy
from apiripple.registry.repo import RegistryRepo
from apiripple.registry.spec import SourceSpec, load_source_spec, require_eligible
from apiripple.registry.state import SourceStateRepo
from apiripple.render.markdown import render_digest_markdown, write_digest_json
from apiripple.sinks.base import PublishScope, PublishScopeError
from apiripple.sinks.registry import default_sink
from apiripple.sources.scope import SourceScope
from apiripple.store.db import Store, write_raw_snapshot
from apiripple.sync_lock import (
    SourceBusyError,
    release_source_lock,
    try_acquire_source_lock,
    update_source_lock,
)
from apiripple.vault.emit import NoteFolder, shared_template_files

console = Console()

_SECRET_KEY = re.compile(r"token|secret|passw|authorization|api[_-]?key|credential", re.I)
EMPTY_SDK: dict[str, Any] = {"releases": [], "package_versions": [], "openapi_changes": []}


def redact(value: Any) -> Any:
    """Copy of ``value`` with anything that looks like a credential replaced by ``***``."""
    if isinstance(value, dict):
        return {k: "***" if _SECRET_KEY.search(str(k)) else redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


@dataclass
class RunOptions:
    trigger: str = "manual"
    sync_scope: SourceScope | None = None
    publish: bool = True
    plan_only: bool = False
    job_id: int | None = None
    reporter: Any | None = None
    progress_callback: Callable[[int, int, str], None] | None = None
    fetch_client: FetchClient | None = None
    sdk_summary: dict[str, Any] | None = None
    position: tuple[int, int] = (0, 1)  # (index, count) among the sources of this invocation


@dataclass
class SourceRunResult:
    source_id: str
    run_id: int | None
    status: str
    exit_code: int
    published: bool = False
    reason: str = ""
    stats: RunStats = field(default_factory=RunStats)


@dataclass(frozen=True)
class Gate:
    publish: bool
    reason: str = ""


def evaluate_gate(
    *,
    discovery_healthy: bool,
    discovered: int,
    usable: int,
    ratio: float,
    threshold: float,
    empty_ok: bool,
    max_documents: int,
    cancelled: bool,
) -> Gate:
    """The per-source quality gate. A closed gate means nothing is written for this source."""
    if cancelled:
        return Gate(False, "cancelled")
    if not discovery_healthy:
        return Gate(False, "discovery incomplete")
    if discovered > max_documents:
        return Gate(False, f"{discovered} documents exceeds the limit of {max_documents}")
    if discovered == 0:
        return Gate(empty_ok, "" if empty_ok else "no documents discovered")
    if usable == 0:
        return Gate(False, "no document could be fetched")
    if ratio < threshold:
        return Gate(False, f"success ratio {ratio:.1%} is below {threshold:.1%}")
    return Gate(True)


def config_snapshot(
    spec: SourceSpec,
    adapter_version: str,
    policy: dict[str, EffectiveValue],
    *,
    trigger: str,
    scope: SourceScope | None,
) -> dict[str, Any]:
    """The redacted effective config, written to ``runs.config_json`` before any fetch (LF-10)."""
    return redact(
        {
            "source": {
                "id": spec.id,
                "domain": spec.domain_id,
                "adapter": spec.adapter,
                "adapter_version": adapter_version,
                "vault_root": spec.root,
                "allowed_hosts": list(spec.allowed_hosts),
                "adapter_config": spec.adapter_config,
                "targets": [{"role": t["role"], "url": t["url"]} for t in spec.targets],
            },
            "scope": scope.to_json() if scope else spec.scope,
            "policy": {
                k: {"value": v.value, "origin": v.origin, "clamped": v.clamped}
                for k, v in policy.items()
            },
            "trigger": trigger,
            "pipeline": {
                "parser_version": PARSER_VERSION,
                "render_version": RENDER_VERSION,
            },
        }
    )


def _whole_source(scope: SourceScope | None) -> bool:
    if scope is None:
        return True
    return scope.mode == "whole" and not (
        scope.include_prefixes or scope.exclude_prefixes or scope.page_url_paths
    )


def _phase(opts: RunOptions, key: str, label: str, **kwargs: Any) -> None:
    if opts.reporter:
        index, count = opts.position
        opts.reporter.phase(key, index=index, count=count, label=label, **kwargs)


async def run_source(
    store: Store, settings: Settings, source_id: str, opts: RunOptions
) -> SourceRunResult:
    repo = RegistryRepo(store)
    require_eligible(repo, source_id)
    spec = load_source_spec(repo, source_id)
    adapter = get_adapter(spec.adapter)
    token = uuid.uuid4().hex
    acquired, holder = try_acquire_source_lock(store, source_id, os.getpid(), token)
    if not acquired:
        raise SourceBusyError(
            source_id, (holder or {}).get("run_id"), str((holder or {}).get("host") or "")
        )

    states = SourceStateRepo(store)
    policy = effective_policy(spec, settings)
    scope = opts.sync_scope or SourceScope.from_json(spec.scope)
    stats = RunStats()
    run_id: int | None = None
    finished = False
    cancelled = False
    client = opts.fetch_client
    own_client = client is None

    def finish(status: str, summary: dict[str, Any]) -> None:
        nonlocal finished
        assert run_id is not None
        store.finish_run(
            run_id,
            status=status,
            pages_total=stats.pages_discovered,
            pages_ok=stats.pages_ok,
            pages_not_modified=stats.pages_not_modified,
            pages_failed=stats.pages_failed,
            summary={
                "source_id": source_id,
                "errors": stats.errors[:50],
                "change_count": len(stats.page_changes),
                "discovery_failures": stats.discovery_failures,
                "cancelled": cancelled,
                **summary,
            },
        )
        finished = True

    try:
        run_id = store.start_run(
            kind="sync",
            scope_json=scope.to_json() if opts.sync_scope else {"source_ids": [source_id]},
            source_id=source_id,
            trigger=opts.trigger,
            config_json=config_snapshot(
                spec, adapter.version, policy, trigger=opts.trigger, scope=scope
            ),
            adapter_version=adapter.version,
        )
        update_source_lock(store, source_id, token, run_id=run_id)
        states.record_run(source_id, run_id)
        if opts.job_id is not None:
            store.update_job(opts.job_id, run_id=run_id)

        problems = [i for i in adapter.validate(spec) if i.level == "error"]
        if problems:
            reason = "; ".join(f"{i.field}: {i.message}" for i in problems)
            stats.errors.append(f"invalid source config: {reason}")
            console.print(f"[red]{source_id}: invalid config: {reason}[/red]")
            finish("failed", {"gate": f"invalid config: {reason}", "published": False})
            return SourceRunResult(source_id, run_id, "failed", 1, reason=reason, stats=stats)

        if client is None:
            client = FetchClient(
                user_agent=settings.user_agent,
                max_concurrency=int(policy["max_concurrency"].value),
                requests_per_second=float(policy["requests_per_second"].value),
                max_retries=int(policy["max_retries"].value),
                policy=adapter.fetch_policy(spec),
            )
        saved = store.get_app_state(f"bundle:{source_id}")
        ctx = SourceContext(
            spec=spec,
            settings=settings,
            client=client,
            scope=scope,
            prior=saved if isinstance(saved, dict) else {},
        )

        _phase(opts, "discover", f"Discovering {spec.display_name}", unit="step")
        bundle: BundleResult | None = None
        stored_ids: dict[str, str] | None = None
        if adapter.capabilities.bundle:
            # One request returns every document; there is no per-page fetch afterwards.
            bundle = await adapter.fetch_bundle(ctx, adapter.resolve(ctx))
            for digest, body in bundle.raw:
                write_raw_snapshot(settings.raw_html_dir(), digest, body)
            discovery = Discovery(artifacts=bundle.artifacts, failures=bundle.failures)
            if bundle.not_modified and bundle.healthy:
                stored = store.source_pages(source_id)
                discovery.artifacts = [
                    DiscoveredPage(
                        source_id=source_id,
                        api_name="",
                        api_title="",
                        doc_version="",
                        display_name=row["display_name"] or row["page_id"],
                        url_path=row["page_id"],
                        cdn_source=row["cdn_source"],
                        portal_url=row["portal_url"] or "",
                    )
                    for row in stored
                ]
                stored_ids = {row["cdn_source"]: row["page_id"] for row in stored}
        else:
            discovery = await adapter.discover(ctx, adapter.resolve(ctx))
        pages = discovery.artifacts
        stats.discovery_failures = list(discovery.failures)
        stats.pages_discovered = len(pages)
        console.print(f"{source_id}: discovered {len(pages)} pages")
        page_id_by_cdn = stored_ids if stored_ids is not None else assign_page_ids(pages)
        discovered_ids = set(page_id_by_cdn.values())
        if stored_ids is not None:
            # A 304 says the file is unchanged since the last read. A page that last read lacked
            # is still lacking, so it must not count as seen: otherwise a removal could never be
            # confirmed while the file stays the same.
            discovered_ids -= {
                pid
                for pid, since in store.source_page_states(source_id).items()
                if since is not None
            }

        threshold = float(policy["success_threshold"].value)
        max_documents = int(policy["max_documents"].value)
        batch = NoteBatch()
        page_bases = adapter.render_bases(ctx)
        page_ctx = PageContext(
            page_base_url=page_bases[0],
            portal_base_url=page_bases[1],
            parse=lambda page, body: adapter.parse(ctx, page, body),
            folder=NoteFolder(spec.domain_folder, spec.subfolder),
            refresh=lambda page: adapter.refresh(ctx, page),
            diff=adapter.diff,
            url_for=(lambda page: page.cdn_source)
            if getattr(adapter, "direct_urls", False)
            else None,
        )

        if bundle is not None:
            if discovery.healthy and 0 < len(pages) <= max_documents:
                _phase(
                    opts, "fetch", f"Reading {spec.display_name}", total=len(pages), unit="pages"
                )
                if bundle.not_modified:
                    reuse_stored_pages(
                        store,
                        pages=pages,
                        page_ids=page_id_by_cdn,
                        ctx=page_ctx,
                        run_id=run_id,
                        stats=stats,
                        batch=batch,
                    )
                else:
                    ingest_bundle(
                        store,
                        bundle=bundle,
                        page_ids=page_id_by_cdn,
                        ctx=page_ctx,
                        run_id=run_id,
                        stats=stats,
                        batch=batch,
                    )
                store.set_app_state(f"bundle:{source_id}", {**ctx.prior, **bundle.state})
                store.update_run_progress(
                    run_id,
                    pages_done=len(pages),
                    pages_total=len(pages),
                    message=f"Read {len(pages)} documents",
                    cancelled=False,
                )
            for failure in bundle.failures:
                stats.errors.append(failure)
        elif discovery.healthy and 0 < len(pages) <= max_documents:
            _phase(opts, "fetch", f"Fetching {spec.display_name}", total=len(pages), unit="pages")
            step = int(policy["max_concurrency"].value) * 4
            done = 0
            for i in range(0, len(pages), step):
                if store.is_run_cancelled(run_id):
                    cancelled = True
                    break
                chunk = pages[i : i + step]
                results = await asyncio.gather(
                    *[
                        _process_page(
                            client,
                            store,
                            settings,
                            p,
                            page_ctx,
                            run_id,
                            stats,
                            batch,
                            page_id_by_cdn.get(p.cdn_source),
                        )
                        for p in chunk
                    ]
                )
                if not all(results):
                    cancelled = True
                    break
                done += len(chunk)
                update_source_lock(store, source_id, token)
                if opts.reporter:
                    opts.reporter.advance(len(chunk), message=f"{source_id}: {done}/{len(pages)}")
                if opts.progress_callback:
                    opts.progress_callback(done, len(pages), f"{source_id}: {done}/{len(pages)}")
                store.update_run_progress(
                    run_id,
                    pages_done=done,
                    pages_total=len(pages),
                    message=f"Synced {done}/{len(pages)}",
                    cancelled=cancelled,
                )

        gate = evaluate_gate(
            discovery_healthy=discovery.healthy,
            discovered=len(pages),
            usable=stats.pages_ok + stats.pages_not_modified,
            ratio=stats.success_ratio,
            threshold=threshold,
            empty_ok=adapter.capabilities.empty_ok,
            max_documents=max_documents,
            cancelled=cancelled,
        )

        # Missing-document bookkeeping depends only on the discovery, not on the publish gate.
        confirmed: set[str] = set()
        missing_summary = {"flagged": 0, "cleared": 0, "confirmed": 0}
        if (
            not cancelled
            and _whole_source(scope)
            and not adapter.capabilities.append_only  # a sliding feed window proves nothing
        ):
            decision = decide_missing(
                store.source_page_states(source_id),
                discovered_ids,
                run_id,
                healthy=discovery.healthy and bool(pages),
            )
            if decision.clear_all:
                store.clear_pages_missing(source_id)
            else:
                store.set_pages_missing(decision.flag, run_id)
                store.clear_pages_missing(source_id, decision.clear)
            confirmed = decision.confirmed
            from apiripple.intel.removed import record_removals

            record_removals(
                store,
                run_id=run_id,
                source_id=source_id,
                adapter=spec.adapter,
                page_ids=confirmed,
            )
            missing_summary = {
                "flagged": len(decision.flag),
                "cleared": len(decision.clear),
                "confirmed": len(decision.confirmed),
            }
            states.record_discovery(source_id, healthy=discovery.healthy and bool(pages))

        today = date.today()
        sdk_summary = opts.sdk_summary or EMPTY_SDK
        tiered_digest = build_tiered_digest(store, run_id)
        if tiered_digest["total"] or opts.sdk_summary:
            batch.put(
                f"_Changes/{today.isoformat()} Run {run_id} Digest.md",
                render_digest_markdown(today, run_id, tiered_digest, sdk_summary),
            )
        write_digest_json(
            settings.resolved_data_dir() / "reports" / f"run-{run_id}.json",
            _report_payload(run_id, today, stats, sdk_summary),
        )
        for rel, text in shared_template_files(settings.repo_root).items():
            batch.put(rel, text)

        published = False
        publish_summary: dict[str, Any] = {}
        publish_error = ""
        if gate.publish and (opts.publish or opts.plan_only):
            _phase(opts, "swap", f"Publishing {spec.display_name}", unit="step")
            sink = default_sink()
            scope_out = PublishScope(source_id=source_id, root=spec.root)
            try:
                plan = sink.plan(
                    batch,
                    settings.resolved_vault_dir(),
                    store,
                    scope_out,
                    seen_ids=discovered_ids,
                    confirmed_missing=confirmed,
                )
                if opts.plan_only:
                    from apiripple.vault.plan_preview import print_publish_plan

                    print_publish_plan(source_id, plan)
                    publish_summary = {"plan": plan.summary(), "applied": False}
                else:
                    backup_root = (
                        settings.resolved_data_dir()
                        / "backups"
                        / "publish"
                        / source_id
                        / f"run-{run_id:08d}"
                    )
                    result = sink.apply(
                        plan,
                        batch,
                        settings.resolved_vault_dir(),
                        store,
                        scope_out,
                        run_id=run_id,
                        backup_root=backup_root,
                    )
                    published = True
                    publish_summary = {
                        "plan": result.plan_summary,
                        "applied": True,
                        **result.stats,
                    }
            except PublishScopeError as exc:
                publish_error = f"publish refused: {exc}"
            except Exception as exc:  # noqa: BLE001 - sink rolled the source back
                publish_error = f"publish failed and was rolled back: {str(exc)[:200]}"
        elif not gate.publish and gate.reason and not cancelled:
            console.print(f"[yellow]{source_id}: not published ({gate.reason})[/yellow]")

        if publish_error:
            stats.errors.append(publish_error)
            console.print(f"[red]{source_id}: {publish_error}[/red]")

        blocked = (not gate.publish and not cancelled) or bool(publish_error)
        if cancelled:
            status = "cancelled"
        elif not discovery.healthy:
            status = "failed" if not pages else "partial"
        elif blocked:
            status = "failed"
        elif stats.pages_failed == 0:
            status = "success"
        else:
            status = "partial"

        states.record_outcome(
            source_id, success=status in ("success", "partial") and not blocked, published=published
        )
        if spec.adapter == "url_list" and published:
            from apiripple.discovery.site_links import scan_after_sync

            notice = scan_after_sync(store, settings, spec.domain_id)
            if notice:
                ctx.notices.append(notice)
        finish(
            status,
            {
                "published": published,
                "gate": gate.reason or publish_error,
                "publish": publish_summary,
                "missing": missing_summary,
                "trigger": opts.trigger,
                "notices": list(dict.fromkeys(ctx.notices))[:20],
            },
        )
        console.print(
            f"{source_id}: run #{run_id} {status} ok={stats.pages_ok} "
            f"304={stats.pages_not_modified} failed={stats.pages_failed} "
            f"ratio={stats.success_ratio:.1%}"
        )
        healthy_exit = (
            discovery.healthy and not blocked and not cancelled and stats.success_ratio >= threshold
        )
        return SourceRunResult(
            source_id,
            run_id,
            status,
            0 if healthy_exit else 1,
            published=published,
            reason=gate.reason or publish_error,
            stats=stats,
        )
    except BaseException as exc:
        if run_id is not None and not finished:
            from apiripple.web.progress import JobCancelled

            if isinstance(exc, JobCancelled):
                cancelled = True
            finish(
                "cancelled" if cancelled else "failed",
                {"published": False, "gate": str(exc)[:200]},
            )
        raise
    finally:
        if run_id is not None and not finished:
            finish("interrupted", {"published": False})
        if own_client and client is not None:
            await client.aclose()
        release_source_lock(store, source_id, token)


def _report_payload(
    run_id: int, today: date, stats: RunStats, sdk_summary: dict[str, Any]
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "date": today.isoformat(),
        "stats": {
            "pages_total": stats.pages_total,
            "pages_ok": stats.pages_ok,
            "pages_not_modified": stats.pages_not_modified,
            "pages_failed": stats.pages_failed,
        },
        "changes": [
            {
                "page_key": c.page_key,
                "display_name": c.display_name,
                "portal_url": c.portal_url,
                "is_new": c.is_new,
                "items": [
                    {"category": i.category, "message": i.message, "severity": i.severity}
                    for i in c.items
                ],
            }
            for c in stats.page_changes
        ],
        "sdk": sdk_summary,
    }


__all__ = [
    "Gate",
    "RunOptions",
    "SourceRunResult",
    "config_snapshot",
    "evaluate_gate",
    "redact",
    "run_source",
]
