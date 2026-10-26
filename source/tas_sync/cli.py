from __future__ import annotations

import asyncio
import os
from typing import Optional

import typer
import uvicorn
from rich.console import Console

from tas_sync.config import get_settings
from tas_sync.ontology.export import export_cypher, export_graphml, export_jsonld, export_turtle
from tas_sync.ontology.project import rebuild_graph
from tas_sync.reparse import reparse_all
from tas_sync.run import doctor as doctor_run
from tas_sync.run import discover_sources, run_sync
from tas_sync.fetch.client import FetchClient

app = typer.Typer(no_args_is_help=True, add_completion=False)
graph_app = typer.Typer(no_args_is_help=True, add_completion=False)
migrate_app = typer.Typer(no_args_is_help=True, add_completion=False)
db_app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(graph_app, name="graph")
app.add_typer(migrate_app, name="migrate")
app.add_typer(db_app, name="db")
console = Console()


@app.callback()
def _cli_entry() -> None:
    from tas_sync.logging_config import configure_logging

    configure_logging(get_settings().resolved_data_dir())


@app.command()
def doctor() -> None:
    """Validate all configured TOC source IDs."""
    raise typer.Exit(asyncio.run(doctor_run()))


@app.command()
def discover(
    source: Optional[list[str]] = typer.Option(None, "--source", "-s", help="Limit to source id(s)"),
) -> None:
    """List discovered pages (count only)."""

    async def _disc() -> None:
        settings = get_settings()
        client = FetchClient(
            user_agent=settings.user_agent,
            max_concurrency=settings.max_concurrency,
            requests_per_second=settings.requests_per_second,
            max_retries=settings.max_retries,
        )
        try:
            pages, failures = await discover_sources(client, settings, source)
            console.print(f"Discovered {len(pages)} pages")
            if failures:
                console.print(f"[yellow]TOC failures[/yellow]: {', '.join(failures)}")
        finally:
            await client.aclose()

    asyncio.run(_disc())


@app.command("run")
def run_cmd(
    source: Optional[list[str]] = typer.Option(None, "--source", "-s"),
    skip_vault_swap: bool = typer.Option(False, help="Render to staging without swapping vault"),
    plan: bool = typer.Option(
        False,
        "--plan",
        help="Sync to staging only and print a vault write preview (no swap)",
    ),
) -> None:
    """Discover, fetch, parse, diff, and emit the Obsidian vault."""
    settings = get_settings()
    dry_run = plan or skip_vault_swap
    code = asyncio.run(run_sync(source_filter=source, skip_vault_swap=dry_run))
    if plan and code == 0:
        from tas_sync.vault.plan_preview import print_staging_plan

        print_staging_plan(settings.resolved_staging_dir(), settings.resolved_vault_dir())
    raise typer.Exit(code)


vault_app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(vault_app, name="vault")


@vault_app.command("watch")
def vault_watch_cmd() -> None:
    """Watch the vault directory for external file changes."""
    from tas_sync.vault.watch import watch_vault

    settings = get_settings()
    watch_vault(settings.resolved_vault_dir())


@migrate_app.command("v2")
def migrate_v2_cmd(
    dry_run: bool = typer.Option(False, help="Report counts only; do not backup or write"),
) -> None:
    """Backfill page_id, documents, and page_versions from existing snapshots."""
    from tas_sync.migrate.v2 import run_migration_v2

    raise typer.Exit(run_migration_v2(dry_run=dry_run))


@app.command("reparse")
def reparse_cmd(
    limit: Optional[int] = typer.Option(None, help="Limit pages for testing"),
    dry_run: bool = typer.Option(False, help="Count pages only; no writes"),
) -> None:
    """Re-parse raw HTML for current pages (offline, preserves page_id)."""
    raise typer.Exit(reparse_all(limit=limit, dry_run=dry_run))


@migrate_app.command("v3")
def migrate_v3_cmd(
    apply: bool = typer.Option(False, "--apply", help="Backup DB/vault and run reparse"),
    sync: bool = typer.Option(False, "--sync", help="After reparse, run full sync (vault adopt)"),
    reindex: bool = typer.Option(False, "--reindex", help="After sync, rebuild note index + FTS"),
    reparse_limit: Optional[int] = typer.Option(None, help="Limit reparse pages when applying"),
) -> None:
    """M2 repair: scan → backup → reparse → optional sync → reindex → verify."""
    from tas_sync.migrate.v3 import run_migration_v3

    raise typer.Exit(
        run_migration_v3(
            dry_run=not apply,
            reparse_limit=reparse_limit,
            run_sync_after=sync,
            reindex=reindex,
        )
    )


@db_app.command("compact")
def db_compact_cmd() -> None:
    """Drop legacy snapshot rows (when documents exist) and VACUUM the state DB."""
    from tas_sync.store.compact import compact_database
    from tas_sync.store.db import Store

    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    report = compact_database(store)
    console.print(report)
    raise typer.Exit(0)


@vault_app.command("reindex")
def vault_reindex_cmd() -> None:
    """Rebuild note_index, links, and FTS from vault markdown files."""
    from tas_sync.store.db import Store
    from tas_sync.vault.indexer import reindex_vault_all

    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    n = reindex_vault_all(store, settings.resolved_vault_dir())
    console.print(f"Reindexed {n} notes.")
    raise typer.Exit(0)


@graph_app.command("rebuild")
def graph_rebuild() -> None:
    """Project snapshots into the ontology graph."""
    raise typer.Exit(rebuild_graph())


@graph_app.command("push-neo4j")
def graph_push_neo4j() -> None:
    """Mirror SQLite graph entities into Neo4j."""
    from tas_sync.graph.neo4j_store import push_to_neo4j

    stats = push_to_neo4j()
    console.print(stats)
    raise typer.Exit(0)


@graph_app.command("export")
def graph_export(
    fmt: str = typer.Argument(..., help="graphml|jsonld|turtle|cypher"),
) -> None:
    settings = get_settings()
    out = settings.resolved_data_dir() / "exports"
    out.mkdir(parents=True, exist_ok=True)
    if fmt == "graphml":
        export_graphml(out / "graph.graphml", settings)
    elif fmt == "jsonld":
        export_jsonld(out / "graph.jsonld", settings)
    elif fmt == "turtle":
        export_turtle(out / "graph.ttl", settings)
    elif fmt == "cypher":
        export_cypher(out / "graph.cypher", settings)
    else:
        console.print(f"[red]Unknown format[/red] {fmt}")
        raise typer.Exit(1)
    console.print(f"Exported to {out}")


@app.command("serve")
def serve_cmd(
    host: str | None = typer.Option(None, help="Bind host (default: ui_bind_host from settings)"),
    port: int = typer.Option(8765),
) -> None:
    """Start the local dashboard and API."""
    from pathlib import Path

    settings = get_settings()
    bind = host if host is not None else settings.ui_bind_host
    from tas_sync.web.security import auth_disabled, is_loopback_bind

    if not is_loopback_bind(bind) and auth_disabled():
        console.print(
            "[red]Refusing to bind to a non-loopback address without API auth.[/red] "
            "Set TAS_API_TOKEN or bind to 127.0.0.1."
        )
        raise typer.Exit(1)
    if not is_loopback_bind(bind) and not os.environ.get("TAS_API_TOKEN", "").strip():
        console.print(
            "[red]Non-loopback bind requires TAS_API_TOKEN[/red] (or pass --host 127.0.0.1)."
        )
        raise typer.Exit(1)
    static_index = Path(__file__).resolve().parent / "web" / "static" / "index.html"
    if not static_index.is_file():
        console.print(
            "[yellow]Web UI bundle missing[/yellow] — run: [bold]cd web && npm install && npm run build[/bold]"
        )
    uvicorn.run("tas_sync.web.app:app", host=bind, port=port, reload=False)


if __name__ == "__main__":
    app()
