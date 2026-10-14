# 13 — weave-shadcn Upstream Fixes & Consumption

Status: proposed · Decision (2026-10-14): **fix upstream** (`weave-shadcn/`, remote `github.com/Sukbuk/weave-shadcn`) and publish a versioned tarball; app-specific components stay in `web/src/ui` as token-themed adapters.

## 1. Problems found (from audit)
| # | Problem | Impact on tas-sync |
|---|---|---|
| W1 | `build` = `tsc && vite build`; Vite `emptyOutDir` deletes the emitted `.d.ts`; `types` points at a missing file | web shims `declare module` → all imports `any`; hid the `Banner` props bug |
| W2 | `dist` is stale (Oct 7) vs uncommitted `Sidebar.tsx` fix (Oct 9: `SidebarNavItem` `onClick`) | mobile nav click composition broken |
| W3 | `Resizable` is a native rewrite: ignores `defaultSize/minSize/maxSize`, hardcoded 5 % min, no keyboard, nested groups break (deep `querySelectorAll`) | 3-pane vault/graph layouts impossible |
| W4 | `TreeView`: 40 px rows, only ←/→ keys, no virtualisation/DnD/context menu/rename | unusable for 6k-file tree |
| W5 | No `ContextMenu`, `AlertDialog`, `ScrollArea`, `HoverCard`, `Kbd`, `CodeBlock` (Radix deps installed but unwrapped) | tree/tab menus, destructive confirms, shortcut hints |
| W6 | No prose/markdown typography; `RichText` uses `prose` classes without the typography plugin and **unsanitised** `dangerouslySetInnerHTML` | preview styling; XSS risk if reused |
| W7 | No `.dark` class / `color-scheme` on dark themes | Tailwind `dark:` and third-party (CodeMirror) can't follow the selected theme |
| W8 | Compiled CSS includes Tailwind preflight; `@theme inline` mapping not exported | consumer re-runs Tailwind → duplicate preflight, missing utilities, `[var(--…)]` everywhere, `font-mono` ≠ Source Code Pro |
| W9 | Fonts referenced at `/fonts/ArtifaktElement-*.woff2` but not shipped; mono font has no `@font-face` | 404s, Arial fallback |
| W10 | `Tabs` canvas variant has no close/dirty affordance | document tabs |
| W11 | No diff/status-background tokens (only solid `--success`/`--destructive`) | diff viewer colours |
| W12 | Unused deps (radix toast/menubar/collapsible…, recharts); broken sample (`adsk-weave-shadcn-0.1.0.tgz` missing); 10.8 MB `weave-shadcn.zip` at root | hygiene |

## 2. Upstream work items (release `1.1.0`)
1. **Types**: `vite build` with `emptyOutDir:false` *or* `vite-plugin-dts`; CI asserts `dist/index.d.ts` exists and a consumer fixture typechecks.
2. **Commit + rebuild** the Sidebar fix; add CHANGELOG; semver tags.
3. **Resizable**: re-base on `react-resizable-panels` (shadcn standard API) — honours sizes, keyboard resize, nesting, `autoSaveId` persistence.
4. **New wrappers**: `ContextMenu`, `AlertDialog`, `ScrollArea`, `HoverCard`, `Kbd`, `CodeBlock` (mono, copy button, optional language label) — styled with existing `--menu-*`, `--tooltip-*` tokens.
5. **TreeView**: roving tabindex with ↑↓←→/Home/End/type-ahead, density-aware row height (`--treeview-row-height`), `renderActions`/`onContextMenu` props. (Virtualised large-tree use stays in the app adapter.)
6. **`Prose`** component + `.weave-prose` CSS: headings, lists, tables, code, blockquote, callouts (info/warning/danger/tip), task lists, hr, images — mapped to weave type scale and tokens; `RichText` sanitises with DOMPurify.
7. **Theme**: `ThemeProvider` toggles `.dark` and `color-scheme: dark|light` on `<html>` for dark themes; expose `useTheme().isDark` (exists) in docs for third-party theming.
8. **Tokens**: `--diff-add-bg`, `--diff-add-fg`, `--diff-add-word-bg`, `--diff-del-bg`, `--diff-del-fg`, `--diff-del-word-bg`, `--diff-gutter`, `--editor-readonly-bg`, `--editor-selection` for light/dark/blue × densities (derive from `--success`/`--destructive` via `color-mix`, verify ≥ 3:1 for word highlights).
9. **CSS exports**: `@adsk/weave-shadcn/styles` (as today), `@adsk/weave-shadcn/tokens.css` (variables only, no preflight), `@adsk/weave-shadcn/theme.css` (`@theme inline` mapping for consumer Tailwind v4).
10. **Fonts**: ship Artifakt woff2 under `dist/fonts` with relative URLs (licence permitting — confirm with brand team) or document the consumer path; add `@font-face` for Source Code Pro or set mono stack to a system mono.
11. **Tabs**: `closable`, `dirty` props for canvas variant.
12. **Hygiene**: drop unused deps, fix sample, remove root zip, add Storybook stories for all new pieces.

## 3. Consumption in tas-sync
- `web/vendor/adsk-weave-shadcn-1.1.0.tgz` committed (dir already exists, empty); `"@adsk/weave-shadcn": "file:vendor/adsk-weave-shadcn-1.1.0.tgz"` → clean clone, CI and Docker build without the sibling repo. Upgrade = drop new tarball + bump.
- Remove `declare module "@adsk/weave-shadcn"`; remove `legacy-peer-deps`; add Vite `resolve.dedupe: ["react","react-dom"]`.
- `index.css`: `@import "tailwindcss"` (once) + `@import "@adsk/weave-shadcn/tokens.css"` + `@import "@adsk/weave-shadcn/theme.css"`; delete the mismatched `"Artifakt Element"` override.
- Fallback while 1.1.0 is in progress: app adapters may wrap Radix/`react-resizable-panels` directly with the same API, then swap imports when upstream lands (tracked per item in `docs/tasks/todo.md`).
