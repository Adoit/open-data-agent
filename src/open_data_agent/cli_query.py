"""oda query — execute SQL safely with auto-logging."""

from __future__ import annotations

import logging
import warnings
from pathlib import Path
from typing import Any

import click
from rich.console import Console
from rich.table import Table

from open_data_agent.config import get_config
from open_data_agent.db.connection import ConnectionManager
from open_data_agent.db.diagnostics import DiagnosticEngine
from open_data_agent.db.dialect import (
    DialectAdapter,
    MySQLAdapter,
    PostgreSQLAdapter,
    SQLiteAdapter,
)
from open_data_agent.db.query import QueryEngine
from open_data_agent.exceptions import SafetyError, StaleDocsWarning

__all__ = ["query"]

logger = logging.getLogger("open_data_agent.cli_query")
console = Console()
err_console = Console(stderr=True)

_DEFAULT_DOCS_DIR = Path("docs") / "data-catalog"


def _is_docs_stale(staleness_days: int) -> bool:
    """Return True if the catalog docs are stale or missing (reads _index.md frontmatter only)."""
    from datetime import UTC, datetime

    catalog_index = _DEFAULT_DOCS_DIR / "_index.md"

    if not catalog_index.exists():
        return True

    try:
        content = catalog_index.read_text()
        lines = content.splitlines()

        if not lines or lines[0].strip() != "---":
            return True  # No frontmatter — treat as stale
        for line in lines[1:]:
            stripped = line.strip()
            if stripped == "---":
                break
            if stripped.startswith("generated_at:"):
                ts_str = stripped[len("generated_at:") :].strip().strip('"')
                ts = datetime.fromisoformat(ts_str)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=UTC)
                age_days = (datetime.now(UTC) - ts).days
                return age_days > staleness_days

    except Exception:
        return True

    return True  # no generated_at found in frontmatter


@click.command(name="query")
@click.argument("sql")
@click.option("--strict", is_flag=True, help="Block query if schema docs are stale")
@click.option("--format", "fmt", type=click.Choice(["table", "json", "csv"]), default="table")
def query(sql: str, strict: bool, fmt: str) -> None:
    """Execute a read-only SQL query against the active database.

    All queries are safety-checked and auto-limited.
    Results are auto-logged to query history.

    Example:
        oda query "SELECT * FROM customers"
    """
    config = get_config()
    effective_strict = strict or config.strict_mode

    mgr = ConnectionManager()
    active = mgr.get_active_connection()
    if active is None:
        err_console.print(
            "[red]✗[/red] No active connection. Run [bold]oda connect <name>[/bold] first."
        )
        raise SystemExit(1)

    params = mgr.get_connection(active)
    db_type = params["db_type"]

    if effective_strict and _is_docs_stale(config.docs_staleness_days):
        err_console.print("[red]✗[/red] Docs are stale. Run 'oda docs generate' to refresh.")
        raise SystemExit(1)
    elif not effective_strict and _is_docs_stale(config.docs_staleness_days):
        warnings.warn(
            "Schema docs are stale. Run 'oda docs generate' to refresh.",
            StaleDocsWarning,
            stacklevel=2,
        )
        err_console.print(
            "[yellow]⚠[/yellow] Schema docs are stale. "
            "Run [bold]oda docs generate[/bold] to refresh."
        )

    conn: Any = None
    adapter: DialectAdapter
    try:
        if db_type == "sqlite":
            import sqlite3

            conn = sqlite3.connect(params["database"], check_same_thread=False)
            conn.row_factory = sqlite3.Row
            adapter = SQLiteAdapter()
        elif db_type == "postgresql":
            import psycopg

            conn = psycopg.connect(
                host=params["host"],
                port=int(params["port"]),
                dbname=params["database"],
                user=params["username"],
                password=params["password"],
                autocommit=True,
            )
            adapter = PostgreSQLAdapter()
        elif db_type == "mysql":
            import pymysql

            conn = pymysql.connect(
                host=params["host"],
                port=int(params["port"]),
                database=params["database"],
                user=params["username"],
                password=params["password"],
            )
            adapter = MySQLAdapter()
        else:
            err_console.print(f"[red]✗[/red] Unsupported db_type: {db_type}")
            raise SystemExit(1)
    except SystemExit:
        if conn is not None:
            conn.close()
        raise
    except Exception:
        if conn is not None:
            conn.close()
        raise

    from open_data_agent.history import HistoryTracker

    tracker = HistoryTracker()

    engine = QueryEngine(
        adapter,
        conn,
        config=config,
        history_tracker=tracker,
        connection_name=active,
        db_type=db_type,
    )

    try:
        try:
            result = engine.execute(sql, question=sql)
        except SafetyError as exc:
            err_console.print(f"[red]✗[/red] Safety check failed: {exc}")
            raise SystemExit(1) from exc
        except Exception as exc:
            err_console.print(f"[red]✗[/red] Query failed: {exc}")
            raise SystemExit(1) from exc

        if result.error:
            err_console.print(f"[red]✗[/red] Query error: {result.error}")
            # Skip diagnostics on timeout: connection may have a daemon thread still running.
            if not result.error.startswith("Query timed out"):
                diag = DiagnosticEngine(adapter, conn)
                diag.diagnose(sql, result)
            raise SystemExit(1)

        if fmt == "table":
            t = Table(title=f"Results ({result.row_count} rows, {result.duration_ms:.1f}ms)")
            for col in result.columns:
                t.add_column(col)
            for row in result.rows:
                t.add_row(*[str(v) if v is not None else "NULL" for v in row])
            console.print(t)
        elif fmt == "json":
            import json

            records = [dict(zip(result.columns, row, strict=False)) for row in result.rows]
            click.echo(json.dumps(records, default=str, indent=2))
        elif fmt == "csv":
            import csv
            import io

            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(result.columns)
            for row in result.rows:
                writer.writerow(row)
            click.echo(buf.getvalue())

        if result.row_count == 0:
            diag = DiagnosticEngine(adapter, conn)
            diag.diagnose(sql, result)

        if result.truncated:
            err_console.print(
                f"[yellow]⚠[/yellow] Result limited to {result.limit_applied} rows. "
                "Use --limit or adjust config to see more."
            )
    finally:
        if conn is not None:
            conn.close()
