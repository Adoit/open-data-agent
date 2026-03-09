"""Unit tests for oda docs CLI commands (generate, status)."""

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
    conn.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO customers VALUES (1, 'Alice')")
    conn.commit()
    conn.close()
    return db_path


class TestOdaDocsGenerateNoActiveConnection:
    def test_exits_1_when_no_active_connection(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_docs.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = None
            result = runner.invoke(cli, ["docs", "generate"])
        assert result.exit_code == 1


class TestOdaDocsGenerate:
    def test_generates_catalog_files(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        out_dir = tmp_path / "catalog"
        runner = CliRunner()
        with patch("open_data_agent.cli_docs.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(
                cli, ["docs", "generate", "--output-dir", str(out_dir)]
            )
        assert result.exit_code == 0
        assert (out_dir / "_index.md").exists()
        assert (out_dir / "main" / "customers.md").exists()

    def test_output_shows_tables_generated(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        out_dir = tmp_path / "catalog"
        runner = CliRunner()
        with patch("open_data_agent.cli_docs.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            result = runner.invoke(
                cli, ["docs", "generate", "--output-dir", str(out_dir)]
            )
        assert result.exit_code == 0
        assert "tables written" in result.output or "generated" in result.output.lower()

    def test_skip_existing_flag_accepted(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        out_dir = tmp_path / "catalog"
        runner = CliRunner()
        with patch("open_data_agent.cli_docs.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            # First run
            runner.invoke(cli, ["docs", "generate", "--output-dir", str(out_dir)])
            # Second run with --skip-existing
            result = runner.invoke(
                cli, ["docs", "generate", "--skip-existing", "--output-dir", str(out_dir)]
            )
        assert result.exit_code == 0


class TestOdaDocsStatus:
    def test_exits_1_when_no_active_connection(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_docs.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = None
            result = runner.invoke(cli, ["docs", "status"])
        assert result.exit_code == 1

    def test_exits_1_when_a_table_doc_is_missing(self, tmp_path: Path) -> None:
        """Generate docs then delete one table doc — status should exit 1 (missing)."""
        db_path = _setup_db(tmp_path)
        out_dir = tmp_path / "catalog"
        runner = CliRunner()
        with patch("open_data_agent.cli_docs.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            # Generate first so the catalog exists
            runner.invoke(cli, ["docs", "generate", "--output-dir", str(out_dir)])
            # Delete one table doc to simulate missing
            table_doc = out_dir / "main" / "customers.md"
            if table_doc.exists():
                table_doc.unlink()
            result = runner.invoke(
                cli, ["docs", "status", "--output-dir", str(out_dir)]
            )
        assert result.exit_code == 1

    def test_exits_0_when_docs_fresh(self, tmp_path: Path) -> None:
        db_path = _setup_db(tmp_path)
        out_dir = tmp_path / "catalog"
        runner = CliRunner()
        with patch("open_data_agent.cli_docs.ConnectionManager") as mock_mgr:
            mock_mgr.return_value.get_active_connection.return_value = "test"
            mock_mgr.return_value.get_connection.return_value = _make_params(db_path)
            # Generate first
            runner.invoke(cli, ["docs", "generate", "--output-dir", str(out_dir)])
            # Status should pass
            result = runner.invoke(
                cli, ["docs", "status", "--output-dir", str(out_dir)]
            )
        assert result.exit_code == 0
