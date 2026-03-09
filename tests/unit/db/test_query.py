"""Unit tests for QueryEngine and DiagnosticEngine."""

from __future__ import annotations

import sqlite3

import pytest

from open_data_agent.config import Config
from open_data_agent.db.dialect import SQLiteAdapter
from open_data_agent.db.query import QueryEngine, QueryResult
from open_data_agent.exceptions import SafetyError


@pytest.fixture
def engine(sqlite_db_with_data: sqlite3.Connection) -> QueryEngine:
    config = Config(row_limit=10, max_row_limit=100)
    return QueryEngine(SQLiteAdapter(), sqlite_db_with_data, config=config)


class TestQueryEngineExecute:
    def test_select_returns_query_result(self, engine: QueryEngine) -> None:
        result = engine.execute("SELECT * FROM customers")
        assert isinstance(result, QueryResult)
        assert result.row_count > 0

    def test_columns_populated(self, engine: QueryEngine) -> None:
        result = engine.execute("SELECT id, name FROM customers")
        assert "id" in result.columns
        assert "name" in result.columns

    def test_safety_error_propagated(self, engine: QueryEngine) -> None:
        with pytest.raises(SafetyError):
            engine.execute("DROP TABLE customers")

    def test_duration_ms_populated(self, engine: QueryEngine) -> None:
        result = engine.execute("SELECT 1")
        assert result.duration_ms >= 0


class TestLimitInjection:
    def test_limit_injected_when_absent(self, sqlite_db_with_data: sqlite3.Connection) -> None:
        config = Config(row_limit=2, max_row_limit=100)
        engine = QueryEngine(SQLiteAdapter(), sqlite_db_with_data, config=config)
        result = engine.execute("SELECT * FROM customers")
        assert result.truncated is True
        assert result.limit_applied == 2

    def test_existing_limit_respected(self, sqlite_db_with_data: sqlite3.Connection) -> None:
        config = Config(row_limit=100, max_row_limit=1000)
        engine = QueryEngine(SQLiteAdapter(), sqlite_db_with_data, config=config)
        result = engine.execute("SELECT * FROM customers LIMIT 1")
        assert result.limit_applied == 1

    def test_excessive_limit_clamped(self, sqlite_db_with_data: sqlite3.Connection) -> None:
        config = Config(row_limit=1000, max_row_limit=5)
        engine = QueryEngine(SQLiteAdapter(), sqlite_db_with_data, config=config)
        result = engine.execute("SELECT * FROM customers LIMIT 99999")
        assert result.limit_applied == 5
        assert result.truncated is True


class TestDiagnosticEngine:
    def test_zero_rows_triggers_diagnostic_to_stderr(
        self, sqlite_db_with_data: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from open_data_agent.db.diagnostics import DiagnosticEngine

        result = QueryResult(
            columns=["id"],
            rows=[],
            row_count=0,
            duration_ms=1.0,
            sql="SELECT * FROM customers WHERE status='nonexistent'",
            truncated=False,
            limit_applied=100,
        )
        engine = DiagnosticEngine(SQLiteAdapter(), sqlite_db_with_data)
        engine.diagnose("SELECT * FROM customers WHERE status='nonexistent'", result)

        captured = capsys.readouterr()
        assert "[diagnostic]" in captured.err

    def test_error_diagnostic_written_to_stderr(
        self, sqlite_db_with_data: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from open_data_agent.db.diagnostics import DiagnosticEngine

        result = QueryResult(
            columns=[],
            rows=[],
            row_count=0,
            duration_ms=1.0,
            sql="SELECT * FROM nonexistent_table",
            truncated=False,
            limit_applied=100,
            error="no such table: nonexistent_table",
        )
        engine = DiagnosticEngine(SQLiteAdapter(), sqlite_db_with_data)
        output = engine.diagnose("SELECT * FROM nonexistent_table", result)
        assert "[diagnostic]" in output

    def test_normal_result_no_stderr(
        self, sqlite_db_with_data: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
    ) -> None:
        from open_data_agent.db.diagnostics import DiagnosticEngine

        result = QueryResult(
            columns=["id"],
            rows=[(1,)],
            row_count=1,
            duration_ms=1.0,
            sql="SELECT id FROM customers LIMIT 1",
            truncated=False,
            limit_applied=1,
        )
        engine = DiagnosticEngine(SQLiteAdapter(), sqlite_db_with_data)
        engine.diagnose("SELECT id FROM customers LIMIT 1", result)
        captured = capsys.readouterr()
        # Normal result → no stderr output
        assert captured.err == ""
