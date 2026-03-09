"""Public re-export of all shared dataclasses.

Import from here for a stable, single-entry-point contract:

    from open_data_agent.models import NormalizedColumn, QueryResult, Config
"""

from __future__ import annotations

# Config is defined in config.py to keep merge logic co-located.
# Re-exported here for convenience.
from open_data_agent.config import Config
from open_data_agent.db.query import QueryResult
from open_data_agent.db.schema import NormalizedColumn

__all__ = ["NormalizedColumn", "QueryResult", "Config"]
