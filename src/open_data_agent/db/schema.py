"""SchemaInspector — uniform DB introspection across SQLite, PostgreSQL, and MySQL."""

from __future__ import annotations

import contextlib
import logging
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from open_data_agent.db.dialect import DialectAdapter
    from open_data_agent.db.query import QueryResult

__all__ = ["NormalizedColumn", "SchemaInspector"]

logger = logging.getLogger("open_data_agent.db.schema")


@dataclass
class NormalizedColumn:
    """Uniform column representation across all DB dialects."""

    name: str
    data_type: str
    is_nullable: bool
    default_value: str | None
    is_primary_key: bool
    ordinal_position: int
    comment: str | None = None  # PG: pg_description, MySQL: COLUMN_COMMENT, SQLite: None


class SchemaInspector:
    """Uniform schema introspection over any DialectAdapter."""

    def __init__(self, adapter: DialectAdapter, conn: Any) -> None:
        self._adapter = adapter
        self._conn = conn

    def get_schemas(self) -> list[str]:
        """Return a list of schema names in the connected database."""
        sql = self._adapter.introspect_schemas_sql()
        cursor = self._conn.execute(sql)
        rows = cursor.fetchall()
        return [row[0] for row in rows]

    def get_tables(self, schema: str) -> list[str]:
        """Return a list of table names in the given schema."""
        from open_data_agent.db.dialect import SQLiteAdapter

        sql = self._adapter.introspect_tables_sql(schema)
        if isinstance(self._adapter, SQLiteAdapter):
            # SQLite uses a static query with no schema filter needed
            cursor = self._conn.execute(sql)
        else:
            # PostgreSQL / MySQL — pass schema as a bind parameter to prevent injection
            cursor = self._conn.execute(sql, (schema,))
        rows = cursor.fetchall()
        return [row[0] for row in rows]

    def get_columns(self, schema: str, table: str) -> list[NormalizedColumn]:
        """Return normalized column definitions for the given table."""
        from open_data_agent.db.dialect import SQLiteAdapter

        if isinstance(self._adapter, SQLiteAdapter):
            # SQLite uses PRAGMA — special helper on adapter
            return self._adapter.execute_introspect_columns(self._conn, schema, table)

        # PostgreSQL / MySQL — pass schema + table as bind parameters to prevent injection
        sql = self._adapter.introspect_columns_sql(schema, table)
        cursor = self._conn.execute(sql, (schema, table))
        columns_desc = [d[0] for d in cursor.description]
        rows = [dict(zip(columns_desc, row, strict=False)) for row in cursor.fetchall()]
        return [self._adapter.normalize_column_row(row) for row in rows]

    def get_sample(self, schema: str, table: str, n: int = 5) -> QueryResult:
        """Return up to *n* rows. Fetches n+1 to detect truncation without false positives."""
        from open_data_agent.db.query import QueryResult

        if n < 1:
            n = 1

        adapter = self._adapter
        quoted = (
            f"{adapter.quote_identifier(schema)}.{adapter.quote_identifier(table)}"
            if schema and schema != "main"
            else adapter.quote_identifier(table)
        )
        sql = f"SELECT * FROM {quoted} LIMIT {n + 1}"
        t0 = time.monotonic()
        cursor = self._conn.execute(sql)
        duration_ms = (time.monotonic() - t0) * 1000
        columns = [d[0] for d in cursor.description] if cursor.description else []
        all_rows = cursor.fetchall()
        truncated = len(all_rows) > n
        rows = all_rows[:n]
        return QueryResult(
            columns=columns,
            rows=[tuple(r) for r in rows],
            row_count=len(rows),
            duration_ms=duration_ms,
            sql=f"SELECT * FROM {quoted} LIMIT {n}",
            truncated=truncated,
            limit_applied=n,
        )

    def get_profile(
        self, schema: str, table: str, timeout_seconds: int = 30
    ) -> dict[str, dict[str, Any]]:
        """Return per-column stats: null_count, distinct_count, min, max, sample_values."""
        columns = self.get_columns(schema, table)
        adapter = self._adapter
        quoted_table = (
            f"{adapter.quote_identifier(schema)}.{adapter.quote_identifier(table)}"
            if schema and schema != "main"
            else adapter.quote_identifier(table)
        )

        def _run_with_timeout(sql: str) -> Any:
            """Run a stat query with a timeout; returns rows or None on timeout/error."""
            result_holder: dict[str, Any] = {}
            exc_holder: list[Exception] = []

            def _run() -> None:
                try:
                    cur = self._conn.execute(sql)
                    result_holder["cursor_rows"] = cur.fetchall()
                except Exception as e:
                    exc_holder.append(e)

            t = threading.Thread(target=_run, daemon=True)
            t.start()
            t.join(timeout=timeout_seconds)
            if t.is_alive():
                with contextlib.suppress(AttributeError, Exception):
                    self._conn.interrupt()
                t.join(timeout=1.0)
                logger.warning("Profile query timed out after %ds: %s", timeout_seconds, sql[:120])
                return None
            if exc_holder:
                logger.debug("Profile query failed: %s", exc_holder[0])
                return None
            return result_holder.get("cursor_rows")

        profile: dict[str, dict[str, Any]] = {}
        for col in columns:
            qcol = adapter.quote_identifier(col.name)
            stats: dict[str, Any] = {}

            rows = _run_with_timeout(f"SELECT COUNT(*) FROM {quoted_table} WHERE {qcol} IS NULL")
            stats["null_count"] = rows[0][0] if rows else None

            rows = _run_with_timeout(f"SELECT COUNT(DISTINCT {qcol}) FROM {quoted_table}")
            stats["distinct_count"] = rows[0][0] if rows else None

            rows = _run_with_timeout(f"SELECT MIN({qcol}), MAX({qcol}) FROM {quoted_table}")
            stats["min"] = rows[0][0] if rows else None
            stats["max"] = rows[0][1] if rows else None

            rows = _run_with_timeout(
                f"SELECT DISTINCT {qcol} FROM {quoted_table} WHERE {qcol} IS NOT NULL LIMIT 5"
            )
            stats["sample_values"] = [r[0] for r in rows] if rows else []

            profile[col.name] = stats

        return profile
