"""Unit tests for EvalRunner — YAML parsing, dialect filtering, pass/fail, add."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
import yaml

from open_data_agent.eval_runner import EvalRunner
from open_data_agent.exceptions import ConfigError


def _write_yaml(path: Path, data: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.dump(data, allow_unicode=True), encoding="utf-8")


_ENTRY_SQLITE = {
    "id": "sales-001",
    "question": "How many customers?",
    "sql": "SELECT COUNT(*) FROM customers",
    "dialects": ["sqlite", "postgresql"],
    "active": True,
}

_ENTRY_PG_ONLY = {
    "id": "sales-002",
    "question": "PG-only query",
    "sql": "SELECT 1",
    "dialects": ["postgresql"],
    "active": True,
}

_ENTRY_INACTIVE = {
    "id": "sales-003",
    "question": "Inactive entry",
    "sql": "SELECT 1",
    "dialects": ["sqlite"],
    "active": False,
}


class TestEvalRunnerLoad:
    def test_loads_entries(self, tmp_path: Path) -> None:
        p = tmp_path / "evals" / "golden_queries.yaml"
        _write_yaml(p, [_ENTRY_SQLITE, _ENTRY_PG_ONLY])
        runner = EvalRunner()
        entries = runner.load(p)
        assert len(entries) == 2

    def test_returns_empty_for_nonexistent_file(self, tmp_path: Path) -> None:
        runner = EvalRunner()
        entries = runner.load(tmp_path / "nonexistent.yaml")
        assert entries == []

    def test_defaults_active_to_true(self, tmp_path: Path) -> None:
        p = tmp_path / "gq.yaml"
        entry = {k: v for k, v in _ENTRY_SQLITE.items() if k != "active"}
        _write_yaml(p, [entry])
        runner = EvalRunner()
        entries = runner.load(p)
        assert entries[0]["active"] is True

    def test_raises_on_missing_required_field(self, tmp_path: Path) -> None:
        p = tmp_path / "gq.yaml"
        _write_yaml(p, [{"id": "x-001", "question": "q"}])  # missing sql + dialects
        runner = EvalRunner()
        with pytest.raises(ConfigError, match="missing required field"):
            runner.load(p)

    def test_raises_on_non_list_yaml(self, tmp_path: Path) -> None:
        p = tmp_path / "gq.yaml"
        p.write_text("key: value\n", encoding="utf-8")
        runner = EvalRunner()
        with pytest.raises(ConfigError, match="must contain a YAML list"):
            runner.load(p)

    def test_empty_yaml_returns_empty(self, tmp_path: Path) -> None:
        p = tmp_path / "gq.yaml"
        p.write_text("", encoding="utf-8")
        runner = EvalRunner()
        entries = runner.load(p)
        assert entries == []


class TestEvalRunnerFilterForDialect:
    def test_filters_by_dialect(self) -> None:
        runner = EvalRunner()
        entries = [_ENTRY_SQLITE, _ENTRY_PG_ONLY, _ENTRY_INACTIVE]
        result = runner.filter_for_dialect(entries, "sqlite")
        assert len(result) == 1
        assert result[0]["id"] == "sales-001"

    def test_excludes_inactive(self) -> None:
        runner = EvalRunner()
        entries = [_ENTRY_INACTIVE]
        result = runner.filter_for_dialect(entries, "sqlite")
        assert result == []

    def test_multi_dialect_entry_included_for_each(self) -> None:
        runner = EvalRunner()
        entries = [_ENTRY_SQLITE]
        pg_result = runner.filter_for_dialect(entries, "postgresql")
        sqlite_result = runner.filter_for_dialect(entries, "sqlite")
        assert len(pg_result) == 1
        assert len(sqlite_result) == 1

    def test_empty_entries(self) -> None:
        runner = EvalRunner()
        assert runner.filter_for_dialect([], "sqlite") == []


class TestEvalRunnerRun:
    def _make_engine(self, tmp_path: Path) -> Any:
        """Build a real QueryEngine backed by an in-memory SQLite DB."""
        from open_data_agent.db.dialect import SQLiteAdapter
        from open_data_agent.db.query import QueryEngine

        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
        conn.execute("INSERT INTO customers VALUES (1, 'Alice')")
        conn.commit()

        adapter = SQLiteAdapter()
        return QueryEngine(adapter, conn), adapter

    def test_passing_query(self, tmp_path: Path) -> None:
        engine, adapter = self._make_engine(tmp_path)
        runner = EvalRunner()
        entries = [_ENTRY_SQLITE]
        results = runner.run(entries, adapter, engine)
        assert len(results) == 1
        assert results[0]["passed"] is True
        assert results[0]["row_count"] >= 1

    def test_failing_query_zero_rows(self, tmp_path: Path) -> None:
        from open_data_agent.db.dialect import SQLiteAdapter
        from open_data_agent.db.query import QueryEngine

        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE empty_table (id INTEGER)")
        conn.commit()
        engine = QueryEngine(SQLiteAdapter(), conn)
        adapter = SQLiteAdapter()

        runner = EvalRunner()
        entries = [
            {
                "id": "test-001",
                "question": "Zero rows",
                "sql": "SELECT * FROM empty_table",
                "dialects": ["sqlite"],
                "active": True,
            }
        ]
        results = runner.run(entries, adapter, engine, min_rows=1)
        assert results[0]["passed"] is False
        assert results[0]["row_count"] == 0

    def test_failing_query_with_error(self, tmp_path: Path) -> None:
        from open_data_agent.db.dialect import SQLiteAdapter
        from open_data_agent.db.query import QueryEngine

        conn = sqlite3.connect(":memory:")
        engine = QueryEngine(SQLiteAdapter(), conn)
        adapter = SQLiteAdapter()

        runner = EvalRunner()
        entries = [
            {
                "id": "err-001",
                "question": "Bad table",
                "sql": "SELECT * FROM nonexistent_table_xyz",
                "dialects": ["sqlite"],
                "active": True,
            }
        ]
        results = runner.run(entries, adapter, engine)
        assert results[0]["passed"] is False
        assert results[0]["error"] is not None

    def test_result_fields_present(self, tmp_path: Path) -> None:
        engine, adapter = self._make_engine(tmp_path)
        runner = EvalRunner()
        results = runner.run([_ENTRY_SQLITE], adapter, engine)
        required = {"id", "question", "sql", "passed", "row_count", "duration_ms", "error"}
        assert required.issubset(set(results[0].keys()))


class TestEvalRunnerNextId:
    def test_generates_first_id(self) -> None:
        runner = EvalRunner()
        assert runner.next_id_for_domain([], "sales") == "sales-001"

    def test_increments_existing(self) -> None:
        runner = EvalRunner()
        entries = [{"id": "sales-001"}, {"id": "sales-002"}]
        assert runner.next_id_for_domain(entries, "sales") == "sales-003"

    def test_different_domain_does_not_interfere(self) -> None:
        runner = EvalRunner()
        entries = [{"id": "orders-005"}]
        assert runner.next_id_for_domain(entries, "sales") == "sales-001"


class TestEvalRunnerAppendEntry:
    def test_creates_file_and_appends(self, tmp_path: Path) -> None:
        p = tmp_path / "evals" / "gq.yaml"
        runner = EvalRunner()
        entry = {
            "id": "sales-001",
            "question": "q",
            "sql": "SELECT 1",
            "dialects": ["sqlite"],
            "active": True,
        }
        runner.append_entry(p, entry, [])
        assert p.exists()
        loaded = runner.load(p)
        assert len(loaded) == 1
        assert loaded[0]["id"] == "sales-001"

    def test_rejects_duplicate_id(self, tmp_path: Path) -> None:
        p = tmp_path / "gq.yaml"
        runner = EvalRunner()
        entry = {
            "id": "sales-001",
            "question": "q",
            "sql": "SELECT 1",
            "dialects": ["sqlite"],
            "active": True,
        }
        runner.append_entry(p, entry, [])
        with pytest.raises(ConfigError, match="already exists"):
            runner.append_entry(p, entry, runner.load(p))

    def test_appends_to_existing(self, tmp_path: Path) -> None:
        p = tmp_path / "gq.yaml"
        runner = EvalRunner()
        e1 = {
            "id": "s-001",
            "question": "q1",
            "sql": "SELECT 1",
            "dialects": ["sqlite"],
            "active": True,
        }
        e2 = {
            "id": "s-002",
            "question": "q2",
            "sql": "SELECT 2",
            "dialects": ["sqlite"],
            "active": True,
        }
        runner.append_entry(p, e1, [])
        runner.append_entry(p, e2, runner.load(p))
        loaded = runner.load(p)
        assert len(loaded) == 2
