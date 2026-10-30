# 35: weave-shadcn plan: brand layer, tokens, components (1.2.0)

Status: **proposed** · Library: `weave-shadcn/` (`@adsk/weave-shadcn@1.1.0`, own git history, consumed by `web/` via `web/vendor/adsk-weave-shadcn-1.1.0.tgz`) · Builds on [v2/13-weave-shadcn-upstream.md](../v2/13-weave-shadcn-upstream.md)
Decision in scope: D-9. **weave-shadcn stays the default UI kit, and Autodesk HIG stays its default look.** APIRipple is a brand preset, not a fork.

## 1. Gap summary

| Need (from [34](34-ux-spec.md)) | weave 1.1.0 |
|-----------------------------|-------------|
| Brand accent other than HIG blue | **Missing.** `--primary` is fixed per scheme (`#0696d7`). |
| Near-black and pure-white surfaces | Missing; darkest is dark-gray (around `#2a2a2a`), and light-gray has grey chrome |
| Chart and severity tokens | Missing (`--diff-*` exists) |
| Collapsible nav groups with badges | Missing; `SidebarGroup` is a label |
| KPI strip, stat card, sparkline, chart | Missing; `recharts` is a dependency but isn't wrapped |
| Master list (searchable, status, counts) | Missing; closest is `ProjectAccountSwitcher` |
| Entity header | Missing |
| Activity/change feed | Missing |
| Risk and operation badges | Partial (Badge colour variants only) |
| Filter bar with chips | Partial (Chip and Select exist; no pattern) |
| Sortable list | Missing |
| Diff view, code block | App-side only (`web/src/ui/adapters/DiffView.tsx`) |
| HoverCard, Prose, closable Tabs | Missing (v2/13 items 4, 6 and 11) |
| Fonts shipped | Missing (v2/13 item 10) |
| RichText sanitized | **Not done**: `dangerouslySetInnerHTML` at `RichText.tsx:421` (v2/13 item 6) |

## 2. Work items

### W1 [High] Brand dimension

Add a third theme axis alongside scheme and density.

- **API:**
  - `ThemeProvider brand="hig" | "apiripple" | string` (default `"hig"`).
  - Sets `data-brand` on `<html>`, and `useTheme()` exposes `brand`.
  - `BRANDS` is added to `lib/constants.ts`.
  - `THEME_NAMES` is unchanged, so existing consumers aren't affected.
- **Tokens:** each brand defines a small, fixed set. The `@theme inline` block maps these to utilities.

  | Token | Purpose |
  |-------|---------|
  | `--brand` | Fill |
  | `--brand-foreground` | Text on the fill |
  | `--brand-strong` | Indicator or text that is AA on the current surface |
  | `--brand-muted` | Tinted background |
  | `--primary`, `--primary-hover`, `--ring`, `--sidebar-primary`, `--top-nav-accent` | Re-point to the brand tokens |
  | `--font-sans` | Optional |

- **`apiripple` preset:**

  | Token | Value | Contrast |
  |-------|-------|----------|
  | `--brand` | `#EEEF10` | — |
  | `--brand-foreground` | `#0B0B0C` | About 16:1 |
  | `--brand-strong` (dark schemes) | `#EEEF10` | About 16:1 on `#0B0B0C` |
  | `--brand-strong` (light schemes) | `#6B6A00` | About 5.7:1 on white |
  | `--brand-muted` | `color-mix(in oklab, #EEEF10 14%, transparent)` | — |

- **Rule (documented in `Theming.mdx`):** `--brand` is never used as a text colour. Use `--brand-strong` for text.
- **Verify:** a contrast unit test computes ratios for every brand × scheme pair (AA ≥ 4.5 text, ≥ 3 UI). A Storybook toolbar adds a brand switch. Visual snapshot of the TopNav and Sidebar in 2 brands × 4 schemes.

### W2 [Medium] ADSK Black and ADSK Light schemes

The owner named and confirmed these two schemes on 2026-10-26. They are a matched pair: the same structure and token set, with inverted ramps.

**ADSK Black** (`adsk-black`, dark):

- Three new classes: `.hig-adsk-black-{low,medium,high}`.
- **Surface ramp:** `#0B0B0C` (bg), `#111113`, `#161618` (card), `#1C1C1F`, `#26262A` (hover); border `#2A2A2E`.
- **Text:** `#F2F2F2`, muted `#9A9AA0` (≥ 4.5:1 on card).
- **Status colours** retuned for the deeper background.
**ADSK Light** (`adsk-light`, light):

- Three new classes: `.hig-adsk-light-{low,medium,high}`.
- **Surface ramp:** `#FFFFFF` (bg and card), `#F7F7F8`, `#F2F2F3` (panels), `#EBEBED` (hover); border `#E2E2E5`. It has white chrome rather than HIG light-gray's grey chrome, to match ADSK Black's flat look.
- **Text:** `#0B0B0C`, muted `#5C5C63` (≥ 4.5:1 on white).
- With the `apiripple` brand, the active indicator and accent text use `--brand-strong` `#6B6A00`. Yellow `#EEEF10` is used only as a fill with black text, for example the primary button.

**Both schemes:**

- `COLOR_SCHEMES` grows from 3 to 5 and `THEME_NAMES` from 9 to 15.
- The web theme menu lists ADSK Light and ADSK Black first, then the HIG schemes.
- An `isDark` flag is added per scheme, so OS-follow mode can pick ADSK Light or ADSK Black.

### W3 [Medium] Semantic tokens

- **Charts:** `--chart-1…8`, a categorical palette validated for colour-vision deficiency and given light and dark values; plus `--chart-grid` and `--chart-axis`.
- **Risk:** `--risk-breaking`, `--risk-potential`, `--risk-compatible`, `--risk-docs`, `--risk-unknown` (each with `-fg` and `-bg`).
- **Operation:** `--op-added`, `--op-modified`, `--op-removed`.
- **Status:** `--status-ok`, `-warn`, `-error`, `-idle`.
- Export them from `tokens.css`. `web/` switches from `/styles` to `tokens.css` plus `theme.css`; this finishes v2/13 §3.

### W4 [Medium] Primitives

| Component | Notes |
|-----------|-------|
| `Collapsible` | Radix; the dependency is already installed |
| `HoverCard` | Radix (v2/13 item 4) |
| `Tabs` `closable` and `dirty` | v2/13 item 11 |
| `Prose` | Typography for rendered Markdown (v2/13 item 6) |
| `CodeBlock` | Copy button; highlighting via a consumer-supplied function, so there's no highlighter dependency in the kit |
| `SortableList` | Pointer drag on a handle, plus keyboard (Space to grab, ↑/↓, Space to drop), with an `aria-live` announcement. No new dependency: native pointer events. |

### W5 [Medium] Sidebar upgrades

- `SidebarGroup collapsible defaultOpen` with a persisted-state callback.
- `SidebarNavItem badge` (count or dot).
- Nested items, and an `active` indicator bar using `--brand-strong`.
- An icon-only collapsed mode with tooltips (exists; check it with groups).

### W6 [Medium] Composite components

| Component | Spec |
|-----------|------|
| `MasterList` | Header (title and add action), optional `Select` scope, `SearchInput`, virtualized rows (icon, title, subtitle, trailing count or status), selection with the brand edge, `aria-activedescendant` keyboard nav |
| `EntityHeader` | Icon tile, title, status pill, description, tag chips with "+N more", actions slot |
| `StatCard` / `KpiStrip` | Label, value, sub-value (for example "2 hours ago"), optional delta (↑/↓ with sign and text, not colour only) and optional `Sparkline`. `KpiStrip` lays out cells with dividers and wraps responsively. |
| `Sparkline` | Plain SVG with no chart dependency; `aria-label` summary |
| `ActivityFeed` | Rows with leading badge(s), title, monospace meta line (`POST /path`), relative `Timestamp`, chevron link; grouping header; empty state |
| `RiskBadge` / `OperationBadge` | Icon plus text, using the W3 tokens |
| `FilterBar` | Facets as `Combobox`/`Select`, active-filter `Chip`s with remove, "Clear all", result count |
| `DiffView` | Move from `web/src/ui/adapters/DiffView.tsx`: unified, side-by-side and semantic modes, using `--diff-*` tokens |
| `GraphLegend` | Swatch and label list, with toggles to filter types |

### W7 [Low] Charts entry point

- `@adsk/weave-shadcn/charts` subpath: thin `AreaChart`, `BarChart` and `DonutChart` wrappers over the existing `recharts` dependency, themed by `--chart-*`.
- Tooltips work from the keyboard, with a table fallback for screen readers.
- It is **a separate entry** so the core bundle doesn't grow. If `recharts` isn't wanted, delete it (v2/13 hygiene) and keep only `Sparkline`.

### W8 [High] Debts carried from v2/13

- **Sanitize `RichText` HTML** (DOMPurify or an equivalent allowlist). This is a security issue.
- Ship the fonts in `dist/fonts`, subject to the Artifakt licence check, or document a system-font fallback.
- Remove `weave-shadcn.zip` (10.8 MB) and unused dependencies.
- Fix the README variant count.
- TreeView keyboard navigation (Home, End, ↑/↓, ←/→) and `renderActions`.

## 3. Release and consumption

- **weave 1.2.0** (minor, additive): W1–W6 and W8; W7 if accepted. Record it in the CHANGELOG with a migration note: "no breaking changes; `brand` defaults to `hig`".
- Add Storybook stories for every new component in 2 brands × light and dark schemes, with axe checks enabled.
- `npm run deploy:local` produces the tarball. Update `web/vendor/` and `web/package.json`. Delete the app-side duplicates (`DiffView` adapter, custom filter rows, `components/layout/Resizable.tsx` once W-Resizable lands).
- **Verify in the app**, not only in Storybook: the TreeView padding lesson (2026-10-21) applies. Run Playwright screenshots of the shell in `apiripple` × `adsk-black`, `adsk-light`, `light-gray`, `dark-blue`.

## 4. Effort

| Items | Effort |
|-------|--------|
| W1 + W2 + W3 | L (≈3 d) |
| W4 + W5 | M (≈2 d) |
| W6 | L (≈4 d) |
| W7 | S |
| W8 | M |
| **Total** | **≈11 d** |

W1–W3 is scheduled in A1, and W4–W8 in A4 ([36](36-roadmap.md)).
