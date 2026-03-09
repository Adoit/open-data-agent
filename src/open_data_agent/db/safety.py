"""SafetyChecker — read-only SQL enforcement with dialect-aware dangerous pattern detection.

Every SQL query MUST pass through SafetyChecker.validate() before execution.
There is no bypass or override mechanism.

Usage:
    from open_data_agent.db.safety import SafetyChecker
    checker = SafetyChecker(adapter)
    checker.validate(sql)  # raises SafetyError if blocked
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from open_data_agent.exceptions import SafetyError

if TYPE_CHECKING:
    from open_data_agent.db.dialect import DialectAdapter

__all__ = ["SafetyChecker"]

logger = logging.getLogger("open_data_agent.db.safety")

# Universal blocked prefixes — regardless of dialect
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
    """Validates SQL queries for read-only safety before execution.

    Checks:
    1. Whitelist: SQL must start with an allowed prefix (SELECT, WITH, etc.)
    2. Blacklist: SQL must not start with a blocked write/DDL prefix
    3. Dialect patterns: regex checks for dialect-specific dangerous constructs
    """

    def __init__(self, adapter: DialectAdapter) -> None:
        self._adapter = adapter
        self._allowed_prefixes = frozenset(p.upper() for p in adapter.safe_prefixes)
        self._dangerous_patterns = [
            re.compile(p, re.IGNORECASE | re.DOTALL) for p in adapter.dangerous_patterns
        ]

    def validate(self, sql: str) -> None:
        """Validate SQL for read-only safety.

        Args:
            sql: SQL string to validate.

        Raises:
            SafetyError: If the SQL contains any blocked operation.
        """
        if not sql or not sql.strip():
            raise SafetyError("Empty SQL is not allowed")

        normalized = sql.strip()
        first_token = normalized.split()[0].upper().rstrip(";")

        # Check against universal blocked prefixes
        if first_token in _UNIVERSAL_BLOCKED_PREFIXES:
            raise SafetyError(
                f"SQL blocked: '{first_token}' statements are not allowed. "
                "Only read-only queries are permitted."
            )

        # Check against adapter's allowed prefixes (whitelist)
        if first_token not in self._allowed_prefixes:
            raise SafetyError(
                f"SQL blocked: '{first_token}' is not in the allowed statement list. "
                f"Allowed: {', '.join(sorted(self._allowed_prefixes))}"
            )

        # Check dialect-specific dangerous patterns (e.g., ; DROP TABLE injected after SELECT)
        for pattern in self._dangerous_patterns:
            match = pattern.search(normalized)
            if match:
                raise SafetyError(
                    f"SQL blocked: dangerous pattern detected: '{match.group(0).strip()}'. "
                    "Possible SQL injection attempt."
                )

        logger.debug("SQL passed safety check: %.80s...", normalized)
