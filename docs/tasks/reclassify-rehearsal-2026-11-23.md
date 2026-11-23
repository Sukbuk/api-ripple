# T2 reclassify rehearsal (2026-11-23)

Read-only dry-run on the owner workspace DB (`data/state.db`):

| Metric | Before | After (projected) |
|--------|--------|-------------------|
| Baseline rows | 66,478 | 77,648 |
| Visible (non-baseline) | 13,314 | 2,144 |

Rule counts (non-baseline rows matched):

| Rule | Count |
|------|------:|
| `prose_without_evidence` | 7,913 |
| `parser_bump_runs_no_evidence` | 9,735 |
| `combined_unique` | 11,170 |
| `origin_tool_parser` | 0 |
| `reparse_runs` | 0 |
| `legacy_unclassified` | 0 |

Applied the same logic on a **copy** of `state.db` (`APIRIPPLE_DATA_DIR` temp dir, `--apply --no-backup`):

| Metric | Before | After |
|--------|--------|-------|
| Baseline rows | 66,478 | 78,014 |
| Visible (non-baseline) | 13,314 | 1,778 |
| `migration_011_applied` | — | 366 |

**Owner:** run `apiripple db reclassify` (dry-run), then `apiripple db reclassify --apply` on a filesystem backup of `data/` before touching the live workspace. Reversible with `UPDATE changes SET is_baseline = 0 WHERE …` only if needed (prefer restore from backup).