"""In-process agent registry (identity -> factory). Registration happens
explicitly by user code; nothing is auto-discovered or loaded dynamically."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from rudra.agents.interfaces import Agent
from rudra.core.exceptions import AgentError


class AgentRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, Callable[..., Agent]] = {}

    def register(self, name: str, factory: Callable[..., Agent]) -> None:
        if name in self._factories:
            raise AgentError(f"agent factory already registered: {name}")
        self._factories[name] = factory

    def create(self, name: str, **kwargs: Any) -> Agent:
        try:
            return self._factories[name](**kwargs)
        except KeyError:
            raise AgentError(f"unknown agent factory: {name}") from None

    def names(self) -> list[str]:
        return sorted(self._factories)
