# v6 P0.0 verification pass

Date: 2026-11-02 · Scope: close unfinished audits from [50-second-opinion.md](50-second-opinion.md) §2.2

## Frontend flows (confirm in PR2 e2e)

- [ ] From **Today**, reach Library, Sources, Explore, Settings in at most two navigation steps
- [ ] Inbox keyboard: j/k/s/r/d without firing inside dropdowns (regression in `inbox.journey.spec.ts`)
- [ ] History tab shows baseline rows with `include_baseline=true`

## Capability gaps (code read)

- [x] Baseline flag on `changes.is_baseline` with History opt-in
- [x] Passage evidence API `GET /api/inbox/{id}/evidence`
- [ ] Customer manifest and tiers (PR3)
- [ ] Customer brief engine (PR4)

## Accessibility

- [ ] axe clean on Today, Library, Sources after PR2 (`a11y.smoke.spec.ts`)

## Sign-off

Record CI run links in `docs/tasks/todo.md` per phase; do not tick v6 boxes without a link.
