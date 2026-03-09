"""oda memory commands — add, list, search."""

from __future__ import annotations

import logging

import click
from rich.console import Console
from rich.table import Table

from open_data_agent.exceptions import ConfigError
from open_data_agent.memory import MemoryManager

__all__ = ["memory"]

logger = logging.getLogger("open_data_agent.cli_memory")
console = Console()
err_console = Console(stderr=True)

_CATEGORIES = ["query_pattern", "business_context", "correction", "data_quality"]


@click.group(name="memory")
def memory() -> None:
    """Manage curated knowledge files for AI agent context."""


@memory.command(name="add")
@click.option("--title", default=None, help="Memory entry title")
@click.option(
    "--category",
    default=None,
    type=click.Choice(_CATEGORIES),
    help="Knowledge category",
)
@click.option("--content", default=None, help="Markdown body content")
@click.option("--tags", default=None, help="Comma-separated tags")
def memory_add(
    title: str | None,
    category: str | None,
    content: str | None,
    tags: str | None,
) -> None:
    """Add a new knowledge entry to the memory directory.

    If flags are not provided, prompts interactively.
    """
    if title is None:
        title = click.prompt("Title")
    if category is None:
        category = click.prompt(
            "Category",
            type=click.Choice(_CATEGORIES),
            show_choices=True,
        )
    if content is None:
        console.print("Content (enter text, finish with a line containing only '.'):")
        lines: list[str] = []
        while True:
            try:
                line = input()
            except EOFError:
                break
            if line == ".":
                break
            lines.append(line)
        content = "\n".join(lines)

    tag_list: list[str] = []
    if tags:
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    mgr = MemoryManager()
    try:
        path = mgr.add(title, content, category, tags=tag_list)
        console.print(f"✓ Memory saved to {path}")
    except ConfigError as exc:
        err_console.print(f"✗ {exc}", style="red")
        raise SystemExit(1) from exc


@memory.command(name="list")
def memory_list() -> None:
    """List all memory entries."""
    mgr = MemoryManager()
    entries = mgr.list_entries()

    if not entries:
        console.print("No memory entries found.")
        return

    t = Table(title="Memory Entries")
    t.add_column("Title")
    t.add_column("Category")
    t.add_column("Created At", width=20)
    t.add_column("Tags")

    for entry in entries:
        tags = entry.get("tags") or []
        t.add_row(
            str(entry.get("title", "")),
            str(entry.get("category", "")),
            str(entry.get("created_at", ""))[:19],
            ", ".join(str(t_) for t_ in tags),
        )
    console.print(t)


@memory.command(name="search")
@click.argument("term")
def memory_search(term: str) -> None:
    """Search memory entries by TERM (case-insensitive, matches title/content/tags)."""
    mgr = MemoryManager()
    results = mgr.search(term)

    if not results:
        console.print(f"No memory entries found matching '{term}'.")
        return

    t = Table(title=f"Memory matching '{term}'")
    t.add_column("Title")
    t.add_column("Category")
    t.add_column("Created At", width=20)
    t.add_column("Tags")

    for entry in results:
        tags = entry.get("tags") or []
        t.add_row(
            str(entry.get("title", "")),
            str(entry.get("category", "")),
            str(entry.get("created_at", ""))[:19],
            ", ".join(str(t_) for t_ in tags),
        )
    console.print(t)
