"""Unit tests for MySQLAdapter — dialect SQL generation (no live DB)."""

from __future__ import annotations

import pytest

from open_data_agent.db.dialect import DialectAdapter, MySQLAdapter
from open_data_agent.db.schema import NormalizedColumn
from open_data_agent.exceptions import DialectError


@pytest.fixture
def adapter() -> MySQLAdapter:
    return MySQLAdapter()


class TestMySQLAdapterInterface:
    def test_is_dialect_adapter(self, adapter: MySQLAdapter) -> None:
        assert isinstance(adapter, DialectAdapter)

    def test_quote_identifier_backticks(self, adapter: MySQLAdapter) -> None:
        assert adapter.quote_identifier("my col") == "`my col`"

    def test_quote_identifier_escapes_backtick(self, adapter: MySQLAdapter) -> None:
        assert adapter.quote_identifier("col`name") == "`col``name`"

    def test_date_trunc_month(self, adapter: MySQLAdapter) -> None:
        result = adapter.date_trunc("month", "created_at")
        assert "DATE_FORMAT" in result
        assert "%Y-%m-01" in result

    def test_date_trunc_year(self, adapter: MySQLAdapter) -> None:
        result = adapter.date_trunc("year", "created_at")
        assert "%Y-01-01" in result

    def test_date_trunc_unsupported_raises_dialect_error(self, adapter: MySQLAdapter) -> None:
        with pytest.raises(DialectError):
            adapter.date_trunc("quarter", "created_at")

    def test_current_timestamp(self, adapter: MySQLAdapter) -> None:
        assert adapter.current_timestamp() == "NOW()"

    def test_interval(self, adapter: MySQLAdapter) -> None:
        result = adapter.interval(30, "day")
        assert "30" in result
        assert "DAY" in result.upper()

    def test_safe_prefixes_includes_select(self, adapter: MySQLAdapter) -> None:
        assert "SELECT" in adapter.safe_prefixes

    def test_dangerous_patterns_includes_load_data(self, adapter: MySQLAdapter) -> None:
        patterns = " ".join(adapter.dangerous_patterns)
        assert "LOAD" in patterns

    def test_dangerous_patterns_includes_grant(self, adapter: MySQLAdapter) -> None:
        patterns = " ".join(adapter.dangerous_patterns)
        assert "GRANT" in patterns


class TestMySQLNormalizeColumnRow:
    def test_normalize_basic_row(self, adapter: MySQLAdapter) -> None:
        row = {
            "name": "email",
            "data_type": "varchar",
            "is_nullable": 1,
            "default_value": None,
            "is_primary_key": 0,
            "ordinal_position": 3,
            "comment": "",
        }
        col = adapter.normalize_column_row(row)
        assert isinstance(col, NormalizedColumn)
        assert col.name == "email"
        assert col.data_type == "varchar"
        assert col.is_nullable is True
        assert col.is_primary_key is False
        assert col.ordinal_position == 3
        assert col.comment is None  # empty string → None

    def test_normalize_with_comment(self, adapter: MySQLAdapter) -> None:
        row = {
            "name": "id",
            "data_type": "int",
            "is_nullable": 0,
            "default_value": None,
            "is_primary_key": 1,
            "ordinal_position": 1,
            "comment": "Auto-increment PK",
        }
        col = adapter.normalize_column_row(row)
        assert col.is_primary_key is True
        assert col.comment == "Auto-increment PK"
