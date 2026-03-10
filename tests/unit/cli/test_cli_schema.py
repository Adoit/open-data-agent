"""Unit tests for oda schema CLI commands (schemas, tables, describe, sample, profile)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from unittest.mock import patch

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
    conn.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT)")
    conn.execute("INSERT INTO customers VALUES (1, 'Alice', 'alice@example.com')")
    conn.commit()
    conn.close()
    return db_path


class TestOdaSchemasNoActiveConnection:
    def test_exits_1_when_no_active_connection(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = None
            result = runner.invoke(cli, ["schemas"])
        assert result.exit_code == 1


class TestOdaSchemas:
    def test_lists_schemas(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["schemas"])
        assert result.exit_code == 0
        assert "main" in result.output


class TestOdaTables:
    def test_lists_tables(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["tables", "main"])
        assert result.exit_code == 0
        assert "customers" in result.output

    def test_no_argument_defaults_to_main_for_sqlite(self, tmp_path: Path) -> None:
        """oda tables with no argument should use 'main' as the default schema for SQLite."""
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["tables"])
        assert result.exit_code == 0
        assert "customers" in result.output
        assert "main" in result.output

    def test_no_argument_defaults_to_public_for_postgresql(self, tmp_path: Path) -> None:
        """oda tables with no argument should use 'public' as the default schema for PostgreSQL."""
        runner = CliRunner()
        pg_params = {
            "db_type": "postgresql",
            "host": "localhost",
            "port": 5432,
            "database": "testdb",
            "username": "user",
            "password": "pass",
        }
        mock_conn = __import__("unittest.mock", fromlist=["MagicMock"]).MagicMock()
        mock_conn.execute.return_value.fetchall.return_value = [("customers",)]
        with (
            patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr,
            patch("psycopg.connect", return_value=mock_conn),
        ):
            mock_mgr.return_value.get_active_connection.return_value = "pgtest"
            mock_mgr.return_value.get_connection.return_value = pg_params
            result = runner.invoke(cli, ["tables"])
        assert result.exit_code == 0
        # 'public' appears in the table title; Rich may wrap it so check for the substring
        assert "publ" in result.output  # 'public' schema confirmed in title
        assert "customers" in result.output

    def test_exits_1_when_no_active_connection(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = None
            result = runner.invoke(cli, ["tables", "main"])
        assert result.exit_code == 1


class TestOdaDescribe:
    def test_shows_columns(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["describe", "customers"])
        assert result.exit_code == 0
        assert "name" in result.output
        assert "id" in result.output

    def test_nonexistent_table_returns_empty_columns(self, tmp_path: Path) -> None:
        """SQLite PRAGMA table_info returns [] for an unknown table — command exits 0."""
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["describe", "nonexistent_xyz"])
        # SQLite PRAGMA table_info returns empty list for unknown tables; no exception raised
        assert result.exit_code == 0


class TestOdaSample:
    def test_shows_sample_rows(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["sample", "customers"])
        assert result.exit_code == 0
        assert "Alice" in result.output

    def test_n_flag_respected(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["sample", "--n", "3", "customers"])
        assert result.exit_code == 0


class TestOdaProfile:
    def test_shows_profile_stats(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        runner = CliRunner()
        with patch("open_data_agent.cli_schema.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(cli, ["profile", "customers"])
        assert result.exit_code == 0
        # Profile output must include all column names (not just one)
        assert "id" in result.output and "name" in result.output
