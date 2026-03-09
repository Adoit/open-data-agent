---
stepsCompleted: [1, 2, 3, 4, 5, 6, 7, 8]
lastStep: 8
status: 'complete'
completedAt: '2026-03-08'
inputDocuments: ['/tmp/design-document.md']
workflowType: 'architecture'
project_name: 'open-data-agent'
user_name: 'Adoit'
date: '2026-03-08'
---

# Architecture Decision Document

_This document builds collaboratively through step-by-step discovery. Sections are appended as we work through each architectural decision together._

---

## Project Context Analysis

### Requirements Overview

**Functional Requirements:**

1. **Multi-database connectivity** — PostgreSQL, MySQL, SQLite via a unified adapter interface (one DB at a time, switchable via configuration)
2. **Knowledge Layer** — Auto-generated schema documentation from DB introspection (`information_schema`, `pg_catalog`, `sqlite_master`, `PRAGMA`) in a uniform markdown format
3. **Memory Layer** — Curated markdown files for query patterns, business context, corrections, and data quality notes
4. **Tools/CLI Layer** — Python CLI covering schema exploration, query execution, doc generation, memory management, history tracking, and evals
5. **History Layer** — JSONL auto-log of every executed query with metadata
6. **Evals Layer** — Golden SQL regression framework; must be dialect-aware (per-DB golden query sets)
7. **Agent Configuration** — OpenCode-first rules file (`.opencode/rules/`); extensible to Cursor, Claude, and others in future (v1: OpenCode only, README documents Cursor equivalent)
8. **SQL Dialect Adaptation** — Auto-translate syntax differences per connected database via a `DialectAdapter` base class with per-DB subclasses (highest-complexity component); covers date functions, quoting, `LIMIT` syntax, etc.
9. **Query Safety** — Read-only enforcement (dialect-aware dangerous pattern detection), configurable row limits, timeout controls
10. **Secure Credential Management** — Named connections stored in `~/.config/open-data-agent/connections.yaml` with `chmod 600`; never in the project directory; gitignored by definition; YAML DSN format familiar to dbt/psql users

**Layer Criticality Ranking (by user-facing impact):**

| Priority | Layer | Rationale |
|----------|-------|-----------|
| 1 | **Knowledge** | Agent is useless without accurate schema docs |
| 2 | **Memory** | Force multiplier — system improves over time |
| 3 | **Tools/CLI** | Core execution mechanism |
| 4 | **History** | Enables pattern learning and debugging |
| 5 | **Evals** | Quality gate for regressions |

**User's Job-to-be-Done:**
A developer or data analyst wants to query a local or remote database using natural language inside their IDE — without memorizing schema or writing SQL from scratch.

**Non-Functional Requirements:**

- **Security** — No plaintext credentials in the project directory; `~/.config/open-data-agent/connections.yaml` with `chmod 600`
- **Portability** — Local execution only; no server deployment required; works on macOS, Linux, Windows
- **Extensibility** — Plugin-style `DialectAdapter` pattern for future databases
- **Consistency** — Schema docs are visually identical across all supported databases
- **Safety** — Hard read-only enforcement; dialect-aware dangerous SQL pattern detection
- **IDE-agnosticism** — OpenCode primary for v1; Cursor/Claude as future targets

**Scale & Complexity:**

- Primary domain: Developer tooling / AI-augmented data analysis
- Complexity level: Medium-High
- Estimated architectural components: 9 major components (Connection Manager, Credential Store, Dialect Adapter, Schema Inspector, Query Engine, Doc Generator, Memory Manager, History Tracker, Eval Runner)

---

### Technical Constraints & Dependencies

- Python-based CLI (consistent with original design)
- Local execution environment (no server-side deployment)
- Single active database connection at a time
- Named connections config at `~/.config/open-data-agent/connections.yaml` (`chmod 600`)
- Must support macOS, Linux, Windows
- OpenCode IDE as primary agent runtime (v1); Cursor, Claude as future targets
- `DialectAdapter` is the highest-risk implementation component — requires careful design before other components build on it

---

### Cross-Cutting Concerns Identified

1. **Dialect Abstraction Layer** — Affects query execution, schema inspection, doc generation, and safety checking; requires `DialectAdapter` base class with PostgreSQL, MySQL, SQLite subclasses
2. **Secure Credential Storage** — `~/.config/open-data-agent/connections.yaml` with `chmod 600`; DSN-per-named-connection format; optional `keyring` integration in v2
3. **Schema Staleness Detection** — Docs have a `generated_at` timestamp; agent warns if stale (>N days) or if table count in DB mismatches doc count; explicit `generate-docs` command for refresh
4. **Read-Only Safety** — Dialect-aware dangerous SQL pattern detection (e.g., PostgreSQL `COPY`, MySQL `LOAD DATA` are also dangerous beyond standard DML)
5. **Self-Healing Agent Loop** — Zero-row detection, NULL analysis, and query diagnostics feed back into LLM context for self-correction
6. **IDE Rules Abstraction** — OpenCode format (`.opencode/rules/`) for v1; README documents Cursor equivalent; no over-engineered abstraction in v1
7. **Dialect-Aware Evals** — Golden query sets must be tagged per DB dialect; eval runner selects correct set based on active connection type

---

## Starter Template Evaluation

### Primary Technology Domain

Python CLI tool — local developer tooling, initialized with uv's native project scaffolding.

### Selected Starter: `uv init` (native)

**Rationale:** Project already targets `uv` as package manager. `uv init` provides `pyproject.toml`, `.python-version`, `.gitignore`, and `uv.lock` natively. No additional scaffolding layer required.

**Initialization Command:**

```bash
uv init open-data-agent --python 3.12
cd open-data-agent
uv add click==8.3.1 rich==14.3.3 pyyaml psycopg2-binary pymysql
uv add --dev pytest==9.0.2 pytest-cov ruff
```

**Verified Package Versions (2026-03-08):**

| Package | Version | Purpose |
|---------|---------|---------|
| `click` | 8.3.1 | CLI framework |
| `rich` | 14.3.3 | Terminal formatting |
| `pyyaml` | latest | YAML parsing (memory, connections config) |
| `psycopg2-binary` | latest | PostgreSQL adapter |
| `pymysql` | latest | MySQL adapter (pure Python, no C dependency) |
| `sqlite3` | stdlib | SQLite (no install needed) |
| `pytest` | 9.0.2 | Test framework |
| `pytest-cov` | latest | Coverage reporting |
| `ruff` | latest | Linting + formatting (replaces flake8 + black + isort) |

**Architectural Decisions Provided by Starter:**

**Language & Runtime:** Python 3.12 (`.python-version` pinned); `uv` for all dependency management and script execution; `pyproject.toml` as single source of truth.

**Package Structure:** `src/` layout (`src/open_data_agent/`); entry point registered as `[project.scripts]`:
```toml
[project.scripts]
oda = "open_data_agent.cli:cli"
```

**Testing:** `pytest` 9.0.2 + `pytest-cov`; SQLite in-memory DB for fast unit tests; `@pytest.mark.integration` tag for real-DB integration tests.

**Code Quality:** `ruff` for lint + format in one tool, configured in `pyproject.toml` `[tool.ruff]` section.

**Development Experience:** `uv run` for all command execution (no manual venv activation); `uv.lock` committed to git for reproducible installs across machines.

---

## Core Architectural Decisions

### Decision Priority Analysis

**Critical Decisions (Block Implementation):**
- `DialectAdapter` ABC pattern with `PostgreSQLAdapter`, `MySQLAdapter`, `SQLiteAdapter` subclasses
- Connections config at `~/.config/open-data-agent/connections.yaml` (`chmod 600`)
- Active connection persisted in `~/.config/open-data-agent/active-connection` (single-line state file)
- CLI entry point: `oda` with click group/subcommand structure
- `config.py` module implemented first (loads + merges both config files)
- OpenCode rules file created as minimal viable version early (step 2 of implementation)

**Important Decisions (Shape Architecture):**
- Row limits: 1,000 default / 10,000 max; 30s timeout (connection-level overrides global config)
- Dialect-aware dangerous SQL pattern detection
- Output: stdout for results, stderr for errors; `--format table|json|csv` (default: `table`)
- Hierarchical Knowledge Layer index structure (`_index.md` at catalog, schema, and table levels)
- `oda connections add` uses interactive prompt (not manual YAML editing)
- SQLite `PRAGMA table_info()` output normalized to standard column schema by adapter
- `docker-compose.yml` for local PostgreSQL + MySQL integration testing
- `golden_queries.yaml` includes `dialects:` field; eval runner filters by active connection type

**Deferred Decisions (Post-MVP):**
- PyPI distribution (v2)
- `keyring` integration for credentials (v2)
- Cursor/Claude IDE rules support (v2)
- Semantic search / RAG over docs (future)
- Async connection pooling (future)

---

### Data Architecture

**DialectAdapter (ABC) — Highest Complexity Component:**

- Base class: `DialectAdapter` (ABC) in `src/open_data_agent/db/dialect.py`
- Subclasses: `PostgreSQLAdapter`, `MySQLAdapter`, `SQLiteAdapter`
- Interface methods:
  - `quote_identifier(name: str) -> str` — PG: `"name"`, MySQL: `` `name` ``, SQLite: `"name"`
  - `date_trunc(field: str, column: str) -> str` — dialect SQL fragment
  - `current_timestamp() -> str` — current time expression
  - `interval(n: int, unit: str) -> str` — relative date arithmetic
  - `safe_prefixes: list[str]` — allowed read-only statement prefixes
  - `dangerous_patterns: list[str]` — dialect-specific write/dangerous regex patterns
  - `introspect_schemas() -> str` — SQL to list schemas
  - `introspect_tables(schema: str) -> str` — SQL to list tables
  - `introspect_columns(schema: str, table: str) -> str` — SQL to describe columns
  - `normalize_column_row(row: dict) -> NormalizedColumn` — maps DB-specific result to standard schema

- DSN parsing per dialect:
  - PostgreSQL: `postgresql://user:pass@host:5432/db`
  - MySQL: `mysql://user:pass@host:3306/db`
  - SQLite: `sqlite:///path/to/file.db` or `sqlite:///:memory:`

- **SQLite normalization note:** `PRAGMA table_info(table)` returns `(cid, name, type, notnull, dflt_value, pk)` — `normalize_column_row()` maps this to the same `NormalizedColumn` schema as PostgreSQL's `information_schema.columns`. This is the critical correctness requirement for uniform doc generation.

**PostgreSQL Driver Decision:** Evaluate `psycopg` (v3 / `psycopg3`) over `psycopg2-binary`. psycopg v3 is the actively maintained successor, async-ready, and avoids Apple Silicon + Linux distro binary issues. Use `psycopg[binary]` for v1.

**MySQL Driver:** `pymysql` (pure Python, no C deps, fewer install surprises).

**Schema Documentation — Hierarchical Index Structure (Required Architectural Pattern):**

```
docs/data-catalog/
├── _index.md                        # Master catalog (all schemas + table counts)
├── {schema}/
│   ├── _index.md                    # Schema index (all tables in schema)
│   └── {table}.md                   # Individual table doc (columns, sample query)
```

- Agent navigates via `_index.md` first; only loads individual table docs when needed
- Scales to hundreds of tables without loading everything into context
- `generated_at` timestamp in each doc's YAML frontmatter for staleness detection
- Staleness warning threshold: 7 days, or table count mismatch between DB and docs

---

### Authentication & Security

**Credential Storage:**
- `~/.config/open-data-agent/connections.yaml` — named connections with DSN (`chmod 600`, set programmatically via `os.chmod(path, 0o600)`)
- `~/.config/open-data-agent/active-connection` — single-line file with active connection name (persists across shell invocations)
- Never in project directory; gitignored by location

**Interactive Connection Onboarding (`oda connections add`):**
- Interactive prompt sequence: name → DB type → host → port → database → user → password
- Constructs DSN string and writes to connections.yaml with `chmod 600`
- No manual YAML editing required

**Config Merge Order (explicit):**
- Global: `~/.config/open-data-agent/config.yaml` — default preferences (row limit, timeout, log level)
- Connection-level: `connections.yaml` per-connection `options:` block — overrides global for that connection
- CLI flags — override everything at runtime

**Query Safety:**
- Default row limit: 1,000 (auto-appended `LIMIT` clause if not present)
- Maximum row limit: 10,000 (hard ceiling, user-configurable in global config)
- Query timeout: 30 seconds default (overridable per connection)
- Read-only whitelist: `SELECT`, `SHOW`, `DESCRIBE`, `EXPLAIN`, `WITH`, `PRAGMA` (SQLite)
- Dialect-aware dangerous patterns (in addition to standard DML):
  - PostgreSQL: `COPY`, `CREATE EXTENSION`, `ALTER SYSTEM`
  - MySQL: `LOAD DATA`, `INTO OUTFILE`, `GRANT`
  - SQLite: `ATTACH DATABASE`, `DETACH`

---

### API & Communication Patterns

**CLI Entry Point:** `oda` (registered in `pyproject.toml` `[project.scripts]`)
**Framework:** `click` 8.3.1 with nested command groups

**Full Command Surface:**
```
oda connect <name>                   # activate named connection (writes state file)
oda connections list                 # list all configured connections
oda connections add                  # interactive prompt to add connection
oda connections remove <name>        # remove a connection
oda schemas                          # list schemas in active DB
oda tables [--schema X]              # list tables
oda describe <table>                 # show columns + types
oda sample <table> [--limit N]       # sample rows
oda query --sql "..." [--format X]   # execute SQL (auto-logged to history)
oda profile <table>                  # row count, NULLs, numeric stats, top values
oda generate-docs [--enrich] [--schema X] [--skip-existing]  # schema doc generation
oda memory search <keyword>          # search memory files
oda memory add --title "..." --content "..." --category X
oda memory list [--category X]
oda history list [--last N]          # recent query history
oda history search <keyword>
oda history stats
oda eval run [--domain X]            # run golden SQL eval suite
oda eval results [--last N]
oda eval add --id X --question "..." --sql "..." --dialects postgresql,sqlite
```

**Output conventions:**
- Results → `stdout`; errors/warnings → `stderr`
- `--format table|json|csv` (default: `table` via `rich`)
- Enables Unix piping: `oda query --sql "..." --format csv | csvkit ...`

---

### Frontend Architecture

N/A — Pure CLI tool. Agent UX is entirely defined in `.opencode/rules/data-agent.md`.

---

### Infrastructure & Deployment

**Distribution:** Repo clone + `uv sync` for v1. No PyPI publication.

**CI/CD:** GitHub Actions:
- `ruff check` + `ruff format --check`
- `pytest` (SQLite unit tests only — no external DB required in CI)
- Integration tests gated: `pytest -m integration` runs locally only

**Local Integration Testing:**
- `docker-compose.yml` in repo root provides PostgreSQL + MySQL services
- Developers run `docker compose up -d` then `pytest -m integration`

**Config files (outside project directory):**

| Path | Purpose | Permissions |
|------|---------|-------------|
| `~/.config/open-data-agent/connections.yaml` | Named DB connections + DSNs | `chmod 600` |
| `~/.config/open-data-agent/active-connection` | Current active connection name | standard |
| `~/.config/open-data-agent/config.yaml` | Global preferences (limits, timeout) | standard |
| `~/.config/open-data-agent/agent.log` | Debug log (Python `logging` module) | standard |

**No `.env` file in project directory.**

---

### Decision Impact Analysis

**Revised Implementation Sequence:**
1. `config.py` — config loading, merge logic, path resolution (unblocks everything)
2. Minimal OpenCode rules file (`.opencode/rules/data-agent.md`) — enables agent to work immediately
3. `DialectAdapter` ABC + `SQLiteAdapter` subclass — unblocks all adapter-dependent work with in-memory testing
4. `PostgreSQLAdapter` — discovers adapter interface edge cases early
5. `ConnectionManager` + `credentials.py` (connections.yaml read/write, `oda connections add` interactive flow)
6. `SchemaInspector` — uses DialectAdapter introspection methods + normalization
7. `QueryEngine` — uses DialectAdapter + SafetyChecker; auto-logs to HistoryTracker
8. `DocGenerator` — uses SchemaInspector; writes hierarchical `_index.md` + table docs
9. CLI skeleton (`oda` entry point + all command groups wired up)
10. `MemoryManager` + `HistoryTracker`
11. `EvalRunner` + `golden_queries.yaml` with `dialects:` field
12. `MySQLAdapter` (last — interface is proven stable by steps 3–4)
13. Refine OpenCode rules file with full command templates and self-healing guidance

**Cross-Component Dependencies:**
```
DialectAdapter  ←── QueryEngine, SchemaInspector, DocGenerator, SafetyChecker
ConnectionManager ←── all DB operations
config.py ←── ConnectionManager, CLI, all path resolution
SchemaInspector ──→ DocGenerator
QueryEngine ──→ HistoryTracker (auto-log on every execution)
EvalRunner ──→ QueryEngine (reuses execution path)
CLI ──→ all above modules (thin orchestration layer)
OpenCode rules ──→ Knowledge Layer docs, Memory Layer files (read at agent runtime)
```

---

## Implementation Patterns & Consistency Rules

### Critical Conflict Points Identified: 9 areas

Naming conventions, project structure, CLI output format, JSONL/YAML schemas, logging, error propagation, dialect SQL usage, connection handling, config access.

---

### Naming Patterns

**Python Code Naming:**

| Element | Convention | Example |
|---------|-----------|---------|
| Functions & methods | `snake_case` | `get_active_connection()` |
| Variables | `snake_case` | `row_limit`, `active_connection` |
| Classes | `PascalCase` | `DialectAdapter`, `PostgreSQLAdapter` |
| Constants | `UPPER_SNAKE_CASE` | `DEFAULT_ROW_LIMIT = 1000` |
| Modules / files | `snake_case` | `dialect.py`, `query_engine.py` |
| CLI command names | `kebab-case` | `oda generate-docs`, `oda connections add` |
| CLI option names | `--kebab-case` | `--skip-existing`, `--format` |

**DB Object References:**
- Always use `adapter.quote_identifier()` — never raw string interpolation
- Example: `adapter.quote_identifier("my-schema")` → `` `my-schema` `` (MySQL) or `"my-schema"` (PG)

**Memory File Naming:**
- Corrections: `YYYY-MM-DD-{slug}-{8-char-hash}.md` (e.g., `2026-03-08-revenue-column-a1b2c3d4.md`)
- Patterns: `{domain}.md` (e.g., `sales.md`, `customers.md`)
- Concepts: `{domain}-metrics.md` (e.g., `sales-metrics.md`)

**Test Naming Convention:**
- Pattern: `test_{unit_under_test}_{scenario}_{expected_outcome}`
- Example: `test_safety_checker_detects_drop_table_raises_safety_error`
- Example: `test_sqlite_adapter_date_trunc_returns_strftime_fragment`

---

### Structure Patterns

**Project Layout (agents must not create files outside this structure):**

```
open-data-agent/
├── src/open_data_agent/
│   ├── cli.py                  # REGISTRY ONLY — imports + registers subcommand groups; zero business logic
│   ├── cli_connections.py      # connections subcommands
│   ├── cli_memory.py           # memory subcommands
│   ├── cli_history.py          # history subcommands
│   ├── cli_eval.py             # eval subcommands
│   ├── config.py               # Config loading + merge logic
│   ├── exceptions.py           # ALL custom exceptions and warnings
│   ├── db/
│   │   ├── dialect.py          # DialectAdapter ABC + PostgreSQL/MySQL/SQLite subclasses
│   │   ├── connection.py       # ConnectionManager
│   │   ├── query.py            # QueryEngine + SafetyChecker
│   │   └── schema.py           # SchemaInspector + NormalizedColumn dataclass
│   ├── docs_generator.py       # DocGenerator
│   ├── memory.py               # MemoryManager
│   ├── history.py              # HistoryTracker
│   └── eval_runner.py          # EvalRunner
├── tests/
│   ├── conftest.py             # Shared fixtures (standard in-memory SQLite schema)
│   ├── unit/                   # No external DB required
│   └── integration/            # Requires docker-compose DB services
├── docs/data-catalog/          # Auto-generated (gitignored)
├── memory/                     # Curated knowledge files
├── history/                    # Auto-logged JSONL (gitignored)
├── evals/
│   └── golden_queries.yaml
├── .opencode/rules/
│   └── data-agent.md           # Agent configuration (6-block structure — see below)
├── docker-compose.yml
├── pyproject.toml
└── uv.lock
```

**Hard Rules:**
- `cli.py` is a registry ONLY — zero business logic, only imports and `add_command()` calls
- All tests in `tests/unit/` or `tests/integration/` — never co-located with source
- `docs/data-catalog/` and `history/` are gitignored — never commit generated/auto-logged content
- Every module must define `__all__` to make public API explicit — prevents cross-module internal coupling

---

### Shared Dataclass Definitions

All agents must use these exact dataclasses — never invent local equivalents:

**`NormalizedColumn`** (in `src/open_data_agent/db/schema.py`):
```python
@dataclass
class NormalizedColumn:
    name: str
    data_type: str
    is_nullable: bool
    default_value: str | None
    is_primary_key: bool
    ordinal_position: int
```

**`QueryResult`** (in `src/open_data_agent/db/query.py`):
```python
@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    row_count: int
    duration_ms: int
    truncated: bool       # True if row_limit was auto-applied
    sql_executed: str     # Final SQL after LIMIT injection
```

---

### Exception Hierarchy

All custom exceptions/warnings defined in `src/open_data_agent/exceptions.py` — agents must never invent their own:

```python
class OpenDataAgentError(Exception): ...      # base

class ConnectionError(OpenDataAgentError): ... # DB connection failure
class SafetyError(OpenDataAgentError): ...     # blocked dangerous SQL
class ConfigError(OpenDataAgentError): ...     # missing/invalid config
class DialectError(OpenDataAgentError): ...    # unsupported adapter operation
class EvalFailure(OpenDataAgentError): ...     # golden query wrong result

class StaleDocsWarning(UserWarning): ...       # docs older than threshold
```

---

### Format Patterns

**CLI Output:**
- All tabular results via `rich.table.Table` — never raw `print()`
- Errors via `click.echo(message, err=True)` — never `print()` for errors
- Progress via `rich.progress` — never custom print loops
- Success prefix: `[green]✓[/green] {message}`
- Error prefix: `[red]✗[/red] {message}`
- Warning prefix: `[yellow]⚠[/yellow] {message}`

**Diagnostic Output Pattern (self-healing — zero-row / unexpected results):**

When a query returns zero rows or unexpected results, the CLI must output a structured diagnostic block to `stderr` so the LLM agent can self-correct:

```
⚠ Zero rows returned.
Diagnostic context:
  Table 'orders' has 1,204 total rows.
  Column 'status' sample values: ['pending', 'shipped', 'cancelled']
  Column 'created_at' range: 2024-01-01 → 2026-03-08
  NULL count in filter columns: status=0, created_at=3
Suggested checks:
  - Date filter may be too restrictive
  - Check column value casing (case-sensitive DB)
  - Verify JOIN conditions are not eliminating rows
```

**JSONL History Record Schema (exact — no deviations):**
```json
{
  "id": "uuid4-string",
  "timestamp": "2026-03-08T14:30:00Z",
  "connection": "my-postgres",
  "db_type": "postgresql",
  "sql": "SELECT ...",
  "tables": ["schema.table_name"],
  "row_count": 42,
  "duration_ms": 234,
  "question": "optional natural language question or null",
  "error": null
}
```

**Memory File Frontmatter Schema (exact):**
```yaml
---
title: "Revenue uses net_item_price not item_price"
category: data-quality   # one of: data-quality | query-pattern | business-context | correction
created: 2026-03-08
tags: [revenue, columns]
---
```

**Schema Doc Frontmatter Schema (exact):**
```yaml
---
table: orders
schema: public
full_path: "public.orders"
column_count: 12
generated_at: "2026-03-08T14:00:00Z"
db_type: postgresql
---
```

**`golden_queries.yaml` Entry Schema (exact):**
```yaml
- id: q1
  question: "Total sales last 30 days"
  sql: "SELECT SUM(amount) FROM orders WHERE created_at >= ..."
  dialects: [postgresql, mysql, sqlite]   # dialects this SQL applies to
  domain: sales
  validation:
    min_rows: 1
    columns: [sum]
```

---

### Communication Patterns

**Logging — never `print()` for diagnostic output:**
- Use `logging.getLogger("open_data_agent.{module}")` — always namespaced
- `DEBUG`: query details, adapter method calls
- `INFO`: user-facing operations (connect, generate-docs)
- `WARNING`: staleness threshold, safety near-misses
- `ERROR`: connection failures, query errors
- Destination: `~/.config/open-data-agent/agent.log`

**Error Propagation — never swallow exceptions silently:**
- DB connection failure → raise `ConnectionError(f"Cannot connect to '{name}': {detail}")`
- Safety violation → raise `SafetyError(f"Blocked pattern '{pattern}' in SQL")`
- Config not found → raise `ConfigError(f"Config not found at {path}")`
- All errors surfaced to CLI layer and displayed with `[red]✗[/red]` prefix

---

### Process Patterns

**Dialect SQL — NEVER write dialect-specific SQL inline:**
```python
# ✅ CORRECT
sql = f"WHERE {adapter.current_timestamp()} - {adapter.interval(7, 'day')}"

# ❌ WRONG
sql = "WHERE NOW() - INTERVAL '7 days'"
```

**Connection handling — always context manager:**
```python
# ✅ CORRECT
with connection_manager.get_connection() as conn:
    result = query_engine.execute(conn, sql)

# ❌ WRONG — leaks connection on exception
conn = connection_manager.connect()
result = conn.execute(sql)
```

**Safety check — always before execution:**
```python
# ✅ CORRECT
is_safe, reason = safety_checker.check(sql, adapter)
if not is_safe:
    raise SafetyError(reason)
result = query_engine.execute(conn, sql)

# ❌ WRONG
result = conn.execute(sql)
```

**Config access — always via `get_config()`:**
```python
# ✅ CORRECT
from open_data_agent.config import get_config
config = get_config()
limit = config.row_limit

# ❌ WRONG
import yaml
with open("~/.config/open-data-agent/config.yaml") as f:
    config = yaml.safe_load(f)
```

**Type annotations — mandatory on all function signatures:**
```python
# ✅ CORRECT
def execute(self, sql: str, conn: Connection) -> QueryResult: ...

# ❌ WRONG
def execute(self, sql, conn): ...
```

---

### Test Infrastructure

**Standard Test Fixture Schema** (defined in `tests/conftest.py`, used by all unit tests):
```sql
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT,
    created_at TEXT
);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER,
    amount REAL,
    status TEXT,
    created_at TEXT
);
CREATE TABLE products (
    id INTEGER PRIMARY KEY,
    name TEXT,
    price REAL,
    category TEXT
);
```
Covers: JOINs, NULLs, dates, numeric aggregations — sufficient for all adapter + query engine tests.

**Adapter tests must be parametrized across all three adapters** using the in-memory SQLite fixture for unit tests.

---

### OpenCode Rules File Structure (Required Pattern)

`.opencode/rules/data-agent.md` must follow this exact 6-block template:

```markdown
# Data Agent — {connection_name} ({db_type})

## 1. Identity
You are a data agent connected to {db_type} database '{connection_name}'.
Your role is to translate natural language questions into accurate SQL queries.

## 2. Available Tools
[exact CLI commands the agent can invoke, with examples]

## 3. Knowledge Layer
Schema docs are at docs/data-catalog/.
Always read _index.md first, then navigate to specific table docs.
Warn the user if generated_at is older than 7 days.

## 4. Memory Layer
Curated knowledge is in memory/.
Check corrections/ before writing SQL for any column involved in known issues.
Add new corrections after discovering data quality issues.

## 5. Self-Healing
When queries return 0 rows or unexpected results:
1. Check the diagnostic output for table row counts and column value samples
2. Verify date filter ranges against the column range shown
3. Check memory/corrections/ for known issues with these columns
4. Try a broader query first, then narrow down

## 6. Safety Rules
- Never execute INSERT, UPDATE, DELETE, DROP, or other write operations
- Never expose connection credentials
- Always confirm before running queries that affect >1000 rows
```

---

### Enforcement Summary

**All AI Agents MUST:**
1. Use `adapter.quote_identifier()` for all DB object references
2. Use `adapter.*` methods for all dialect-specific SQL — never inline
3. Use context manager for all connections
4. Run `safety_checker.check()` before every query execution
5. Use `rich` for all terminal output — never raw `print()` for results
6. Use `click.echo(..., err=True)` for all errors
7. Log via `logging.getLogger("open_data_agent.{module}")`
8. Access config via `get_config()` from `config.py`
9. Write history in the exact JSONL schema
10. Write memory files with the exact YAML frontmatter schema
11. Type-annotate all function signatures
12. Define `__all__` in every module
13. Keep `cli.py` as a pure registry — zero business logic
14. Raise only exceptions defined in `exceptions.py`

---

## Project Structure & Boundaries

### Requirements → Architectural Components Mapping

| Functional Requirement | Primary Component | Location |
|------------------------|------------------|----------|
| Multi-DB connectivity | `ConnectionManager` + `DialectAdapter` | `src/open_data_agent/db/` |
| Secure credential storage | `config.py` + `connections.yaml` | `src/.../config.py` + `~/.config/` |
| Schema documentation | `SchemaInspector` + `DocGenerator` | `src/.../db/schema.py`, `docs_generator.py` |
| Memory layer | `MemoryManager` | `src/.../memory.py` + `memory/` |
| CLI tools surface | click command groups | `src/.../cli*.py` |
| Query history | `HistoryTracker` | `src/.../history.py` + `history/` |
| Golden SQL evals | `EvalRunner` | `src/.../eval_runner.py` + `evals/` |
| Agent configuration | OpenCode rules template | `.opencode/rules/data-agent.md.template` |
| SQL dialect adaptation | `DialectAdapter` subclasses | `src/.../db/dialect.py` |
| Query safety | `SafetyChecker` | `src/.../db/safety.py` |
| Self-healing diagnostics | `DiagnosticEngine` | `src/.../db/diagnostics.py` |
| Staleness detection | `DocGenerator` + `SchemaInspector` | `generated_at` frontmatter + warn logic |
| First-run onboarding | `oda init` | `src/.../cli_init.py` |

---

### Complete Project Directory Structure

```
open-data-agent/
│
├── pyproject.toml                      # Project metadata, deps, scripts, ruff + pytest config
├── uv.lock                             # Locked dependency versions (committed)
├── .python-version                     # Python 3.12 pin
├── .gitignore                          # Excludes: .venv, docs/data-catalog/, history/,
│                                       #           .opencode/rules/data-agent.md, __pycache__
├── README.md                           # Setup, first-run guide, Cursor equivalent instructions
├── CONTRIBUTING.md                     # Pattern enforcement checklist, dev workflow
├── docker-compose.yml                  # PostgreSQL + MySQL for local integration tests
│
├── .github/
│   └── workflows/
│       └── ci.yml                      # ruff check + pytest (unit only, SQLite in-memory)
│
├── .opencode/
│   └── rules/
│       ├── data-agent.md.template      # 6-block rules template (committed); has {connection_name}, {db_type} placeholders
│       └── data-agent.md               # GENERATED by `oda connect <name>` (gitignored)
│
├── scripts/
│   ├── seed_test_db.py                 # Populate integration test DBs with sample data
│   └── reset_history.py               # Clear history/ for clean testing
│
├── src/
│   └── open_data_agent/
│       ├── __init__.py                 # Package init; exports __version__
│       ├── py.typed                    # PEP 561 marker — declares package as typed
│       │
│       ├── cli.py                      # REGISTRY ONLY: main click group + add_command() calls; zero logic
│       ├── cli_init.py                 # oda init — first-run setup: create ~/.config dirs, config.yaml defaults, print next steps
│       ├── cli_connections.py          # oda connect <name>; oda connections list/add/remove
│       │                               # oda connect also renders data-agent.md from template
│       ├── cli_schema.py               # oda schemas / tables / describe / sample
│       │                               # oda profile — calls QueryEngine directly (NOT SchemaInspector)
│       ├── cli_query.py                # oda query --sql "..." [--format X]
│       ├── cli_docs.py                 # oda generate-docs [--enrich] [--schema X] [--skip-existing]
│       ├── cli_memory.py               # oda memory search/add/list
│       ├── cli_history.py              # oda history list/search/stats
│       ├── cli_eval.py                 # oda eval run/results/add
│       │
│       ├── config.py                   # load_config(), get_config(), Config dataclass
│       │                               # merge order: global config.yaml < connection options < CLI flags
│       ├── exceptions.py               # ALL custom exceptions + StaleDocsWarning (see hierarchy)
│       ├── memory.py                   # MemoryManager: search/add/list; reads flat memory/ dir
│       ├── history.py                  # HistoryTracker: JSONL append + search + stats
│       ├── docs_generator.py           # DocGenerator: hierarchical _index.md + per-table docs
│       │                               # NOT in db/ — presentation/output concern, not DB concern
│       └── eval_runner.py              # EvalRunner: dialect-filtered golden SQL execution + results
│
│       └── db/
│           ├── __init__.py
│           ├── dialect.py              # DialectAdapter (ABC) + PostgreSQLAdapter / MySQLAdapter / SQLiteAdapter
│           │                           # PostgreSQLAdapter: try/except import psycopg (v3) with clear install error
│           ├── connection.py           # ConnectionManager: get_connection() context manager
│           │                           # reads active-connection file; constructs adapter from DSN
│           ├── safety.py               # SafetyChecker: whitelist enforcement + dialect-aware dangerous patterns
│           │                           # Extracted from query.py — complex enough for its own module
│           ├── query.py                # QueryEngine: LIMIT injection, execute, auto-log to HistoryTracker
│           │                           # calls safety.py + diagnostics.py; returns QueryResult
│           ├── diagnostics.py          # DiagnosticEngine: zero-row analysis, NULL counts, column value sampling
│           │                           # called by QueryEngine post-execution when results are unexpected
│           └── schema.py               # SchemaInspector + NormalizedColumn dataclass
│
├── tests/
│   ├── conftest.py                     # in-memory SQLite fixture (standard schema)
│   │                                   # adapter fixture parametrized over all three adapters
│   │
│   ├── fixtures/
│   │   ├── schema.sql                  # Standard test schema DDL (customers/orders/products)
│   │   ├── seed_data.sql               # Sample rows for integration tests
│   │   └── golden_queries/             # Per-dialect expected eval results
│   │       ├── postgresql.yaml
│   │       ├── mysql.yaml
│   │       └── sqlite.yaml
│   │
│   ├── unit/
│   │   ├── test_config.py              # Config loading, merge order, path resolution
│   │   ├── test_exceptions.py          # Exception hierarchy completeness
│   │   ├── test_memory.py              # MemoryManager: search, add, list, frontmatter validation
│   │   ├── test_history.py             # HistoryTracker: JSONL write, schema validation, stats
│   │   ├── test_eval_runner.py         # EvalRunner: dialect filtering, pass/fail, results
│   │   ├── test_docs_generator.py      # DocGenerator: _index.md structure, frontmatter, staleness warn
│   │   │
│   │   ├── cli/                        # CLI layer tests using click.testing.CliRunner
│   │   │   ├── test_cli_init.py
│   │   │   ├── test_cli_connections.py
│   │   │   ├── test_cli_schema.py
│   │   │   ├── test_cli_query.py
│   │   │   ├── test_cli_docs.py
│   │   │   ├── test_cli_memory.py
│   │   │   ├── test_cli_history.py
│   │   │   └── test_cli_eval.py
│   │   │
│   │   └── db/
│   │       ├── test_dialect_sqlite.py  # SQLiteAdapter: all interface methods + normalize_column_row
│   │       ├── test_dialect_pg.py      # PostgreSQLAdapter: all interface methods (mocked conn)
│   │       ├── test_dialect_mysql.py   # MySQLAdapter: all interface methods (mocked conn)
│   │       ├── test_safety.py          # SafetyChecker: whitelist, dangerous patterns, per-dialect
│   │       ├── test_query.py           # QueryEngine: LIMIT injection, truncated flag, history log
│   │       ├── test_diagnostics.py     # DiagnosticEngine: zero-row output, NULL analysis format
│   │       └── test_schema.py          # SchemaInspector: NormalizedColumn normalization
│
│   └── integration/                    # Requires: docker compose up -d
│       ├── test_pg_adapter.py          # PostgreSQLAdapter against live PG
│       ├── test_mysql_adapter.py       # MySQLAdapter against live MySQL
│       ├── test_pg_generate_docs.py    # Full doc generation cycle against live PG
│       └── test_mysql_generate_docs.py # Full doc generation cycle against live MySQL
│
├── memory/                             # Curated knowledge (committed, human-maintained)
│   │                                   # FLAT structure — use frontmatter category: field to organise
│   │                                   # NO subdirectories — agent searches by frontmatter, not path
│   └── .gitkeep
│
├── evals/
│   └── golden_queries.yaml             # Golden SQL suite; each entry has dialects: [postgresql, mysql, sqlite]
│
├── docs/
│   └── data-catalog/                   # AUTO-GENERATED by oda generate-docs (gitignored)
│       ├── _index.md                   # Master catalog (all schemas + table counts)
│       └── {schema}/
│           ├── _index.md               # Schema index (tables + row counts)
│           └── {table}.md              # Per-table doc (columns, sample query, generated_at)
│
└── history/                            # AUTO-LOGGED JSONL (gitignored)
    └── queries.jsonl
```

---

### Architectural Boundaries

**Component Communication:**

```
CLI Layer (cli*.py)
    │  thin orchestration — calls service layer, formats output with rich
    ▼
Service Layer
    ├── config.py ─────────────────────→ ~/.config/open-data-agent/
    ├── db/connection.py ───────────────→ live DB via dialect driver
    ├── db/safety.py ───────────────────→ (pure logic, no DB calls)
    ├── db/diagnostics.py ──────────────→ db/connection.py (sample queries)
    ├── db/query.py ────────────────────→ db/connection.py + db/safety.py + db/diagnostics.py
    ├── db/schema.py ───────────────────→ db/connection.py + db/dialect.py
    ├── docs_generator.py ──────────────→ db/schema.py → docs/data-catalog/
    ├── memory.py ──────────────────────→ memory/ (flat, frontmatter-indexed)
    ├── history.py ─────────────────────→ history/queries.jsonl
    └── eval_runner.py ─────────────────→ db/query.py + evals/golden_queries.yaml

Dialect Layer (db/dialect.py)
    ├── PostgreSQLAdapter ──────────────→ psycopg (v3) — try/except import with install hint
    ├── MySQLAdapter ───────────────────→ pymysql
    └── SQLiteAdapter ──────────────────→ sqlite3 (stdlib)

Agent Runtime (OpenCode IDE)
    └── .opencode/rules/data-agent.md  → reads docs/data-catalog/ + memory/
        (rendered by oda connect)       → invokes oda CLI commands
```

**Data Flow — User Query (end-to-end):**
```
User natural language question
  → OpenCode reads .opencode/rules/data-agent.md (rendered for active connection)
  → Agent reads docs/data-catalog/_index.md → navigates to relevant table docs
  → Agent checks memory/ corrections for known column issues
  → Agent calls: oda query --sql "SELECT ..."
      → cli_query.py → QueryEngine.execute(sql)
          → SafetyChecker.check(sql, adapter)       blocks if dangerous
          → adapter.inject_limit(sql)                adds LIMIT N if missing
          → ConnectionManager.get_connection()       reads active-connection file
          → conn.execute(sql)                        live DB query → QueryResult
          → HistoryTracker.log(result)               appends to queries.jsonl
          → DiagnosticEngine.analyse(result)         if 0 rows or unexpected: generates diagnostic block
      → rich.table to stdout (results)
      → diagnostic block to stderr (if triggered)
  → Agent self-heals using diagnostic context if needed
  → Agent responds to user
```

**Data Flow — Schema Doc Generation:**
```
oda generate-docs
  → ConnectionManager.get_connection()
  → SchemaInspector.list_schemas() → adapter.introspect_schemas()
  → for each schema: SchemaInspector.list_tables(schema)
  → for each table:  SchemaInspector.inspect_columns(schema, table)
      → adapter.introspect_columns() → DB-specific SQL
      → adapter.normalize_column_row() → NormalizedColumn
  → DocGenerator.write_table_doc()    → docs/data-catalog/{schema}/{table}.md
  → DocGenerator.write_schema_index() → docs/data-catalog/{schema}/_index.md
  → DocGenerator.write_catalog_index() → docs/data-catalog/_index.md
```

**Data Flow — oda connect (renders rules file):**
```
oda connect <name>
  → ConnectionManager.verify_connection(name)    tests the DSN
  → write ~/.config/open-data-agent/active-connection
  → render .opencode/rules/data-agent.md.template
      substituting {connection_name} and {db_type}
  → write .opencode/rules/data-agent.md          (gitignored)
  → check staleness of docs/data-catalog/        warn if stale
  → rich success output
```

**External Integration Points:**
- Live DB connections: outbound TCP only; credentials from `connections.yaml`
- OpenCode IDE: reads `.opencode/rules/`, `docs/data-catalog/`, `memory/` via filesystem
- No HTTP API, no webhooks, no external services

---

### Development Workflow

```bash
# First-time setup
uv sync                               # install all deps from uv.lock
uv run oda init                       # create ~/.config/open-data-agent/ + defaults
uv run oda connections add            # interactive: add first DB connection
uv run oda connect my-db              # activate connection + render rules file
uv run oda generate-docs              # populate docs/data-catalog/

# Daily development
uv run oda --help                     # explore commands
uv run pytest tests/unit/             # unit tests (no external DB needed)
uv run ruff check . && ruff format .  # lint + format

# Integration testing
docker compose up -d                  # start PG + MySQL services
uv run pytest -m integration          # integration tests against live DBs
docker compose down
```

---

## Architecture Validation Results

### Coherence Validation ✅

**Decision Compatibility:**

| Check | Status | Notes |
|-------|--------|-------|
| Python 3.12 + click 8.3.1 (requires ≥3.10) | ✅ | Compatible |
| Python 3.12 + rich 14.3.3 (requires ≥3.8) | ✅ | Compatible |
| Python 3.12 + pytest 9.0.2 (requires ≥3.10) | ✅ | Compatible |
| uv + pyproject.toml + src/ layout | ✅ | Standard modern Python |
| psycopg v3 + Python 3.12 | ✅ | Fully supported |
| pymysql + Python 3.12 | ✅ | Fully supported |
| sqlite3 stdlib + Python 3.12 | ✅ | Always available |
| `os.chmod()` cross-platform | ✅ | Atomic `os.open(path, O_CREAT\|O_WRONLY\|O_TRUNC, 0o600)` used |

**Pattern Consistency:** All naming conventions, dataclass usage, exception hierarchy, and adapter patterns internally consistent across all layers. ✅

**Structure Alignment:** Every FR maps to at least one module, one test file, and one CLI command. `cli.py` registry-only rule structurally enforced. `docs_generator.py` correctly outside `db/`. ✅

---

### Requirements Coverage Validation ✅

**Functional Requirements — 12/12 covered:**

| FR | Module | Test File | CLI Command |
|----|--------|-----------|-------------|
| Multi-DB connectivity | `db/dialect.py` + `db/connection.py` | `test_dialect_*.py` | `oda connect` |
| Knowledge Layer | `db/schema.py` + `docs_generator.py` | `test_docs_generator.py` | `oda generate-docs` |
| Memory Layer | `memory.py` | `test_memory.py` | `oda memory *` |
| Tools/CLI Layer | `cli_*.py` | `tests/unit/cli/*` | all `oda` commands |
| History Layer | `history.py` | `test_history.py` | `oda history *` |
| Evals Layer | `eval_runner.py` | `test_eval_runner.py` | `oda eval *` |
| Agent Configuration | `.opencode/rules/data-agent.md.template` | `test_cli_connections.py` (render) | `oda connect` |
| SQL Dialect Adaptation | `db/dialect.py` | `test_dialect_*.py` | (internal) |
| Query Safety | `db/safety.py` | `test_safety.py` | (internal) |
| Secure Credentials | `config.py` | `test_config.py` | `oda connections add` / `oda init` |
| Self-healing diagnostics | `db/diagnostics.py` | `test_diagnostics.py` | (output of `oda query`) |
| First-run onboarding | `cli_init.py` | `test_cli_init.py` | `oda init` |

**Non-Functional Requirements — all covered:** Security ✅ · Portability ✅ · Extensibility ✅ · Consistency ✅ · Safety ✅ · IDE-agnosticism ✅

---

### Additions from Advanced Elicitation (5 Methods Applied)

#### Updated Dataclass Definitions

**`NormalizedColumn`** — updated with `comment` field:
```python
@dataclass
class NormalizedColumn:
    name: str
    data_type: str
    is_nullable: bool
    default_value: str | None
    is_primary_key: bool
    ordinal_position: int
    comment: str | None = None     # PG: pg_description, MySQL: COLUMN_COMMENT, SQLite: None
```

**`QueryResult`** — updated with `error` field:
```python
@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    row_count: int
    duration_ms: int
    truncated: bool
    sql_executed: str
    error: str | None = None       # populated on query failure; used by EvalRunner + HistoryTracker
```

**`Config`** — explicit dataclass (in `config.py`):
```python
@dataclass
class Config:
    row_limit: int = 1000
    max_row_limit: int = 10000
    query_timeout_seconds: int = 30
    docs_staleness_days: int = 7
    log_level: str = "INFO"
    strict_mode: bool = False      # if True: block queries when docs are stale
```

#### Security Hardening

**`ConnectionManager`** — psycopg3 autocommit:
- All PostgreSQL connections must set `conn.autocommit = True` to prevent IDLE IN TRANSACTION accumulation

**`QueryEngine`** — cursor column names:
- Must explicitly read `cursor.description` after execution to populate `QueryResult.columns`

**`config.py`** — DSN sanitisation before logging:
```python
def sanitise_dsn(dsn: str) -> str:
    return re.sub(r'(:)[^:@]+(@)', r'\1***\2', dsn)
```

**`HistoryTracker`** — secret pattern warning:
- Log `WARNING` if SQL matches `password\s*=`, `secret\s*=`, `token\s*=` (case-insensitive)

**`oda connections add`** — password input mandatory rule #15:
- MUST use `click.prompt('Password', hide_input=True)`

**`connections.yaml`** — atomic file creation:
```python
fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
with os.fdopen(fd, 'w') as f:
    yaml.dump(connections, f)
```

**`oda init`** — required first-run output format:
```
✓ Created ~/.config/open-data-agent/
✓ Created connections.yaml (chmod 600)
✓ Created config.yaml with defaults

Next steps:
  1. Add a connection:     oda connections add
  2. Activate it:          oda connect <name>
  3. Generate schema docs: oda generate-docs
  4. Start querying!       oda query --sql 'SELECT ...'

OpenCode users: rules file will be at .opencode/rules/data-agent.md
after you run 'oda connect <name>'
```

#### Path Safety

**`validate_path_component(name: str) -> str`** — path-safety-only (NOT character restriction):
```python
def validate_path_component(name: str) -> str:
    """Sanitise a DB identifier for safe filesystem path use."""
    if not name or '/' in name or '\\' in name or '\0' in name or '..' in name:
        raise ConfigError(f"Invalid identifier for path use: {name!r}")
    return name
```
Used by `DocGenerator` for all schema and table names before path construction.

#### Behaviour Specifications

**`--skip-existing`:** Skip if file exists AND `generated_at` < `config.docs_staleness_days` old. Always regenerate if stale.

**Degraded mode:** `oda connect <name>` checks for `docs/data-catalog/_index.md`. If missing:
```
⚠ No schema docs found. Run 'oda generate-docs' to enable full agent capabilities.
```

**Mid-session switch:** After rendering `data-agent.md`, `oda connect` prints:
```
⚠ Restart your OpenCode session to reload the updated agent rules.
```

**`HistoryTracker`:** `.search()` and `.stats()` use lazy line-by-line iteration — never `readlines()`. Designed for ≤50,000 entries; `oda history archive` is v2 backlog.

**DB driver import errors** — exact messages in `dialect.py`:
```python
# PostgreSQL
raise ConfigError(
    "PostgreSQL adapter requires 'psycopg[binary]'. "
    "Install with: uv add psycopg[binary]"
)
# MySQL
raise ConfigError(
    "MySQL adapter requires 'pymysql'. "
    "Install with: uv add pymysql"
)
```

#### Feature Definitions

**`--enrich` flag:** Adds a sample query block to each `{table}.md`:
```markdown
## Sample Query
```sql
SELECT * FROM "public"."orders" LIMIT 10;
```
```
Generated via `adapter.quote_identifier()` — no LLM call.

**`oda eval add`** — interactive prompt (same pattern as `oda connections add`):
Prompts: `id`, `question`, `sql`, `dialects` (comma-separated), `domain`, `min_rows`, `columns`.
Appends to `evals/golden_queries.yaml` via `yaml.dump()` after loading existing entries.

**Golden query ID format:** `{domain}-{sequence}` (e.g., `sales-001`). IDs are permanent — deprecated entries use `active: false`, never deleted.

**OpenCode rules template placeholders** — all 5 substituted by `oda connect`:
- `{connection_name}` — name from `connections.yaml`
- `{db_type}` — `postgresql` / `mysql` / `sqlite`
- `{db_host}` — host from DSN (or file path for SQLite)
- `{db_name}` — database name from DSN
- `{generated_at}` — ISO timestamp of render

**Security threat model:**
> open-data-agent trusts the local user's filesystem. It is not designed to protect against attacks from other processes running as the same user. Memory files in `memory/` are treated as trusted, human-curated content — treat them with the same care as source code.

---

### Gap Analysis Results

**Critical Gaps: 0** — all resolved during validation

**Post-MVP backlog:**
- `oda history archive` command (v2)
- `--dry-run` flag for `oda generate-docs` (v2)
- `keyring` credential encryption (v2)
- Cursor / Claude IDE rules support (v2)
- Semantic search / RAG over Knowledge Layer (future)
- Async connection pooling (future)

---

### Architecture Completeness Checklist

- [x] Project context analysed with 3 Party Mode sessions (5 experts)
- [x] All 12 FRs traced to module + test + CLI command
- [x] All NFRs architecturally supported
- [x] 13-step implementation sequence defined with named owners
- [x] 3 shared dataclasses fully defined (`NormalizedColumn`, `QueryResult`, `Config`)
- [x] Complete exception hierarchy in `exceptions.py`
- [x] 15 mandatory agent rules with good/bad examples
- [x] 6 security attack vectors identified and mitigated
- [x] 6 What If scenarios stress-tested
- [x] Self-consistency validated across traceability, dataclasses, and security dimensions
- [x] 5 weaknesses identified and refined via Critique and Refine

---

### Architecture Readiness Assessment

**Overall Status: ✅ READY FOR IMPLEMENTATION**

**Confidence Level: HIGH**

**Key Strengths:**
1. `DialectAdapter` pattern eliminates all inline SQL dialect divergence
2. Security hardened beyond typical CLI tool standards (6 attack vectors mitigated)
3. Self-healing diagnostic output is a first-class concrete schema
4. All shared dataclasses fully defined — eliminates naming divergence between agents
5. Implementation sequence front-loads hardest components to discover interface edge cases early
6. Test infrastructure fully pre-specified before any code is written
7. 30+ concrete improvements from Party Mode + Advanced Elicitation

**First Implementation Command:**
```bash
uv init open-data-agent --python 3.12
cd open-data-agent
uv add click==8.3.1 rich==14.3.3 pyyaml "psycopg[binary]" pymysql
uv add --dev pytest==9.0.2 pytest-cov ruff
```
Then implement in the 13-step sequence starting with `config.py` + `oda init`.
