"""Unit tests for SafetyChecker."""

from __future__ import annotations

import pytest

from open_data_agent.db.dialect import MySQLAdapter, PostgreSQLAdapter, SQLiteAdapter
from open_data_agent.db.safety import SafetyChecker
from open_data_agent.exceptions import SafetyError


@pytest.fixture
def sqlite_checker() -> SafetyChecker:
    return SafetyChecker(SQLiteAdapter())


@pytest.fixture
def pg_checker() -> SafetyChecker:
    return SafetyChecker(PostgreSQLAdapter())


@pytest.fixture
def mysql_checker() -> SafetyChecker:
    return SafetyChecker(MySQLAdapter())


class TestAllowedPrefixes:
    def test_select_passes_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        sqlite_checker.validate("SELECT * FROM customers")

    def test_with_passes_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        sqlite_checker.validate("WITH cte AS (SELECT 1) SELECT * FROM cte")

    def test_pragma_passes_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        sqlite_checker.validate("PRAGMA table_info(customers)")

    def test_explain_passes_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        sqlite_checker.validate("EXPLAIN SELECT * FROM orders")

    def test_select_passes_pg(self, pg_checker: SafetyChecker) -> None:
        pg_checker.validate("SELECT 1")

    def test_select_passes_mysql(self, mysql_checker: SafetyChecker) -> None:
        mysql_checker.validate("SELECT name FROM users")


class TestBlockedPrefixes:
    def test_insert_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError, match="INSERT"):
            sqlite_checker.validate("INSERT INTO customers VALUES (1, 'Alice')")

    def test_update_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("UPDATE customers SET name='Bob' WHERE id=1")

    def test_delete_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("DELETE FROM customers WHERE id=1")

    def test_drop_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("DROP TABLE customers")

    def test_create_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("CREATE TABLE foo (id INT)")

    def test_alter_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("ALTER TABLE customers ADD COLUMN age INT")

    def test_truncate_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("TRUNCATE TABLE customers")

    def test_case_insensitive_insert_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("insert into customers values (1,'x')")


class TestDangerousPatterns:
    def test_attach_database_blocked_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError, match="dangerous pattern"):
            sqlite_checker.validate("SELECT 1; ATTACH DATABASE 'evil.db' AS e")

    def test_semicolon_drop_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("SELECT 1; DROP TABLE customers")

    def test_copy_blocked_pg(self, pg_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            pg_checker.validate("SELECT 1; COPY customers TO '/tmp/out.csv'")

    def test_load_data_blocked_mysql(self, mysql_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            mysql_checker.validate("SELECT 1; LOAD DATA INFILE '/etc/passwd' INTO TABLE t")


class TestPerAdapterPrefixes:
    """Verify dialect-specific safe/blocked prefix behaviour per FR9 spec."""

    def test_show_allowed_pg(self, pg_checker: SafetyChecker) -> None:
        pg_checker.validate("SHOW search_path")

    def test_show_allowed_mysql(self, mysql_checker: SafetyChecker) -> None:
        mysql_checker.validate("SHOW TABLES")

    def test_show_blocked_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("SHOW TABLES")

    def test_describe_allowed_mysql(self, mysql_checker: SafetyChecker) -> None:
        mysql_checker.validate("DESCRIBE customers")

    def test_describe_blocked_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("DESCRIBE customers")

    def test_describe_blocked_pg(self, pg_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            pg_checker.validate("DESCRIBE customers")

    def test_pragma_allowed_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        sqlite_checker.validate("PRAGMA table_info(customers)")

    def test_pragma_blocked_pg(self, pg_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            pg_checker.validate("PRAGMA table_info(customers)")

    def test_table_shorthand_allowed_pg(self, pg_checker: SafetyChecker) -> None:
        """PostgreSQL TABLE <name> is a valid shorthand for SELECT * FROM <name>."""
        pg_checker.validate("TABLE customers")

    def test_table_shorthand_blocked_sqlite(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("TABLE customers")


class TestEdgeCases:
    def test_empty_sql_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError, match="Empty"):
            sqlite_checker.validate("")

    def test_whitespace_only_blocked(self, sqlite_checker: SafetyChecker) -> None:
        with pytest.raises(SafetyError):
            sqlite_checker.validate("   ")
