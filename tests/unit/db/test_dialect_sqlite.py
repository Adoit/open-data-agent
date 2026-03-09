"""Unit tests for SQLiteAdapter — all interface methods + normalize_column_row."""

from __future__ import annotations

import sqlite3

import pytest

from open_data_agent.db.dialect import DialectAdapter, SQLiteAdapter
from open_data_agent.db.schema import NormalizedColumn
from open_data_agent.exceptions import DialectError


@pytest.fixture
def adapter() -> SQLiteAdapter:
    return SQLiteAdapter()


class TestSQLiteAdapterInterface:
    def test_is_dialect_adapter(self, adapter: SQLiteAdapter) -> None:
        assert isinstance(adapter, DialectAdapter)

    def test_quote_identifier_simple(self, adapter: SQLiteAdapter) -> None:
        assert adapter.quote_identifier("my_table") == '"my_table"'

    def test_quote_identifier_with_space(self, adapter: SQLiteAdapter) -> None:
        assert adapter.quote_identifier("my table") == '"my table"'

    def test_quote_identifier_escapes_double_quotes(self, adapter: SQLiteAdapter) -> None:
        assert adapter.quote_identifier('say "hello"') == '"say ""hello"""'

    def test_date_trunc_month(self, adapter: SQLiteAdapter) -> None:
        result = adapter.date_trunc("month", "created_at")
        assert "strftime" in result
        assert "%Y-%m-01" in result

    def test_date_trunc_year(self, adapter: SQLiteAdapter) -> None:
        result = adapter.date_trunc("year", "created_at")
        assert "%Y-01-01" in result

    def test_date_trunc_day(self, adapter: SQLiteAdapter) -> None:
        result = adapter.date_trunc("day", "created_at")
        assert "%Y-%m-%d" in result

    def test_date_trunc_unsupported_raises_dialect_error(self, adapter: SQLiteAdapter) -> None:
        with pytest.raises(DialectError):
            adapter.date_trunc("quarter", "created_at")

    def test_current_timestamp(self, adapter: SQLiteAdapter) -> None:
        ts = adapter.current_timestamp()
        assert "now" in ts.lower()

    def test_interval_days(self, adapter: SQLiteAdapter) -> None:
        result = adapter.interval(7, "day")
        assert "7" in result
        assert "day" in result

    def test_interval_unsupported_raises_dialect_error(self, adapter: SQLiteAdapter) -> None:
        with pytest.raises(DialectError):
            adapter.interval(1, "fortnight")

    def test_safe_prefixes_includes_select(self, adapter: SQLiteAdapter) -> None:
        assert "SELECT" in adapter.safe_prefixes

    def test_safe_prefixes_includes_pragma(self, adapter: SQLiteAdapter) -> None:
        assert "PRAGMA" in adapter.safe_prefixes

    def test_dangerous_patterns_is_list(self, adapter: SQLiteAdapter) -> None:
        assert isinstance(adapter.dangerous_patterns, list)
        assert len(adapter.dangerous_patterns) > 0


class TestSQLiteIntrospection:
    def test_introspect_schemas_returns_main(
        self, adapter: SQLiteAdapter, sqlite_db: sqlite3.Connection
    ) -> None:
        sql = adapter.introspect_schemas_sql()
        cursor = sqlite_db.execute(sql)
        rows = cursor.fetchall()
        schema_names = [row[0] for row in rows]
        assert "main" in schema_names

    def test_introspect_tables_returns_fixture_tables(
        self, adapter: SQLiteAdapter, sqlite_db: sqlite3.Connection
    ) -> None:
        sql = adapter.introspect_tables_sql("main")
        cursor = sqlite_db.execute(sql)
        rows = cursor.fetchall()
        table_names = [row[0] for row in rows]
        assert "customers" in table_names
        assert "orders" in table_names
        assert "products" in table_names

    def test_introspect_columns_returns_normalized(
        self, adapter: SQLiteAdapter, sqlite_db: sqlite3.Connection
    ) -> None:
        columns = adapter.execute_introspect_columns(sqlite_db, "main", "customers")
        assert len(columns) > 0
        for col in columns:
            assert isinstance(col, NormalizedColumn)

    def test_customers_has_id_column(
        self, adapter: SQLiteAdapter, sqlite_db: sqlite3.Connection
    ) -> None:
        columns = adapter.execute_introspect_columns(sqlite_db, "main", "customers")
        names = [c.name for c in columns]
        assert "id" in names

    def test_id_is_primary_key(self, adapter: SQLiteAdapter, sqlite_db: sqlite3.Connection) -> None:
        columns = adapter.execute_introspect_columns(sqlite_db, "main", "customers")
        id_col = next(c for c in columns if c.name == "id")
        assert id_col.is_primary_key is True

    def test_all_normalized_column_fields_populated(
        self, adapter: SQLiteAdapter, sqlite_db: sqlite3.Connection
    ) -> None:
        columns = adapter.execute_introspect_columns(sqlite_db, "main", "orders")
        for col in columns:
            assert col.name is not None
            assert col.data_type is not None
            assert isinstance(col.is_nullable, bool)
            assert isinstance(col.is_primary_key, bool)
            assert isinstance(col.ordinal_position, int)
            assert col.ordinal_position >= 1

    def test_ordinal_positions_are_sequential(
        self, adapter: SQLiteAdapter, sqlite_db: sqlite3.Connection
    ) -> None:
        columns = adapter.execute_introspect_columns(sqlite_db, "main", "customers")
        positions = [c.ordinal_position for c in columns]
        assert positions == list(range(1, len(positions) + 1))
