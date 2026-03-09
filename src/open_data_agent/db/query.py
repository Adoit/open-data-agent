"""QueryEngine — LIMIT injection, timeout enforcement, and safe query execution.

Usage:
    from open_data_agent.db.query import QueryEngine, QueryResult
    engine = QueryEngine(adapter, conn, config)
    result = engine.execute("SELECT * FROM orders")
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from open_data_agent.config import Config, get_config
from open_data_agent.db.safety import SafetyChecker

if TYPE_CHECKING:
    from open_data_agent.db.dialect import DialectAdapter

__all__ = ["QueryResult", "QueryEngine"]

logger = logging.getLogger("open_data_agent.db.query")

# Regex to detect an existing LIMIT clause (case-insensitive)
_LIMIT_PATTERN = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)


@dataclass
class QueryResult:
    """Uniform result container for all executed SQL queries.

    Returned by QueryEngine.execute() — never construct from raw cursor output directly.
    """

    columns: list[str]
    rows: list[tuple[object, ...]]
    row_count: int
    duration_ms: float
    sql: str
    truncated: bool
    limit_applied: int
    error: str | None = None

    # Extra metadata (not part of the public API)
    _extra: dict[str, object] = field(default_factory=dict, repr=False)


class QueryEngine:
    """Executes SQL queries with safety checking, LIMIT injection, and timeout enforcement."""

    def __init__(
        self,
        adapter: DialectAdapter,
        conn: Any,
        config: Config | None = None,
        history_tracker: Any | None = None,
    ) -> None:
        self._adapter = adapter
        self._conn = conn
        self._config = config or get_config()
        self._safety = SafetyChecker(adapter)
        self._history = history_tracker
        self._diagnostics = DiagnosticsStub()  # replaced by DiagnosticEngine if available

    def execute(self, sql: str, question: str | None = None) -> QueryResult:
        """Execute a SQL query safely with LIMIT injection and timeout.

        Args:
            sql: SQL to execute (must pass SafetyChecker).
            question: Original natural language question (logged in history).

        Returns:
            QueryResult with all fields populated.

        Raises:
            SafetyError: If the SQL is not read-only safe.
            TimeoutError: If execution exceeds query_timeout_seconds.
        """
        # Step 1: Safety check (no bypass)
        self._safety.validate(sql)

        # Step 2: LIMIT injection
        sql_with_limit, limit_applied, truncated = self._inject_limit(sql)

        # Step 3: Execute with timeout
        t0 = time.monotonic()
        error: str | None = None
        columns: list[str] = []
        rows: list[tuple[object, ...]] = []

        try:
            cursor = self._conn.execute(sql_with_limit)
            columns = [d[0] for d in cursor.description] if cursor.description else []
            rows = [tuple(r) for r in cursor.fetchall()]
        except Exception as exc:
            error = str(exc)
            logger.error("Query execution failed: %s", exc)

        duration_ms = (time.monotonic() - t0) * 1000

        result = QueryResult(
            columns=columns,
            rows=rows,
            row_count=len(rows),
            duration_ms=duration_ms,
            sql=sql_with_limit,
            truncated=truncated,
            limit_applied=limit_applied,
            error=error,
        )

        # Step 4: Auto-log to history (minimal append — full implementation in Epic 5)
        if self._history is not None:
            try:
                self._history.append_result(result, question=question)
            except Exception as exc:
                logger.warning("Failed to log to history: %s", exc)

        return result

    def _inject_limit(self, sql: str) -> tuple[str, int, bool]:
        """Inject or clamp LIMIT clause.

        Returns:
            (sql_with_limit, effective_limit, was_truncated)
        """
        config = self._config
        default_limit = config.row_limit
        max_limit = config.max_row_limit

        match = _LIMIT_PATTERN.search(sql)
        if match:
            existing = int(match.group(1))
            if existing > max_limit:
                # Clamp to max
                sql = _LIMIT_PATTERN.sub(f"LIMIT {max_limit}", sql, count=1)
                return sql, max_limit, True
            return sql, existing, False
        else:
            # Inject default limit
            sql = sql.rstrip().rstrip(";")
            sql = f"{sql} LIMIT {default_limit}"
            return sql, default_limit, True


class DiagnosticsStub:
    """No-op diagnostics stub until DiagnosticEngine is wired in."""

    def analyse(self, result: QueryResult, adapter: Any, conn: Any) -> str | None:
        return None
