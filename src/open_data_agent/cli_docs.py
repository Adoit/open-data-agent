"""oda docs commands — generate and check schema documentation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from open_data_agent.config import get_config
from open_data_agent.db.connection import ConnectionManager
from open_data_agent.db.dialect import (
    DialectAdapter,
    MySQLAdapter,
    PostgreSQLAdapter,
    SQLiteAdapter,
)
from open_data_agent.db.schema import SchemaInspector
from open_data_agent.docs_generator import DocGenerator

__all__ = ["docs"]

logger = logging.getLogger("open_data_agent.cli_docs")
console = Console()
err_console = Console(stderr=True)

_DEFAULT_DOCS_DIR = Path("docs") / "data-catalog"


def _get_generator() -> tuple[DocGenerator, Any]:
    """Build a DocGenerator from the active connection.

    Returns (generator, conn). The caller is responsible for closing conn.
    """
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

    try:
        inspector = SchemaInspector(adapter, conn)
        config = get_config()
        return DocGenerator(
            inspector, db_type=db_type, profile_timeout_seconds=config.query_timeout_seconds
        ), conn
    except Exception:
        conn.close()
        raise


@click.group(name="docs")
def docs() -> None:
    """Manage schema documentation catalog."""


@docs.command(name="generate")
@click.option("--skip-existing", is_flag=True, help="Skip tables with fresh docs")
@click.option("--enrich", is_flag=True, help="Append column profile stats to table docs")
@click.option("--output-dir", default=None, type=click.Path(), help="Output directory")
def docs_generate(skip_existing: bool, enrich: bool, output_dir: str | None) -> None:
    """Generate the hierarchical markdown data catalog.

    Writes schema and table docs to docs/data-catalog/ (or --output-dir).
    """
    config = get_config()
    out = Path(output_dir) if output_dir else _DEFAULT_DOCS_DIR

    conn = None
    try:
        gen, conn = _get_generator()
    except SystemExit:
        raise

    try:
        with Progress(
            SpinnerColumn(), TextColumn("[progress.description]{task.description}"), transient=True
        ) as progress:
            task = progress.add_task("Generating docs...", total=None)
            stats = gen.generate(
                out,
                skip_existing=skip_existing,
                enrich=enrich,
                staleness_days=config.docs_staleness_days,
            )
            progress.remove_task(task)
    finally:
        if conn is not None:
            conn.close()

    console.print(
        f"[green]✓[/green] Docs generated: "
        f"{stats['tables_generated']} tables written, "
        f"{stats['tables_skipped']} skipped. "
        f"Catalog at [bold]{out}[/bold]"
    )


@docs.command(name="status")
@click.option("--output-dir", default=None, type=click.Path(), help="Output directory")
def docs_status(output_dir: str | None) -> None:
    """Check status of schema documentation catalog.

    Exits with code 1 if any docs are stale or missing.
    """
    config = get_config()
    out = Path(output_dir) if output_dir else _DEFAULT_DOCS_DIR

    conn = None
    try:
        gen, conn = _get_generator()
    except SystemExit:
        raise

    try:
        status = gen.get_status(out, staleness_days=config.docs_staleness_days)
    finally:
        if conn is not None:
            conn.close()

    t = Table(title=f"Docs Status: {out}")
    t.add_column("Metric")
    t.add_column("Count", justify="right")
    t.add_row("Total tables", str(status["total"]))
    t.add_row("[green]Up to date[/green]", str(status["up_to_date"]))
    t.add_row("[yellow]Stale[/yellow]", str(status["stale"]))
    t.add_row("[red]Missing[/red]", str(status["missing"]))
    console.print(t)

    if status["stale"] > 0 or status["missing"] > 0:
        err_console.print(
            "[yellow]⚠[/yellow] Docs are stale or missing. "
            "Run [bold]oda docs generate[/bold] to refresh."
        )
        raise SystemExit(1)
