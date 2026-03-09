"""Unit tests for MemoryManager — add, list, search, slug collision, invalid category."""

from __future__ import annotations

from pathlib import Path

import pytest

from open_data_agent.exceptions import ConfigError
from open_data_agent.memory import MemoryManager


class TestMemoryManagerAdd:
    def test_creates_file(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        path = mgr.add("Revenue column", "Use net_item_price not item_price", "data_quality")
        assert path.exists()

    def test_file_has_yaml_frontmatter(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        path = mgr.add("Revenue column", "Use net_item_price", "data_quality")
        content = path.read_text()
        assert content.startswith("---")
        assert "title:" in content
        assert "category:" in content
        assert "created_at:" in content
        assert "tags:" in content

    def test_file_body_contains_content(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        path = mgr.add("My title", "My body content here", "business_context")
        content = path.read_text()
        assert "My body content here" in content

    def test_creates_directory_automatically(self, tmp_path: Path) -> None:
        mem_dir = tmp_path / "deep" / "memory"
        mgr = MemoryManager(memory_dir=mem_dir)
        mgr.add("Test", "content", "correction")
        assert mem_dir.exists()

    def test_invalid_category_raises_config_error(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        with pytest.raises(ConfigError, match="Invalid category"):
            mgr.add("Test", "content", "invalid_category")

    def test_slug_collision_handled(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        path1 = mgr.add("Same title", "first", "correction")
        path2 = mgr.add("Same title", "second", "correction")
        assert path1 != path2
        assert path1.exists()
        assert path2.exists()

    def test_all_valid_categories_accepted(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        for cat in ["query_pattern", "business_context", "correction", "data_quality"]:
            mgr.add(f"Title {cat}", "body", cat)
        entries = mgr.list_entries()
        assert len(entries) == 4

    def test_tags_stored_in_frontmatter(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        path = mgr.add("Tagged entry", "content", "query_pattern", tags=["sql", "revenue"])
        content = path.read_text()
        assert "sql" in content
        assert "revenue" in content


class TestMemoryManagerListEntries:
    def test_list_round_trip(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("Entry A", "content A", "correction")
        mgr.add("Entry B", "content B", "data_quality")
        entries = mgr.list_entries()
        titles = [e["title"] for e in entries]
        assert "Entry A" in titles
        assert "Entry B" in titles

    def test_list_empty_directory(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "empty_memory")
        entries = mgr.list_entries()
        assert entries == []

    def test_list_nonexistent_directory(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "nonexistent")
        entries = mgr.list_entries()
        assert entries == []

    def test_list_includes_path(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("My entry", "content", "business_context")
        entries = mgr.list_entries()
        assert "_path" in entries[0]


class TestMemoryManagerSearch:
    def test_search_by_title(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("Revenue insight", "content", "business_context")
        mgr.add("Unrelated entry", "content", "correction")
        results = mgr.search("revenue")
        assert len(results) == 1
        assert results[0]["title"] == "Revenue insight"

    def test_search_case_insensitive(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("Revenue insight", "content", "business_context")
        results = mgr.search("REVENUE")
        assert len(results) == 1

    def test_search_by_body_content(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("Some title", "Use net_item_price for revenue", "data_quality")
        results = mgr.search("net_item_price")
        assert len(results) == 1

    def test_search_by_tag(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("Tagged", "content", "query_pattern", tags=["important", "revenue"])
        results = mgr.search("important")
        assert len(results) == 1

    def test_search_no_matches(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("Entry", "content", "correction")
        results = mgr.search("zzznomatch")
        assert results == []

    def test_search_empty_directory(self, tmp_path: Path) -> None:
        mgr = MemoryManager(memory_dir=tmp_path / "nonexistent")
        results = mgr.search("anything")
        assert results == []

    def test_search_reads_each_file_once(self, tmp_path: Path) -> None:
        """Regression: search() must read each file only once (no double read_text)."""
        import pathlib

        mgr = MemoryManager(memory_dir=tmp_path / "memory")
        mgr.add("Revenue insight", "use net price", "business_context")

        reads: list[str] = []
        orig = pathlib.Path.read_text

        def counting_read(self: pathlib.Path, *args: object, **kwargs: object) -> str:
            reads.append(str(self))
            return orig(self, *args, **kwargs)  # type: ignore[arg-type]

        pathlib.Path.read_text = counting_read  # type: ignore[method-assign]
        try:
            mgr.search("revenue")
        finally:
            pathlib.Path.read_text = orig  # type: ignore[method-assign]

        # Each .md file should be read exactly once during search
        md_reads = [r for r in reads if r.endswith(".md")]
        assert md_reads.count(md_reads[0]) == 1, "search() read the same file more than once"
