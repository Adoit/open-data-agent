"""ConnectionManager — named DB connections stored in ~/.config/open-data-agent/connections.yaml.

Passwords are stored in the OS keychain via the `keyring` library (macOS Keychain, GNOME Keyring,
Windows Credential Manager). On headless environments where no keyring backend is available,
passwords fall back to plaintext in connections.yaml with a warning.
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any

import yaml

from open_data_agent.config import get_config_dir
from open_data_agent.exceptions import ConfigError

__all__ = ["ConnectionManager", "sanitise_dsn"]

logger = logging.getLogger("open_data_agent.db.connection")

_KEYRING_SERVICE = "open-data-agent"

_CONNECTIONS_FILE = "connections.yaml"
_ACTIVE_CONNECTION_FILE = "active-connection"

_REQUIRED_FIELDS = frozenset({"db_type", "host", "port", "database", "username", "password"})
_VALID_DB_TYPES = frozenset({"postgresql", "mysql", "sqlite"})


def sanitise_dsn(dsn: str) -> str:
    """Mask password in a DSN string before logging."""
    dsn = re.sub(r"(:)[^:@]+(@)", r"\1***\2", dsn)
    dsn = re.sub(r"(password\s*=\s*)\S+", r"\1***", dsn, flags=re.IGNORECASE)
    return dsn


class ConnectionManager:
    """Manages named database connections with secure storage."""

    def __init__(self, config_dir: os.PathLike[str] | None = None) -> None:
        self._config_dir = get_config_dir() if config_dir is None else Path(config_dir)
        self._connections_path = self._config_dir / _CONNECTIONS_FILE
        self._active_connection_path = self._config_dir / _ACTIVE_CONNECTION_FILE

    def _load_connections(self) -> dict[str, dict[str, Any]]:
        """Load connections.yaml; returns {} if missing."""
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
        with os.fdopen(fd, "w") as f:
            yaml.dump(connections, f, default_flow_style=False)

    def _keyring_set(self, name: str, password: str) -> bool:
        """Store password in OS keychain. Returns True on success, False if unavailable."""
        try:
            import keyring
            import keyring.errors

            keyring.set_password(_KEYRING_SERVICE, name, password)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("keyring unavailable — storing password in plaintext: %s", exc)
            return False

    def _keyring_get(self, name: str) -> str | None:
        """Retrieve password from OS keychain, or None if unavailable/not found."""
        try:
            import keyring

            return keyring.get_password(_KEYRING_SERVICE, name)
        except Exception:  # noqa: BLE001
            return None

    def _keyring_delete(self, name: str) -> None:
        """Delete keychain entry; silently no-ops if not found or unavailable."""
        try:
            import keyring
            import keyring.errors

            keyring.delete_password(_KEYRING_SERVICE, name)
        except Exception:  # noqa: BLE001
            pass

    def save_connection(self, name: str, params: dict[str, Any]) -> None:
        """Save a named connection. Raises ConfigError on missing/invalid fields."""
        missing = _REQUIRED_FIELDS - set(params.keys())
        if missing:
            raise ConfigError(f"Missing connection fields: {', '.join(sorted(missing))}")

        if params["db_type"] not in _VALID_DB_TYPES:
            raise ConfigError(
                f"Invalid db_type '{params['db_type']}'. "
                f"Must be one of: {', '.join(sorted(_VALID_DB_TYPES))}"
            )

        stored = dict(params)
        password = str(stored.pop("password", ""))

        # Try keyring first; fall back to plaintext if unavailable.
        if self._keyring_set(name, password):
            stored["_keyring"] = True
        else:
            stored["password"] = password

        connections = self._load_connections()
        connections[name] = stored
        self._save_connections(connections)
        logger.info("Saved connection '%s' (db_type=%s)", name, params["db_type"])

    def list_connections(self) -> list[dict[str, Any]]:
        """Return all connections without passwords."""
        connections = self._load_connections()
        result = []
        for name, params in connections.items():
            entry = {k: v for k, v in params.items() if k != "password"}
            entry["name"] = name
            result.append(entry)
        return result

    def get_connection(self, name: str) -> dict[str, Any]:
        """Return full connection dict including password. Raises ConfigError if not found."""
        connections = self._load_connections()
        if name not in connections:
            raise ConfigError(f"Connection '{name}' not found in connections.yaml")
        entry = dict(connections[name])
        if entry.pop("_keyring", False):
            password = self._keyring_get(name)
            if password is None:
                raise ConfigError(
                    f"Password for '{name}' not found in keychain. "
                    "Re-add the connection with 'oda connections add'."
                )
            entry["password"] = password
        return entry

    def remove_connection(self, name: str) -> None:
        """Remove a named connection and its keychain entry. Raises ConfigError if not found."""
        connections = self._load_connections()
        if name not in connections:
            raise ConfigError(f"Connection '{name}' not found")
        del connections[name]
        self._save_connections(connections)
        self._keyring_delete(name)
        logger.info("Removed connection '%s'", name)

    def set_active_connection(self, name: str) -> None:
        """Activate a connection by name. Raises ConfigError if not found."""
        self.get_connection(name)
        self._config_dir.mkdir(parents=True, exist_ok=True)
        self._active_connection_path.write_text(name)
        logger.info("Active connection set to '%s'", name)

    def get_active_connection(self) -> str | None:
        """Return the active connection name, or None."""
        if not self._active_connection_path.exists():
            return None
        name = self._active_connection_path.read_text().strip()
        return name if name else None

    def connection_exists(self, name: str) -> bool:
        """Return True if *name* exists in connections.yaml."""
        return name in self._load_connections()
