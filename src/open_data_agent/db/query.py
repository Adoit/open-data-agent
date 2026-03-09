"""QueryEngine — safety check, LIMIT injection, timeout-protected execution, history logging."""

from __future__ import annotations

import contextlib
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from open_data_agent.config import Config, get_config
from open_data_agent.db.safety import SafetyChecker

if TYPE_CHECKING:
    from open_data_agent.db.dialect import DialectAdapter

__all__ = ["QueryResult", "QueryEngine"]

logger = logging.getLogger("open_data_agent.db.query")

# Applied to stripped SQL so LIMIT inside literals/comments is not falsely detected.
_LIMIT_PATTERN = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)

# Length-preserving replacements keep match positions identical to the original SQL.
_SINGLE_QUOTE_LITERAL = re.compile(r"'(?:[^']|'')*'", re.DOTALL)
_LINE_COMMENT = re.compile(r"--[^\n]*")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
# Handles both $$...$$  and  $tag$...$tag$ via backreference \1.
_DOLLAR_QUOTE = re.compile(r"\$([^$]*)\$.*?\$\1\$", re.DOTALL)


def _strip_literals_and_comments(sql: str) -> str:
    """Blank out literals and comments with same-length spaces (preserves match positions).

    Order: block comments → dollar-quoted strings → single-quoted strings → line comments.
    """
    stripped = _BLOCK_COMMENT.sub(lambda m: " " * len(m.group(0)), sql)
    stripped = _DOLLAR_QUOTE.sub(lambda m: " " * len(m.group(0)), stripped)
    stripped = _SINGLE_QUOTE_LITERAL.sub(lambda m: " " * len(m.group(0)), stripped)
    stripped = _LINE_COMMENT.sub(lambda m: " " * len(m.group(0)), stripped)
    return stripped


@dataclass
class QueryResult:
    """Result of a QueryEngine.execute() call."""

    columns: list[str]
    rows: list[tuple[object, ...]]
    row_count: int
    duration_ms: float
    sql: str
    truncated: bool
    limit_applied: int
    error: str | None = None
    _extra: dict[str, object] = field(default_factory=dict, repr=False)


class QueryEngine:
    """Executes SQL with safety check → LIMIT injection → timeout-protected execution."""

    def __init__(
        self,
        adapter: DialectAdapter,
        conn: Any,
        config: Config | None = None,
        history_tracker: Any | None = None,
        connection_name: str = "",
        db_type: str = "",
    ) -> None:
        self._adapter = adapter
        self._conn = conn
        self._config = config or get_config()
        self._safety = SafetyChecker(adapter)
        self._history = history_tracker
        self._connection_name = connection_name
        self._db_type = db_type

    def execute(self, sql: str, question: str | None = None) -> QueryResult:
        """Execute SQL safely. Raises SafetyError if blocked. Timeout surfaces as result.error."""
        self._safety.validate(sql)
        sql_with_limit, limit_applied, truncated = self._inject_limit(sql)

        timeout_seconds = self._config.query_timeout_seconds
        t0 = time.monotonic()
        error: str | None = None
        columns: list[str] = []
        rows: list[tuple[object, ...]] = []

        if self._adapter.supports_server_timeout:
            columns, rows, error = self._execute_with_server_timeout(
                sql_with_limit, timeout_seconds
            )
        else:
            columns, rows, error = self._execute_with_thread_timeout(
                sql_with_limit, timeout_seconds
            )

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

        if self._history is not None:
            try:
                self._history.append_result(
                    result,
                    question=question,
                    connection=self._connection_name,
                    db_type=self._db_type,
                )
            except Exception as exc:
                logger.warning("Failed to log to history: %s", exc)

        return result

    def _execute_with_server_timeout(
        self, sql: str, timeout_seconds: int
    ) -> tuple[list[str], list[tuple[object, ...]], str | None]:
        """Execute using a DB-level statement timeout (PostgreSQL, MySQL)."""
        try:
            self._adapter.set_statement_timeout(self._conn, timeout_seconds)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Failed to set DB-level statement timeout (%ss): %s — "
                "query will proceed without server-side timeout",
                timeout_seconds,
                exc,
            )

        try:
            cursor = self._conn.execute(sql)
            cols = [d[0] for d in cursor.description] if cursor.description else []
            fetched = [tuple(r) for r in cursor.fetchall()]
            return cols, fetched, None
        except Exception as exc:  # noqa: BLE001
            if self._is_timeout_exception(exc):
                logger.error("Query timed out: %s", sql[:200])
                return [], [], f"Query timed out after {timeout_seconds}s"
            logger.error("Query execution failed: %s", exc)
            return [], [], str(exc)
        finally:
            with contextlib.suppress(Exception):
                self._adapter.set_statement_timeout(self._conn, 0)

    @staticmethod
    def _is_timeout_exception(exc: Exception) -> bool:
        """True if *exc* is a DB-level statement timeout (pgcode 57014 or MySQL errno 3024/1969)."""
        pgcode = getattr(exc, "pgcode", None) or getattr(exc, "sqlstate", None)
        if pgcode == "57014":
            return True
        errno = getattr(exc, "args", (None,))[0] if exc.args else None
        return errno in (3024, 1969)

    def _execute_with_thread_timeout(
        self, sql: str, timeout_seconds: int
    ) -> tuple[list[str], list[tuple[object, ...]], str | None]:
        """Execute in a daemon thread with a join timeout (SQLite fallback)."""
        result_holder: dict[str, Any] = {}
        exc_holder: list[Exception] = []

        def _run() -> None:
            try:
                cursor = self._conn.execute(sql)
                result_holder["columns"] = (
                    [d[0] for d in cursor.description] if cursor.description else []
                )
                result_holder["rows"] = [tuple(r) for r in cursor.fetchall()]
            except Exception as exc:
                exc_holder.append(exc)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        thread.join(timeout=timeout_seconds)

        if thread.is_alive():
            with contextlib.suppress(AttributeError):
                self._conn.interrupt()
            thread.join(timeout=1.0)
            if thread.is_alive():
                logger.warning(
                    "Query thread did not stop after interrupt — thread may be leaked: %s",
                    sql[:200],
                )
            logger.error("Query timed out: %s", sql[:200])
            return [], [], f"Query timed out after {timeout_seconds}s"

        if exc_holder:
            logger.error("Query execution failed: %s", exc_holder[0])
            return [], [], str(exc_holder[0])

        return (
            result_holder.get("columns", []),
            result_holder.get("rows", []),
            None,
        )

    def _inject_limit(self, sql: str) -> tuple[str, int, bool]:
        """Inject or clamp LIMIT; returns (sql_with_limit, effective_limit, was_truncated)."""
        config = self._config
        default_limit = config.row_limit
        max_limit = config.max_row_limit

        # Search stripped SQL so LIMIT inside literals/comments isn't falsely matched.
        stripped = _strip_literals_and_comments(sql)
        match = _LIMIT_PATTERN.search(stripped)
        if match:
            existing = int(match.group(1))
            if existing > max_limit:
                # Length-preserving strip keeps match positions identical to original SQL.
                start, end = match.start(), match.end()
                sql = sql[:start] + f"LIMIT {max_limit}" + sql[end:]
                return sql, max_limit, True
            return sql, existing, False
        else:
            # Inject on a new line so it isn't swallowed by a trailing -- comment.
            sql = sql.rstrip().rstrip(";")
            sql = f"{sql}\nLIMIT {default_limit}"
            return sql, default_limit, True
