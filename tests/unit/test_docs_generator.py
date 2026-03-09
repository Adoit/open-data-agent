"""Unit tests for DocGenerator — directory structure, frontmatter, staleness, path safety."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from open_data_agent.db.dialect import SQLiteAdapter
from open_data_agent.db.schema import SchemaInspector
from open_data_agent.docs_generator import DocGenerator, validate_path_component
from open_data_agent.exceptions import ConfigError


@pytest.fixture
def generator(sqlite_db_with_data: sqlite3.Connection) -> DocGenerator:
    inspector = SchemaInspector(SQLiteAdapter(), sqlite_db_with_data)
    return DocGenerator(inspector, db_type="sqlite")


class TestValidatePathComponent:
    def test_valid_name_passes(self) -> None:
        assert validate_path_component("my_table") == "my_table"

    def test_forward_slash_raises(self) -> None:
        with pytest.raises(ConfigError):
            validate_path_component("schema/table")

    def test_backslash_raises(self) -> None:
        with pytest.raises(ConfigError):
            validate_path_component("schema\\table")

    def test_dotdot_raises(self) -> None:
        with pytest.raises(ConfigError):
            validate_path_component("../evil")

    def test_null_byte_raises(self) -> None:
        with pytest.raises(ConfigError):
            validate_path_component("table\0name")

    def test_empty_string_raises(self) -> None:
        with pytest.raises(ConfigError):
            validate_path_component("")


class TestDocGeneratorStructure:
    def test_creates_root_index(self, generator: DocGenerator, tmp_path: Path) -> None:
        generator.generate(tmp_path)
        assert (tmp_path / "_index.md").exists()

    def test_creates_schema_dir(self, generator: DocGenerator, tmp_path: Path) -> None:
        generator.generate(tmp_path)
        assert (tmp_path / "main").is_dir()

    def test_creates_schema_index(self, generator: DocGenerator, tmp_path: Path) -> None:
        generator.generate(tmp_path)
        assert (tmp_path / "main" / "_index.md").exists()

    def test_creates_table_docs(self, generator: DocGenerator, tmp_path: Path) -> None:
        generator.generate(tmp_path)
        assert (tmp_path / "main" / "customers.md").exists()
        assert (tmp_path / "main" / "orders.md").exists()
        assert (tmp_path / "main" / "products.md").exists()

    def test_table_doc_has_frontmatter(self, generator: DocGenerator, tmp_path: Path) -> None:
        generator.generate(tmp_path)
        content = (tmp_path / "main" / "customers.md").read_text()
        assert "generated_at:" in content
        assert "table: customers" in content
        assert "db_type: sqlite" in content

    def test_table_doc_has_column_list(self, generator: DocGenerator, tmp_path: Path) -> None:
        generator.generate(tmp_path)
        content = (tmp_path / "main" / "customers.md").read_text()
        assert "id" in content
        assert "name" in content

    def test_returns_stats(self, generator: DocGenerator, tmp_path: Path) -> None:
        stats = generator.generate(tmp_path)
        assert "tables_generated" in stats
        assert "tables_skipped" in stats
        assert stats["tables_generated"] > 0


class TestDocGeneratorSkipExisting:
    def test_skip_existing_skips_fresh_docs(self, generator: DocGenerator, tmp_path: Path) -> None:
        # First run
        stats1 = generator.generate(tmp_path)
        generated1 = stats1["tables_generated"]

        # Second run with skip_existing
        stats2 = generator.generate(tmp_path, skip_existing=True)
        # All tables should be skipped (freshly generated)
        assert stats2["tables_skipped"] >= generated1


class TestDocGeneratorStatus:
    def test_status_shows_all_missing_when_no_catalog(
        self, generator: DocGenerator, tmp_path: Path
    ) -> None:
        status = generator.get_status(tmp_path / "nonexistent")
        assert status["total"] == 0

    def test_status_shows_up_to_date_after_generate(
        self, generator: DocGenerator, tmp_path: Path
    ) -> None:
        generator.generate(tmp_path)
        status = generator.get_status(tmp_path)
        assert status["up_to_date"] > 0
        assert status["missing"] == 0
        assert status["stale"] == 0
