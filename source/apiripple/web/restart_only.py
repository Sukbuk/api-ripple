from __future__ import annotations

# Settings that must not change at runtime via the API (SEC-2, PLAT-10).
RESTART_ONLY_FIELDS = frozenset(
    {
        "ui_bind_host",
        "config_dir",
        "data_dir",
        "staging_dir",
        "neo4j_uri",
        "user_agent",
    }
)

# Writable via dashboard PUT but take effect only after restart (U5).
RESTART_DEFERRED_FIELDS = frozenset({"vault_dir"})
