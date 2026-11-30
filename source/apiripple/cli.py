from __future__ import annotations

import asyncio
import webbrowser
from pathlib import Path

import typer

from apiripple import envvars
from apiripple.config import get_settings
from apiripple.console_io import cli_console, ensure_utf8_stdio
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.ontology.export import export_cypher, export_graphml, export_jsonld, export_turtle
from apiripple.ontology.project import rebuild_graph
from apiripple.pipeline.reparse import reparse_all
from apiripple.run import discover_sources, run_sync
from apiripple.run import doctor as doctor_run

app = typer.Typer(no_args_is_help=True, add_completion=False)
graph_app = typer.Typer(no_args_is_help=True, add_completion=False)
migrate_app = typer.Typer(no_args_is_help=True, add_completion=False)
db_app = typer.Typer(no_args_is_help=True, add_completion=False)
schedule_app = typer.Typer(no_args_is_help=True, add_completion=False)
probe_app = typer.Typer(no_args_is_help=True, add_completion=False)
workspace_app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(graph_app, name="graph")
app.add_typer(migrate_app, name="migrate")
app.add_typer(db_app, name="db")
app.add_typer(schedule_app, name="schedule")
app.add_typer(probe_app, name="probe")
app.add_typer(workspace_app, name="workspace")
console = cli_console()


@app.callback()
def _cli_entry() -> None:
    ensure_utf8_stdio()
    from apiripple.logging_config import configure_logging

    configure_logging(get_settings().resolved_data_dir())


@app.command("init")
def init_cmd(
    workspace: Path = typer.Option(
        None,
        "--workspace",
        "-w",
        help="Workspace root (creates config/, data/, vault/)",
    ),
    vault: Path | None = typer.Option(None, "--vault", help="Obsidian vault path"),
    json_out: bool = typer.Option(False, "--json", help="Print machine-readable summary"),
) -> None:
    """Create workspace directories and default config (M5 first-run)."""
    from apiripple.init_workspace import run_init

    target = workspace or Path.cwd() / "apiripple-workspace"
    raise typer.Exit(run_init(target, vault_path=vault, json_out=json_out))


@app.command("mcp")
def mcp_cmd() -> None:
    """Serve the read-only MCP tools over stdio (one JSON message per line)."""
    import sys

    from apiripple.agent.stdio import serve_stdio
    from apiripple.store.db import Store

    serve_stdio(lambda: Store(get_settings().db_path()), sys.stdin, sys.stdout)


@app.command("llms")
def llms_cmd(
    domain: str = typer.Option(..., "--domain", "-d", help="Domain id"),
    out: Path = typer.Option(..., "--out", "-o", help="Folder for llms*.txt"),
) -> None:
    """Write llms.txt, llms-full.txt and llms-changes.txt for one domain."""
    from apiripple.agent.llms import write_llms
    from apiripple.registry.repo import RegistryError
    from apiripple.store.db import Store

    try:
        paths = write_llms(Store(get_settings().db_path()), domain, out)
    except RegistryError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc
    for path in paths:
        console.print(str(path))


@app.command("status")
def status_cmd(json_out: bool = typer.Option(False, "--json", help="JSON output")) -> None:
    """Show sync health, schedule, and job queue."""
    from apiripple.status_cmd import collect_status

    raise typer.Exit(collect_status(json_out=json_out))


@db_app.command("backup")
def db_backup_cmd(
    dest: Path | None = typer.Option(None, "--dest", help="Output .tar.gz path"),
) -> None:
    from apiripple.backup import backup_workspace

    settings = get_settings()
    path = backup_workspace(settings, dest)
    console.print(f"Backup written to {path}")
    raise typer.Exit(0)


@db_app.command("restore")
def db_restore_cmd(
    archive: Path = typer.Argument(..., help="Backup .tar.gz from apiripple db backup"),
    merge: bool = typer.Option(False, help="Merge into existing workspace instead of replacing"),
) -> None:
    from apiripple.backup import restore_workspace

    restore_workspace(get_settings(), archive, merge=merge)
    console.print("Restore complete.")
    raise typer.Exit(0)


@db_app.command("reclassify")
def db_reclassify_cmd(
    apply: bool = typer.Option(
        False, "--apply", help="Write is_baseline updates (default: dry run)"
    ),
    no_backup: bool = typer.Option(
        False, "--no-backup", help="Skip workspace backup when applying"
    ),
    json_out: bool = typer.Option(False, "--json", help="Machine-readable report"),
) -> None:
    """Dry-run or apply T2 backlog baseline flags (reversible)."""
    from apiripple.intel.reclassify import format_report, reclassify
    from apiripple.store.db import Store

    store = Store(get_settings().db_path())
    report = reclassify(
        store,
        dry_run=not apply,
        backup=apply and not no_backup,
    )
    if json_out:
        import json

        console.print(
            json.dumps(
                {
                    "dry_run": report.dry_run,
                    "before_baseline": report.before_baseline,
                    "before_visible": report.before_visible,
                    "after_baseline": report.after_baseline,
                    "after_visible": report.after_visible,
                    "flagged": report.flagged,
                    "backup_path": str(report.backup_path) if report.backup_path else None,
                }
            )
        )
    else:
        console.print(format_report(report))
    raise typer.Exit(0)


@app.command()
def doctor() -> None:
    """Validate all configured TOC source IDs."""
    raise typer.Exit(asyncio.run(doctor_run()))


@app.command()
def discover(
    source: list[str] | None = typer.Option(None, "--source", "-s", help="Limit to source id(s)"),
) -> None:
    """List discovered pages (count only)."""

    async def _disc() -> None:
        settings = get_settings()
        client = FetchClient(
            user_agent=settings.user_agent,
            max_concurrency=settings.max_concurrency,
            requests_per_second=settings.requests_per_second,
            max_retries=settings.max_retries,
            policy=FetchPolicy.from_settings(settings),
        )
        try:
            pages, failures = await discover_sources(client, settings, source)
            console.print(f"Discovered {len(pages)} pages")
            if failures:
                console.print(f"[yellow]TOC failures[/yellow]: {', '.join(failures)}")
        finally:
            await client.aclose()

    asyncio.run(_disc())


@schedule_app.command("install")
def schedule_install_cmd(
    system: bool = typer.Option(
        False, "--system", help="Install a boot-level service (requires admin on macOS/Linux)"
    ),
) -> None:
    """Start `apiripple serve --headless` at login or boot; it owns every schedule."""
    from apiripple.schedule_install import install_service

    raise typer.Exit(install_service(system=system))


@schedule_app.command("uninstall")
def schedule_uninstall_cmd(
    legacy: bool = typer.Option(
        False,
        "--legacy",
        help="Remove the units the old `tas-sync run` installer wrote",  # legacy-brand
    ),
    system: bool = typer.Option(False, "--system", help="Remove the boot-level service unit"),
) -> None:
    """Remove the login or boot unit."""
    from apiripple.schedule_install import uninstall_service

    raise typer.Exit(uninstall_service(legacy=legacy, system=system))


@probe_app.command("toc")
def probe_toc_cmd() -> None:
    """Probe TOC page counts and emit source.toc_changed notifications (M6)."""
    from apiripple.probes.toc_probe import run_toc_probes

    report = run_toc_probes()
    console.print(report)
    raise typer.Exit(0)


@app.command("run")
def run_cmd(
    source: list[str] | None = typer.Option(None, "--source", "-s"),
    skip_vault_swap: bool = typer.Option(
        False, help="Fetch and version pages without writing notes"
    ),
    plan: bool = typer.Option(
        False,
        "--plan",
        help="Fetch, then print what each source would write; no notes are written",
    ),
    remote: bool = typer.Option(
        False,
        "--remote",
        help="Enqueue sync on a running server (requires APIRIPPLE_API_URL)",
    ),
) -> None:
    """Discover, fetch, parse, diff, and emit the Obsidian vault."""
    if remote:
        from apiripple.cli_remote import remote_enqueue_sync

        result = remote_enqueue_sync(list(source) if source else None)
        console.print(result)
        raise typer.Exit(0)

    code = asyncio.run(
        run_sync(source_filter=source, skip_vault_swap=skip_vault_swap, plan_only=plan)
    )
    raise typer.Exit(code)


vault_app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(vault_app, name="vault")


@vault_app.command("watch")
def vault_watch_cmd() -> None:
    """Watch the vault directory for external file changes."""
    from apiripple.vault.watch import watch_vault

    settings = get_settings()
    watch_vault(settings.resolved_vault_dir())


@migrate_app.command("v2")
def migrate_v2_cmd(
    dry_run: bool = typer.Option(False, help="Report counts only; do not backup or write"),
) -> None:
    """Backfill page_id, documents, and page_versions from existing snapshots."""
    from apiripple.migrate.v2 import run_migration_v2

    raise typer.Exit(run_migration_v2(dry_run=dry_run))


@app.command("reparse")
def reparse_cmd(
    limit: int | None = typer.Option(None, help="Limit pages for testing"),
    dry_run: bool = typer.Option(False, help="Count pages only; no writes"),
) -> None:
    """Re-parse raw HTML for current pages (offline, preserves page_id)."""
    raise typer.Exit(reparse_all(limit=limit, dry_run=dry_run))


@migrate_app.command("v3")
def migrate_v3_cmd(
    apply: bool = typer.Option(False, "--apply", help="Backup DB/vault and run reparse"),
    sync: bool = typer.Option(False, "--sync", help="After reparse, run full sync (vault adopt)"),
    reindex: bool = typer.Option(False, "--reindex", help="After sync, rebuild note index + FTS"),
    reparse_limit: int | None = typer.Option(None, help="Limit reparse pages when applying"),
) -> None:
    """M2 repair: scan → backup → reparse → optional sync → reindex → verify."""
    from apiripple.migrate.v3 import run_migration_v3

    raise typer.Exit(
        run_migration_v3(
            dry_run=not apply,
            reparse_limit=reparse_limit,
            run_sync_after=sync,
            reindex=reindex,
        )
    )


@migrate_app.command("v4")
def migrate_v4_cmd(
    apply: bool = typer.Option(
        False, "--apply", help="Apply to the real database (backs up first)"
    ),
) -> None:
    """Registry migration: dry run on a copy, verify page ids and note paths are unchanged."""
    from apiripple.migrate.v4 import run_migration_v4

    raise typer.Exit(run_migration_v4(dry_run=not apply))


config_app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(config_app, name="config")


@config_app.command("export")
def config_export_cmd(
    out: Path | None = typer.Option(None, "--out", help="Write to a file instead of stdout"),
) -> None:
    """Export domains, sources and targets as YAML (no secrets)."""
    from apiripple.registry.config_io import export_registry
    from apiripple.registry.repo import RegistryRepo
    from apiripple.store.db import Store

    store = Store(get_settings().db_path())
    store.init_schema()
    text = export_registry(RegistryRepo(store))
    if out:
        out.write_text(text, encoding="utf-8")
        console.print(f"Wrote {out}")
    else:
        typer.echo(text)


@config_app.command("import")
def config_import_cmd(
    file: Path = typer.Argument(..., exists=True, dir_okay=False),
    apply: bool = typer.Option(False, "--apply", help="Write; the default is a dry run"),
) -> None:
    """Import YAML. Create-only: nothing is changed or pruned, sources start disabled, no host is granted."""  # noqa: E501
    from apiripple.registry.config_io import import_registry
    from apiripple.registry.repo import RegistryError, RegistryRepo
    from apiripple.store.db import Store

    store = Store(get_settings().db_path())
    store.init_schema()
    try:
        report = import_registry(
            RegistryRepo(store), file.read_text(encoding="utf-8"), dry_run=not apply
        )
    except RegistryError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"{'Applied' if apply else 'Dry run'}: {report}")
    raise typer.Exit(1 if report.errors else 0)


@db_app.command("compact")
def db_compact_cmd() -> None:
    """Drop legacy snapshot rows (when documents exist) and VACUUM the state DB."""
    from apiripple.store.compact import compact_database
    from apiripple.store.db import Store

    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    report = compact_database(store)
    console.print(report)
    raise typer.Exit(0)


@vault_app.command("reindex")
def vault_reindex_cmd() -> None:
    """Rebuild note_index, links, and FTS from vault markdown files."""
    from apiripple.store.db import Store
    from apiripple.vault.indexer import reindex_vault_all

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
    from apiripple.graph.neo4j_store import push_to_neo4j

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
    open_browser: bool = typer.Option(
        False, "--open", help="Open dashboard in the default browser"
    ),
    headless: bool = typer.Option(
        False, "--headless", help="Run the scheduler and API with no browser and no UI warnings"
    ),
    exit_on_stdin_eof: bool = typer.Option(
        False,
        "--exit-on-stdin-eof",
        help="Stop when stdin closes (desktop sidecar shutdown)",
    ),
    parent_pid: int | None = typer.Option(
        None, "--parent-pid", help="Exit when the parent process is no longer alive"
    ),
    emit_ready: bool = typer.Option(
        False,
        "--emit-ready",
        help="Print APIRIPPLE_READY port=N on stdout once /healthz responds",
    ),
) -> None:
    """Start the local dashboard, API and scheduler."""
    from pathlib import Path

    from apiripple.serve_runtime import run_uvicorn_server

    settings = get_settings()
    bind = host if host is not None else settings.ui_bind_host
    from apiripple.web.security import auth_disabled, is_loopback_bind

    if not is_loopback_bind(bind) and auth_disabled():
        console.print(
            "[red]Refusing to bind to a non-loopback address without API auth.[/red] "
            "Set APIRIPPLE_API_TOKEN or bind to 127.0.0.1."
        )
        raise typer.Exit(1)
    if not is_loopback_bind(bind) and not envvars.get("API_TOKEN").strip():
        console.print(
            "[red]Non-loopback bind requires APIRIPPLE_API_TOKEN[/red] (or pass --host 127.0.0.1)."
        )
        raise typer.Exit(1)
    static_index = Path(__file__).resolve().parent / "web" / "static" / "index.html"
    if not static_index.is_file() and not headless:
        console.print(
            "[yellow]Web UI bundle missing[/yellow] — run: [bold]cd web && npm install && npm run build[/bold]"  # noqa: E501
        )
    url_host = "127.0.0.1" if bind in {"0.0.0.0", "::"} else bind
    if port == 0 or emit_ready:
        run_uvicorn_server(
            bind=bind,
            port=port,
            headless=headless,
            exit_on_stdin_eof=exit_on_stdin_eof,
            parent_pid=parent_pid,
            emit_ready=emit_ready or port == 0,
        )
        return
    url = f"http://{url_host}:{port}/"
    if open_browser and not headless:
        webbrowser.open(url)
    run_uvicorn_server(
        bind=bind,
        port=port,
        headless=headless,
        exit_on_stdin_eof=exit_on_stdin_eof,
        parent_pid=parent_pid,
        emit_ready=False,
    )


@app.command("desktop")
def desktop_cmd(
    shell: str | None = typer.Option(
        None, "--shell", help="window (Tauri) or browser (default from build / APIRIPPLE_SHELL)"
    ),
) -> None:
    """Open the dashboard in the desktop shell or the default browser."""
    from apiripple.desktop.launcher import run_desktop

    try:
        run_desktop(shell=shell)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc


@workspace_app.command("migrate")
def workspace_migrate_cmd(
    apply: bool = typer.Option(False, "--apply", help="Copy, verify, then set the original aside"),
    json_out: bool = typer.Option(False, "--json", help="Print the report as JSON"),
) -> None:
    """Move the legacy workspace folder to the apiripple location (dry run by default)."""
    import json

    from apiripple import workspace_migrate

    try:
        report = workspace_migrate.migrate(apply=apply)
    except (FileNotFoundError, FileExistsError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from exc
    if json_out:
        print(json.dumps(report.as_dict(), indent=2))
    else:
        mode = "Applied" if report.applied else ("Dry run" if not apply else "FAILED")
        console.print(f"[bold]{mode}[/bold]: {report.source} -> {report.target}")
        console.print(f"  files={report.before.files} bytes={report.before.bytes}")
        if report.after:
            console.print(f"  after: files={report.after.files} bytes={report.after.bytes}")
        if report.original_kept_at:
            console.print(f"  original kept at {report.original_kept_at} (delete when satisfied)")
        for w in report.warnings:
            console.print(f"  [yellow]{w}[/yellow]")
        if not apply:
            console.print("Re-run with --apply to migrate. Stop the app and close the vault first.")
    raise typer.Exit(0 if report.ok else 1)


def legacy_app() -> None:  # legacy-brand: the ``tas-sync`` console script
    """Entry point for the deprecated alias command."""
    typer.echo("tas-sync is now apiripple; this alias is removed in 2.0.", err=True)  # legacy-brand
    app()


def main() -> None:
    import sys

    if getattr(sys, "frozen", False) and len(sys.argv) == 1:
        from apiripple.desktop.shell import resolve_shell
        from apiripple.serve_runtime import load_build_info

        if resolve_shell(load_build_info().get("default_shell")) == "browser":
            serve_cmd(open_browser=True, headless=False)
            return
        from apiripple.desktop.launcher import run_desktop

        run_desktop()
        return
    app()


if __name__ == "__main__":
    main()
