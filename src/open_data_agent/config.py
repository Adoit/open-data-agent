"""Configuration loading and path resolution (defaults → global yaml → connection options → CLI)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from open_data_agent.exceptions import ConfigError

__all__ = ["Config", "get_config", "get_config_dir"]

logger = logging.getLogger("open_data_agent.config")

_CONFIG_DIR_NAME = "open-data-agent"
_CONFIG_FILE_NAME = "config.yaml"


@dataclass
class Config:
    """Resolved configuration object.

    Field precedence: CLI flags > connection options > global config.yaml > defaults.
    """

    row_limit: int = 1000
    max_row_limit: int = 10000
    query_timeout_seconds: int = 30
    docs_staleness_days: int = 7
    log_level: str = "INFO"
    strict_mode: bool = False


def get_config_dir() -> Path:
    """Return the config directory path (~/.config/open-data-agent/)."""
    return Path.home() / ".config" / _CONFIG_DIR_NAME


def _load_yaml_file(path: Path) -> dict[str, Any]:
    """Load a YAML file, returning an empty dict if the file does not exist."""
    if not path.exists():
        logger.debug("Config file not found at %s — using defaults", path)
        return {}
    try:
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        if not isinstance(data, dict):
            raise ConfigError(f"Expected a YAML mapping in {path}, got {type(data).__name__}")
        return data
    except yaml.YAMLError as exc:
        raise ConfigError(f"Failed to parse YAML config at {path}: {exc}") from exc


def get_config(
    connection_options: dict[str, Any] | None = None,
    **cli_overrides: Any,
) -> Config:
    """Build and return a resolved Config, applying connection options and CLI overrides."""
    resolved: dict[str, Any] = {
        "row_limit": 1000,
        "max_row_limit": 10000,
        "query_timeout_seconds": 30,
        "docs_staleness_days": 7,
        "log_level": "INFO",
        "strict_mode": False,
    }

    global_config_path = get_config_dir() / _CONFIG_FILE_NAME
    global_yaml = _load_yaml_file(global_config_path)
    for key in resolved:
        if key in global_yaml:
            resolved[key] = global_yaml[key]

    if connection_options:
        for key in resolved:
            if key in connection_options:
                resolved[key] = connection_options[key]

    for key, value in cli_overrides.items():
        if value is not None and key in resolved:
            resolved[key] = value

    return Config(**resolved)
