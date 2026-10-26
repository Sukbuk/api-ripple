# 17 — UI/UX Polish Overhaul

Date: 2026-10-19 · Status: **in progress**  
Scope: layout system, Vault workspace (panes, CRUD, CM6 editor), Graph Explorer (Cytoscape), Settings redesign, cross-app spacing.  
Builds on: [16-vault-ui-enhancement.md](16-vault-ui-enhancement.md) (V0/V1 done), [12-ui-ux-spec.md](12-ui-ux-spec.md).

## Decisions (confirmed)

- Graph canvas: **Cytoscape.js** + `cytoscape-fcose`; remove `@neo4j-nvl/*`.
- Editor: **CodeMirror 6** with Obsidian-style live preview; protected generated region.
- Vault: full CRUD, trash + undo; desktop-first (min 768px).
- Spacing: density-aware CSS variables on `html[data-density]`.

## Phases

| Phase | Focus | Exit |
|-------|--------|------|
| P0 | `.gitignore` fix, spacing tokens, layout primitives, baseline screenshots | Vault sources tracked; primitives exported |
| P1 | Vault panes + CRUD API/UI | Playwright create/rename/delete/undo |
| P2 | CM6 + reader polish + save/conflict UX | Protected region not editable; Ctrl+S |
| P3 | Graph backend enrichments + Cytoscape canvas + grouping | Zoom/fit/group; SQLite expand fallback |
| P4 | Settings vertical nav + dirty save bar | zod validation; editor prefs complete |
| P5 | Cross-app pass + verification gate | pytest + vitest + Playwright + axe |

## API additions (Vault CRUD)

See doc 16 §5 V2.6: `POST/PATCH/DELETE /api/vault/file`, `POST/DELETE /api/vault/folder`, trash restore.

## API additions (Graph)

Nodes include `api_id`, `api_title`, `category`, `note_path` where known; `POST /api/graph/expand` works on SQLite fallback.

## Component map

```
web/src/components/layout/   Panel, PanelHeader, Toolbar, SectionHeader, FormSection, EmptyState, InlineMeta
web/src/ui/adapters/         GraphCanvas.tsx, MarkdownEditor (CM6)
web/src/features/vault/      explorer/, editor/, inspector/, hooks/
```

Track implementation checkboxes in `docs/tasks/todo.md` (section “UI polish doc 17”).
