# Lessons

## 2026-10-14 — P0–P5 shipped "done" while the product was broken
- **Pattern:** phases were marked complete from plan checklists and unit tests; the vault and UI were never exercised end to end (second sync emptied 70% of notes; every route crashed).
- **Rule:** a phase is done only when (1) a two-run golden vault test passes and (2) a Playwright smoke loads every route with no console errors. Inspect real output files, not just test counts.
- **Rule:** never type a dependency as `any` (`declare module`) or return untyped `dict`s across the API seam — contract drift (`completed` vs `success`) hides there.
- **Rule:** a "fix" that re-renders from a lossy snapshot is not a fix; check what the snapshot omits.
- **Rule:** destructive filesystem operations (`rmtree`) must be scoped to what the current run owns and covers.
