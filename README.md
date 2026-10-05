# tas-sync

Weekly sync of [Autodesk Platform Services](https://aps.autodesk.com/developer/documentation) API documentation into an Obsidian knowledge vault, with semantic change detection.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
tas-sync doctor
tas-sync run --source oauth_v2
tas-sync run
```

## Docker

```bash
docker compose -f docker/docker-compose.yml up -d
```

See [docs/plan/SPEC.md](docs/plan/SPEC.md) for architecture and configuration.
