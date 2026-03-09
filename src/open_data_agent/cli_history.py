"""oda history commands — list, search, stats."""

from __future__ import annotations

import logging
from collections import Counter

import click
from rich.console import Console
from rich.table import Table

from open_data_agent.history import HistoryTracker

__all__ = ["history"]

logger = logging.getLogger("open_data_agent.cli_history")
console = Console()


@click.group(name="history")
def history() -> None:
    """Browse and search query execution history."""


@history.command(name="list")
@click.option("--n", default=20, type=int, help="Number of recent entries to show")
def history_list(n: int) -> None:
    """Show the most recent query history entries."""
    tracker = HistoryTracker()
    entries = list(tracker.iter_entries())

    if not entries:
        console.print("No history found.")
        return

    # Newest first
    entries = entries[-n:][::-1]

    t = Table(title=f"Recent Queries (last {len(entries)})")
    t.add_column("ID", style="dim", width=8)
    t.add_column("Timestamp", width=20)
    t.add_column("Connection")
    t.add_column("SQL", max_width=60)
    t.add_column("Rows", justify="right")
    t.add_column("ms", justify="right")

    for entry in entries:
        t.add_row(
            str(entry.get("id", ""))[:8],
            str(entry.get("timestamp", ""))[:19],
            str(entry.get("connection", "")),
            str(entry.get("sql", ""))[:60],
            str(entry.get("row_count", "")),
            str(round(float(entry.get("duration_ms", 0)), 1)),
        )
    console.print(t)


@history.command(name="search")
@click.argument("term")
def history_search(term: str) -> None:
    """Search query history for TERM (case-insensitive)."""
    tracker = HistoryTracker()
    term_lower = term.lower()
    matches = [
        e
        for e in tracker.iter_entries()
        if term_lower in str(e.get("sql", "")).lower()
        or term_lower in str(e.get("question", "")).lower()
    ]

    if not matches:
        console.print(f"No history found matching '{term}'.")
        return

    t = Table(title=f"History matching '{term}'")
    t.add_column("ID", style="dim", width=8)
    t.add_column("Timestamp", width=20)
    t.add_column("Connection")
    t.add_column("SQL", max_width=60)
    t.add_column("Rows", justify="right")

    for entry in matches:
        t.add_row(
            str(entry.get("id", ""))[:8],
            str(entry.get("timestamp", ""))[:19],
            str(entry.get("connection", "")),
            str(entry.get("sql", ""))[:60],
            str(entry.get("row_count", "")),
        )
    console.print(t)


@history.command(name="stats")
def history_stats() -> None:
    """Show summary statistics for query history."""
    tracker = HistoryTracker()
    entries = list(tracker.iter_entries())

    if not entries:
        console.print("No history found.")
        return

    total = len(entries)
    errors = sum(1 for e in entries if e.get("error"))
    error_rate = (errors / total * 100) if total else 0
    durations = [
        float(e.get("duration_ms", 0)) for e in entries if e.get("duration_ms") is not None
    ]
    avg_duration = sum(durations) / len(durations) if durations else 0

    connection_counts = Counter(str(e.get("connection", "")) for e in entries)

    all_tables: list[str] = []
    for e in entries:
        tables = e.get("tables") or []
        all_tables.extend(tables)
    top_tables = Counter(all_tables).most_common(5)

    t = Table(title="Query History Stats")
    t.add_column("Metric")
    t.add_column("Value", justify="right")
    t.add_row("Total queries", str(total))
    t.add_row("Error rate", f"{error_rate:.1f}%")
    t.add_row("Avg duration (ms)", f"{avg_duration:.1f}")
    for conn, count in connection_counts.most_common(3):
        t.add_row(f"  Connection: {conn}", str(count))
    for tbl, count in top_tables:
        t.add_row(f"  Table: {tbl}", str(count))
    console.print(t)
