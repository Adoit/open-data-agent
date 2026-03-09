"""DialectAdapter ABC and SQLite / PostgreSQL / MySQL implementations."""

from __future__ import annotations

import sqlite3
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from open_data_agent.db.schema import NormalizedColumn
from open_data_agent.exceptions import DialectError

if TYPE_CHECKING:
    pass

__all__ = [
    "DialectAdapter",
    "SQLiteAdapter",
    "PostgreSQLAdapter",
    "MySQLAdapter",
]


class DialectAdapter(ABC):
    """ABC for all DB adapters. All dialect-specific SQL must live in subclasses."""

    @abstractmethod
    def quote_identifier(self, name: str) -> str:
        """Wrap an identifier in the dialect's quote chars."""

    @abstractmethod
    def date_trunc(self, field: str, column: str) -> str:
        """SQL fragment truncating *column* to *field* granularity (year/month/day/…)."""

    @abstractmethod
    def current_timestamp(self) -> str:
        """SQL expression for the current timestamp."""

    @abstractmethod
    def interval(self, n: int, unit: str) -> str:
        """SQL interval expression for *n* *unit*s."""

    @property
    @abstractmethod
    def safe_prefixes(self) -> list[str]:
        """Allowed read-only statement prefixes."""

    @property
    @abstractmethod
    def dangerous_patterns(self) -> list[str]:
        """Regex patterns for dialect-specific dangerous constructs."""

    @abstractmethod
    def introspect_schemas_sql(self) -> str:
        """SQL that lists schema names."""

    @abstractmethod
    def introspect_tables_sql(self, schema: str) -> str:
        """SQL that lists table names in *schema*."""

    @abstractmethod
    def introspect_columns_sql(self, schema: str, table: str) -> str:
        """SQL that describes columns in *schema*.*table*."""

    @abstractmethod
    def normalize_column_row(self, row: dict[str, Any]) -> NormalizedColumn:
        """Map a dialect-specific introspection row to NormalizedColumn."""

    @property
    def supports_server_timeout(self) -> bool:
        """True if the dialect supports a DB-level statement timeout (no thread needed)."""
        return False

    def set_statement_timeout(self, conn: Any, timeout_seconds: int) -> None:  # noqa: B027
        """Set a DB-level statement timeout on *conn*. No-op for dialects that don't support it."""


# ─────────────────────────────────────────────────────────────────────────────
# SQLiteAdapter
# ─────────────────────────────────────────────────────────────────────────────


class SQLiteAdapter(DialectAdapter):
    """Adapter for SQLite (stdlib sqlite3)."""

    def quote_identifier(self, name: str) -> str:
        escaped = name.replace('"', '""')
        return f'"{escaped}"'

    def date_trunc(self, field: str, column: str) -> str:
        """strftime-based DATE_TRUNC equivalent."""
        formats: dict[str, str] = {
            "year": "%Y-01-01",
            "month": "%Y-%m-01",
            "week": "%Y-%W-1",  # ISO week start (Monday)
            "day": "%Y-%m-%d",
            "hour": "%Y-%m-%d %H:00:00",
            "minute": "%Y-%m-%d %H:%M:00",
        }
        fmt = formats.get(field.lower())
        if fmt is None:
            raise DialectError(f"SQLiteAdapter.date_trunc: unsupported field '{field}'")
        return f"strftime('{fmt}', {column})"

    def current_timestamp(self) -> str:
        return "datetime('now')"

    def interval(self, n: int, unit: str) -> str:
        """SQLite date modifier, e.g. interval(7, 'day') → "'+7 days'"."""
        unit_map: dict[str, str] = {
            "year": "years",
            "month": "months",
            "week": "weeks",
            "day": "days",
            "hour": "hours",
            "minute": "minutes",
            "second": "seconds",
        }
        sqlite_unit = unit_map.get(unit.lower())
        if sqlite_unit is None:
            raise DialectError(f"SQLiteAdapter.interval: unsupported unit '{unit}'")
        return f"'+{n} {sqlite_unit}'"

    @property
    def safe_prefixes(self) -> list[str]:
        # PRAGMA is the SQLite introspection command; SHOW/DESCRIBE are not supported.
        return ["SELECT", "WITH", "EXPLAIN", "PRAGMA"]

    @property
    def dangerous_patterns(self) -> list[str]:
        return [
            r"ATTACH\s+DATABASE",
            r"DETACH\s+(DATABASE\s+)?",
            r";\s*DROP",
            r";\s*DELETE",
            r";\s*UPDATE",
            r";\s*INSERT",
            r";\s*CREATE",
            r";\s*ALTER",
        ]

    def introspect_schemas_sql(self) -> str:
        # SQLite has no named schemas; expose 'main' as the single schema.
        return "SELECT 'main' AS schema_name"

    def introspect_tables_sql(self, schema: str) -> str:
        return (
            "SELECT name AS table_name "
            "FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        )

    def introspect_columns_sql(self, schema: str, table: str) -> str:
        return f"PRAGMA table_info({self.quote_identifier(table)})"

    def normalize_column_row(self, row: dict[str, Any]) -> NormalizedColumn:
        """Map a PRAGMA table_info row (cid, name, type, notnull, dflt_value, pk) to NormalizedColumn."""
        return NormalizedColumn(
            name=str(row["name"]),
            data_type=str(row["type"]) if row["type"] else "TEXT",
            is_nullable=not bool(row["notnull"]),
            default_value=str(row["dflt_value"]) if row["dflt_value"] is not None else None,
            is_primary_key=bool(row["pk"]),
            ordinal_position=int(row["cid"]) + 1,
            comment=None,
        )

    def execute_introspect_columns(
        self,
        conn: sqlite3.Connection,
        schema: str,
        table: str,
    ) -> list[NormalizedColumn]:
        """Execute PRAGMA table_info and return normalized columns."""
        cursor = conn.execute(self.introspect_columns_sql(schema, table))
        columns_desc = [d[0] for d in cursor.description]
        rows = [dict(zip(columns_desc, row, strict=False)) for row in cursor.fetchall()]
        return [self.normalize_column_row(row) for row in rows]


# ─────────────────────────────────────────────────────────────────────────────
# PostgreSQLAdapter
# ─────────────────────────────────────────────────────────────────────────────


class PostgreSQLAdapter(DialectAdapter):
    """Adapter for PostgreSQL (psycopg v3)."""

    def quote_identifier(self, name: str) -> str:
        escaped = name.replace('"', '""')
        return f'"{escaped}"'

    def date_trunc(self, field: str, column: str) -> str:
        return f"DATE_TRUNC('{field.lower()}', {column})"

    def current_timestamp(self) -> str:
        return "NOW()"

    def interval(self, n: int, unit: str) -> str:
        return f"INTERVAL '{n} {unit.lower()}s'"

    @property
    def safe_prefixes(self) -> list[str]:
        # TABLE = shorthand for SELECT * FROM. SHOW = config params. DESCRIBE/PRAGMA not supported.
        return ["SELECT", "WITH", "EXPLAIN", "SHOW", "TABLE"]

    @property
    def dangerous_patterns(self) -> list[str]:
        return [
            r";\s*DROP",
            r";\s*DELETE",
            r";\s*UPDATE",
            r";\s*INSERT",
            r";\s*CREATE",
            r";\s*ALTER",
            r";\s*TRUNCATE",
            r"COPY\s+\w",
            r"CREATE\s+EXTENSION",
            r"ALTER\s+SYSTEM",
        ]

    @property
    def supports_server_timeout(self) -> bool:
        return True

    def set_statement_timeout(self, conn: Any, timeout_seconds: int) -> None:
        """Set PostgreSQL statement_timeout (milliseconds)."""
        conn.execute(f"SET statement_timeout = {timeout_seconds * 1000}")

    def introspect_schemas_sql(self) -> str:
        return (
            "SELECT schema_name "
            "FROM information_schema.schemata "
            "WHERE schema_name NOT IN ('information_schema', 'pg_catalog', 'pg_toast') "
            "  AND schema_name NOT LIKE 'pg_temp_%' "
            "  AND schema_name NOT LIKE 'pg_toast_temp_%' "
            "ORDER BY schema_name"
        )

    def introspect_tables_sql(self, schema: str) -> str:
        # Callers pass (schema,) as bind params.
        return (
            "SELECT table_name "
            "FROM information_schema.tables "
            "WHERE table_schema = %s "
            "  AND table_type = 'BASE TABLE' "
            "ORDER BY table_name"
        )

    def introspect_columns_sql(self, schema: str, table: str) -> str:
        # Callers pass (schema, table) as bind params.
        return (
            "SELECT "
            "  c.column_name AS name, "
            "  c.data_type AS data_type, "
            "  CASE WHEN c.is_nullable = 'YES' THEN true ELSE false END AS is_nullable, "
            "  c.column_default AS default_value, "
            "  CASE WHEN kcu.column_name IS NOT NULL THEN true ELSE false END AS is_primary_key, "
            "  c.ordinal_position, "
            "  pgd.description AS comment "
            "FROM information_schema.columns c "
            "LEFT JOIN information_schema.table_constraints tc "
            "  ON tc.table_schema = c.table_schema "
            "  AND tc.table_name = c.table_name "
            "  AND tc.constraint_type = 'PRIMARY KEY' "
            "LEFT JOIN information_schema.key_column_usage kcu "
            "  ON kcu.constraint_name = tc.constraint_name "
            "  AND kcu.column_name = c.column_name "
            "LEFT JOIN pg_catalog.pg_statio_all_tables st "
            "  ON st.schemaname = c.table_schema AND st.relname = c.table_name "
            "LEFT JOIN pg_catalog.pg_description pgd "
            "  ON pgd.objoid = st.relid AND pgd.objsubid = c.ordinal_position "
            "WHERE c.table_schema = %s AND c.table_name = %s "
            "ORDER BY c.ordinal_position"
        )

    def normalize_column_row(self, row: dict[str, Any]) -> NormalizedColumn:
        return NormalizedColumn(
            name=str(row["name"]),
            data_type=str(row["data_type"]),
            is_nullable=bool(row["is_nullable"]),
            default_value=str(row["default_value"]) if row["default_value"] is not None else None,
            is_primary_key=bool(row["is_primary_key"]),
            ordinal_position=int(row["ordinal_position"]),
            comment=str(row["comment"]) if row.get("comment") is not None else None,
        )


# ─────────────────────────────────────────────────────────────────────────────
# MySQLAdapter
# ─────────────────────────────────────────────────────────────────────────────


class MySQLAdapter(DialectAdapter):
    """Adapter for MySQL (pymysql)."""

    def quote_identifier(self, name: str) -> str:
        escaped = name.replace("`", "``")
        return f"`{escaped}`"

    def date_trunc(self, field: str, column: str) -> str:
        """DATE_FORMAT-based DATE_TRUNC equivalent."""
        formats: dict[str, str] = {
            "year": "%Y-01-01",
            "month": "%Y-%m-01",
            "day": "%Y-%m-%d",
            "hour": "%Y-%m-%d %H:00:00",
            "minute": "%Y-%m-%d %H:%i:00",
        }
        fmt = formats.get(field.lower())
        if fmt is None:
            raise DialectError(f"MySQLAdapter.date_trunc: unsupported field '{field}'")
        return f"DATE_FORMAT({column}, '{fmt}')"

    def current_timestamp(self) -> str:
        return "NOW()"

    def interval(self, n: int, unit: str) -> str:
        return f"INTERVAL {n} {unit.upper()}"

    @property
    def safe_prefixes(self) -> list[str]:
        # DESCRIBE = SHOW COLUMNS shorthand. PRAGMA/TABLE not supported.
        return ["SELECT", "WITH", "EXPLAIN", "SHOW", "DESCRIBE"]

    @property
    def dangerous_patterns(self) -> list[str]:
        return [
            r";\s*DROP",
            r";\s*DELETE",
            r";\s*UPDATE",
            r";\s*INSERT",
            r";\s*CREATE",
            r";\s*ALTER",
            r";\s*TRUNCATE",
            r"LOAD\s+DATA",
            r"INTO\s+OUTFILE",
            r"\bGRANT\b",
        ]

    @property
    def supports_server_timeout(self) -> bool:
        return True

    def set_statement_timeout(self, conn: Any, timeout_seconds: int) -> None:
        """Set MySQL MAX_EXECUTION_TIME (ms). NOTE: applies to SELECT only; 0 disables."""
        conn.execute(f"SET SESSION MAX_EXECUTION_TIME = {timeout_seconds * 1000}")

    def introspect_schemas_sql(self) -> str:
        return (
            "SELECT schema_name "
            "FROM information_schema.schemata "
            "WHERE schema_name NOT IN ('information_schema', 'performance_schema', 'mysql', 'sys') "
            "ORDER BY schema_name"
        )

    def introspect_tables_sql(self, schema: str) -> str:
        # Callers pass (schema,) as bind params.
        return (
            "SELECT table_name "
            "FROM information_schema.tables "
            "WHERE table_schema = %s "
            "  AND table_type = 'BASE TABLE' "
            "ORDER BY table_name"
        )

    def introspect_columns_sql(self, schema: str, table: str) -> str:
        # Callers pass (schema, table) as bind params.
        return (
            "SELECT "
            "  column_name AS name, "
            "  data_type, "
            "  CASE WHEN is_nullable = 'YES' THEN 1 ELSE 0 END AS is_nullable, "
            "  column_default AS default_value, "
            "  CASE WHEN column_key = 'PRI' THEN 1 ELSE 0 END AS is_primary_key, "
            "  ordinal_position, "
            "  column_comment AS comment "
            "FROM information_schema.columns "
            "WHERE table_schema = %s AND table_name = %s "
            "ORDER BY ordinal_position"
        )

    def normalize_column_row(self, row: dict[str, Any]) -> NormalizedColumn:
        return NormalizedColumn(
            name=str(row["name"]),
            data_type=str(row["data_type"]),
            is_nullable=bool(row["is_nullable"]),
            default_value=str(row["default_value"]) if row["default_value"] is not None else None,
            is_primary_key=bool(row["is_primary_key"]),
            ordinal_position=int(row["ordinal_position"]),
            # COLUMN_COMMENT is "" when unset; use `not in` to preserve comments like "0".
            comment=str(row["comment"]) if row.get("comment") not in (None, "") else None,
        )
