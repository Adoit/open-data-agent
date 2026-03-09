"""Unit tests for oda eval CLI commands (run, results, add)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

import yaml
from click.testing import CliRunner

from open_data_agent.cli import cli


def _make_params(db_path: str) -> dict:
    return {
        "db_type": "sqlite",
        "database": db_path,
        "host": "localhost",
        "port": 0,
        "username": "",
        "password": "",
    }


def _setup_db(tmp_path: Path) -> str:
    db_path = str(tmp_path / "test.db")
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO customers VALUES (1, 'Alice')")
    conn.commit()
    conn.close()
    return db_path


def _write_golden(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.dump(entries), encoding="utf-8")


class TestOdaEvalRunNoActiveConnection:
    def test_exits_1_when_no_active_connection(self, tmp_path: Path) -> None:
        gq = tmp_path / "evals" / "golden_queries.yaml"
        _write_golden(gq, [])
        runner = CliRunner()
        with patch("open_data_agent.cli_eval._get_active_connection", return_value=None):
            result = runner.invoke(cli, ["eval", "run", "--path", str(gq)])
        assert result.exit_code == 1


class TestOdaEvalRunHappyPath:
    def test_run_passes_with_valid_golden_query(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        gq = tmp_path / "evals" / "golden_queries.yaml"
        _write_golden(
            gq,
            [
                {
                    "id": "customers-001",
                    "question": "How many customers?",
                    "sql": "SELECT COUNT(*) FROM customers",
                    "dialects": ["sqlite"],
                    "active": True,
                }
            ],
        )
        runner = CliRunner()
        with (
            patch(
                "open_data_agent.cli_eval._get_active_connection", return_value=("test", "sqlite")
            ),
            patch("open_data_agent.db.connection.ConnectionManager") as mock_mgr,
        ):
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["eval", "run", "--path", str(gq)])
        assert result.exit_code == 0
        assert "Passed:" in result.output

    def test_run_writes_results_file(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        gq = tmp_path / "evals" / "golden_queries.yaml"
        results_path = tmp_path / "evals" / "results" / "latest.json"
        _write_golden(
            gq,
            [
                {
                    "id": "customers-001",
                    "question": "q",
                    "sql": "SELECT COUNT(*) FROM customers",
                    "dialects": ["sqlite"],
                    "active": True,
                }
            ],
        )
        runner = CliRunner()
        with (
            patch(
                "open_data_agent.cli_eval._get_active_connection", return_value=("test", "sqlite")
            ),
            patch("open_data_agent.db.connection.ConnectionManager") as mock_mgr,
            patch("open_data_agent.cli_eval._RESULTS_PATH", results_path),
        ):
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            runner.invoke(cli, ["eval", "run", "--path", str(gq)])
        assert results_path.exists()
        data = json.loads(results_path.read_text())
        assert len(data) == 1
        assert data[0]["id"] == "customers-001"

    def test_run_exits_1_on_failing_query(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        gq = tmp_path / "evals" / "golden_queries.yaml"
        _write_golden(
            gq,
            [
                {
                    "id": "fail-001",
                    "question": "Empty table",
                    "sql": "SELECT * FROM nonexistent_table_xyz",
                    "dialects": ["sqlite"],
                    "active": True,
                }
            ],
        )
        runner = CliRunner()
        with (
            patch(
                "open_data_agent.cli_eval._get_active_connection", return_value=("test", "sqlite")
            ),
            patch("open_data_agent.db.connection.ConnectionManager") as mock_mgr,
        ):
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["eval", "run", "--path", str(gq)])
        assert result.exit_code == 1

    def test_run_no_golden_queries_for_dialect(self, tmp_path: Path) -> None:
        gq = tmp_path / "evals" / "golden_queries.yaml"
        _write_golden(
            gq,
            [
                {
                    "id": "pg-001",
                    "question": "PG only",
                    "sql": "SELECT 1",
                    "dialects": ["postgresql"],
                    "active": True,
                }
            ],
        )
        runner = CliRunner()
        with patch(
            "open_data_agent.cli_eval._get_active_connection", return_value=("test", "sqlite")
        ):
            result = runner.invoke(cli, ["eval", "run", "--path", str(gq)])
        # No matching queries → exits 0 with info message
        assert result.exit_code == 0


class TestOdaEvalResults:
    def test_no_results_file_exits_0(self, tmp_path: Path) -> None:
        missing = tmp_path / "evals" / "results" / "latest.json"
        runner = CliRunner()
        result = runner.invoke(cli, ["eval", "results", "--path", str(missing)])
        assert result.exit_code == 0
        assert "No eval results" in result.output

    def test_shows_results_table(self, tmp_path: Path) -> None:
        results_path = tmp_path / "latest.json"
        results_path.write_text(
            json.dumps(
                [
                    {
                        "id": "sales-001",
                        "question": "How many?",
                        "sql": "SELECT COUNT(*) FROM t",
                        "passed": True,
                        "row_count": 1,
                        "duration_ms": 5.0,
                        "error": None,
                    }
                ]
            ),
            encoding="utf-8",
        )
        runner = CliRunner()
        result = runner.invoke(cli, ["eval", "results", "--path", str(results_path)])
        assert result.exit_code == 0
        assert "sales-001" in result.output
        assert "Passed:" in result.output


class TestOdaEvalAdd:
    def test_add_entry_non_interactive(self, tmp_path: Path) -> None:
        gq = tmp_path / "evals" / "golden_queries.yaml"
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "eval",
                "add",
                "--id",
                "sales-001",
                "--question",
                "How many customers?",
                "--sql",
                "SELECT COUNT(*) FROM customers",
                "--dialects",
                "sqlite",
                "--path",
                str(gq),
            ],
        )
        assert result.exit_code == 0
        assert gq.exists()
        assert "sales-001" in result.output

    def test_add_duplicate_id_exits_1(self, tmp_path: Path) -> None:
        gq = tmp_path / "evals" / "golden_queries.yaml"
        runner = CliRunner()
        # First add
        runner.invoke(
            cli,
            [
                "eval",
                "add",
                "--id",
                "sales-001",
                "--question",
                "q",
                "--sql",
                "SELECT 1",
                "--dialects",
                "sqlite",
                "--path",
                str(gq),
            ],
        )
        # Duplicate add
        result = runner.invoke(
            cli,
            [
                "eval",
                "add",
                "--id",
                "sales-001",
                "--question",
                "q2",
                "--sql",
                "SELECT 2",
                "--dialects",
                "sqlite",
                "--path",
                str(gq),
            ],
        )
        assert result.exit_code == 1

    def test_add_invalid_dialect_exits_1(self, tmp_path: Path) -> None:
        gq = tmp_path / "evals" / "golden_queries.yaml"
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "eval",
                "add",
                "--id",
                "sales-001",
                "--question",
                "q",
                "--sql",
                "SELECT 1",
                "--dialects",
                "oracle",
                "--path",
                str(gq),
            ],
        )
        assert result.exit_code == 1
