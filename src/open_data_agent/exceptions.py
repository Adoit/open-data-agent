"""All custom exceptions and warnings for open-data-agent.

Every exception raised by oda must be defined here.
No other module should define its own exceptions.
"""

from __future__ import annotations

__all__ = [
    "OdaError",
    "ConnectionError",
    "SafetyError",
    "ConfigError",
    "DialectError",
    "EvalFailure",
    "StaleDocsWarning",
]


class OdaError(Exception):
    """Base class for all open-data-agent errors."""


class ConnectionError(OdaError):
    """Raised when a database connection cannot be established or is invalid."""


class SafetyError(OdaError):
    """Raised when a SQL query is blocked by the safety checker."""


class ConfigError(OdaError):
    """Raised when configuration is missing, invalid, or cannot be resolved."""


class DialectError(OdaError):
    """Raised when an unsupported or invalid dialect operation is requested."""


class EvalFailure(OdaError):
    """Raised when a golden SQL eval query produces unexpected results."""


class StaleDocsWarning(UserWarning):
    """Warning emitted when schema documentation is older than the staleness threshold."""
