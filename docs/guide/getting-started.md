# Getting started

Goal: from a clean machine to a first synced source in 10 minutes.

## Install

You need Python 3.11 or later and Git.

```text
git clone <repo-url> apiripple
cd apiripple
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS and Linux
pip install -e .
```

## Create a workspace

```text
apiripple init --workspace ./apiripple-workspace
```

This creates `config/`, `data/` and `vault/`. Point `vault/` at an Obsidian vault if you use one.

## Start the app

```text
apiripple serve --open
```

The dashboard opens at `http://127.0.0.1:8765/`. It binds to loopback only; binding elsewhere needs
`APIRIPPLE_API_TOKEN`.

## Add a first source

1. Open **Domains**, then **Add domain**. Give it a name and a vault folder.
2. Open the domain, then **Add source**. Pick a connector (see [Connectors](adapters.md)).
3. Run **Check**. Tick each host you allow the app to contact. Nothing is fetched from a host you
   did not tick.
4. Enable the source and choose **Sync now**.

The first sync writes one Markdown note per document into the domain folder of your vault.

## Check it worked

- **Runs** shows the run with status `success`.
- **Library** shows the notes.
- After a second sync, **Inbox** lists what changed since the first.

From the command line: `apiripple status`, and `apiripple run -s <source-id>` for one source.
