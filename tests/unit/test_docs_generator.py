"""Unit tests for DocGenerator — directory structure, frontmatter, staleness, path safety."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from open_data_agent.db.dialect import SQLiteAdapter
from open_data_agent.db.schema import SchemaInspector
from open_data_agent.docs_generator import DocGenerator, validate_path_component
from open_data_agent.exceptions import SafetyError


@pytest.fixture
def generator(sqlite_db_with_data: sqlite3.Connection) -> DocGenerator:
    inspector = SchemaInspector(SQLiteAdapter(), sqlite_db_with_data)
    return DocGenerator(inspector, db_type="sqlite")


class TestValidatePathComponent:
    def test_valid_name_passes(self) -> None:
        assert validate_path_component("my_table") == "my_table"

    def test_forward_slash_raises(self) -> None:
        with pytest.raises(SafetyError):
            validate_path_component("schema/table")

    def test_backslash_raises(self) -> None:
        with pytest.raises(SafetyError):
            validate_path_component("schema\\table")

    def test_dotdot_raises(self) -> None:
        with pytest.raises(SafetyError):
            validate_path_component("../evil")

    def test_null_byte_raises(self) -> None:
        with pytest.raises(SafetyError):
            validate_path_component("table\0name")

    def test_empty_string_raises(self) -> None:
        with pytest.raises(SafetyError):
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


class TestDocGeneratorEnrich:
    def test_enrich_adds_profile_section(self, generator: DocGenerator, tmp_path: Path) -> None:
        """generate(enrich=True) must append a ## Profile section to table docs."""
        generator.generate(tmp_path, enrich=True)
        content = (tmp_path / "main" / "customers.md").read_text()
        assert "## Profile" in content

    def test_enrich_profile_has_column_stats(self, generator: DocGenerator, tmp_path: Path) -> None:
        """Profile section must include column names and at least some stat values."""
        generator.generate(tmp_path, enrich=True)
        content = (tmp_path / "main" / "customers.md").read_text()
        # The 'id' column must appear in the profile table
        profile_start = content.find("## Profile")
        assert profile_start != -1
        profile_section = content[profile_start:]
        assert "id" in profile_section

    def test_enrich_false_has_no_profile_section(
        self, generator: DocGenerator, tmp_path: Path
    ) -> None:
        """generate(enrich=False, the default) must NOT include a ## Profile section."""
        generator.generate(tmp_path, enrich=False)
        content = (tmp_path / "main" / "customers.md").read_text()
        assert "## Profile" not in content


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


class TestCatalogIndexGeneratedAt:
    def test_catalog_index_contains_generated_at(
        self, generator: DocGenerator, tmp_path: Path
    ) -> None:
        """_write_catalog_index must write generated_at: so _is_docs_stale() can read it."""
        generator.generate(tmp_path)
        content = (tmp_path / "_index.md").read_text()
        assert "generated_at:" in content

    def test_catalog_index_has_yaml_frontmatter(
        self, generator: DocGenerator, tmp_path: Path
    ) -> None:
        """Catalog _index.md must use --- delimited YAML frontmatter (matches architecture spec)."""
        generator.generate(tmp_path)
        lines = (tmp_path / "_index.md").read_text().splitlines()
        assert lines[0] == "---", "First line must be --- (YAML frontmatter open)"
        # Find the closing ---
        close_idx = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), None)
        assert close_idx is not None, "No closing --- found for YAML frontmatter"
        # generated_at must appear inside the frontmatter block
        frontmatter_lines = lines[1:close_idx]
        assert any(line.startswith("generated_at:") for line in frontmatter_lines), (
            "generated_at: not found inside frontmatter block"
        )

    def test_catalog_index_generated_at_is_iso_timestamp(
        self, generator: DocGenerator, tmp_path: Path
    ) -> None:
        """The generated_at value inside the YAML frontmatter must be a valid ISO 8601 datetime.

        Searches only within the --- delimited frontmatter block, consistent with
        how _is_docs_stale() parses the file.
        """
        from datetime import datetime

        generator.generate(tmp_path)
        lines = (tmp_path / "_index.md").read_text().splitlines()
        assert lines and lines[0].strip() == "---", "No YAML frontmatter found"

        for line in lines[1:]:
            if line.strip() == "---":
                break  # End of frontmatter — generated_at not found
            if line.startswith("generated_at:"):
                ts_str = line[len("generated_at:") :].strip().strip('"')
                # Should not raise
                dt = datetime.fromisoformat(ts_str)
                assert dt is not None
                return
        pytest.fail("No generated_at: line found inside YAML frontmatter of catalog _index.md")


class TestIsDocsStale:
    """Tests for cli_query._is_docs_stale() — frontmatter-aware staleness detection."""

    def _make_catalog_index(self, path: Path, generated_at: str) -> None:
        """Write a catalog _index.md with proper YAML frontmatter."""
        content = f'---\ngenerated_at: "{generated_at}"\n---\n\n# Data Catalog\n'
        path.write_text(content)

    def test_returns_true_when_file_missing(self, tmp_path: Path) -> None:
        from unittest.mock import patch

        from open_data_agent.cli_query import _is_docs_stale

        fake_dir = tmp_path / "docs" / "data-catalog"
        with patch("open_data_agent.cli_query._DEFAULT_DOCS_DIR", fake_dir):
            assert _is_docs_stale(7) is True

    def test_returns_false_for_fresh_docs(self, tmp_path: Path) -> None:
        from datetime import UTC, datetime
        from unittest.mock import patch

        from open_data_agent.cli_query import _is_docs_stale

        fake_dir = tmp_path / "docs" / "data-catalog"
        fake_dir.mkdir(parents=True)
        now = datetime.now(UTC).isoformat(timespec="seconds")
        self._make_catalog_index(fake_dir / "_index.md", now)

        with patch("open_data_agent.cli_query._DEFAULT_DOCS_DIR", fake_dir):
            assert _is_docs_stale(7) is False

    def test_returns_true_for_old_docs(self, tmp_path: Path) -> None:
        from datetime import UTC, datetime, timedelta
        from unittest.mock import patch

        from open_data_agent.cli_query import _is_docs_stale

        fake_dir = tmp_path / "docs" / "data-catalog"
        fake_dir.mkdir(parents=True)
        old_ts = (datetime.now(UTC) - timedelta(days=10)).isoformat(timespec="seconds")
        self._make_catalog_index(fake_dir / "_index.md", old_ts)

        with patch("open_data_agent.cli_query._DEFAULT_DOCS_DIR", fake_dir):
            assert _is_docs_stale(7) is True

    def test_returns_true_when_no_frontmatter(self, tmp_path: Path) -> None:
        """A catalog _index.md without --- frontmatter must be treated as stale."""
        from unittest.mock import patch

        from open_data_agent.cli_query import _is_docs_stale

        fake_dir = tmp_path / "docs" / "data-catalog"
        fake_dir.mkdir(parents=True)
        # Old-style body-level generated_at (no frontmatter delimiters)
        (fake_dir / "_index.md").write_text('# Data Catalog\n\ngenerated_at: "2026-01-01"\n')

        with patch("open_data_agent.cli_query._DEFAULT_DOCS_DIR", fake_dir):
            assert _is_docs_stale(7) is True

    def test_generate_then_stale_check_roundtrip(
        self, generator: DocGenerator, tmp_path: Path
    ) -> None:
        """DocGenerator.generate() → _is_docs_stale() returns False (full roundtrip)."""
        from unittest.mock import patch

        from open_data_agent.cli_query import _is_docs_stale

        catalog_dir = tmp_path / "catalog"
        generator.generate(catalog_dir)

        with patch("open_data_agent.cli_query._DEFAULT_DOCS_DIR", catalog_dir):
            assert _is_docs_stale(7) is False
