"""Unit tests for HistoryTracker — JSONL write, schema validation, stats."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from open_data_agent.history import HistoryTracker

_SAMPLE_ENTRY = {
    "id": "abc-123",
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


class TestHistoryTrackerAppend:
    def test_creates_file_on_first_append(self, tmp_path: Path) -> None:
        tracker = HistoryTracker(history_file=tmp_path / "history.jsonl")
        tracker.append(_SAMPLE_ENTRY)
        assert (tmp_path / "history.jsonl").exists()

    def test_entry_is_valid_json(self, tmp_path: Path) -> None:
        tracker = HistoryTracker(history_file=tmp_path / "history.jsonl")
        tracker.append(_SAMPLE_ENTRY)
        content = (tmp_path / "history.jsonl").read_text().strip()
        parsed = json.loads(content)
        assert parsed["id"] == "abc-123"

    def test_multiple_appends_are_separate_lines(self, tmp_path: Path) -> None:
        tracker = HistoryTracker(history_file=tmp_path / "history.jsonl")
        tracker.append(_SAMPLE_ENTRY)
        tracker.append({**_SAMPLE_ENTRY, "id": "def-456"})
        lines = (tmp_path / "history.jsonl").read_text().strip().splitlines()
        assert len(lines) == 2

    def test_all_10_fields_present(self, tmp_path: Path) -> None:
        tracker = HistoryTracker(history_file=tmp_path / "history.jsonl")
        tracker.append(_SAMPLE_ENTRY)
        content = (tmp_path / "history.jsonl").read_text().strip()
        parsed = json.loads(content)
        required = {
            "id",
            "timestamp",
            "connection",
            "db_type",
            "sql",
            "tables",
            "row_count",
            "duration_ms",
            "question",
            "error",
        }
        assert required.issubset(set(parsed.keys()))


class TestHistoryTrackerIterEntries:
    def test_lazy_iteration(self, tmp_path: Path) -> None:
        tracker = HistoryTracker(history_file=tmp_path / "history.jsonl")
        tracker.append(_SAMPLE_ENTRY)
        tracker.append({**_SAMPLE_ENTRY, "id": "def-456"})
        entries = list(tracker.iter_entries())
        assert len(entries) == 2

    def test_empty_file_yields_nothing(self, tmp_path: Path) -> None:
        tracker = HistoryTracker(history_file=tmp_path / "nonexistent.jsonl")
        entries = list(tracker.iter_entries())
        assert entries == []

    def test_iteration_returns_dicts(self, tmp_path: Path) -> None:
        tracker = HistoryTracker(history_file=tmp_path / "history.jsonl")
        tracker.append(_SAMPLE_ENTRY)
        entry = next(tracker.iter_entries())
        assert isinstance(entry, dict)


class TestHistoryTrackerSecretWarning:
    def test_warns_on_password_in_sql(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        import logging

        tracker = HistoryTracker(history_file=tmp_path / "history.jsonl")
        with caplog.at_level(logging.WARNING, logger="open_data_agent.history"):
            tracker.append({**_SAMPLE_ENTRY, "sql": "SELECT * FROM t WHERE password='secret'"})
        assert any(
            "secret" in r.message.lower() or "password" in r.message.lower() for r in caplog.records
        )
