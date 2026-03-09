"""EvalRunner — Golden SQL regression framework.

Loads golden_queries.yaml, filters by active dialect, executes via QueryEngine,
and returns structured EvalResult dicts.

Usage:
    from open_data_agent.eval_runner import EvalRunner
    runner = EvalRunner()
    entries = runner.load(Path("evals/golden_queries.yaml"))
    filtered = runner.filter_for_dialect(entries, "sqlite")
    results = runner.run(filtered, adapter, query_engine)
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import yaml

from open_data_agent.exceptions import ConfigError

__all__ = ["EvalRunner", "EvalResult"]

logger = logging.getLogger("open_data_agent.eval_runner")

_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*-\d{3}$")  # e.g. sales-001

# Type alias for clarity
EvalResult = dict[str, Any]


class EvalRunner:
    """Loads, filters, and runs golden SQL queries against a live database."""

    def load(self, path: Path) -> list[dict[str, Any]]:
        """Parse golden_queries.yaml and return all entries.

        Each entry must have: id, question, sql, dialects (list[str]).
        Optional: active (bool, default True).

        Raises:
            ConfigError: If the file is missing required fields or malformed.
        """
        if not path.exists():
            return []
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"Failed to parse {path}: {exc}") from exc

        if raw is None:
            return []
        if not isinstance(raw, list):
            raise ConfigError(f"{path} must contain a YAML list of entries")

        entries: list[dict[str, Any]] = []
        for i, item in enumerate(raw):
            if not isinstance(item, dict):
                raise ConfigError(f"Entry {i} in {path} is not a mapping")
            for required in ("id", "question", "sql", "dialects"):
                if required not in item:
                    raise ConfigError(f"Entry {i} in {path} missing required field '{required}'")
            # Default active to True
            item.setdefault("active", True)
            entries.append(item)

        return entries

    def filter_for_dialect(
        self, entries: list[dict[str, Any]], db_type: str
    ) -> list[dict[str, Any]]:
        """Return entries where db_type is in dialects list and active is True."""
        return [
            e for e in entries if e.get("active", True) and db_type in (e.get("dialects") or [])
        ]

    def run(
        self,
        entries: list[dict[str, Any]],
        adapter: Any,
        query_engine: Any,
        min_rows: int = 1,
    ) -> list[EvalResult]:
        """Execute each entry via query_engine and return EvalResult dicts.

        Args:
            entries: Filtered golden query entries.
            adapter: Active DialectAdapter (unused directly here; passed for future use).
            query_engine: QueryEngine instance.
            min_rows: Minimum rows required for a query to pass (default 1).

        Returns:
            List of EvalResult dicts with: id, question, sql, passed, row_count,
            duration_ms, error.
        """
        results: list[EvalResult] = []
        for entry in entries:
            qid = entry["id"]
            question = entry["question"]
            sql = entry["sql"]
            try:
                qr = query_engine.execute(sql, question=question)
                passed = qr.error is None and qr.row_count >= min_rows
                results.append(
                    {
                        "id": qid,
                        "question": question,
                        "sql": sql,
                        "passed": passed,
                        "row_count": qr.row_count,
                        "duration_ms": round(qr.duration_ms, 2),
                        "error": qr.error,
                    }
                )
            except Exception as exc:
                logger.error("Eval %s failed with exception: %s", qid, exc)
                results.append(
                    {
                        "id": qid,
                        "question": question,
                        "sql": sql,
                        "passed": False,
                        "row_count": 0,
                        "duration_ms": 0.0,
                        "error": str(exc),
                    }
                )
        return results

    def next_id_for_domain(self, entries: list[dict[str, Any]], domain: str) -> str:
        """Generate the next sequential ID for a given domain.

        Format: {domain}-{sequence zero-padded to 3 digits}, e.g. sales-003.
        """
        max_seq = 0
        prefix = f"{domain}-"
        for e in entries:
            eid = str(e.get("id", ""))
            if eid.startswith(prefix):
                tail = eid[len(prefix) :]
                if tail.isdigit():
                    max_seq = max(max_seq, int(tail))
        return f"{domain}-{max_seq + 1:03d}"

    def append_entry(
        self,
        path: Path,
        entry: dict[str, Any],
        existing: list[dict[str, Any]],
    ) -> None:
        """Append a new entry to golden_queries.yaml.

        Raises:
            ConfigError: If the entry ID already exists.
        """
        existing_ids = {str(e["id"]) for e in existing}
        if entry["id"] in existing_ids:
            raise ConfigError(f"ID '{entry['id']}' already exists. IDs are permanent.")

        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(
                "# golden_queries.yaml — Golden SQL regression suite\n# Each entry: id, question, sql, dialects, active\n---\n",
                encoding="utf-8",
            )

        # Read existing content and append new entry
        all_entries = existing + [entry]
        path.write_text(
            yaml.dump(all_entries, default_flow_style=False, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
