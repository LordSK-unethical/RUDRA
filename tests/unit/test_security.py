"""Security invariants for the foundation."""

from __future__ import annotations

import pathlib

import pytest

from rudra.core.config import Settings

SRC = pathlib.Path(__file__).resolve().parents[2] / "src" / "rudra"


def test_no_hardcoded_secrets_in_source():
    banned = ["password =", "api_key =", "secret_key =", "BEGIN PRIVATE KEY"]
    offenders = []
    for py in SRC.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        for b in banned:
            if b in text:
                offenders.append((str(py), b))
    # .env.example / docs may show placeholder *values*, source code may not
    assert not offenders, offenders


def test_no_live_mode_available():
    import pydantic

    with pytest.raises((pydantic.ValidationError, Exception)):
        Settings(mode="live")  # type: ignore[arg-type]


def test_no_broker_or_live_execution_code():
    banned_tokens = ["ccxt", "ib_insync", "alpaca", "place_order_live"]
    for py in SRC.rglob("*.py"):
        text = py.read_text(encoding="utf-8").lower()
        for tok in banned_tokens:
            assert tok not in text, f"{tok} found in {py}"


def test_env_file_not_committed_shape():
    root = pathlib.Path(__file__).resolve().parents[2]
    root / ".env"
    # a developer-local .env is allowed on disk but must be gitignored
    gitignore = (root / ".gitignore").read_text(encoding="utf-8")
    assert "\n.env\n" in gitignore
    assert (root / ".env.example").read_text(encoding="utf-8").count(
        "rudra_dev_password_change_me"
    ) != 0
