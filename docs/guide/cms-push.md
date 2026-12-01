# Push data to the CMS (the pipeline control center)

APIRipple can push the machine-sourced documentation it syncs — endpoints, scopes, the portal page
index, freshness and the change feed — into the **aps-platform-solutions** CMS, from a **Pipeline** page.

It does this by driving a companion tool, **aps-hydration**, which is the only code that reads the
store into a versioned bundle, verifies it, and writes it into the CMS. APIRipple is the control plane:
it decides when, shows the state, and keeps the history. The push writes only the CMS's
`data/generated/` directory; you review the diff and commit it yourself.

The feature is **off by default**. Turn it on in **Settings → CMS push**.

## One-time setup

In **Settings → CMS push**:

1. **Enable the Pipeline page.**
2. **aps-hydration repo path** — the checkout that contains `src/cli.mjs`.
3. **CMS repo path** — the aps-platform-solutions checkout (it has `content/apis/` and `data/generated/`).
4. **Node path** (optional) — a specific Node 22.5+ binary. Leave empty to use `node` on your PATH.

Click **Save**, then **Test connection**. A healthy result means the tool was found and speaks a
protocol this build understands.

Node 22.5 or newer is required, because producing the bundle uses Node's built-in SQLite.

## The weekly flow

On the **Pipeline** page:

1. **Preview an update.** APIRipple runs the tool to read the store, build a bundle, verify it, and
   compute the diff against the CMS. Nothing is written to the CMS yet.
2. **Review.** The preview shows the files that would change, the upstream changes grouped by risk
   (with the potentially breaking ones listed), and anything that needs a human — new APS APIs it does
   not recognise, mappings that no longer resolve, and CMS records with no source.
3. **Push.** If the preview has potentially breaking changes or unrecognised sources, you must tick an
   acknowledgement first. The push writes only `data/generated/` in the CMS working tree.
4. **Commit.** In the CMS, run `git diff data/generated/`, then commit it as a pull request.

## What makes a push safe

- **What you reviewed is what you push.** A push re-verifies the bundle and refuses if the bundle or
  the CMS has changed since the preview. If that happens, run a fresh preview.
- **Only `data/generated/`.** The tool never writes editorial content, and APIRipple never writes the
  CMS itself.
- **Every attempt is recorded.** The **History** tab lists each preview and push — including refused
  and cancelled ones — with the bundle run, files changed, and whether breaking changes were
  acknowledged.
- **One at a time.** A preview or push waits for any running sync, and APIRipple runs only one at once.

## Troubleshooting

- **"The CMS push feature is off"** — enable it in Settings → CMS push.
- **Health shows a tool mismatch** — the aps-hydration tool is a different protocol version than this
  build; update whichever is older.
- **A push was refused** — the CMS or the bundle moved since the preview. Run a new preview and review
  the new diff.
- **Node not found** — install Node 22.5+ or set the Node path in Settings.

Automation (a scheduled push) and the deeper design are described in the aps-hydration repo's
`docs/plan/05-control-center.md`.
