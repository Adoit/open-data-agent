"""Unit tests for oda query CLI command."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from open_data_agent.cli import cli


def _active_connection_patches(tmp_path: Path):
    """Return a stack of patches that make the active connection point at a temp SQLite DB."""
    db_path = str(tmp_path / "test.db")
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO customers VALUES (1, 'Alice')")
    conn.commit()
    conn.close()

    params = {
        "db_type": "sqlite",
        "database": db_path,
        "host": "localhost",
        "port": 0,
        "username": "",
        "password": "",
    }
    return params


class TestOdaQueryNoActiveConnection:
    def test_exits_1_when_no_active_connection(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = None
            result = runner.invoke(cli, ["query", "SELECT 1"])
        assert result.exit_code == 1

    def test_error_message_shown_when_no_active_connection(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = None
            result = runner.invoke(cli, ["query", "SELECT 1"])
        assert "No active connection" in result.output


class TestOdaQueryHappyPath:
    def test_executes_select_and_prints_table(self, tmp_path: Path) -> None:
        params = _active_connection_patches(tmp_path)
        runner = CliRunner()
        with (
            patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr,
            patch("open_data_agent.cli_query._is_docs_stale", return_value=False),
        ):
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = params
            result = runner.invoke(cli, ["query", "SELECT * FROM customers"])
        assert result.exit_code == 0
        assert "Alice" in result.output

    def test_json_format_output(self, tmp_path: Path) -> None:
        import json

        params = _active_connection_patches(tmp_path)
        runner = CliRunner()
        with (
            patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr,
            patch("open_data_agent.cli_query._is_docs_stale", return_value=False),
        ):
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = params
            result = runner.invoke(cli, ["query", "--format", "json", "SELECT * FROM customers"])
        assert result.exit_code == 0
        # Extract just the JSON array from the output (truncation warning may follow it)
        json_end = result.output.rfind("]") + 1
        json_str = result.output[:json_end]
        parsed = json.loads(json_str)
        assert isinstance(parsed, list)
        assert len(parsed) == 1
        assert parsed[0]["name"] == "Alice"

    def test_csv_format_output(self, tmp_path: Path) -> None:
        import csv

        params = _active_connection_patches(tmp_path)
        runner = CliRunner()
        with (
            patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr,
            patch("open_data_agent.cli_query._is_docs_stale", return_value=False),
        ):
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = params
            result = runner.invoke(cli, ["query", "--format", "csv", "SELECT * FROM customers"])
        assert result.exit_code == 0
        # _is_docs_stale is mocked to False so no stale-docs warning is emitted.
        # The Click test runner merges stdout+stderr; strip any Rich warning lines
        # (which start with the ⚠ character written by err_console) so the CSV
        # parser only sees the header + data rows.
        csv_lines = [
            line for line in result.output.splitlines()
            if line and not line.startswith("\u26a0")
        ]
        reader = csv.DictReader(csv_lines)
        rows = list(reader)
        assert len(rows) == 1
        assert rows[0]["name"] == "Alice"


class TestOdaQueryStrictMode:
    def test_strict_mode_blocks_stale_docs(self, tmp_path: Path) -> None:
        params = _active_connection_patches(tmp_path)
        runner = CliRunner()
        with (
            patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr,
            patch("open_data_agent.cli_query._is_docs_stale", return_value=True),
        ):
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = params
            result = runner.invoke(cli, ["query", "--strict", "SELECT 1"])
        assert result.exit_code == 1

    def test_no_strict_warns_on_stale_docs_but_runs(self, tmp_path: Path) -> None:
        params = _active_connection_patches(tmp_path)
        runner = CliRunner()
        with (
            patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr,
            patch("open_data_agent.cli_query._is_docs_stale", return_value=True),
        ):
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = params
            result = runner.invoke(cli, ["query", "SELECT * FROM customers"])
        # Query should still execute (not blocked) and warning must be visible
        assert result.exit_code == 0
        assert "stale" in result.output.lower()


class TestOdaQuerySafetyError:
    def test_blocked_sql_exits_1(self, tmp_path: Path) -> None:
        params = _active_connection_patches(tmp_path)
        runner = CliRunner()
        with (
            patch("open_data_agent.cli_query.ConnectionManager") as mock_mgr,
            patch("open_data_agent.cli_query._is_docs_stale", return_value=False),
        ):
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = params
            result = runner.invoke(cli, ["query", "DROP TABLE customers"])
        assert result.exit_code == 1
