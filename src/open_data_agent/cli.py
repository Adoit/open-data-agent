"""CLI registry — imports and registers all subcommand groups. Zero business logic."""

from __future__ import annotations

import click

from open_data_agent.cli_connections import connect, connections
from open_data_agent.cli_docs import docs
from open_data_agent.cli_eval import eval_group
from open_data_agent.cli_history import history
from open_data_agent.cli_init import init
from open_data_agent.cli_memory import memory
from open_data_agent.cli_query import query
from open_data_agent.cli_schema import describe, profile, sample, schemas, tables

__all__ = ["cli"]


@click.group()
@click.version_option()
def cli() -> None:
    """oda — open-data-agent CLI for natural language database querying."""


cli.add_command(init)
cli.add_command(connections)
cli.add_command(connect)
cli.add_command(schemas)
cli.add_command(tables)
cli.add_command(describe)
cli.add_command(sample)
cli.add_command(profile)
cli.add_command(docs)
cli.add_command(query)
cli.add_command(history)
cli.add_command(memory)
cli.add_command(eval_group, name="eval")
