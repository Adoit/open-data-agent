"""SafetyChecker — read-only SQL enforcement with dialect-aware dangerous pattern detection."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from open_data_agent.exceptions import SafetyError

if TYPE_CHECKING:
    from open_data_agent.db.dialect import DialectAdapter

__all__ = ["SafetyChecker"]

logger = logging.getLogger("open_data_agent.db.safety")

_UNIVERSAL_BLOCKED_PREFIXES = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "CREATE",
        "ALTER",
        "TRUNCATE",
        "REPLACE",
        "MERGE",
        "GRANT",
        "REVOKE",
        "CALL",
        "EXEC",
        "EXECUTE",
    }
)


class SafetyChecker:
    """Validates SQL for read-only safety: whitelist prefix, blacklist prefix, dialect patterns."""

    def __init__(self, adapter: DialectAdapter) -> None:
        self._adapter = adapter
        self._allowed_prefixes = frozenset(p.upper() for p in adapter.safe_prefixes)
        self._dangerous_patterns = [
            re.compile(p, re.IGNORECASE | re.DOTALL) for p in adapter.dangerous_patterns
        ]

    def validate(self, sql: str) -> None:
        """Raise SafetyError if SQL contains any blocked or dangerous operation."""
        if not sql or not sql.strip():
            raise SafetyError("Empty SQL is not allowed")

        normalized = sql.strip()
        first_token = normalized.split()[0].upper().rstrip(";")

        if first_token in _UNIVERSAL_BLOCKED_PREFIXES:
            raise SafetyError(
                f"SQL blocked: '{first_token}' statements are not allowed. "
                "Only read-only queries are permitted."
            )

        if first_token not in self._allowed_prefixes:
            raise SafetyError(
                f"SQL blocked: '{first_token}' is not in the allowed statement list. "
                f"Allowed: {', '.join(sorted(self._allowed_prefixes))}"
            )

        for pattern in self._dangerous_patterns:
            match = pattern.search(normalized)
            if match:
                raise SafetyError(
                    f"SQL blocked: dangerous pattern detected: '{match.group(0).strip()}'. "
                    "Possible SQL injection attempt."
                )

        logger.debug("SQL passed safety check: %.80s...", normalized)
