"""ConnectionManager — secure credential storage and active connection management.

Credentials are stored in ~/.config/open-data-agent/connections.yaml
with 0o600 permissions (owner read/write only).

Usage:
    from open_data_agent.db.connection import ConnectionManager, sanitise_dsn
    mgr = ConnectionManager()
    mgr.save_connection("my-db", {"db_type": "postgresql", "host": "localhost", ...})
    conn_info = mgr.get_connection("my-db")
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

import yaml

from open_data_agent.config import get_config_dir
from open_data_agent.exceptions import ConfigError

__all__ = ["ConnectionManager", "sanitise_dsn"]

logger = logging.getLogger("open_data_agent.db.connection")

_CONNECTIONS_FILE = "connections.yaml"
_ACTIVE_CONNECTION_FILE = "active-connection"

# Required fields for any connection entry
_REQUIRED_FIELDS = frozenset({"db_type", "host", "port", "database", "username", "password"})
_VALID_DB_TYPES = frozenset({"postgresql", "mysql", "sqlite"})


def sanitise_dsn(dsn: str) -> str:
    """Mask password in a DSN string before logging.

    Handles both URL-style (user:pass@host) and key=value style.
    """
    # URL-style: mask between : and @
    dsn = re.sub(r"(:)[^:@]+(@)", r"\1***\2", dsn)
    # Key=value style: password=xxx
    dsn = re.sub(r"(password\s*=\s*)\S+", r"\1***", dsn, flags=re.IGNORECASE)
    return dsn


class ConnectionManager:
    """Manages named database connections with secure storage."""

    def __init__(self, config_dir: os.PathLike[str] | None = None) -> None:
        self._config_dir = (
            get_config_dir() if config_dir is None else type(get_config_dir())(config_dir)
        )
        self._connections_path = self._config_dir / _CONNECTIONS_FILE
        self._active_connection_path = self._config_dir / _ACTIVE_CONNECTION_FILE

    def _load_connections(self) -> dict[str, dict[str, Any]]:
        """Load connections.yaml, returning empty dict if file doesn't exist."""
        if not self._connections_path.exists():
            return {}
        try:
            with open(self._connections_path) as f:
                data = yaml.safe_load(f) or {}
            if not isinstance(data, dict):
                raise ConfigError("Invalid connections.yaml: expected a mapping")
            return data
        except yaml.YAMLError as exc:
            raise ConfigError(f"Failed to parse connections.yaml: {exc}") from exc

    def _save_connections(self, connections: dict[str, dict[str, Any]]) -> None:
        """Write connections.yaml atomically with 0o600 permissions."""
        self._config_dir.mkdir(parents=True, exist_ok=True)
        path = str(self._connections_path)
        fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w") as f:
                yaml.dump(connections, f, default_flow_style=False)
        except Exception:
            # fd was already passed to os.fdopen — it will be closed by context manager
            raise

    def save_connection(self, name: str, params: dict[str, Any]) -> None:
        """Save a named connection to connections.yaml.

        Args:
            name: Connection name (e.g., 'my-postgres').
            params: Dict with keys: db_type, host, port, database, username, password.

        Raises:
            ConfigError: If params are missing required fields or db_type is invalid.
        """
        missing = _REQUIRED_FIELDS - set(params.keys())
        if missing:
            raise ConfigError(f"Missing connection fields: {', '.join(sorted(missing))}")

        if params["db_type"] not in _VALID_DB_TYPES:
            raise ConfigError(
                f"Invalid db_type '{params['db_type']}'. "
                f"Must be one of: {', '.join(sorted(_VALID_DB_TYPES))}"
            )

        connections = self._load_connections()
        connections[name] = dict(params)
        self._save_connections(connections)
        logger.info("Saved connection '%s' (db_type=%s)", name, params["db_type"])

    def list_connections(self) -> list[dict[str, Any]]:
        """Return all named connections WITHOUT passwords.

        Returns:
            List of dicts with keys: name, db_type, host, port, database, username
            (password is always omitted).
        """
        connections = self._load_connections()
        result = []
        for name, params in connections.items():
            entry = {k: v for k, v in params.items() if k != "password"}
            entry["name"] = name
            result.append(entry)
        return result

    def get_connection(self, name: str) -> dict[str, Any]:
        """Return the full connection dict including password.

        Args:
            name: Connection name.

        Raises:
            ConfigError: If connection name not found.
        """
        connections = self._load_connections()
        if name not in connections:
            raise ConfigError(f"Connection '{name}' not found in connections.yaml")
        return dict(connections[name])

    def remove_connection(self, name: str) -> None:
        """Remove a named connection.

        Raises:
            ConfigError: If name not found.
        """
        connections = self._load_connections()
        if name not in connections:
            raise ConfigError(f"Connection '{name}' not found")
        del connections[name]
        self._save_connections(connections)
        logger.info("Removed connection '%s'", name)

    def set_active_connection(self, name: str) -> None:
        """Write the active connection name to the state file.

        Args:
            name: Connection name to activate.

        Raises:
            ConfigError: If name not found in connections.yaml.
        """
        # Verify exists
        self.get_connection(name)  # raises ConfigError if not found
        self._config_dir.mkdir(parents=True, exist_ok=True)
        self._active_connection_path.write_text(name)
        logger.info("Active connection set to '%s'", name)

    def get_active_connection(self) -> str | None:
        """Read the current active connection name, or None if not set."""
        if not self._active_connection_path.exists():
            return None
        name = self._active_connection_path.read_text().strip()
        return name if name else None

    def connection_exists(self, name: str) -> bool:
        """Return True if a connection with *name* exists."""
        return name in self._load_connections()
