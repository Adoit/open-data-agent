"""oda schema commands — schemas, tables, describe, sample, profile."""

from __future__ import annotations

import logging
from typing import Any

import click
from rich.console import Console
from rich.table import Table

from open_data_agent.db.connection import ConnectionManager
from open_data_agent.db.dialect import (
    DialectAdapter,
    MySQLAdapter,
    PostgreSQLAdapter,
    SQLiteAdapter,
)
from open_data_agent.db.schema import SchemaInspector

__all__ = ["schemas", "tables", "describe", "sample", "profile"]

logger = logging.getLogger("open_data_agent.cli_schema")
console = Console()
err_console = Console(stderr=True)


def _get_inspector() -> tuple[SchemaInspector, str, Any, str]:
    """Return (inspector, active_name, conn, default_schema) or raise SystemExit."""
    mgr = ConnectionManager()
    active = mgr.get_active_connection()
    if active is None:
        err_console.print(
            "[red]✗[/red] No active connection. Run [bold]oda connect <name>[/bold] first."
        )
        raise SystemExit(1)

    params = mgr.get_connection(active)
    db_type = params["db_type"]

    conn: Any = None
    adapter: DialectAdapter
    default_schema: str
    try:
        if db_type == "sqlite":
            import sqlite3

            conn = sqlite3.connect(params["database"], check_same_thread=False)
            conn.row_factory = sqlite3.Row
            adapter = SQLiteAdapter()
            default_schema = "main"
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
            default_schema = "public"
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
            default_schema = params["database"]
        else:
            err_console.print(f"[red]✗[/red] Unsupported db_type: {db_type}")
            raise SystemExit(1)

        return SchemaInspector(adapter, conn), active, conn, default_schema
    except SystemExit:
        if conn is not None:
            conn.close()
        raise
    except Exception:
        if conn is not None:
            conn.close()
        raise


def _parse_table_arg(table_arg: str, default_schema: str) -> tuple[str, str]:
    """Parse 'schema.table' or 'table' into (schema, table)."""
    if "." in table_arg:
        parts = table_arg.split(".", 1)
        return parts[0], parts[1]
    return default_schema, table_arg


@click.command(name="schemas")
def schemas() -> None:
    """List all schemas in the active database."""
    conn = None
    try:
        inspector, active, conn, _default_schema = _get_inspector()
    except SystemExit:
        raise

    try:
        schema_list = inspector.get_schemas()
        t = Table(title=f"Schemas in '{active}'")
        t.add_column("Schema Name", style="bold cyan")
        for s in schema_list:
            t.add_row(s)
        console.print(t)
    except Exception as exc:
        err_console.print(f"[red]✗[/red] Failed to list schemas: {exc}")
        raise SystemExit(1) from exc
    finally:
        if conn is not None:
            conn.close()


@click.command(name="tables")
@click.argument("schema", default=None, required=False)
def tables(schema: str | None) -> None:
    """List all tables in the given schema of the active database."""
    conn = None
    try:
        inspector, active, conn, default_schema = _get_inspector()
    except SystemExit:
        raise
    if schema is None:
        schema = default_schema

    try:
        table_list = inspector.get_tables(schema)
        t = Table(title=f"Tables in '{active}'.'{schema}'")
        t.add_column("Table Name", style="bold cyan")
        for tbl in table_list:
            t.add_row(tbl)
        console.print(t)
    except SystemExit:
        raise
    except Exception as exc:
        err_console.print(f"[red]✗[/red] Schema not found or error: {exc}")
        raise SystemExit(1) from exc
    finally:
        if conn is not None:
            conn.close()


@click.command(name="describe")
@click.argument("table")
def describe(table: str) -> None:
    """Show column definitions for TABLE (schema.table or table)."""
    conn = None
    try:
        inspector, _, conn, default_schema = _get_inspector()
    except SystemExit:
        raise

    try:
        schema_name, table_name = _parse_table_arg(table, default_schema)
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
    except Exception as exc:
        err_console.print(f"[red]✗[/red] Failed to describe '{table}': {exc}")
        raise SystemExit(1) from exc
    finally:
        if conn is not None:
            conn.close()


@click.command(name="sample")
@click.argument("table")
@click.option("--n", default=5, type=int, help="Number of rows to sample")
def sample(table: str, n: int) -> None:
    """Show sample rows from TABLE (schema.table or table)."""
    from open_data_agent.config import get_config

    config = get_config()
    n = min(n, config.max_row_limit)

    conn = None
    try:
        inspector, _, conn, default_schema = _get_inspector()
    except SystemExit:
        raise

    try:
        schema_name, table_name = _parse_table_arg(table, default_schema)
        result = inspector.get_sample(schema_name, table_name, n=n)
        t = Table(title=f"Sample: {table} (up to {n} rows)")
        for col in result.columns:
            t.add_column(col)
        for row in result.rows:
            t.add_row(*[str(v) if v is not None else "NULL" for v in row])
        console.print(t)
    except Exception as exc:
        err_console.print(f"[red]✗[/red] Failed to sample '{table}': {exc}")
        raise SystemExit(1) from exc
    finally:
        if conn is not None:
            conn.close()


@click.command(name="profile")
@click.argument("table")
def profile(table: str) -> None:
    """Show column statistics for TABLE (schema.table or table)."""
    conn = None
    try:
        inspector, _, conn, default_schema = _get_inspector()
    except SystemExit:
        raise

    try:
        schema_name, table_name = _parse_table_arg(table, default_schema)
        from open_data_agent.config import get_config

        prof = inspector.get_profile(
            schema_name, table_name, timeout_seconds=get_config().query_timeout_seconds
        )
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
    except Exception as exc:
        err_console.print(f"[red]✗[/red] Failed to profile '{table}': {exc}")
        raise SystemExit(1) from exc
    finally:
        if conn is not None:
            conn.close()
