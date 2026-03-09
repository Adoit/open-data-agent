"""Unit tests for oda init command."""

from __future__ import annotations

import stat
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from open_data_agent.cli import cli


class TestOdaInit:
    def test_creates_config_dir(self, tmp_path: Path) -> None:
        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            result = runner.invoke(cli, ["init"])

        assert result.exit_code == 0
        assert config_dir.exists()

    def test_creates_connections_yaml(self, tmp_path: Path) -> None:
        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            runner.invoke(cli, ["init"])

        connections_file = config_dir / "connections.yaml"
        assert connections_file.exists()

    def test_creates_config_yaml(self, tmp_path: Path) -> None:
        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            runner.invoke(cli, ["init"])

        config_file = config_dir / "config.yaml"
        assert config_file.exists()

    @pytest.mark.skipif(sys.platform == "win32", reason="chmod not meaningful on Windows")
    def test_connections_yaml_has_secure_permissions(self, tmp_path: Path) -> None:
        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            runner.invoke(cli, ["init"])

        connections_file = config_dir / "connections.yaml"
        file_stat = connections_file.stat()
        # Only owner should have read/write (0o600)
        assert stat.S_IMODE(file_stat.st_mode) == 0o600

    def test_idempotent_second_run(self, tmp_path: Path) -> None:
        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            runner.invoke(cli, ["init"])
            # Write something to config.yaml to verify it's not overwritten
            config_file = config_dir / "config.yaml"
            original_content = config_file.read_text()

            result = runner.invoke(cli, ["init"])

        assert result.exit_code == 0
        assert "Already initialised." in result.output
        # Existing file unchanged
        assert config_file.read_text() == original_content

    def test_prints_next_steps(self, tmp_path: Path) -> None:
        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            result = runner.invoke(cli, ["init"])

        assert "oda connections add" in result.output
        assert "oda connect" in result.output
        assert "oda docs generate" in result.output

    def test_help_shows_description(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["init", "--help"])
        assert result.exit_code == 0
        assert "Initialise" in result.output or "config directory" in result.output

    def test_config_yaml_has_default_values(self, tmp_path: Path) -> None:
        import yaml

        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            runner.invoke(cli, ["init"])

        config_file = config_dir / "config.yaml"
        data = yaml.safe_load(config_file.read_text())
        assert data["row_limit"] == 1000
        assert data["strict_mode"] is False
        assert data["log_level"] == "INFO"

    def test_no_rich_markup_in_output(self, tmp_path: Path) -> None:
        """Regression: cli_init must not print '[green]' or '[/green]' literally."""
        runner = CliRunner()
        config_dir = tmp_path / "open-data-agent"

        with patch("open_data_agent.cli_init.get_config_dir", return_value=config_dir):
            result = runner.invoke(cli, ["init"])

        assert "[green]" not in result.output
        assert "[/green]" not in result.output
        # Checkmark should appear as the actual Unicode character, not markup
        assert "✓" in result.output
