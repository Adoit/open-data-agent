"""DocGenerator — hierarchical markdown data catalog generator."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from open_data_agent.exceptions import SafetyError

if TYPE_CHECKING:
    from open_data_agent.db.schema import SchemaInspector

__all__ = ["DocGenerator", "validate_path_component"]

logger = logging.getLogger("open_data_agent.docs_generator")

_STALENESS_MARKER = "generated_at:"


def validate_path_component(name: str) -> str:
    """Sanitise a DB identifier for filesystem use; raises SafetyError on path-unsafe chars."""
    if not name:
        raise SafetyError("Invalid identifier for path use: empty string")
    if "/" in name or "\\" in name or "\0" in name or ".." in name:
        raise SafetyError(f"Invalid identifier for path use: {name!r}")
    return name


def _is_stale(doc_path: Path, staleness_days: int) -> bool:
    """Return True if the doc is older than staleness_days (reads frontmatter only)."""
    if not doc_path.exists():
        return True

    try:
        content = doc_path.read_text()
        lines = content.splitlines()

        if not lines or lines[0].strip() != "---":
            return True  # No frontmatter — treat as stale
        for line in lines[1:]:
            stripped = line.strip()
            if stripped == "---":
                break
            if stripped.startswith(_STALENESS_MARKER):
                ts_str = stripped[len(_STALENESS_MARKER) :].strip().strip('"')
                ts = datetime.fromisoformat(ts_str)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=UTC)
                age_days = (datetime.now(UTC) - ts).days
                return age_days > staleness_days
    except Exception:
        return True

    return True  # no generated_at in frontmatter


class DocGenerator:
    """Generates a hierarchical markdown data catalog from a SchemaInspector."""

    def __init__(
        self,
        inspector: SchemaInspector,
        db_type: str = "sqlite",
        profile_timeout_seconds: int = 30,
    ) -> None:
        self._inspector = inspector
        self._db_type = db_type
        self._profile_timeout_seconds = profile_timeout_seconds

    def generate(
        self,
        output_dir: Path,
        skip_existing: bool = False,
        enrich: bool = False,
        staleness_days: int = 7,
    ) -> dict[str, Any]:
        """Generate the full data catalog; returns {tables_generated, tables_skipped, tables_total}."""
        output_dir.mkdir(parents=True, exist_ok=True)
        schemas = self._inspector.get_schemas()

        stats = {"tables_generated": 0, "tables_skipped": 0, "tables_total": 0}
        catalog_entries: list[dict[str, Any]] = []

        for schema in schemas:
            tables = self._inspector.get_tables(schema)
            stats["tables_total"] += len(tables)

            try:
                schema_dir = output_dir / validate_path_component(schema)
            except SafetyError:
                logger.warning("Skipping schema '%s': invalid path component", schema)
                continue

            schema_dir.mkdir(exist_ok=True)
            schema_entries: list[str] = []

            for table in tables:
                try:
                    table_name = validate_path_component(table)
                except SafetyError:
                    logger.warning("Skipping table '%s': invalid path component", table)
                    stats["tables_skipped"] += 1
                    continue

                table_doc_path = schema_dir / f"{table_name}.md"

                if skip_existing and not _is_stale(table_doc_path, staleness_days):
                    logger.debug("Skipping '%s.%s' — up to date", schema, table)
                    stats["tables_skipped"] += 1
                    schema_entries.append(table)
                    continue

                try:
                    cols = self._inspector.get_columns(schema, table)
                    sample = self._inspector.get_sample(schema, table, n=5)
                    profile = (
                        self._inspector.get_profile(
                            schema, table, timeout_seconds=self._profile_timeout_seconds
                        )
                        if enrich
                        else None
                    )
                    generated_at = datetime.now(UTC).isoformat(timespec="seconds")

                    content = self._render_table_doc(
                        schema, table, cols, sample, profile, generated_at
                    )
                    table_doc_path.write_text(content)
                    stats["tables_generated"] += 1
                    schema_entries.append(table)
                    logger.info("Generated doc for '%s.%s'", schema, table)
                except OSError:
                    raise  # systemic I/O failures (disk full, permission denied)
                except Exception as exc:
                    logger.error("Failed to generate doc for '%s.%s': %s", schema, table, exc)
                    stats["tables_skipped"] += 1

            self._write_schema_index(schema_dir, schema, schema_entries)
            catalog_entries.append({"schema": schema, "tables": schema_entries})

        self._write_catalog_index(output_dir, catalog_entries)
        return stats

    def _render_table_doc(
        self,
        schema: str,
        table: str,
        cols: list[Any],
        sample: Any,
        profile: dict[str, Any] | None,
        generated_at: str,
    ) -> str:
        """Render a table markdown document."""
        lines = [
            "---",
            f"table: {table}",
            f"schema: {schema}",
            f'full_path: "{schema}.{table}"',
            f"column_count: {len(cols)}",
            f'generated_at: "{generated_at}"',
            f"db_type: {self._db_type}",
            "---",
            "",
            f"# {schema}.{table}",
            "",
            "## Columns",
            "",
            "| Name | Type | Nullable | PK | Default | Comment |",
            "|------|------|----------|----|---------|---------|",
        ]
        for col in cols:
            lines.append(
                f"| {col.name} | {col.data_type} | "
                f"{'YES' if col.is_nullable else 'NO'} | "
                f"{'✓' if col.is_primary_key else ''} | "
                f"{col.default_value or ''} | "
                f"{col.comment or ''} |"
            )

        lines.append("")
        lines.append("## Sample Rows")
        lines.append("")
        if sample.columns:
            lines.append("| " + " | ".join(sample.columns) + " |")
            lines.append("| " + " | ".join(["---"] * len(sample.columns)) + " |")
            for row in sample.rows:
                lines.append(
                    "| " + " | ".join(str(v) if v is not None else "NULL" for v in row) + " |"
                )
        else:
            lines.append("_No rows available_")

        if profile:
            lines.append("")
            lines.append("## Profile")
            lines.append("")
            lines.append("| Column | Null Count | Distinct | Min | Max | Sample Values |")
            lines.append("|--------|-----------|---------|-----|-----|---------------|")
            for col_name, stats in profile.items():
                samples = ", ".join(str(v) for v in (stats.get("sample_values") or [])[:3])
                lines.append(
                    f"| {col_name} | {stats.get('null_count', '')} | "
                    f"{stats.get('distinct_count', '')} | "
                    f"{stats.get('min', '')} | {stats.get('max', '')} | {samples} |"
                )

        return "\n".join(lines) + "\n"

    def _write_schema_index(self, schema_dir: Path, schema: str, tables: list[str]) -> None:
        lines = [f"# Schema: {schema}", "", "## Tables", ""]
        for t in sorted(tables):
            lines.append(f"- [{t}](./{t}.md)")
        (schema_dir / "_index.md").write_text("\n".join(lines) + "\n")

    def _write_catalog_index(self, output_dir: Path, catalog_entries: list[dict[str, Any]]) -> None:
        generated_at = datetime.now(UTC).isoformat(timespec="seconds")
        lines = [
            "---",
            f'generated_at: "{generated_at}"',
            "---",
            "",
            "# Data Catalog",
            "",
            "## Schemas",
            "",
        ]
        for entry in catalog_entries:
            schema = entry["schema"]
            count = len(entry["tables"])
            lines.append(f"- [{schema}](./{schema}/_index.md) — {count} tables")
        (output_dir / "_index.md").write_text("\n".join(lines) + "\n")

    def get_status(self, output_dir: Path, staleness_days: int = 7) -> dict[str, Any]:
        """Return {total, up_to_date, stale, missing} counts for docs in output_dir."""
        if not output_dir.exists():
            return {"total": 0, "up_to_date": 0, "stale": 0, "missing": 0}

        schemas = self._inspector.get_schemas()
        status = {"total": 0, "up_to_date": 0, "stale": 0, "missing": 0}

        for schema in schemas:
            tables = self._inspector.get_tables(schema)
            for table in tables:
                status["total"] += 1
                try:
                    schema_name = validate_path_component(schema)
                    table_name = validate_path_component(table)
                except SafetyError:
                    status["missing"] += 1
                    continue

                doc_path = output_dir / schema_name / f"{table_name}.md"
                if not doc_path.exists():
                    status["missing"] += 1
                elif _is_stale(doc_path, staleness_days):
                    status["stale"] += 1
                else:
                    status["up_to_date"] += 1

        return status
