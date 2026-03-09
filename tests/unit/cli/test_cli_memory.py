"""Unit tests for oda memory add, list, and search commands."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from open_data_agent.cli_memory import memory
from open_data_agent.memory import MemoryManager


def _patched_runner(tmp_path: Path) -> tuple[CliRunner, MemoryManager]:
    """Return a CliRunner + MemoryManager pre-pointed at tmp_path."""
    mgr = MemoryManager(memory_dir=tmp_path / "memory")
    return CliRunner(), mgr


class TestMemoryAdd:
    def test_add_noninteractive(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(
                memory,
                ["add", "--title", "My note", "--category", "correction", "--content", "Fix X"],
            )
        assert result.exit_code == 0
        assert "✓" in result.output
        entries = mgr.list_entries()
        assert len(entries) == 1
        assert entries[0]["title"] == "My note"

    def test_add_with_tags(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(
                memory,
                [
                    "add",
                    "--title",
                    "Tagged",
                    "--category",
                    "data_quality",
                    "--content",
                    "body",
                    "--tags",
                    "alpha,beta",
                ],
            )
        assert result.exit_code == 0
        entries = mgr.list_entries()
        assert "alpha" in entries[0].get("tags", [])

    def test_add_invalid_category(self, tmp_path: Path) -> None:
        runner = CliRunner()
        result = runner.invoke(
            memory,
            ["add", "--title", "T", "--category", "INVALID", "--content", "C"],
        )
        # Click Choice should reject it with a non-zero exit or error message
        assert result.exit_code != 0


class TestMemoryList:
    def test_list_shows_entries(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        mgr.add("Entry One", "content", "business_context")
        mgr.add("Entry Two", "body", "correction")
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(memory, ["list"])
        assert result.exit_code == 0
        assert "Entry One" in result.output
        assert "Entry Two" in result.output

    def test_list_empty(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(memory, ["list"])
        assert result.exit_code == 0
        assert "No memory entries found" in result.output

    def test_list_shows_columns(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        mgr.add("My Title", "content", "query_pattern", tags=["foo"])
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(memory, ["list"])
        assert "Title" in result.output
        assert "Category" in result.output
        assert "query_pattern" in result.output


class TestMemorySearch:
    def test_search_finds_match(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        mgr.add("Revenue insight", "use net price", "business_context")
        mgr.add("Unrelated", "nothing", "correction")
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(memory, ["search", "revenue"])
        assert result.exit_code == 0
        assert "Revenue insight" in result.output
        assert "Unrelated" not in result.output

    def test_search_no_results(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        mgr.add("Something", "content", "correction")
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(memory, ["search", "zzznomatch"])
        assert result.exit_code == 0
        assert "No memory entries found" in result.output

    def test_search_empty_memory(self, tmp_path: Path) -> None:
        runner, mgr = _patched_runner(tmp_path)
        with patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr):
            result = runner.invoke(memory, ["search", "anything"])
        assert result.exit_code == 0
        assert "No memory entries found" in result.output


class TestMemoryAddErrorRouting:
    def test_config_error_exits_nonzero(self, tmp_path: Path) -> None:
        """Regression: ConfigError in memory add must exit with code 1."""
        from open_data_agent.exceptions import ConfigError

        runner, mgr = _patched_runner(tmp_path)
        # Patch mgr.add to raise ConfigError
        with (
            patch("open_data_agent.cli_memory.MemoryManager", return_value=mgr),
            patch.object(mgr, "add", side_effect=ConfigError("bad category")),
        ):
            result = runner.invoke(
                memory,
                ["add", "--title", "T", "--category", "correction", "--content", "C"],
            )
        assert result.exit_code == 1

    def test_err_console_is_stderr(self) -> None:
        """Regression: cli_memory must declare err_console = Console(stderr=True)."""
        import open_data_agent.cli_memory as mod

        # err_console must exist and be configured for stderr
        assert hasattr(mod, "err_console"), "cli_memory must export err_console"
        assert mod.err_console._file is None or mod.err_console.stderr, (
            "err_console must write to stderr"
        )
