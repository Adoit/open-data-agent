"""Unit tests for SchemaInspector using the standard SQLite fixture."""

from __future__ import annotations

import sqlite3

import pytest

from open_data_agent.db.dialect import SQLiteAdapter
from open_data_agent.db.query import QueryResult
from open_data_agent.db.schema import NormalizedColumn, SchemaInspector


@pytest.fixture
def inspector(sqlite_db: sqlite3.Connection) -> SchemaInspector:
    return SchemaInspector(SQLiteAdapter(), sqlite_db)


class TestSchemaInspectorGetSchemas:
    def test_returns_list_of_strings(self, inspector: SchemaInspector) -> None:
        schemas = inspector.get_schemas()
        assert isinstance(schemas, list)
        assert all(isinstance(s, str) for s in schemas)

    def test_sqlite_returns_main(self, inspector: SchemaInspector) -> None:
        schemas = inspector.get_schemas()
        assert "main" in schemas


class TestSchemaInspectorGetTables:
    def test_returns_fixture_tables(self, inspector: SchemaInspector) -> None:
        tables = inspector.get_tables("main")
        assert "customers" in tables
        assert "orders" in tables
        assert "products" in tables

    def test_returns_list_of_strings(self, inspector: SchemaInspector) -> None:
        tables = inspector.get_tables("main")
        assert all(isinstance(t, str) for t in tables)


class TestSchemaInspectorGetColumns:
    def test_returns_list_of_normalized_columns(self, inspector: SchemaInspector) -> None:
        cols = inspector.get_columns("main", "customers")
        assert len(cols) > 0
        for col in cols:
            assert isinstance(col, NormalizedColumn)

    def test_customers_columns_include_id_name_email(self, inspector: SchemaInspector) -> None:
        cols = inspector.get_columns("main", "customers")
        names = [c.name for c in cols]
        assert "id" in names
        assert "name" in names
        assert "email" in names

    def test_id_is_primary_key(self, inspector: SchemaInspector) -> None:
        cols = inspector.get_columns("main", "customers")
        id_col = next(c for c in cols if c.name == "id")
        assert id_col.is_primary_key is True


class TestSchemaInspectorGetSample:
    def test_returns_query_result(self, inspector: SchemaInspector) -> None:
        result = inspector.get_sample("main", "customers")
        assert isinstance(result, QueryResult)

    def test_sample_has_columns(self, inspector: SchemaInspector) -> None:
        result = inspector.get_sample("main", "customers")
        assert len(result.columns) > 0

    def test_sample_default_limit_5(self, inspector: SchemaInspector) -> None:
        result = inspector.get_sample("main", "customers")
        assert result.limit_applied == 5

    def test_truncated_false_when_table_has_fewer_rows_than_n(self) -> None:
        """Table with exactly 3 rows sampled with n=5 must NOT be truncated."""
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        for i in range(3):
            conn.execute(f"INSERT INTO t VALUES ({i})")
        insp = SchemaInspector(SQLiteAdapter(), conn)
        result = insp.get_sample("main", "t", n=5)
        assert result.truncated is False
        assert result.row_count == 3

    def test_truncated_true_when_table_has_more_rows_than_n(self) -> None:
        """Table with 6 rows sampled with n=5 MUST be truncated."""
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        for i in range(6):
            conn.execute(f"INSERT INTO t VALUES ({i})")
        insp = SchemaInspector(SQLiteAdapter(), conn)
        result = insp.get_sample("main", "t", n=5)
        assert result.truncated is True
        assert result.row_count == 5

    def test_truncated_false_when_table_has_exactly_n_rows(self) -> None:
        """Table with exactly n rows must NOT be marked truncated (no data cut off)."""
        conn = sqlite3.connect(":memory:", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        for i in range(5):
            conn.execute(f"INSERT INTO t VALUES ({i})")
        insp = SchemaInspector(SQLiteAdapter(), conn)
        result = insp.get_sample("main", "t", n=5)
        assert result.truncated is False
        assert result.row_count == 5


class TestSchemaInspectorGetProfile:
    def test_returns_dict_per_column(
        self, inspector: SchemaInspector, sqlite_db_with_data: sqlite3.Connection
    ) -> None:
        insp = SchemaInspector(SQLiteAdapter(), sqlite_db_with_data)
        profile = insp.get_profile("main", "customers")
        assert isinstance(profile, dict)
        # Should have an entry per column
        assert "id" in profile
        assert "name" in profile

    def test_profile_has_required_keys(
        self, inspector: SchemaInspector, sqlite_db_with_data: sqlite3.Connection
    ) -> None:
        insp = SchemaInspector(SQLiteAdapter(), sqlite_db_with_data)
        profile = insp.get_profile("main", "orders")
        for col_stats in profile.values():
            assert "null_count" in col_stats
            assert "distinct_count" in col_stats
            assert "min" in col_stats
            assert "max" in col_stats
            assert "sample_values" in col_stats
