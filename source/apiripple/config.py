from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic.fields import FieldInfo
from pydantic_settings import (
    BaseSettings,
    DotEnvSettingsSource,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from apiripple import envvars
from apiripple.brand import ENV_PREFIX, LEGACY_ENV_PREFIX, user_agent


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    return here.parents[2]


def is_dev_checkout() -> bool:
    """True when running from a source tree (``pyproject.toml`` found walking up)."""
    return (_repo_root() / "pyproject.toml").is_file()


def _workspace_config_dir() -> Path:
    config_dir = envvars.get("CONFIG_DIR").strip()
    if config_dir:
        return Path(config_dir)
    from apiripple.workspace import user_workspace_root

    return user_workspace_root() / "config"


def _dotenv_path() -> Path:
    if is_dev_checkout():
        return _repo_root() / ".env"
    return _workspace_config_dir() / ".env"


def _default_settings_yaml_path() -> Path:
    if is_dev_checkout():
        return _repo_root() / "config" / "settings.yaml"
    return _workspace_config_dir() / "settings.yaml"


class YamlSettingsSource(PydanticBaseSettingsSource):
    def __init__(self, settings_cls: type[BaseSettings], yaml_path: Path) -> None:
        super().__init__(settings_cls)
        self.yaml_path = yaml_path

    def get_field_value(self, field: FieldInfo, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:

        config_dir = envvars.get("CONFIG_DIR") or None
        path = (Path(config_dir) / "settings.yaml") if config_dir else self.yaml_path
        if not path.is_file():
            return {}
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if v is not None}


class _LegacyEnvSource(EnvSettingsSource):
    """Reads the deprecated ``TAS_*`` variables after the ``APIRIPPLE_*`` ones (BR-4)."""

    def __init__(self, settings_cls: type[BaseSettings]) -> None:
        super().__init__(settings_cls, env_prefix=LEGACY_ENV_PREFIX)


class _LegacyDotEnvSource(DotEnvSettingsSource):
    def __init__(self, settings_cls: type[BaseSettings]) -> None:
        super().__init__(settings_cls, env_file=_dotenv_path(), env_prefix=LEGACY_ENV_PREFIX)


class SourceConfig(BaseModel):
    id: str
    title: str
    enabled: bool = True
    scope: dict[str, Any] | None = None


class SourcesFile(BaseModel):
    toc_base_url: str
    page_base_url: str
    portal_base_url: str
    sources: list[SourceConfig]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_file=_dotenv_path(),
        extra="ignore",
    )

    repo_root: Path = Field(default_factory=_repo_root)
    config_dir: Path | None = None
    data_dir: Path | None = None
    vault_dir: Path | None = None
    staging_dir: Path | None = None

    max_concurrency: int = 8
    requests_per_second: float = 4.0
    max_retries: int = 5
    success_threshold: float = 0.95
    # Source runs started together. Each source has its own rate limiter, so a value above 1
    # multiplies the request rate until a shared per-host limiter lands.
    max_concurrent_sources: int = Field(default=1, ge=1, le=8)
    # Opt-in APS hook: GitHub release, npm and OpenAPI-file digests added to the run digest.
    aps_sdk_tracking: bool = False
    # Optional contract analysis for OpenAPI sources. Empty means look for `oasdiff` on PATH.
    oasdiff_path: str = ""
    # Seeds the global schedule on a fresh install (5-field cron); empty leaves it disabled.
    schedule_cron: str = ""
    # Time zone the global cron is read in. Empty means this machine's zone.
    schedule_tz: str = ""
    user_agent: str = Field(default_factory=user_agent)

    graph_rebuild_after_run: bool = False
    sdk_member_limit: int = 500

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str | None = None
    neo4j_database: str = "neo4j"
    neo4j_auto_sync: bool = True

    ui_bind_host: str = "127.0.0.1"

    feature_graph: bool = True
    feature_neo4j: bool = False
    feature_ai: bool = False
    feature_experimental: bool = False
    feature_coaching_decks: bool = False
    feature_discovery: bool = False
    feature_cms_push: bool = False

    # CMS push (the pipeline control center). These point at *foreign* repos, so they are plain
    # strings validated by apiripple.cms.settings_validate, never *_dir path-safety fields.
    hydration_repo_path: str = ""
    cms_repo_path: str = ""
    # A specific Node 22.5+ binary; empty means look up `node` on PATH.
    node_path: str = ""

    # off | claude_cli | anthropic_api — see docs/guide/ai-providers.md
    ai_provider: str = "off"
    ai_model: str = ""
    claude_cli_path: str = ""
    ai_disclosure_acknowledged: bool = False
    ai_cli_visible_on_failure: bool = False

    job_log_retention_days: int = 14

    github_token: str | None = None

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        yaml_path = _default_settings_yaml_path()
        return (
            init_settings,
            env_settings,
            _LegacyEnvSource(settings_cls),
            dotenv_settings,
            _LegacyDotEnvSource(settings_cls),
            YamlSettingsSource(settings_cls, yaml_path),
            file_secret_settings,
        )

    def resolved_config_dir(self) -> Path:
        if self.config_dir is not None:
            return self.config_dir
        from apiripple.workspace import default_paths

        return default_paths(self)["config"]

    def resolved_data_dir(self) -> Path:
        if self.data_dir is not None:
            return self.data_dir
        from apiripple.workspace import default_paths

        return default_paths(self)["data"]

    def resolved_vault_dir(self) -> Path:
        if self.vault_dir is not None:
            return self.vault_dir
        from apiripple.workspace import default_paths

        return default_paths(self)["vault"]

    def resolved_staging_dir(self) -> Path:
        if self.staging_dir is not None:
            return self.staging_dir
        from apiripple.workspace import default_paths

        return default_paths(self)["staging"]

    def db_path(self) -> Path:
        return self.resolved_data_dir() / "state.db"

    def raw_html_dir(self) -> Path:
        return self.resolved_data_dir() / "raw"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def clear_settings_cache() -> None:
    get_settings.cache_clear()


def load_sources(settings: Settings | None = None) -> SourcesFile:
    settings = settings or get_settings()
    path = settings.resolved_config_dir() / "sources.yaml"
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    return SourcesFile.model_validate(data)


def save_sources(sf: SourcesFile, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    path = settings.resolved_config_dir() / "sources.yaml"
    payload = sf.model_dump(mode="json")
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


def enabled_sources(settings: Settings | None = None) -> list[SourceConfig]:
    sf = load_sources(settings)
    return [s for s in sf.sources if s.enabled]
