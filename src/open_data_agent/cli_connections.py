"""oda connections — manage database connections.

Commands:
    oda connections add       — interactively add a new connection
    oda connections list      — list all connections (no passwords)
    oda connections remove    — remove a named connection
    oda connections test      — test connectivity for a named connection
    oda connect <name>        — set the active connection
"""

from __future__ import annotations

import logging
from datetime import UTC

import click
from rich.console import Console
from rich.table import Table

from open_data_agent.db.connection import ConnectionManager
from open_data_agent.exceptions import ConfigError

__all__ = ["connections", "connect"]

logger = logging.getLogger("open_data_agent.cli_connections")
console = Console()
err_console = Console(stderr=True)


# ── oda connections group ─────────────────────────────────────────────────────


@click.group(name="connections")
def connections() -> None:
    """Manage database connections."""


@connections.command(name="add")
def connections_add() -> None:
    """Interactively add a new database connection."""
    mgr = ConnectionManager()

    name = click.prompt("Connection name", type=str)
    db_type = click.prompt(
        "Database type",
        type=click.Choice(["postgresql", "mysql", "sqlite"]),
    )

    if db_type == "sqlite":
        host = "localhost"
        port = 0
        database = click.prompt("Database file path (or :memory:)")
        username = ""
        password = ""
    else:
        host = click.prompt("Host", default="localhost")
        default_port = 5432 if db_type == "postgresql" else 3306
        port = click.prompt("Port", default=default_port, type=int)
        database = click.prompt("Database name")
        username = click.prompt("Username")
        password = click.prompt("Password", hide_input=True)

    try:
        mgr.save_connection(
            name,
            {
                "db_type": db_type,
                "host": host,
                "port": port,
                "database": database,
                "username": username,
                "password": password,
            },
        )
        console.print(f"[green]✓[/green] Connection '{name}' saved.")
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc


@connections.command(name="list")
def connections_list() -> None:
    """List all configured connections (passwords not shown)."""
    mgr = ConnectionManager()
    entries = mgr.list_connections()

    if not entries:
        console.print("No connections configured. Run [bold]oda connections add[/bold] to add one.")
        return

    table = Table(title="Configured Connections")
    table.add_column("Name", style="bold cyan")
    table.add_column("DB Type")
    table.add_column("Host")
    table.add_column("Port")
    table.add_column("Database")
    table.add_column("Username")

    for entry in entries:
        table.add_row(
            entry.get("name", ""),
            entry.get("db_type", ""),
            entry.get("host", ""),
            str(entry.get("port", "")),
            entry.get("database", ""),
            entry.get("username", ""),
        )

    console.print(table)


@connections.command(name="remove")
@click.argument("name")
def connections_remove(name: str) -> None:
    """Remove the named connection."""
    mgr = ConnectionManager()
    try:
        mgr.remove_connection(name)
        console.print(f"[green]✓[/green] Connection '{name}' removed.")
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc


@connections.command(name="test")
@click.argument("name")
def connections_test(name: str) -> None:
    """Test connectivity for the named connection."""
    mgr = ConnectionManager()
    try:
        params = mgr.get_connection(name)
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc

    db_type = params["db_type"]
    try:
        if db_type == "sqlite":
            import sqlite3

            db_path = params["database"]
            conn = sqlite3.connect(db_path)
            conn.execute("SELECT 1")
            conn.close()

        elif db_type == "postgresql":
            import psycopg  # type: ignore[import-untyped]

            dsn = (
                f"host={params['host']} port={params['port']} "
                f"dbname={params['database']} user={params['username']} "
                f"password={params['password']}"
            )
            with psycopg.connect(dsn, autocommit=True) as conn:
                conn.execute("SELECT 1")

        elif db_type == "mysql":
            import pymysql  # type: ignore[import-untyped]

            conn_m = pymysql.connect(
                host=params["host"],
                port=int(params["port"]),
                database=params["database"],
                user=params["username"],
                password=params["password"],
            )
            cursor = conn_m.cursor()
            cursor.execute("SELECT 1")
            conn_m.close()

        console.print(f"[green]✓[/green] Connection successful: {name} ({db_type})")

    except Exception as exc:
        err_console.print(f"[red]✗[/red] Connection failed: {exc}")
        raise SystemExit(1) from exc


# ── oda connect <name> ─────────────────────────────────────────────────────────


@click.command(name="connect")
@click.argument("name")
def connect(name: str) -> None:
    """Set <name> as the active database connection.

    All subsequent oda commands will use this connection.
    Also renders the OpenCode rules file for the IDE agent.
    """
    mgr = ConnectionManager()
    try:
        params = mgr.get_connection(name)
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc

    try:
        mgr.set_active_connection(name)
    except ConfigError as exc:
        err_console.print(f"[red]✗[/red] {exc}")
        raise SystemExit(1) from exc

    db_type = params.get("db_type", "?")
    host = params.get("host", "?")
    database = params.get("database", "?")

    console.print(f"[green]✓[/green] Connected to {name} ({db_type} @ {host}/{database})")

    # Render OpenCode rules file (Story 3.6 — implemented there fully)
    _render_opencode_rules(name, params)

    # Check for schema docs
    from pathlib import Path

    catalog_index = Path("docs") / "data-catalog" / "_index.md"
    if not catalog_index.exists():
        console.print(
            "[yellow]⚠[/yellow] No schema docs found. "
            "Run [bold]oda docs generate[/bold] to enable full agent capabilities."
        )


def _render_opencode_rules(name: str, params: dict[str, object]) -> None:
    """Render the OpenCode rules file from template. No-op if template missing."""
    from datetime import datetime
    from pathlib import Path

    template_paths = [
        Path("src") / "open_data_agent" / "templates" / "data-agent.md.tmpl",
        Path(".opencode") / "rules" / "data-agent.md.template",
    ]
    template_content: str | None = None
    for tpath in template_paths:
        if tpath.exists():
            template_content = tpath.read_text()
            break

    if template_content is None:
        return  # Template not found — skip silently

    rendered = template_content.replace("{{connection_name}}", str(name))
    rendered = rendered.replace("{{db_type}}", str(params.get("db_type", "")))
    rendered = rendered.replace("{{db_host}}", str(params.get("host", "")))
    rendered = rendered.replace("{{db_name}}", str(params.get("database", "")))
    rendered = rendered.replace("{{generated_at}}", datetime.now(UTC).isoformat(timespec="seconds"))

    rules_dir = Path(".opencode") / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    rules_file = rules_dir / "data-agent.md"
    rules_file.write_text(rendered)

    console.print(f"[green]✓[/green] OpenCode rules written to {rules_file}")
