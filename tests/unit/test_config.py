from __future__ import annotations

import pytest
from pydantic import ValidationError

from rudra.core.config import RiskConfig, Settings
from rudra.core.exceptions import ConfigurationError


def test_defaults_are_simulation(settings):
    assert settings.mode.value == "simulation"
    assert settings.risk.max_open_positions > 0


def test_env_override(monkeypatch):
    monkeypatch.setenv("RUDRA_LOG_LEVEL", "DEBUG")
    s = Settings()
    assert s.log_level == "DEBUG"


def test_invalid_mode_rejected(monkeypatch):
    monkeypatch.setenv("RUDRA_MODE", "live")
    with pytest.raises(ValidationError):
        Settings()


def test_invalid_log_level_rejected():
    with pytest.raises(ValidationError):
        Settings(log_level="VERBOSE")


def test_missing_config_file_is_clear_error(monkeypatch):
    monkeypatch.setenv("RUDRA_CONFIG_FILE", "does/not/exist.yaml")
    with pytest.raises(ConfigurationError):
        Settings.from_yaml_and_env()


def test_non_positive_risk_limit_rejected():
    with pytest.raises(ValidationError):
        RiskConfig(max_open_positions=0)
