"""Domain exceptions. Messages must never contain credentials/secrets."""

from __future__ import annotations


class RudraError(Exception):
    """Base class for all RUDRA domain errors."""


class ConfigurationError(RudraError):
    """Invalid or missing configuration."""


class DataValidationError(RudraError):
    """Market/experiment data failed validation (record is NOT discarded)."""


class PositionError(RudraError):
    """Invalid position lifecycle operation."""


class RiskRejectedError(RudraError):
    """Execution-level risk engine rejected an action."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"risk rejection: {reason}")


class AgentError(RudraError):
    """Agent interface misuse (initialisation, (de)serialisation, action)."""
