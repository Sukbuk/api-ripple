from __future__ import annotations

from apiripple import envvars
from apiripple.serve_runtime import load_build_info

VALID_SHELLS = frozenset({"window", "browser"})


def resolve_shell(cli_value: str | None = None) -> str:
    """Resolve desktop shell: CLI, env, build default, then ``window``."""
    if cli_value is not None and cli_value.strip():
        value = cli_value.strip().lower()
        if value not in VALID_SHELLS:
            raise ValueError(f"Invalid shell {cli_value!r}; use window or browser")
        return value
    env = envvars.get("SHELL").strip().lower()
    if env in VALID_SHELLS:
        return env
    default = load_build_info().get("default_shell", "window").lower()
    if default in VALID_SHELLS:
        return default
    return "window"
