"""HistoryTracker — JSONL query log with lazy iteration.

Every executed query is appended to ~/.config/open-data-agent/history.jsonl
(or a configured path) with full metadata.

Usage:
    from open_data_agent.history import HistoryTracker
    tracker = HistoryTracker()
    tracker.append(entry)
    for entry in tracker.iter_entries():
        print(entry)
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from open_data_agent.config import get_config_dir

__all__ = ["HistoryTracker"]

logger = logging.getLogger("open_data_agent.history")

_DEFAULT_HISTORY_FILE = "history.jsonl"

# Patterns that may indicate hardcoded secrets in SQL
_SECRET_PATTERNS = [
    re.compile(r"password\s*=", re.IGNORECASE),
    re.compile(r"secret\s*=", re.IGNORECASE),
    re.compile(r"token\s*=", re.IGNORECASE),
    re.compile(r"api_key\s*=", re.IGNORECASE),
]


def _extract_tables_from_sql(sql: str) -> list[str]:
    """Heuristic extraction of table names referenced in SQL."""
    pattern = re.compile(
        r"\bFROM\s+([\w.\"` ]+?)(?:\s+(?:WHERE|JOIN|LEFT|RIGHT|INNER|OUTER|GROUP|ORDER|LIMIT|ON|$))",
        re.IGNORECASE,
    )
    join_pattern = re.compile(
        r"\bJOIN\s+([\w.\"` ]+?)(?:\s+(?:ON|WHERE|LEFT|RIGHT|INNER|OUTER|GROUP|ORDER|LIMIT|$))",
        re.IGNORECASE,
    )
    tables: list[str] = []
    for match in pattern.finditer(sql):
        raw = match.group(1).strip().strip('"').strip("`").strip("'")
        if raw:
            tables.append(raw)
    for match in join_pattern.finditer(sql):
        raw = match.group(1).strip().strip('"').strip("`").strip("'")
        if raw:
            tables.append(raw)
    return list(dict.fromkeys(tables))


class HistoryTracker:
    """Appends query execution records to a JSONL file and provides lazy iteration."""

    def __init__(self, history_file: Path | None = None) -> None:
        self._history_file = history_file or (get_config_dir() / _DEFAULT_HISTORY_FILE)

    def append(self, entry: dict[str, Any]) -> None:
        """Append a single JSONL entry to the history file.

        The file is created if it doesn't exist. Entry must include:
        id, timestamp, connection, db_type, sql, tables, row_count,
        duration_ms, question, error.
        """
        # Warn if SQL contains secret-like patterns
        sql = entry.get("sql", "")
        for pattern in _SECRET_PATTERNS:
            if pattern.search(sql):
                logger.warning(
                    "SQL may contain hardcoded secrets (matched pattern: %s)", pattern.pattern
                )
                break

        self._history_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self._history_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def append_result(
        self, result: Any, question: str | None = None, connection: str = "", db_type: str = ""
    ) -> None:
        """Convenience method: create an entry from a QueryResult and append it."""
        entry = {
            "id": str(uuid.uuid4()),
            "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
            "connection": connection,
            "db_type": db_type,
            "sql": result.sql,
            "tables": _extract_tables_from_sql(result.sql),
            "row_count": result.row_count,
            "duration_ms": round(result.duration_ms, 2),
            "question": question,
            "error": result.error,
        }
        self.append(entry)

    def iter_entries(self) -> Generator[dict[str, Any], None, None]:
        """Lazily yield parsed history entries line by line.

        Never loads the entire file into memory.
        """
        if not self._history_file.exists():
            return
        with open(self._history_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError as exc:
                        logger.warning("Skipping malformed history line: %s", exc)
