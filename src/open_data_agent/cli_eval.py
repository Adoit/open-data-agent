"""oda eval commands — run, results, add."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import click
import yaml
from rich.console import Console
from rich.table import Table

from open_data_agent.eval_runner import EvalRunner
from open_data_agent.exceptions import ConfigError

__all__ = ["eval_group"]

logger = logging.getLogger("open_data_agent.cli_eval")
console = Console()
err_console = Console(stderr=True)

_GOLDEN_QUERIES_PATH = Path("evals") / "golden_queries.yaml"
_RESULTS_PATH = Path("evals") / "results" / "latest.json"
_VALID_DIALECTS = ["postgresql", "mysql", "sqlite"]


def _get_active_connection() -> tuple[str, str] | None:
    """Return (connection_name, db_type) from active connection state file, or None."""
    from open_data_agent.config import get_config_dir

    active_file = get_config_dir() / "active-connection"
    if not active_file.exists():
        return None
    name = active_file.read_text().strip()
    if not name:
        return None
    conn_file = get_config_dir() / "connections.yaml"
    if conn_file.exists():
        try:
            data = yaml.safe_load(conn_file.read_text())
            if isinstance(data, dict) and name in data:
                db_type = data[name].get("db_type", "sqlite")
                return name, db_type
        except Exception:
            pass
    return name, "sqlite"


def _print_results_table(results: list[dict[str, Any]], title: str = "Eval Results") -> None:
    t = Table(title=title)
    t.add_column("ID", style="dim", width=12)
    t.add_column("Question", max_width=40)
    t.add_column("Passed", justify="center", width=8)
    t.add_column("Rows", justify="right", width=6)
    t.add_column("ms", justify="right", width=8)
    t.add_column("Error", max_width=30)

    for r in results:
        passed_str = "✓" if r.get("passed") else "✗"
        passed_style = "green" if r.get("passed") else "red"
        t.add_row(
            str(r.get("id", ""))[:12],
            str(r.get("question", ""))[:40],
            f"[{passed_style}]{passed_str}[/{passed_style}]",
            str(r.get("row_count", "")),
            str(round(float(r.get("duration_ms", 0)), 1)),
            str(r.get("error") or "")[:30],
        )
    console.print(t)


@click.group(name="eval")
def eval_group() -> None:
    """Golden SQL evaluation suite."""


@eval_group.command(name="run")
@click.option(
    "--path",
    "golden_path",
    default=str(_GOLDEN_QUERIES_PATH),
    help="Path to golden_queries.yaml",
)
@click.option("--min-rows", default=1, type=int, help="Minimum rows for a passing query")
def eval_run(golden_path: str, min_rows: int) -> None:
    """Run the golden SQL regression suite for the active connection."""
    active = _get_active_connection()
    if active is None:
        err_console.print(
            "[red]✗[/red] No active connection. Run [bold]oda connect <name>[/bold] first."
        )
        raise SystemExit(1)

    conn_name, db_type = active
    path = Path(golden_path)

    runner = EvalRunner()
    try:
        all_entries = runner.load(path)
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc

    entries = runner.filter_for_dialect(all_entries, db_type)
    if not entries:
        console.print(
            f"No golden queries found for dialect '{db_type}'. Add some with 'oda eval add'."
        )
        return

    from open_data_agent.config import get_config
    from open_data_agent.db.connection import ConnectionManager
    from open_data_agent.db.dialect import (
        DialectAdapter,
        MySQLAdapter,
        PostgreSQLAdapter,
        SQLiteAdapter,
    )
    from open_data_agent.db.query import QueryEngine

    mgr = ConnectionManager()
    conn_params = mgr.get_connection(conn_name)

    raw_conn: Any = None
    adapter: DialectAdapter
    try:
        if db_type == "sqlite":
            adapter = SQLiteAdapter()
            import sqlite3

            raw_conn = sqlite3.connect(
                conn_params.get("database", ":memory:"), check_same_thread=False
            )
        elif db_type == "postgresql":
            adapter = PostgreSQLAdapter()
            import psycopg

            raw_conn = psycopg.connect(
                host=conn_params["host"],
                port=int(conn_params["port"]),
                dbname=conn_params["database"],
                user=conn_params["username"],
                password=conn_params["password"],
                autocommit=True,
            )
        elif db_type == "mysql":
            adapter = MySQLAdapter()
            import pymysql

            raw_conn = pymysql.connect(
                host=conn_params["host"],
                port=int(conn_params["port"]),
                database=conn_params["database"],
                user=conn_params["username"],
                password=conn_params["password"],
            )
        else:
            err_console.print(f"[red]✗[/red] Unsupported db_type: {db_type}")
            raise SystemExit(1)
    except SystemExit:
        if raw_conn is not None:
            raw_conn.close()
        raise
    except Exception:
        if raw_conn is not None:
            raw_conn.close()
        raise

    config = get_config()
    engine = QueryEngine(
        adapter, raw_conn, config=config, connection_name=conn_name, db_type=db_type
    )
    results: list[dict[str, Any]] = []
    try:
        results = runner.run(entries, adapter, engine, min_rows=min_rows)
    finally:
        if raw_conn is not None:
            raw_conn.close()

    _print_results_table(results)

    passed = sum(1 for r in results if r.get("passed"))
    total = len(results)
    console.print(f"\nPassed: {passed} / {total}")

    try:
        _RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
        _RESULTS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
        console.print(f"Results written to {_RESULTS_PATH}")
    except OSError as exc:
        err_console.print(f"[yellow]⚠[/yellow] Could not write results file: {exc}")

    if passed < total:
        raise SystemExit(1)


@eval_group.command(name="results")
@click.option(
    "--path",
    "results_path",
    default=str(_RESULTS_PATH),
    help="Path to results JSON file",
)
def eval_results(results_path: str) -> None:
    """Print the latest eval run results."""
    path = Path(results_path)
    if not path.exists():
        console.print("No eval results found. Run 'oda eval run' first.")
        return

    try:
        results = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        err_console.print(f"[red]✗[/red] Failed to read results: {exc}")
        raise SystemExit(1) from exc

    if not results:
        console.print("No eval results found. Run 'oda eval run' first.")
        return

    _print_results_table(results, title=f"Eval Results — {path}")

    passed = sum(1 for r in results if r.get("passed"))
    total = len(results)
    console.print(f"\nPassed: {passed} / {total}")


@eval_group.command(name="add")
@click.option("--id", "entry_id", default=None, help="Explicit entry ID (e.g. sales-005)")
@click.option("--question", default=None, help="Natural language question")
@click.option("--sql", "sql_str", default=None, help="Golden SQL query")
@click.option(
    "--dialects",
    default=None,
    help="Comma-separated dialects: postgresql,mysql,sqlite",
)
@click.option(
    "--path",
    "golden_path",
    default=str(_GOLDEN_QUERIES_PATH),
    help="Path to golden_queries.yaml",
)
def eval_add(
    entry_id: str | None,
    question: str | None,
    sql_str: str | None,
    dialects: str | None,
    golden_path: str,
) -> None:
    """Add a new golden query to the eval suite."""
    path = Path(golden_path)
    runner = EvalRunner()

    try:
        existing = runner.load(path)
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc

    if question is None:
        question = click.prompt("Question (natural language)")

    if sql_str is None:
        sql_str = click.prompt("SQL")

    if dialects is None:
        dialects_input = click.prompt(
            f"Dialects (comma-separated, choices: {', '.join(_VALID_DIALECTS)})",
            default="sqlite",
        )
        dialects = dialects_input

    dialect_list = [d.strip() for d in dialects.split(",") if d.strip()]
    for d in dialect_list:
        if d not in _VALID_DIALECTS:
            err_console.print(
                f"[red]✗[/red] Invalid dialect '{d}'. Must be one of: {', '.join(_VALID_DIALECTS)}"
            )
            raise SystemExit(1)

    if entry_id is None:
        domain = click.prompt("Domain (e.g. sales, orders)")
        entry_id = runner.next_id_for_domain(existing, domain)

    entry: dict[str, Any] = {
        "id": entry_id,
        "question": question,
        "sql": sql_str,
        "dialects": dialect_list,
        "active": True,
    }

    try:
        runner.append_entry(path, entry, existing)
        console.print(f"✓ Added eval entry '{entry_id}' to {path}")
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc
