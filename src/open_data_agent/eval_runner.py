"""EvalRunner — Golden SQL regression framework."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import yaml

from open_data_agent.exceptions import ConfigError

__all__ = ["EvalRunner", "EvalResult"]

logger = logging.getLogger("open_data_agent.eval_runner")

# Domain hyphens vs sequence separator resolved via isdigit() check in next_id_for_domain().
_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*-\d{3}$")  # e.g. sales-001, order-items-001

_GOLDEN_QUERIES_HEADER = (
    "# golden_queries.yaml — Golden SQL regression suite\n"
    "# Each entry: id, question, sql, dialects, active\n"
    "---\n"
)

EvalResult = dict[str, Any]


class EvalRunner:
    """Loads, filters, and runs golden SQL queries against a live database."""

    def load(self, path: Path) -> list[dict[str, Any]]:
        """Parse golden_queries.yaml; raises ConfigError if malformed or missing required fields."""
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
            entry_id = str(item["id"])
            if not _ID_PATTERN.match(entry_id):
                raise ConfigError(
                    f"Entry {i} in {path} has invalid id '{entry_id}'. "
                    "IDs must match pattern: <domain>-<NNN> (e.g. sales-001, order-items-001)"
                )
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
        """Execute each entry and return EvalResult dicts with pass/fail status."""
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
        """Return the next sequential ID for domain, e.g. sales-003 (domain must match exactly)."""
        max_seq = 0
        prefix = f"{domain}-"
        for e in entries:
            eid = str(e.get("id", ""))
            if eid.startswith(prefix):
                tail = eid[len(prefix) :]
                if tail.isdigit():
                    max_seq = max(max_seq, int(tail))
        next_seq = max_seq + 1
        if next_seq > 999:
            raise ConfigError(
                f"Domain '{domain}' has reached the maximum of 999 entries. "
                "Use a more specific domain name (e.g. 'sales-2026') to continue."
            )
        return f"{domain}-{next_seq:03d}"

    def append_entry(
        self,
        path: Path,
        entry: dict[str, Any],
        existing: list[dict[str, Any]],
    ) -> None:
        """Append a new entry to golden_queries.yaml; raises ConfigError on duplicate or invalid ID."""
        entry_id = str(entry["id"])
        if not _ID_PATTERN.match(entry_id):
            raise ConfigError(
                f"Invalid id '{entry_id}'. IDs must match pattern: <domain>-<NNN> "
                "(e.g. sales-001, order-items-001)"
            )

        existing_ids = {str(e["id"]) for e in existing}
        if entry_id in existing_ids:
            raise ConfigError(f"ID '{entry_id}' already exists. IDs are permanent.")

        path.parent.mkdir(parents=True, exist_ok=True)

        # Re-read from disk to reduce TOCTOU window before writing.
        on_disk = self.load(path)
        on_disk_ids = {str(e["id"]) for e in on_disk}
        if entry_id in on_disk_ids:
            raise ConfigError(f"ID '{entry_id}' already exists. IDs are permanent.")

        all_entries = on_disk + [entry]
        try:
            path.write_text(
                _GOLDEN_QUERIES_HEADER
                + yaml.dump(
                    all_entries, default_flow_style=False, allow_unicode=True, sort_keys=False
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            raise ConfigError(
                f"Failed to write golden queries file '{path}': {exc}"
            ) from exc
