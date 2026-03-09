"""Unit tests for config.py — Config loading, merge order, path resolution."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from open_data_agent.config import Config, get_config, get_config_dir
from open_data_agent.exceptions import ConfigError


class TestGetConfigDir:
    def test_returns_path_object(self) -> None:
        result = get_config_dir()
        assert isinstance(result, Path)

    def test_ends_with_open_data_agent(self) -> None:
        result = get_config_dir()
        assert result.name == "open-data-agent"

    def test_parent_is_dot_config(self) -> None:
        result = get_config_dir()
        assert result.parent.name == ".config"

    def test_resolves_under_home(self) -> None:
        result = get_config_dir()
        assert str(result).startswith(str(Path.home()))


class TestConfigDefaults:
    def test_defaults_when_no_config_file(self, tmp_path: Path) -> None:
        """When no config.yaml exists, defaults are returned."""
        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config()
        assert config.row_limit == 1000
        assert config.max_row_limit == 10000
        assert config.query_timeout_seconds == 30
        assert config.docs_staleness_days == 7
        assert config.log_level == "INFO"
        assert config.strict_mode is False

    def test_config_is_dataclass(self) -> None:
        config = Config()
        assert hasattr(config, "row_limit")
        assert hasattr(config, "max_row_limit")
        assert hasattr(config, "query_timeout_seconds")
        assert hasattr(config, "docs_staleness_days")
        assert hasattr(config, "log_level")
        assert hasattr(config, "strict_mode")


class TestYamlOverride:
    def test_yaml_overrides_defaults(self, tmp_path: Path) -> None:
        """Values in config.yaml override defaults."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"row_limit": 500}))

        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config()

        assert config.row_limit == 500
        # Non-overridden values stay at defaults
        assert config.max_row_limit == 10000

    def test_yaml_strict_mode(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"strict_mode": True}))

        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config()

        assert config.strict_mode is True

    def test_missing_config_file_graceful_fallback(self, tmp_path: Path) -> None:
        """No config.yaml → no error, defaults returned."""
        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config()
        assert config.row_limit == 1000


class TestCliOverride:
    def test_cli_flag_overrides_yaml(self, tmp_path: Path) -> None:
        """CLI flag wins over config.yaml."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"row_limit": 500}))

        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config(row_limit=200)

        assert config.row_limit == 200

    def test_none_cli_override_does_not_apply(self, tmp_path: Path) -> None:
        """None CLI override should not overwrite config.yaml value."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"row_limit": 500}))

        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config(row_limit=None)

        assert config.row_limit == 500


class TestConnectionOptionsOverride:
    def test_connection_options_override_yaml(self, tmp_path: Path) -> None:
        """Per-connection options override global config.yaml."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(yaml.dump({"row_limit": 500}))

        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config(connection_options={"row_limit": 750})

        assert config.row_limit == 750

    def test_cli_overrides_connection_options(self, tmp_path: Path) -> None:
        """CLI flag wins over connection options."""
        with patch("open_data_agent.config.get_config_dir", return_value=tmp_path):
            config = get_config(connection_options={"row_limit": 750}, row_limit=100)
        assert config.row_limit == 100


class TestConfigError:
    def test_invalid_yaml_raises_config_error(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text(": invalid: yaml: [unclosed")

        with (
            patch("open_data_agent.config.get_config_dir", return_value=tmp_path),
            pytest.raises(ConfigError),
        ):
            get_config()

    def test_non_mapping_yaml_raises_config_error(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text("- item1\n- item2\n")

        with (
            patch("open_data_agent.config.get_config_dir", return_value=tmp_path),
            pytest.raises(ConfigError, match="Expected a YAML mapping"),
        ):
            get_config()
