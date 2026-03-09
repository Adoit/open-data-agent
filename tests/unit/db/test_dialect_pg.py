"""Unit tests for PostgreSQLAdapter — dialect SQL generation (no live DB)."""

from __future__ import annotations

import pytest

from open_data_agent.db.dialect import DialectAdapter, PostgreSQLAdapter
from open_data_agent.db.schema import NormalizedColumn


@pytest.fixture
def adapter() -> PostgreSQLAdapter:
    return PostgreSQLAdapter()


class TestPostgreSQLAdapterInterface:
    def test_is_dialect_adapter(self, adapter: PostgreSQLAdapter) -> None:
        assert isinstance(adapter, DialectAdapter)

    def test_quote_identifier_double_quotes(self, adapter: PostgreSQLAdapter) -> None:
        assert adapter.quote_identifier("my col") == '"my col"'

    def test_quote_identifier_escapes_internal_quotes(self, adapter: PostgreSQLAdapter) -> None:
        assert adapter.quote_identifier('say "hi"') == '"say ""hi"""'

    def test_date_trunc_month(self, adapter: PostgreSQLAdapter) -> None:
        result = adapter.date_trunc("month", "created_at")
        assert result == "DATE_TRUNC('month', created_at)"

    def test_date_trunc_year(self, adapter: PostgreSQLAdapter) -> None:
        assert adapter.date_trunc("year", "ts") == "DATE_TRUNC('year', ts)"

    def test_current_timestamp(self, adapter: PostgreSQLAdapter) -> None:
        assert adapter.current_timestamp() == "NOW()"

    def test_interval(self, adapter: PostgreSQLAdapter) -> None:
        result = adapter.interval(7, "day")
        assert "7" in result
        assert "day" in result.lower()

    def test_safe_prefixes_includes_select(self, adapter: PostgreSQLAdapter) -> None:
        assert "SELECT" in adapter.safe_prefixes

    def test_dangerous_patterns_includes_copy(self, adapter: PostgreSQLAdapter) -> None:
        patterns = " ".join(adapter.dangerous_patterns)
        assert "COPY" in patterns

    def test_dangerous_patterns_includes_alter_system(self, adapter: PostgreSQLAdapter) -> None:
        patterns = " ".join(adapter.dangerous_patterns)
        assert "ALTER" in patterns


class TestPostgreSQLNormalizeColumnRow:
    def test_normalize_basic_row(self, adapter: PostgreSQLAdapter) -> None:
        row = {
            "name": "email",
            "data_type": "character varying",
            "is_nullable": True,
            "default_value": None,
            "is_primary_key": False,
            "ordinal_position": 3,
            "comment": None,
        }
        col = adapter.normalize_column_row(row)
        assert isinstance(col, NormalizedColumn)
        assert col.name == "email"
        assert col.data_type == "character varying"
        assert col.is_nullable is True
        assert col.is_primary_key is False
        assert col.ordinal_position == 3
        assert col.comment is None

    def test_normalize_with_comment(self, adapter: PostgreSQLAdapter) -> None:
        row = {
            "name": "id",
            "data_type": "integer",
            "is_nullable": False,
            "default_value": "nextval('...')",
            "is_primary_key": True,
            "ordinal_position": 1,
            "comment": "Primary key",
        }
        col = adapter.normalize_column_row(row)
        assert col.is_primary_key is True
        assert col.comment == "Primary key"
