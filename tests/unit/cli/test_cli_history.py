"""Unit tests for oda history list, search, and stats commands."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from open_data_agent.cli_history import history


def _make_tracker_with_entries(tmp_path: Path, entries: list[dict]) -> Path:
    """Write JSONL entries to a temp history file and return its path."""
    hist_file = tmp_path / "history.jsonl"
    for e in entries:
        hist_file.open("a").write(json.dumps(e) + "\n")
    return hist_file


_ENTRY_A = {
    "id": "aaaa-0001",
    "timestamp": "2026-03-09T10:00:00+00:00",
    "connection": "my-pg",
    "db_type": "postgresql",
    "sql": "SELECT * FROM customers LIMIT 10",
    "tables": ["customers"],
    "row_count": 3,
    "duration_ms": 12.5,
    "question": "Show me all customers",
    "error": None,
}

_ENTRY_B = {
    "id": "bbbb-0002",
    "timestamp": "2026-03-09T11:00:00+00:00",
    "connection": "my-sqlite",
    "db_type": "sqlite",
    "sql": "SELECT * FROM orders WHERE status='pending'",
    "tables": ["orders"],
    "row_count": 0,
    "duration_ms": 5.2,
    "question": "Pending orders",
    "error": "table not found",
}

_ENTRY_C = {
    "id": "cccc-0003",
    "timestamp": "2026-03-09T12:00:00+00:00",
    "connection": "my-pg",
    "db_type": "postgresql",
    "sql": "SELECT COUNT(*) FROM products",
    "tables": ["products"],
    "row_count": 1,
    "duration_ms": 8.0,
    "question": "How many products?",
    "error": None,
}


class TestHistoryList:
    def test_list_shows_entries(self, tmp_path: Path) -> None:
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A, _ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["list"])
        assert result.exit_code == 0
        assert "customers" in result.output or "SELECT" in result.output

    def test_list_empty_history(self, tmp_path: Path) -> None:
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        empty_file = tmp_path / "empty.jsonl"
        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", empty_file) or None,
        ):
            result = runner.invoke(history, ["list"])
        assert result.exit_code == 0
        assert "No history found" in result.output

    def test_list_respects_n_flag(self, tmp_path: Path) -> None:
        """--n 1 should show at most 1 entry."""
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A, _ENTRY_B, _ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["list", "--n", "1"])
        assert result.exit_code == 0
        # Only 1 row should appear (newest = _ENTRY_C)
        assert "cccc" in result.output or "products" in result.output

    def test_list_newest_first(self, tmp_path: Path) -> None:
        """Entries should appear newest first (reversed)."""
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A, _ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["list"])
        # _ENTRY_C (cccc) should appear before _ENTRY_A (aaaa) in output
        idx_c = result.output.find("cccc")
        idx_a = result.output.find("aaaa")
        assert idx_c < idx_a


class TestHistorySearch:
    def test_search_finds_matching_sql(self, tmp_path: Path) -> None:
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A, _ENTRY_B, _ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["search", "customers"])
        assert result.exit_code == 0
        assert "customers" in result.output

    def test_search_case_insensitive(self, tmp_path: Path) -> None:
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["search", "CUSTOMERS"])
        assert result.exit_code == 0
        assert "customers" in result.output.lower() or "aaaa" in result.output

    def test_search_no_matches(self, tmp_path: Path) -> None:
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["search", "zzznomatch"])
        assert result.exit_code == 0
        assert "No history found" in result.output

    def test_search_matches_question_field(self, tmp_path: Path) -> None:
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["search", "how many"])
        assert result.exit_code == 0
        assert "cccc" in result.output or "products" in result.output


class TestHistoryStats:
    def test_stats_basic(self, tmp_path: Path) -> None:
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A, _ENTRY_B, _ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["stats"])
        assert result.exit_code == 0
        assert "3" in result.output  # total queries

    def test_stats_error_rate(self, tmp_path: Path) -> None:
        """With 1 error out of 3, error rate = 33.3%."""
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A, _ENTRY_B, _ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["stats"])
        assert result.exit_code == 0
        assert "33.3" in result.output

    def test_stats_empty_history(self, tmp_path: Path) -> None:
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        empty_file = tmp_path / "empty.jsonl"
        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", empty_file) or None,
        ):
            result = runner.invoke(history, ["stats"])
        assert result.exit_code == 0
        assert "No history found" in result.output

    def test_stats_avg_duration(self, tmp_path: Path) -> None:
        """Average of 12.5, 5.2, 8.0 = ~8.6."""
        hist_file = _make_tracker_with_entries(tmp_path, [_ENTRY_A, _ENTRY_B, _ENTRY_C])
        runner = CliRunner()
        from unittest.mock import patch

        from open_data_agent.history import HistoryTracker

        with patch.object(
            HistoryTracker,
            "__init__",
            lambda self, *a, **kw: setattr(self, "_history_file", hist_file) or None,
        ):
            result = runner.invoke(history, ["stats"])
        assert result.exit_code == 0
        # avg = (12.5 + 5.2 + 8.0) / 3 ≈ 8.6
        assert "8." in result.output
