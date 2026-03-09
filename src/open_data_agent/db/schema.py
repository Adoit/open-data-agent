"""SchemaInspector and NormalizedColumn dataclass.

SchemaInspector provides a uniform interface for DB introspection across
all supported adapters (SQLite, PostgreSQL, MySQL).

Usage:
    from open_data_agent.db.schema import SchemaInspector, NormalizedColumn
    inspector = SchemaInspector(adapter, conn)
    schemas = inspector.get_schemas()
"""

from __future__ import annotations

import logging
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
    """Uniform column representation across all supported database dialects.

    All adapter introspection methods must return instances of this dataclass —
    never raw dicts or dialect-specific row types.
    """

    name: str
    data_type: str
    is_nullable: bool
    default_value: str | None
    is_primary_key: bool
    ordinal_position: int
    comment: str | None = None  # PG: pg_description, MySQL: COLUMN_COMMENT, SQLite: None


class SchemaInspector:
    """Uniform schema introspection layer over any DialectAdapter.

    All methods work identically for SQLite, PostgreSQL, and MySQL —
    the adapter handles dialect-specific SQL.
    """

    def __init__(self, adapter: DialectAdapter, conn: Any) -> None:
        self._adapter = adapter
        self._conn = conn

    def get_schemas(self) -> list[str]:
        """Return a list of schema names in the connected database."""
        sql = self._adapter.introspect_schemas_sql()
        cursor = self._conn.execute(sql)
        rows = cursor.fetchall()
        if rows and hasattr(rows[0], "keys"):
            # Row objects (sqlite3.Row or similar)
            return [row[0] for row in rows]
        return [row[0] for row in rows]

    def get_tables(self, schema: str) -> list[str]:
        """Return a list of table names in the given schema."""
        sql = self._adapter.introspect_tables_sql(schema)
        cursor = self._conn.execute(sql)
        rows = cursor.fetchall()
        return [row[0] for row in rows]

    def get_columns(self, schema: str, table: str) -> list[NormalizedColumn]:
        """Return normalized column definitions for the given table."""
        from open_data_agent.db.dialect import SQLiteAdapter

        if isinstance(self._adapter, SQLiteAdapter):
            # SQLite uses PRAGMA — special helper on adapter
            return self._adapter.execute_introspect_columns(self._conn, schema, table)

        sql = self._adapter.introspect_columns_sql(schema, table)
        cursor = self._conn.execute(sql)
        columns_desc = [d[0] for d in cursor.description]
        rows = [dict(zip(columns_desc, row, strict=False)) for row in cursor.fetchall()]
        return [self._adapter.normalize_column_row(row) for row in rows]

    def get_sample(self, schema: str, table: str, n: int = 5) -> QueryResult:
        """Return up to n rows from the table as a QueryResult."""
        from open_data_agent.db.query import QueryResult

        adapter = self._adapter
        quoted = (
            f"{adapter.quote_identifier(schema)}.{adapter.quote_identifier(table)}"
            if schema and schema != "main"
            else adapter.quote_identifier(table)
        )
        sql = f"SELECT * FROM {quoted} LIMIT {n}"
        t0 = time.monotonic()
        cursor = self._conn.execute(sql)
        duration_ms = (time.monotonic() - t0) * 1000
        columns = [d[0] for d in cursor.description] if cursor.description else []
        rows = cursor.fetchall()
        return QueryResult(
            columns=columns,
            rows=[tuple(r) for r in rows],
            row_count=len(rows),
            duration_ms=duration_ms,
            sql=sql,
            truncated=len(rows) == n,
            limit_applied=n,
        )

    def get_profile(self, schema: str, table: str) -> dict[str, dict[str, Any]]:
        """Return per-column statistics for the given table.

        Returns a dict keyed by column name with:
            null_count, distinct_count, min, max, sample_values
        """
        columns = self.get_columns(schema, table)
        adapter = self._adapter
        quoted_table = (
            f"{adapter.quote_identifier(schema)}.{adapter.quote_identifier(table)}"
            if schema and schema != "main"
            else adapter.quote_identifier(table)
        )

        profile: dict[str, dict[str, Any]] = {}
        for col in columns:
            qcol = adapter.quote_identifier(col.name)
            stats: dict[str, Any] = {}

            # null_count
            try:
                cursor = self._conn.execute(
                    f"SELECT COUNT(*) FROM {quoted_table} WHERE {qcol} IS NULL"
                )
                stats["null_count"] = cursor.fetchone()[0]
            except Exception:
                stats["null_count"] = None

            # distinct_count
            try:
                cursor = self._conn.execute(f"SELECT COUNT(DISTINCT {qcol}) FROM {quoted_table}")
                stats["distinct_count"] = cursor.fetchone()[0]
            except Exception:
                stats["distinct_count"] = None

            # min / max
            try:
                cursor = self._conn.execute(f"SELECT MIN({qcol}), MAX({qcol}) FROM {quoted_table}")
                row = cursor.fetchone()
                stats["min"] = row[0]
                stats["max"] = row[1]
            except Exception:
                stats["min"] = None
                stats["max"] = None

            # sample_values (up to 5 distinct non-null)
            try:
                cursor = self._conn.execute(
                    f"SELECT DISTINCT {qcol} FROM {quoted_table} WHERE {qcol} IS NOT NULL LIMIT 5"
                )
                stats["sample_values"] = [row[0] for row in cursor.fetchall()]
            except Exception:
                stats["sample_values"] = []

            profile[col.name] = stats

        return profile
