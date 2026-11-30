from __future__ import annotations

import json
import shutil
from datetime import UTC
from pathlib import Path

from apiripple.config import Settings, get_settings
from apiripple.console_io import cli_console
from apiripple.identity.page_id import compute_page_id
from apiripple.parse.models import PageDocument
from apiripple.pipeline.version import persist_page_version
from apiripple.render.markdown import render_page_markdown
from apiripple.store.db import Store
from apiripple.vault.emit import vault_relative_path

console = cli_console()


def _backup_paths(settings: Settings, backups: Path) -> tuple[Path, Path | None]:
    backups.mkdir(parents=True, exist_ok=True)
    stamp = backups.name
    db_src = settings.db_path()
    db_dst = backups / f"state-{stamp}.db"
    shutil.copy2(db_src, db_dst)
    vault = settings.resolved_vault_dir()
    vault_dst: Path | None = None
    if vault.is_dir():
        vault_dst = backups / f"vault-{stamp}"
        shutil.copytree(vault, vault_dst, dirs_exist_ok=True)
    return db_dst, vault_dst


def run_migration_v2(*, dry_run: bool = False) -> int:
    """
    One-time v2 data migration (plan §13): backfill page_id, documents, and page_versions
    from existing snapshots. Does not rewrite the vault (R2 VaultWriter).
    """
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()

    from datetime import datetime

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    backups = settings.resolved_data_dir() / "backups" / stamp

    with store.connect() as conn:
        page_count = conn.execute("SELECT COUNT(*) AS n FROM pages").fetchone()["n"]
        snap_count = conn.execute("SELECT COUNT(*) AS n FROM snapshots").fetchone()["n"]

    with store.connect() as conn:
        reg = conn.execute("SELECT COUNT(*) AS n FROM page_registry").fetchone()["n"]
    console.print(
        f"Pages: {page_count}, snapshots: {snap_count}, existing page_registry rows: {reg}"
    )
    if dry_run:
        console.print("[yellow]Dry run - no backup or writes[/yellow]")
        console.print("Would backfill page_id + documents + page_versions from latest snapshots.")
        return 0

    if not settings.db_path().is_file():
        console.print("[red]No database found[/red]")
        return 1

    db_bak, vault_bak = _backup_paths(settings, backups)
    console.print(f"Backed up DB -> {db_bak}")
    if vault_bak:
        console.print(f"Backed up vault -> {vault_bak}")

    migrated = 0
    skipped = 0
    with store.connect() as conn:
        rows = conn.execute(
            """
            SELECT p.page_key, p.source_id, s.model_json
            FROM pages p
            JOIN snapshots s ON s.page_key = p.page_key
            WHERE s.id = (
                SELECT id FROM snapshots WHERE page_key = p.page_key ORDER BY id DESC LIMIT 1
            )
            """
        ).fetchall()

    run_id = store.start_run()
    for row in rows:
        model = json.loads(row["model_json"])
        doc = PageDocument.model_validate(model)
        if not doc.cdn_source:
            skipped += 1
            continue
        from apiripple.discovery.toc import DiscoveredPage

        page = DiscoveredPage(
            source_id=row["source_id"],
            api_name=doc.api_name,
            api_title=doc.api_title,
            doc_version=doc.doc_version,
            display_name=doc.display_name,
            url_path=doc.url_path,
            cdn_source=doc.cdn_source,
            portal_url=doc.portal_url,
            breadcrumb=list(doc.breadcrumb),
            url_path_chain=[doc.url_path] if doc.url_path else [],
        )
        pid = compute_page_id(page)
        doc.page_id = pid
        md = render_page_markdown(doc, first_seen=None, last_changed=None)
        rel = vault_relative_path(doc).as_posix()
        vid = persist_page_version(
            store,
            page_id=pid,
            page_key=row["page_key"],
            source_id=row["source_id"],
            doc=doc,
            run_id=run_id,
            markdown=md,
            note_path=rel,
        )
        if vid is not None:
            migrated += 1

    store.finish_run(
        run_id,
        status="success",
        pages_total=len(rows),
        pages_ok=migrated,
        pages_not_modified=skipped,
        pages_failed=0,
        summary={"migration": "v2", "versions_created": migrated, "skipped": skipped},
    )
    console.print(f"Migration complete: {migrated} versions created, {skipped} skipped")
    return 0
