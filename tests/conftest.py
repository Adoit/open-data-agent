"""Shared pytest fixtures for all tests."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import pytest

_FIXTURES_DIR = Path(__file__).parent / "fixtures"

# ---------------------------------------------------------------------------
# Keyring: replace OS keychain with an in-memory dict for all unit tests.
# Without this, tests would either require a real keychain or fail on CI.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def mock_keyring() -> Generator[dict[str, str], None, None]:
    """Autouse fixture: redirect keyring to an in-memory store for all tests."""
    store: dict[str, str] = {}

    def _set(name: str, password: str) -> bool:
        store[name] = password
        return True

    def _get(name: str) -> str | None:
        return store.get(name)

    def _delete(name: str) -> None:
        store.pop(name, None)

    with (
        patch.object(
            __import__(
                "open_data_agent.db.connection", fromlist=["ConnectionManager"]
            ).ConnectionManager,
            "_keyring_set",
            lambda self, n, p: _set(n, p),
        ),
        patch.object(
            __import__(
                "open_data_agent.db.connection", fromlist=["ConnectionManager"]
            ).ConnectionManager,
            "_keyring_get",
            lambda self, n: _get(n),
        ),
        patch.object(
            __import__(
                "open_data_agent.db.connection", fromlist=["ConnectionManager"]
            ).ConnectionManager,
            "_keyring_delete",
            lambda self, n: _delete(n),
        ),
    ):
        yield store


@pytest.fixture(scope="session")
def sqlite_db() -> Generator[sqlite3.Connection, None, None]:
    """Return a session-scoped in-memory SQLite connection with the standard fixture schema.

    Tables: customers, orders, products (see tests/fixtures/schema.sql)
    check_same_thread=False is required because QueryEngine executes queries in a worker thread.
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row

    schema_sql = (_FIXTURES_DIR / "schema.sql").read_text()
    conn.executescript(schema_sql)
    conn.commit()

    yield conn

    conn.close()


@pytest.fixture(scope="session")
def sqlite_db_with_data() -> Generator[sqlite3.Connection, None, None]:
    """Session-scoped in-memory SQLite connection with standard schema AND seed data.

    check_same_thread=False is required because QueryEngine executes queries in a worker thread.
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row

    schema_sql = (_FIXTURES_DIR / "schema.sql").read_text()
    seed_sql = (_FIXTURES_DIR / "seed_data.sql").read_text()
    conn.executescript(schema_sql)
    conn.executescript(seed_sql)
    conn.commit()

    yield conn

    conn.close()
