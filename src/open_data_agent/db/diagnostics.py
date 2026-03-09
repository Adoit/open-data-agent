"""DiagnosticEngine — structured diagnostic output for zero-row or error query results."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any

import click

if TYPE_CHECKING:
    from open_data_agent.db.dialect import DialectAdapter
    from open_data_agent.db.query import QueryResult

__all__ = ["DiagnosticEngine"]

# Each (col, table) pair fires 2 live queries; cap combinations to bound diagnostic overhead.
_MAX_DIAG_COLUMNS = 4
_MAX_DIAG_TABLES = 2
_MAX_DIAG_SAMPLE_VALUES = 5  # DISTINCT sample values fetched per (col, table) pair

logger = logging.getLogger("open_data_agent.db.diagnostics")

_TABLE_PATTERN = re.compile(
    r"\bFROM\s+([\w.\"` ]+?)(?:\s+(?:WHERE|JOIN|LEFT|RIGHT|INNER|OUTER|GROUP|ORDER|LIMIT|$))",
    re.IGNORECASE,
)
_JOIN_PATTERN = re.compile(
    r"\bJOIN\s+([\w.\"` ]+?)(?:\s+(?:ON|WHERE|LEFT|RIGHT|INNER|OUTER|GROUP|ORDER|LIMIT|$))",
    re.IGNORECASE,
)


def _extract_table_names(sql: str) -> list[str]:
    """Extract referenced table names from SQL."""
    names: list[str] = []
    for match in _TABLE_PATTERN.finditer(sql):
        raw = match.group(1).strip().strip('"').strip("`").strip("'")
        if raw:
            names.append(raw.split(".")[-1])
    for match in _JOIN_PATTERN.finditer(sql):
        raw = match.group(1).strip().strip('"').strip("`").strip("'")
        if raw:
            names.append(raw.split(".")[-1])
    return list(dict.fromkeys(names))  # deduplicate, preserve order


def _extract_filter_columns(sql: str) -> list[str]:
    """Extract column names from WHERE clause (simple heuristic)."""
    where_match = re.search(
        r"\bWHERE\b(.+?)(?:\bGROUP\b|\bORDER\b|\bLIMIT\b|$)", sql, re.IGNORECASE | re.DOTALL
    )
    if not where_match:
        return []
    where_clause = where_match.group(1)
    col_matches = re.findall(
        r"\b([\w]+)\s*(?:=|!=|<>|>|<|>=|<=|LIKE|IN|IS)", where_clause, re.IGNORECASE
    )
    keywords = {"AND", "OR", "NOT", "NULL", "TRUE", "FALSE", "SELECT", "WHERE", "FROM"}
    return [c for c in col_matches if c.upper() not in keywords]


class DiagnosticEngine:
    """Generates self-healing diagnostic output for zero-row or error query results."""

    def __init__(self, adapter: DialectAdapter, conn: Any) -> None:
        self._adapter = adapter
        self._conn = conn

    def diagnose(self, sql: str, result: QueryResult) -> str:
        """Generate diagnostic text for a zero-row or error result; also echoes to stderr."""
        lines: list[str] = ["", "[diagnostic] " + "─" * 50]

        if result.error:
            lines.append(f"[diagnostic] ✗ Query error: {result.error}")
            lines.append("[diagnostic]   Hints:")
            lines.append("[diagnostic]   • Check column names and quoting style")
            lines.append("[diagnostic]   • Verify table exists in active schema")
            lines.append("[diagnostic] " + "─" * 50)
            output = "\n".join(lines)
            click.echo(output, err=True)
            return output

        if result.row_count == 0:
            lines.append("[diagnostic] ⚠ Zero rows returned.")
            lines.append("[diagnostic] Diagnostic context:")

            table_names = _extract_table_names(sql)
            for table in table_names:
                try:
                    quoted = self._adapter.quote_identifier(table)
                    cursor = self._conn.execute(f"SELECT COUNT(*) FROM {quoted}")
                    count = cursor.fetchone()[0]
                    lines.append(f"[diagnostic]   Table '{table}' has {count:,} total rows.")
                except Exception:
                    lines.append(f"[diagnostic]   Table '{table}': could not count rows.")

            filter_cols = _extract_filter_columns(sql)
            for col in filter_cols[:_MAX_DIAG_COLUMNS]:
                for table in table_names[:_MAX_DIAG_TABLES]:
                    try:
                        quoted_table = self._adapter.quote_identifier(table)
                        quoted_col = self._adapter.quote_identifier(col)
                        cursor = self._conn.execute(
                            f"SELECT DISTINCT {quoted_col} FROM {quoted_table} "
                            f"WHERE {quoted_col} IS NOT NULL LIMIT {_MAX_DIAG_SAMPLE_VALUES}"
                        )
                        sample_vals = [str(r[0]) for r in cursor.fetchall()]
                        cursor2 = self._conn.execute(
                            f"SELECT COUNT(*) FROM {quoted_table} WHERE {quoted_col} IS NULL"
                        )
                        null_count = cursor2.fetchone()[0]
                        if sample_vals:
                            lines.append(
                                f"[diagnostic]   Column '{col}' sample values: {sample_vals}"
                            )
                        if null_count:
                            lines.append(f"[diagnostic]   Column '{col}' NULL count: {null_count}")
                    except Exception:
                        pass

            lines.append("[diagnostic] Suggested checks:")
            lines.append("[diagnostic]   • Date filter may be too restrictive")
            lines.append("[diagnostic]   • Check column value casing (case-sensitive DB)")
            lines.append("[diagnostic]   • Verify JOIN conditions are not eliminating rows")
            lines.append("[diagnostic]   • Try a broader query first, then narrow down")
            lines.append("[diagnostic] " + "─" * 50)

        output = "\n".join(lines)
        if lines and result.row_count == 0:
            click.echo(output, err=True)
        return output
