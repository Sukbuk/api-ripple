from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    return here.parents[2]


class SourceConfig(BaseModel):
    id: str
    title: str
    enabled: bool = True


class SourcesFile(BaseModel):
    toc_base_url: str
    page_base_url: str
    portal_base_url: str
    sources: list[SourceConfig]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TAS_",
        env_file=".env",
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
    user_agent: str = "tas-sync/0.1 (+https://github.com/local/tas-sync)"

    github_token: str | None = None

    def resolved_config_dir(self) -> Path:
        return self.config_dir or (self.repo_root / "config")

    def resolved_data_dir(self) -> Path:
        return self.data_dir or (self.repo_root / "data")

    def resolved_vault_dir(self) -> Path:
        return self.vault_dir or (self.repo_root / "vault")

    def resolved_staging_dir(self) -> Path:
        return self.staging_dir or (self.repo_root / "staging")

    def db_path(self) -> Path:
        return self.resolved_data_dir() / "state.db"

    def raw_html_dir(self) -> Path:
        return self.resolved_data_dir() / "raw"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_sources(settings: Settings | None = None) -> SourcesFile:
    settings = settings or get_settings()
    path = settings.resolved_config_dir() / "sources.yaml"
    with path.open(encoding="utf-8") as f:
        data: dict[str, Any] = yaml.safe_load(f)
    return SourcesFile.model_validate(data)


def enabled_sources(settings: Settings | None = None) -> list[SourceConfig]:
    sf = load_sources(settings)
    return [s for s in sf.sources if s.enabled]
