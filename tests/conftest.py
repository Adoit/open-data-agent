"""Shared pytest fixtures for all tests.

Key fixtures:
    sqlite_db: session-scoped in-memory SQLite connection with standard fixture schema.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from pathlib import Path

import pytest

_FIXTURES_DIR = Path(__file__).parent / "fixtures"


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
