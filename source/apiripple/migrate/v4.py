"""``apiripple migrate v4``: registry migration with verification (docs/plan/v4/32 section 9).

Dry run: copy the database to a scratch folder, apply migration 007 and the APS import there,
verify, and print counts. The real database is not touched. Apply: the same steps on the real
database after the migration runner's automatic backup.

Any page that no longer maps to a registry source, any note path that falls outside its source's
folder, or any change to the ``page_id``/``note_path`` fingerprint blocks the migration.
"""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from rich.table import Table

from apiripple.config import get_settings, load_sources
from apiripple.console_io import cli_console
from apiripple.registry.importer import APS_DOMAIN_ID, APS_VAULT_FOLDER, import_aps_sources
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store
from apiripple.web.scheduler import seed_default_schedule_on_store

console = cli_console()


@dataclass
class V4Report:
    domains_created: int = 0
    sources_created: int = 0
    sources_existing: int = 0
    collisions: list[str] = field(default_factory=list)
    pages: int = 0
    unmatched_sources: list[str] = field(default_factory=list)
    outside_folder: list[str] = field(default_factory=list)
    fingerprint_before: str = ""
    fingerprint_after: str = ""

    @property
    def blockers(self) -> list[str]:
        out: list[str] = []
        if self.collisions:
            out.append(f"{len(self.collisions)} folder clashes: {self.collisions[:5]}")
        if self.unmatched_sources:
            out.append(f"pages for unknown sources: {self.unmatched_sources[:5]}")
        if self.outside_folder:
            out.append(f"{len(self.outside_folder)} note paths outside their source folder")
        if self.fingerprint_before != self.fingerprint_after:
            out.append("page_id/note_path fingerprint changed")
        return out


def fingerprint(db_path: Path) -> str:
    """Hash of every ``(page_id, note_path)`` in ``page_registry``."""
    digest = hashlib.sha256()
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT page_id, COALESCE(note_path, '') FROM page_registry ORDER BY page_id, page_key"
        )
        for page_id, note_path in rows:
            digest.update(f"{page_id}\0{note_path}\n".encode())
    finally:
        conn.close()
    return digest.hexdigest()


def _verify(store: Store, report: V4Report) -> None:
    repo = RegistryRepo(store)
    subfolders = {s["id"]: s["vault_subfolder"] for s in repo.list_sources(include_archived=True)}
    with store.connect() as conn:
        rows = conn.execute("SELECT page_id, source_id, note_path FROM page_registry").fetchall()
    report.pages = len(rows)
    unknown: set[str] = set()
    for row in rows:
        source_id = row["source_id"]
        if source_id not in subfolders:
            unknown.add(source_id)
            continue
        note = row["note_path"]
        if note and not note.startswith(f"{APS_VAULT_FOLDER}/{subfolders[source_id]}/"):
            report.outside_folder.append(f"{row['page_id']} -> {note}")
    report.unmatched_sources = sorted(unknown)


def _migrate(db_path: Path, report: V4Report, *, dry_run: bool) -> None:
    store = Store(db_path)
    store.init_schema()
    seed_default_schedule_on_store(store)
    result = import_aps_sources(store, load_sources(), dry_run=False)
    report.domains_created = int(result.domain_created)
    report.sources_created = len(result.created)
    report.sources_existing = len(result.existing)
    report.collisions = result.collisions
    report.fingerprint_after = fingerprint(db_path)
    _verify(store, report)
    if not dry_run and RegistryRepo(store).get_domain(APS_DOMAIN_ID) is None:
        report.collisions.append("aps domain missing after import")


def run_migration_v4(*, dry_run: bool = True) -> int:
    settings = get_settings()
    real_db = settings.db_path()
    if not real_db.is_file():
        console.print(f"[red]No database at {real_db}[/red]")
        return 1
    report = V4Report(fingerprint_before=fingerprint(real_db))
    if dry_run:
        with tempfile.TemporaryDirectory(prefix="apiripple-v4-") as scratch:
            copy = Path(scratch) / real_db.name
            shutil.copy2(real_db, copy)
            _migrate(copy, report, dry_run=True)
    else:
        _migrate(real_db, report, dry_run=False)
    _print(report, dry_run)
    if report.blockers:
        for blocker in report.blockers:
            console.print(f"[red]Blocked:[/red] {blocker}")
        if not dry_run:
            console.print("A backup was written to the data folder's backups directory.")
        return 1
    console.print("[green]Verified.[/green]" + (" Re-run with --apply." if dry_run else ""))
    return 0


def _print(report: V4Report, dry_run: bool) -> None:
    table = Table(title="migrate v4 " + ("(dry run, on a copy)" if dry_run else "(applied)"))
    table.add_column("Check")
    table.add_column("Value")
    table.add_row("domains created", str(report.domains_created))
    table.add_row("sources created", str(report.sources_created))
    table.add_row("sources already present", str(report.sources_existing))
    table.add_row("folder collisions", str(len(report.collisions)))
    table.add_row("pages checked", str(report.pages))
    table.add_row("pages for unknown sources", str(len(report.unmatched_sources)))
    table.add_row("note paths outside source folder", str(len(report.outside_folder)))
    table.add_row("fingerprint before", report.fingerprint_before[:16])
    table.add_row("fingerprint after", report.fingerprint_after[:16])
    console.print(table)
