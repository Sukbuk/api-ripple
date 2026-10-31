# Review workflow

Open **Inbox**. Rows are ordered by: unreviewed in the selected watchlist, then Breaking and May
break, then saved, then newest.

| Key | Action |
|-----|--------|
| `j` / `k` | Next and previous change |
| `s` | Save |
| `r` | Mark reviewed |
| `d` | Dismiss (reason: irrelevant) |
| `i` | Create an insight note |
| `o` | Open the source page |

Every action can be undone with **Undo**. The API needs a reason to dismiss: boilerplate, irrelevant,
duplicate or needs evidence.

- **Evidence**: the detail pane shows a diff of the two stored versions. Rows recorded before
  version links existed show "Evidence unavailable"; the earlier text is never rebuilt.
- **Mute**: hides a page, entity or rule for 1 to 365 days. A mute always has an expiry and can be
  removed at any time.
- **Watchlists**: `POST /api/watchlists` with rules such as
  `{"path_prefixes": ["/data/v1"], "risks": ["breaking", "potential_breaking"]}`. The unread count is
  the number of new matching changes since you last viewed the list.
- **Insights**: create from a change. The note lands in `<domain folder>/_Insights/`. "Reviewed"
  means you checked the source and the wording; it is not approval or verification of customer
  impact.
- **Brief**: `POST /api/briefs` with change ids returns one Markdown file. It works offline.
- **Notifications**: event `changes.breaking` fires for Breaking and May break. A rule can be tied to
  a watchlist so it only fires for matches. Also `source.stale` (an enabled source has had no
  successful run for 72 hours) and `digest.weekly` (one per ISO week, only when something changed). The
  scheduler checks both once a day. Channels: in-app, signed webhook, Teams incoming
  webhook. Payloads carry change ids, risk, basis and an evidence link, never note content.
