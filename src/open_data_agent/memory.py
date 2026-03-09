"""MemoryManager — curated knowledge files with YAML frontmatter."""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from open_data_agent.exceptions import ConfigError

__all__ = ["MemoryManager"]

logger = logging.getLogger("open_data_agent.memory")

_VALID_CATEGORIES = frozenset({"query_pattern", "business_context", "correction", "data_quality"})
_DEFAULT_MEMORY_DIR = Path("memory")


def _slugify(text: str) -> str:
    """Convert text to a filesystem-safe slug."""
    slug = text.lower()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[-\s]+", "-", slug)
    return slug.strip("-")[:60]


class MemoryManager:
    """Manages a flat directory of curated markdown knowledge files."""

    def __init__(self, memory_dir: Path | None = None) -> None:
        self._dir = memory_dir or _DEFAULT_MEMORY_DIR

    def _ensure_dir(self) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)

    def add(
        self,
        title: str,
        content: str,
        category: str,
        tags: list[str] | None = None,
    ) -> Path:
        """Create a new markdown memory file; raises ConfigError for invalid category."""
        if category not in _VALID_CATEGORIES:
            raise ConfigError(
                f"Invalid category '{category}'. "
                f"Must be one of: {', '.join(sorted(_VALID_CATEGORIES))}"
            )

        self._ensure_dir()
        slug = _slugify(title)
        target = self._dir / f"{slug}.md"

        if target.exists():
            base = slug
            i = 1
            while target.exists():
                target = self._dir / f"{base}-{i}.md"
                i += 1

        frontmatter: dict[str, Any] = {
            "title": title,
            "category": category,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "tags": tags or [],
        }

        fm_str = yaml.dump(frontmatter, default_flow_style=False, allow_unicode=True)
        file_content = f"---\n{fm_str}---\n\n{content}\n"
        target.write_text(file_content, encoding="utf-8")
        logger.info("Created memory file: %s", target)
        return target

    def list_entries(self) -> list[dict[str, Any]]:
        """Return all memory entries as frontmatter dicts (no body content)."""
        if not self._dir.exists():
            return []
        results: list[dict[str, Any]] = []
        for path in sorted(self._dir.glob("*.md")):
            entry = self._parse_frontmatter(path)
            if entry is not None:
                entry["_path"] = str(path)
                results.append(entry)
        return results

    def search(self, term: str) -> list[dict[str, Any]]:
        """Return entries whose title, tags, or body contain term (case-insensitive)."""
        term_lower = term.lower()
        results: list[dict[str, Any]] = []
        if not self._dir.exists():
            return results

        for path in sorted(self._dir.glob("*.md")):
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                logger.warning("Could not read memory file %s: %s", path, exc)
                continue
            fm = self._parse_frontmatter_from_text(path, text)
            if fm is None:
                continue

            if term_lower in str(fm.get("title", "")).lower():
                fm["_path"] = str(path)
                results.append(fm)
                continue

            tags = fm.get("tags") or []
            if any(term_lower in str(t).lower() for t in tags):
                fm["_path"] = str(path)
                results.append(fm)
                continue

            if term_lower in text.lower():
                fm["_path"] = str(path)
                results.append(fm)

        return results

    def _parse_frontmatter_from_text(self, path: Path, text: str) -> dict[str, Any] | None:
        """Parse YAML frontmatter from an already-read markdown string."""
        try:
            if not text.startswith("---"):
                return None
            parts = text.split("---", 2)
            if len(parts) < 3:
                return None
            fm = yaml.safe_load(parts[1]) or {}
            if not isinstance(fm, dict):
                return None
            return fm
        except Exception as exc:
            logger.warning("Failed to parse frontmatter in %s: %s", path, exc)
            return None

    def _parse_frontmatter(self, path: Path) -> dict[str, Any] | None:
        """Parse YAML frontmatter from a markdown file."""
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("Failed to read memory file %s: %s", path, exc)
            return None
        return self._parse_frontmatter_from_text(path, text)
