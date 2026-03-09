"""oda schema commands — schemas, tables, describe, sample, profile."""

from __future__ import annotations

import logging

import click
from rich.console import Console
from rich.table import Table

from open_data_agent.db.connection import ConnectionManager
from open_data_agent.db.dialect import MySQLAdapter, PostgreSQLAdapter, SQLiteAdapter
from open_data_agent.db.schema import SchemaInspector

__all__ = ["schemas", "tables", "describe", "sample", "profile"]

logger = logging.getLogger("open_data_agent.cli_schema")
console = Console()
err_console = Console(stderr=True)


def _get_inspector() -> tuple[SchemaInspector, str, object]:
    """Return (inspector, active_name, conn) or raise SystemExit."""
    mgr = ConnectionManager()
    active = mgr.get_active_connection()
    if active is None:
        err_console.print(
            "[red]✗[/red] No active connection. Run [bold]oda connect <name>[/bold] first."
        )
        raise SystemExit(1)

    params = mgr.get_connection(active)
    db_type = params["db_type"]

    if db_type == "sqlite":
        import sqlite3

        conn = sqlite3.connect(params["database"])
        conn.row_factory = sqlite3.Row
        adapter = SQLiteAdapter()
    elif db_type == "postgresql":
        import psycopg  # type: ignore[import-untyped]

        dsn = (
            f"host={params['host']} port={params['port']} "
            f"dbname={params['database']} user={params['username']} "
            f"password={params['password']}"
        )
        conn = psycopg.connect(dsn, autocommit=True)  # type: ignore[assignment]
        adapter = PostgreSQLAdapter()
    elif db_type == "mysql":
        import pymysql  # type: ignore[import-untyped]

        conn = pymysql.connect(  # type: ignore[assignment]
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

    return SchemaInspector(adapter, conn), active, conn


def _parse_table_arg(table_arg: str, default_schema: str = "main") -> tuple[str, str]:
    """Parse 'schema.table' or 'table' into (schema, table)."""
    if "." in table_arg:
        parts = table_arg.split(".", 1)
        return parts[0], parts[1]
    return default_schema, table_arg


# ── Commands ──────────────────────────────────────────────────────────────────


@click.command(name="schemas")
def schemas() -> None:
    """List all schemas in the active database."""
    try:
        inspector, active, _ = _get_inspector()
    except SystemExit:
        raise

    schema_list = inspector.get_schemas()
    t = Table(title=f"Schemas in '{active}'")
    t.add_column("Schema Name", style="bold cyan")
    for s in schema_list:
        t.add_row(s)
    console.print(t)


@click.command(name="tables")
@click.argument("schema", default="main")
def tables(schema: str) -> None:
    """List all tables in the given schema of the active database."""
    try:
        inspector, active, _ = _get_inspector()
    except SystemExit:
        raise

    try:
        table_list = inspector.get_tables(schema)
    except Exception as exc:
        err_console.print(f"[red]✗[/red] Schema not found or error: {exc}")
        raise SystemExit(1) from exc

    t = Table(title=f"Tables in '{active}'.'{schema}'")
    t.add_column("Table Name", style="bold cyan")
    for tbl in table_list:
        t.add_row(tbl)
    console.print(t)


@click.command(name="describe")
@click.argument("table")
def describe(table: str) -> None:
    """Show column definitions for TABLE (schema.table or table)."""
    try:
        inspector, _, _ = _get_inspector()
    except SystemExit:
        raise

    schema_name, table_name = _parse_table_arg(table)
    cols = inspector.get_columns(schema_name, table_name)

    t = Table(title=f"Columns: {table}")
    t.add_column("Name", style="bold cyan")
    t.add_column("Type")
    t.add_column("Nullable")
    t.add_column("PK")
    t.add_column("Default")
    t.add_column("Comment")

    for col in cols:
        t.add_row(
            col.name,
            col.data_type,
            "YES" if col.is_nullable else "NO",
            "✓" if col.is_primary_key else "",
            col.default_value or "",
            col.comment or "",
        )
    console.print(t)


@click.command(name="sample")
@click.argument("table")
@click.option("--n", default=5, type=int, help="Number of rows to sample")
def sample(table: str, n: int) -> None:
    """Show sample rows from TABLE (schema.table or table)."""
    from open_data_agent.config import get_config

    config = get_config()
    n = min(n, config.max_row_limit)

    try:
        inspector, _, _ = _get_inspector()
    except SystemExit:
        raise

    schema_name, table_name = _parse_table_arg(table)
    result = inspector.get_sample(schema_name, table_name, n=n)

    t = Table(title=f"Sample: {table} (up to {n} rows)")
    for col in result.columns:
        t.add_column(col)
    for row in result.rows:
        t.add_row(*[str(v) if v is not None else "NULL" for v in row])
    console.print(t)


@click.command(name="profile")
@click.argument("table")
def profile(table: str) -> None:
    """Show column statistics for TABLE (schema.table or table)."""
    try:
        inspector, _, _ = _get_inspector()
    except SystemExit:
        raise

    schema_name, table_name = _parse_table_arg(table)
    prof = inspector.get_profile(schema_name, table_name)

    t = Table(title=f"Profile: {table}")
    t.add_column("Column", style="bold cyan")
    t.add_column("Null Count")
    t.add_column("Distinct")
    t.add_column("Min")
    t.add_column("Max")
    t.add_column("Sample Values")

    for col_name, stats in prof.items():
        samples = ", ".join(str(v) for v in (stats.get("sample_values") or [])[:3])
        t.add_row(
            col_name,
            str(stats.get("null_count", "")),
            str(stats.get("distinct_count", "")),
            str(stats.get("min", "")),
            str(stats.get("max", "")),
            samples,
        )
    console.print(t)
