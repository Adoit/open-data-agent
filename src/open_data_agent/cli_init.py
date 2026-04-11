"""oda init — first-run onboarding command.

Creates ~/.config/open-data-agent/ with default config files and prints
a structured next-steps guide.
"""

from __future__ import annotations

import os

import click
import yaml
from rich.console import Console

from open_data_agent.config import get_config_dir

__all__ = ["init"]

console = Console()

_DEFAULT_CONFIG_YAML: dict[str, object] = {
    "row_limit": 1000,
    "max_row_limit": 10000,
    "query_timeout_seconds": 30,
    "docs_staleness_days": 7,
    "log_level": "INFO",
    "strict_mode": False,
}


@click.command(name="init")
def init() -> None:
    """Initialise the oda config directory with default settings.

    Creates ~/.config/open-data-agent/ and required config files if they
    do not already exist. Safe to run multiple times — existing files are
    never overwritten.
    """
    config_dir = get_config_dir()

    if config_dir.exists():
        console.print("Already initialised.")
        return

    # Create directory
    config_dir.mkdir(parents=True, exist_ok=True)
    console.print(f"[green]✓[/green] Created {config_dir}/")

    # Create connections.yaml with secure permissions (owner read/write only)
    connections_path = config_dir / "connections.yaml"
    fd = os.open(str(connections_path), os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        yaml.dump({}, f)
    console.print("[green]✓[/green] Created connections.yaml (chmod 600)")

    # Create config.yaml with defaults
    config_path = config_dir / "config.yaml"
    config_path.write_text(yaml.dump(_DEFAULT_CONFIG_YAML, default_flow_style=False))
    console.print("[green]✓[/green] Created config.yaml with defaults")

    console.print(
        "\nNext steps:\n"
        "  1. Add a connection:     oda connections add\n"
        r"  2. Activate it:          oda connect <name>" + "\n"
        "  3. Generate schema docs: oda docs generate\n"
        '  4. Start querying!       oda query "SELECT ..."\n'
        "\nIDE agent rules are generated after you run 'oda connect <name>':\n"
        "  - Cursor:   .cursor/rules/data-agent.mdc\n"
        "  - OpenCode: .opencode/rules/data-agent.md"
    )
