# Operations

## Where data lives

| Item | Location |
|------|----------|
| Settings and sources | `<workspace>/config/` |
| SQLite database, raw pages, backups | `<workspace>/data/` |
| Notes | `<workspace>/vault/` (or the vault path you set) |

`apiripple workspace migrate` moves an older `tas-sync` workspace. It starts with a dry run, copies,
verifies, and renames the original aside. It deletes nothing.

## Backup and restore

```text
apiripple db backup --dest backup.tar.gz
apiripple db restore backup.tar.gz
```

Restore replaces the workspace unless you pass `--merge`. Migrations also take a copy of the
database in `data/backups/` before they run.

## Upgrade and rollback

1. Stop the app.
2. Run `apiripple db backup`.
3. `pip install -U` the new version and start it. Migrations run on start and refuse to continue if
   an applied migration file was edited.

To roll back, install the earlier version and run `apiripple db restore` with the backup from step 2.

## Scheduling

One scheduler runs inside `apiripple serve`. Schedules inherit from source, then domain, then global.
`apiripple schedule install` keeps `serve --headless` alive at login. A second `serve` on the same
workspace does not schedule.

## Measuring change quality

`python -m apiripple.intel.metrics tests/fixtures/intel` runs 30 labelled events and prints
accuracy, false Breaking count (target 0), duplicates and watchlist precision and recall. CI fails
below `baseline.json`.
