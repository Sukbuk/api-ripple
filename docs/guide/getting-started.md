# Getting started

Goal: from a clean machine to a first synced source in about 10 minutes.

## Desktop (recommended)

Download and install the app — no Python or Git required. Follow **[Install](install.md)** for Windows and macOS steps, SmartScreen / Gatekeeper notes, and where data is stored.

After install:

1. On **Today**, use **Get started** to pick a few APS sources (not every family at once).
2. Optional: **Settings → Vault** to point Obsidian at the vault folder.
3. **Settings → Schedule** — weekly sync is on by default on new workspaces.
4. Run **Sync** from the job tray or **Sources**. The first sync records baselines; **Today** shows real changes from the second sync onward.

See **[Concepts](concepts.md)** for domains, sources, and connectors.

## Browser / developer mode

For contributors and advanced users running from a checkout, see **[CONTRIBUTING.md](../../CONTRIBUTING.md)** (`pip install -e .`, `apiripple serve --open`, web build).