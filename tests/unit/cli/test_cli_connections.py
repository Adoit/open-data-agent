"""Unit tests for oda connections and oda connect commands."""

from __future__ import annotations

import stat
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from open_data_agent.cli import cli
from open_data_agent.db.connection import ConnectionManager, sanitise_dsn
from open_data_agent.exceptions import ConfigError

# ── sanitise_dsn ─────────────────────────────────────────────────────────────


class TestSanitiseDsn:
    def test_masks_url_style_password(self) -> None:
        dsn = "postgresql://user:s3cr3t@localhost:5432/mydb"
        result = sanitise_dsn(dsn)
        assert "s3cr3t" not in result
        assert "***" in result

    def test_masks_key_value_password(self) -> None:
        dsn = "host=localhost user=alice password=secret"
        result = sanitise_dsn(dsn)
        assert "secret" not in result
        assert "***" in result

    def test_preserves_non_sensitive_parts(self) -> None:
        dsn = "postgresql://user:pass@localhost:5432/db"
        result = sanitise_dsn(dsn)
        assert "localhost" in result
        assert "5432" in result


# ── ConnectionManager ─────────────────────────────────────────────────────────


class TestConnectionManager:
    _BASE_PARAMS = {
        "db_type": "postgresql",
        "host": "localhost",
        "port": 5432,
        "database": "mydb",
        "username": "alice",
        "password": "s3cr3t",
    }

    def test_save_and_reload_round_trip(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        mgr.save_connection("my-pg", self._BASE_PARAMS)
        loaded = mgr.get_connection("my-pg")
        assert loaded["host"] == "localhost"
        assert loaded["password"] == "s3cr3t"

    def test_list_connections_no_passwords(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        mgr.save_connection("my-pg", self._BASE_PARAMS)
        entries = mgr.list_connections()
        assert len(entries) == 1
        entry = entries[0]
        assert "password" not in entry
        assert entry["name"] == "my-pg"

    def test_remove_connection(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        mgr.save_connection("my-pg", self._BASE_PARAMS)
        mgr.remove_connection("my-pg")
        assert not mgr.connection_exists("my-pg")

    def test_remove_nonexistent_raises_config_error(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        with pytest.raises(ConfigError):
            mgr.remove_connection("nonexistent")

    def test_get_nonexistent_raises_config_error(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        with pytest.raises(ConfigError):
            mgr.get_connection("nonexistent")

    def test_invalid_db_type_raises_config_error(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        bad_params = {**self._BASE_PARAMS, "db_type": "mssql"}
        with pytest.raises(ConfigError, match="Invalid db_type"):
            mgr.save_connection("bad", bad_params)

    def test_missing_fields_raises_config_error(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        with pytest.raises(ConfigError, match="Missing connection fields"):
            mgr.save_connection("bad", {"db_type": "postgresql"})

    @pytest.mark.skipif(sys.platform == "win32", reason="chmod not applicable on Windows")
    def test_connections_yaml_has_0o600_permissions(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        mgr.save_connection("my-pg", self._BASE_PARAMS)
        path = tmp_path / "connections.yaml"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


# ── Active connection state ───────────────────────────────────────────────────


class TestActiveConnection:
    _BASE_PARAMS = {
        "db_type": "postgresql",
        "host": "localhost",
        "port": 5432,
        "database": "mydb",
        "username": "alice",
        "password": "s3cr3t",
    }

    def test_set_and_get_active_connection(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        mgr.save_connection("my-pg", self._BASE_PARAMS)
        mgr.set_active_connection("my-pg")
        assert mgr.get_active_connection() == "my-pg"

    def test_get_active_returns_none_when_not_set(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        assert mgr.get_active_connection() is None

    def test_set_active_nonexistent_raises_config_error(self, tmp_path: Path) -> None:
        mgr = ConnectionManager(config_dir=tmp_path)
        with pytest.raises(ConfigError):
            mgr.set_active_connection("nonexistent")


# ── CLI commands ──────────────────────────────────────────────────────────────


class TestConnectionsListCLI:
    def test_list_empty_shows_message(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_connections.ConnectionManager") as MockMgr:
            MockMgr.return_value.list_connections.return_value = []
            result = runner.invoke(cli, ["connections", "list"])
        assert result.exit_code == 0
        assert "No connections" in result.output

    def test_list_shows_connections(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_connections.ConnectionManager") as MockMgr:
            MockMgr.return_value.list_connections.return_value = [
                {
                    "name": "my-pg",
                    "db_type": "postgresql",
                    "host": "localhost",
                    "port": 5432,
                    "database": "mydb",
                    "username": "alice",
                }
            ]
            result = runner.invoke(cli, ["connections", "list"])
        assert result.exit_code == 0
        assert "my-pg" in result.output
        assert "password" not in result.output.lower()


class TestConnectionsRemoveCLI:
    def test_remove_nonexistent_exits_nonzero(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_connections.ConnectionManager") as MockMgr:
            MockMgr.return_value.remove_connection.side_effect = ConfigError("Not found")
            result = runner.invoke(cli, ["connections", "remove", "nonexistent"])
        assert result.exit_code != 0


class TestConnectCLI:
    def test_connect_sets_active(self, tmp_path: Path) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_connections.ConnectionManager") as MockMgr:
            MockMgr.return_value.get_connection.return_value = {
                "db_type": "postgresql",
                "host": "localhost",
                "database": "mydb",
            }
            MockMgr.return_value.set_active_connection.return_value = None
            result = runner.invoke(cli, ["connect", "my-pg"])
        assert result.exit_code == 0
        assert "my-pg" in result.output

    def test_connect_missing_name_exits_nonzero(self) -> None:
        runner = CliRunner()
        with patch("open_data_agent.cli_connections.ConnectionManager") as MockMgr:
            MockMgr.return_value.get_connection.side_effect = ConfigError("Not found")
            result = runner.invoke(cli, ["connect", "nonexistent"])
        assert result.exit_code != 0
