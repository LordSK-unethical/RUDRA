"""Layering rules: agents/evolution must not reach into persistence or
execution internals; the data layer must not import agents."""

from __future__ import annotations

import ast
import pathlib

SRC = pathlib.Path(__file__).resolve().parents[2] / "src" / "rudra"


def _imports(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
        elif isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
    return mods


def _layer_imports(layer: str) -> set[str]:
    out: set[str] = set()
    for py in (SRC / layer).rglob("*.py"):
        out.update(_imports(py))
    return out


def test_agents_do_not_import_database_or_execution_internals():
    mods = _layer_imports("agents")
    assert not any(m.startswith("rudra.database") for m in mods), mods
    assert not any(m.startswith("rudra.execution") for m in mods), mods


def test_data_layer_does_not_import_agents():
    mods = _layer_imports("data")
    assert not any(m.startswith("rudra.agents") for m in mods), mods


def test_no_strategy_vocabulary_in_foundation():
    """RSI/MACD/EMA/SMA/candlestick-pattern strategy code must not exist."""
    banned = {"rsi", "macd", "moving", "candlestick"}
    offenders = []
    for py in SRC.rglob("*.py"):
        tokens = set(py.stem.lower().split("_"))
        if tokens & banned:
            offenders.append(str(py))
    assert not offenders


def test_foundation_has_no_policy_implementation():
    """agents/ must contain only interfaces/registry/state — no .act impl
    beyond the abstract declaration (tiny allowance for base re-export)."""
    files = {p.name for p in (SRC / "agents").glob("*.py")}
    assert files == {"__init__.py", "base.py", "interfaces.py", "registry.py", "state.py"}, files
