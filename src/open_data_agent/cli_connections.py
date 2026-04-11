"""oda connections — manage database connections."""

from __future__ import annotations

import logging
from datetime import UTC
from typing import Any

import click
from rich.console import Console
from rich.table import Table

from open_data_agent.db.connection import ConnectionManager
from open_data_agent.exceptions import ConfigError

__all__ = ["connections", "connect"]

logger = logging.getLogger("open_data_agent.cli_connections")
console = Console()
err_console = Console(stderr=True)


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
        _conn: Any  # declared once; each branch assigns to it
        if db_type == "sqlite":
            import sqlite3

            db_path = params["database"]
            _conn = sqlite3.connect(db_path, check_same_thread=False)
            _conn.execute("SELECT 1")
            _conn.close()

        elif db_type == "postgresql":
            import psycopg

            with psycopg.connect(
                host=params["host"],
                port=int(params["port"]),
                dbname=params["database"],
                user=params["username"],
                password=params["password"],
                autocommit=True,
            ) as _conn:
                _conn.execute("SELECT 1")

        elif db_type == "mysql":
            import pymysql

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

    _render_opencode_rules(name, params)
    _render_cursor_rules(name, params)

    from pathlib import Path

    catalog_index = Path("docs") / "data-catalog" / "_index.md"
    if not catalog_index.exists():
        console.print(
            "[yellow]⚠[/yellow] No schema docs found. "
            "Run [bold]oda docs generate[/bold] to enable full agent capabilities."
        )


def _render_opencode_rules(name: str, params: dict[str, object]) -> None:
    """Render the OpenCode rules file from template. No-op if template missing."""
    import importlib.resources
    from datetime import datetime
    from pathlib import Path

    template_content: str | None = None

    if hasattr(importlib.resources, "files"):
        try:
            ref = importlib.resources.files("open_data_agent") / "templates" / "data-agent.md.tmpl"
            template_content = ref.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError, TypeError):
            pass

    if template_content is None:
        fallback_paths = [
            Path(".opencode") / "rules" / "data-agent.md.template",
        ]
        for tpath in fallback_paths:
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


def _render_cursor_rules(name: str, params: dict[str, object]) -> None:
    """Render the Cursor IDE rules file from the same template with .mdc frontmatter."""
    import importlib.resources
    from datetime import datetime
    from pathlib import Path

    template_content: str | None = None

    if hasattr(importlib.resources, "files"):
        try:
            ref = importlib.resources.files("open_data_agent") / "templates" / "data-agent.md.tmpl"
            template_content = ref.read_text(encoding="utf-8")
        except (FileNotFoundError, OSError, TypeError):
            pass

    if template_content is None:
        return

    rendered = template_content.replace("{{connection_name}}", str(name))
    rendered = rendered.replace("{{db_type}}", str(params.get("db_type", "")))
    rendered = rendered.replace("{{db_host}}", str(params.get("host", "")))
    rendered = rendered.replace("{{db_name}}", str(params.get("database", "")))
    rendered = rendered.replace("{{generated_at}}", datetime.now(UTC).isoformat(timespec="seconds"))

    frontmatter = (
        "---\n"
        "description: Data agent rules — active DB connection context, "
        "ODA CLI commands, and self-healing guidance\n"
        "alwaysApply: true\n"
        "---\n\n"
    )

    rules_dir = Path(".cursor") / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    rules_file = rules_dir / "data-agent.mdc"
    rules_file.write_text(frontmatter + rendered)

    console.print(f"[green]✓[/green] Cursor rules written to {rules_file}")
