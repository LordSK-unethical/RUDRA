"""Centralised configuration: YAML defaults + environment overrides.

Precedence (highest first): environment variables (``RUDRA_*``) > explicit
YAML file (``RUDRA_CONFIG_FILE``) > ``config/base.yaml`` (if found) > built-in
defaults. ``mode`` is restricted to ``simulation`` in this foundation — any
other value is a configuration error, by design.
"""

from __future__ import annotations

import os
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from rudra.core.constants import ENV_PREFIX
from rudra.core.exceptions import ConfigurationError


class RunMode(StrEnum):
    SIMULATION = "simulation"


class RiskConfig(BaseModel):
    max_open_positions: int = 16
    max_position_size: float = 1_000_000.0
    max_gross_exposure: float = 10_000_000.0

    @field_validator("max_open_positions", "max_position_size", "max_gross_exposure")
    @classmethod
    def _positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("risk limits must be positive")
        return v


def _discover_yaml() -> Path | None:
    explicit = os.environ.get("RUDRA_CONFIG_FILE")
    if explicit:
        p = Path(explicit)
        if not p.exists():
            raise ConfigurationError(f"RUDRA_CONFIG_FILE not found: {explicit}")
        return p
    for cand in (Path("config/base.yaml"), Path.cwd() / "config" / "base.yaml"):
        if cand.exists():
            return cand
    return None


def _load_yaml() -> dict[str, Any]:
    path = _discover_yaml()
    if path is None:
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigurationError(f"invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigurationError(f"configuration root in {path} must be a mapping")
    return data


class Settings(BaseSettings):
    """Validated application settings (no secrets; DB URL comes from env)."""

    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, extra="ignore")

    environment: str = "development"
    mode: RunMode = RunMode.SIMULATION
    log_level: str = "INFO"
    log_file: str | None = None
    database_url: str = "sqlite+pysqlite:///./rudra_dev.db"
    mlflow_enabled: bool = False
    mlflow_tracking_uri: str = "http://localhost:5000"
    mlflow_experiment_name: str = "rudra-foundation"
    risk: RiskConfig = Field(default_factory=RiskConfig)

    @field_validator("log_level")
    @classmethod
    def _check_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if v.upper() not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}")
        return v.upper()

    @classmethod
    def from_yaml_and_env(cls) -> Settings:
        """Build settings: YAML fills defaults, env vars override (settings
        source precedence puts environment above init kwargs)."""
        data = _load_yaml()
        data.pop("app", None)  # metadata section, not a settings field
        try:
            return cls(**data)
        except Exception as exc:
            if isinstance(exc, ConfigurationError):
                raise
            raise ConfigurationError(f"invalid configuration: {exc}") from exc


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor (tests: ``get_settings.cache_clear()``)."""
    return Settings.from_yaml_and_env()
