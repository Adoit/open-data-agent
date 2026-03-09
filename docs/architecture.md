# Open Data Agent — Architecture

> Last updated: 2026-03-09 | Python 3.12 | `uv` project

---

## Table of Contents

1. [Overview](#overview)
2. [Functional Requirements](#functional-requirements)
3. [Non-Functional Requirements](#non-functional-requirements)
4. [Technology Stack](#technology-stack)
5. [Project Structure](#project-structure)
6. [Component Architecture](#component-architecture)
7. [Data Models](#data-models)
8. [Exception Hierarchy](#exception-hierarchy)
9. [Security Model](#security-model)
10. [Query Safety](#query-safety)
11. [CLI Command Surface](#cli-command-surface)
12. [Data Flows](#data-flows)
13. [Configuration System](#configuration-system)
14. [Dialect Adapter System](#dialect-adapter-system)
15. [Testing Strategy](#testing-strategy)
16. [Development Workflow](#development-workflow)
17. [Coding Conventions](#coding-conventions)

---

## Overview

Open Data Agent (`oda`) is a local Python CLI tool that bridges natural language and SQL databases. It is designed as a tool layer for AI coding agents (primarily OpenCode) to query databases without memorising schema or writing SQL from scratch.

**Core loop:**

```
User question → AI agent reads schema docs + memory
             → agent calls `oda query "SELECT ..."`
             → result printed + logged to history
             → if zero rows: diagnostic context emitted to stderr for self-correction
```

**Key design principles:**

- **Read-only by default** — hard enforcement; no bypass mechanism
- **Schema docs as context** — agent navigates a generated markdown catalog, not live introspection
- **Self-healing** — zero-row results trigger structured diagnostics the agent can act on
- **Local-first** — no server, no network service; all data stays on disk
- **Single active connection** — one DB at a time, switchable via config

---

## Functional Requirements

| ID | Requirement |
|----|-------------|
| FR1 | Multi-database connectivity — PostgreSQL, MySQL, SQLite via unified `DialectAdapter` |
| FR2 | Knowledge Layer — auto-generated hierarchical markdown schema catalog |
| FR3 | Memory Layer — curated markdown knowledge files (query patterns, corrections, etc.) |
| FR4 | Tools/CLI Layer — full `oda` command surface for all operations |
| FR5 | History Layer — JSONL auto-log of every executed query |
| FR6 | Evals Layer — dialect-aware golden SQL regression framework |
| FR7 | Agent Configuration — OpenCode rules file rendered from template on `oda connect` |
| FR8 | SQL Dialect Adaptation — `DialectAdapter` ABC with per-DB subclasses |
| FR9 | Query Safety — read-only whitelist, dangerous pattern detection, row limits, timeouts |
| FR10 | Secure Credential Management — `~/.config/open-data-agent/connections.yaml` (`chmod 600`) |
| FR11 | First-Run Onboarding — `oda init` creates config directory and default files |
| FR12 | Self-Healing Diagnostics — structured diagnostic output on zero-row or error results |

---

## Non-Functional Requirements

| ID | Requirement |
|----|-------------|
| NFR1 | **Security** — no credentials in project directory; atomic `0o600` write; hidden password input |
| NFR2 | **Portability** — macOS, Linux, Windows; no server deployment |
| NFR3 | **Extensibility** — `DialectAdapter` ABC plugin pattern; new adapters without modifying core |
| NFR4 | **Consistency** — schema docs visually identical across all DB types via `NormalizedColumn` |
| NFR5 | **Safety** — `SafetyChecker` runs before every query; no exceptions |
| NFR6 | **IDE-agnosticism** — OpenCode primary for v1; template committed, generated file gitignored |
| NFR7 | **Testability** — in-memory SQLite for unit tests; `@pytest.mark.integration` gates live-DB tests |
| NFR8 | **Code Quality** — type annotations on all signatures; `ruff`; `mypy`; `py.typed`; `__all__` everywhere |

---

## Technology Stack

| Package | Version | Purpose |
|---------|---------|---------|
| Python | 3.12 | Runtime (pinned via `.python-version`) |
| `click` | 8.3.1 | CLI framework |
| `rich` | 14.3.3 | Terminal formatting (tables, colours) |
| `pyyaml` | latest | YAML parsing (memory files, connections config) |
| `psycopg` | v3 (`[binary]`) | PostgreSQL driver |
| `pymysql` | latest | MySQL driver (pure Python) |
| `sqlite3` | stdlib | SQLite (no install required) |
| `pytest` | 9.0.2 | Test framework |
| `pytest-cov` | latest | Coverage reporting |
| `ruff` | latest | Linting + formatting |
| `mypy` | latest | Static type checking |
| `uv` | latest | Package manager and script runner |

---

## Project Structure

```
open-data-agent/
├── pyproject.toml                  # Metadata, deps, scripts, ruff + pytest config
├── uv.lock                         # Locked dependency versions (committed)
├── .python-version                 # Python 3.12 pin
├── .gitignore
├── docker-compose.yml              # PostgreSQL + MySQL for local integration tests
│
├── .github/
│   └── workflows/
│       └── ci.yml                  # ruff + mypy + pytest (unit only, SQLite in-memory)
│
├── .opencode/
│   └── rules/
│       ├── data-agent.md.template  # 6-block rules template (committed)
│       └── data-agent.md           # GENERATED by `oda connect` (gitignored)
│
├── src/
│   └── open_data_agent/
│       ├── __init__.py
│       ├── py.typed                # PEP 561 typed marker
│       │
│       ├── cli.py                  # REGISTRY ONLY — imports + add_command() calls; zero logic
│       ├── cli_init.py             # oda init
│       ├── cli_connections.py      # oda connect / connections list|add|remove
│       ├── cli_schema.py           # oda schemas / tables / describe / sample
│       ├── cli_query.py            # oda query
│       ├── cli_docs.py             # oda docs generate|status
│       ├── cli_memory.py           # oda memory add|list|search
│       ├── cli_history.py          # oda history list|search|stats
│       ├── cli_eval.py             # oda eval run|results|add
│       │
│       ├── config.py               # Config dataclass + get_config() + get_config_dir()
│       ├── exceptions.py           # All custom exceptions and warnings
│       ├── memory.py               # MemoryManager
│       ├── history.py              # HistoryTracker
│       ├── docs_generator.py       # DocGenerator
│       ├── eval_runner.py          # EvalRunner
│       │
│       └── db/
│           ├── dialect.py          # DialectAdapter ABC + SQLite/PostgreSQL/MySQL subclasses
│           ├── connection.py       # ConnectionManager
│           ├── safety.py           # SafetyChecker
│           ├── query.py            # QueryEngine + _strip_literals_and_comments
│           ├── diagnostics.py      # DiagnosticEngine
│           └── schema.py           # SchemaInspector + NormalizedColumn
│
├── tests/
│   ├── conftest.py                 # Shared fixtures (in-memory SQLite, standard schema)
│   ├── unit/
│   │   ├── db/                     # test_query.py, test_safety.py, test_schema.py
│   │   ├── cli/                    # test_cli_*.py (CliRunner-based)
│   │   ├── test_config.py
│   │   ├── test_docs_generator.py
│   │   ├── test_eval_runner.py
│   │   ├── test_history.py
│   │   └── test_memory.py
│   └── integration/                # Requires: docker compose up -d
│
├── docs/
│   ├── architecture.md             # This document
│   └── data-catalog/               # AUTO-GENERATED by `oda docs generate` (gitignored)
│
├── memory/                         # Curated knowledge files (committed, human-maintained)
│   └── .gitkeep
│
├── evals/
│   └── golden_queries.yaml
│
└── history/                        # AUTO-LOGGED JSONL (gitignored)
```

**Hard rules on structure:**
- `cli.py` is a registry only — zero business logic
- All tests in `tests/unit/` or `tests/integration/` — never co-located with source
- `docs/data-catalog/` and `history/` are gitignored — never commit generated content
- Every module must define `__all__`

---

## Component Architecture

### Dependency Graph

```
CLI Layer (cli*.py)
    │  thin orchestration — calls service layer, formats output with rich
    ▼
Service Layer
    ├── config.py ─────────────────────→ ~/.config/open-data-agent/
    ├── db/connection.py ───────────────→ live DB via dialect driver
    ├── db/safety.py ───────────────────→ (pure logic, no DB calls)
    ├── db/query.py ────────────────────→ db/connection.py + db/safety.py + db/diagnostics.py
    ├── db/schema.py ───────────────────→ db/connection.py + db/dialect.py
    ├── db/diagnostics.py ──────────────→ db/connection.py (sample queries on zero-row results)
    ├── docs_generator.py ──────────────→ db/schema.py → docs/data-catalog/
    ├── memory.py ──────────────────────→ memory/ (flat directory, frontmatter-indexed)
    ├── history.py ─────────────────────→ ~/.config/open-data-agent/history.jsonl
    └── eval_runner.py ─────────────────→ db/query.py + evals/golden_queries.yaml

Dialect Layer (db/dialect.py)
    ├── PostgreSQLAdapter ──────────────→ psycopg v3
    ├── MySQLAdapter ───────────────────→ pymysql
    └── SQLiteAdapter ──────────────────→ sqlite3 (stdlib)

Agent Runtime (OpenCode IDE)
    └── .opencode/rules/data-agent.md  → reads docs/data-catalog/ + memory/
        (rendered by oda connect)       → invokes oda CLI commands
```

### Component Responsibilities

| Component | Module | Responsibility |
|-----------|--------|----------------|
| `ConnectionManager` | `db/connection.py` | Reads `connections.yaml`, manages active connection state, constructs driver connections |
| `DialectAdapter` | `db/dialect.py` | ABC + per-DB subclasses; all dialect-specific SQL isolated here |
| `SchemaInspector` | `db/schema.py` | Uniform introspection (schemas, tables, columns, sample rows, profile) via adapter |
| `QueryEngine` | `db/query.py` | Safety check → LIMIT injection → timeout-protected execution → history logging |
| `SafetyChecker` | `db/safety.py` | Whitelist + blacklist enforcement; dialect-aware dangerous pattern detection |
| `DiagnosticEngine` | `db/diagnostics.py` | Zero-row analysis: table row counts, column value samples, NULL counts → stderr |
| `DocGenerator` | `docs_generator.py` | Hierarchical markdown catalog from `SchemaInspector`; staleness detection |
| `MemoryManager` | `memory.py` | Add/list/search flat markdown knowledge files with YAML frontmatter |
| `HistoryTracker` | `history.py` | Append/iterate JSONL query log; secret pattern warnings |
| `EvalRunner` | `eval_runner.py` | Load/filter/run/record dialect-aware golden SQL queries |
| `Config` | `config.py` | Layered config resolution (defaults → config.yaml → connection options → CLI flags) |

---

## Data Models

### `Config` (in `config.py`)

```python
@dataclass
class Config:
    row_limit: int = 1000            # default LIMIT auto-injected on queries
    max_row_limit: int = 10000       # hard ceiling; user cannot exceed this
    query_timeout_seconds: int = 30  # query execution timeout
    docs_staleness_days: int = 7     # warn if schema docs older than this
    log_level: str = "INFO"
    strict_mode: bool = False        # if True: block queries when docs are stale
```

### `NormalizedColumn` (in `db/schema.py`)

```python
@dataclass
class NormalizedColumn:
    name: str
    data_type: str
    is_nullable: bool
    default_value: str | None
    is_primary_key: bool
    ordinal_position: int
    comment: str | None = None  # PG: pg_description, MySQL: COLUMN_COMMENT, SQLite: None
```

All three adapters normalise their introspection results to this schema. `DocGenerator` renders it to uniform markdown.

### `QueryResult` (in `db/query.py`)

```python
@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple[object, ...]]
    row_count: int
    duration_ms: float
    sql: str                 # final SQL after LIMIT injection
    truncated: bool          # True when a LIMIT was auto-applied
    limit_applied: int       # the effective LIMIT value
    error: str | None        # populated on failure; None on success
```

### JSONL History Record

Every query is appended to `history.jsonl` in this exact schema:

```json
{
  "id": "uuid4-string",
  "timestamp": "2026-03-09T14:30:00+00:00",
  "connection": "my-postgres",
  "db_type": "postgresql",
  "sql": "SELECT * FROM orders LIMIT 1000",
  "tables": ["orders"],
  "row_count": 42,
  "duration_ms": 12.5,
  "question": "Show me recent orders",
  "error": null
}
```

### Memory File Frontmatter

```yaml
---
title: "Revenue uses net_item_price not item_price"
category: data_quality   # one of: data_quality | query_pattern | business_context | correction
created_at: "2026-03-09T14:00:00+00:00"
tags: [revenue, columns]
---
```

### Schema Doc Frontmatter

```yaml
---
table: orders
schema: public
full_path: "public.orders"
column_count: 12
generated_at: "2026-03-09T14:00:00+00:00"
db_type: postgresql
---
```

### `golden_queries.yaml` Entry

```yaml
- id: sales-001
  question: "Total sales last 30 days"
  sql: "SELECT SUM(amount) FROM orders WHERE created_at >= ..."
  dialects: [postgresql, sqlite]
  active: true
```

ID format: `{domain}-{NNN}` (e.g. `sales-001`, `order-items-042`). IDs are permanent; inactive entries use `active: false`.

---

## Exception Hierarchy

All exceptions are defined in `exceptions.py`. No other module defines its own exceptions.

```python
OdaError(Exception)            # base class for all oda errors
├── ConnectionError            # DB connection failure
├── SafetyError                # SQL blocked by safety checker
├── ConfigError                # missing or invalid configuration
├── DialectError               # unsupported adapter operation
└── EvalFailure                # golden query produced unexpected results

StaleDocsWarning(UserWarning)  # schema docs older than staleness threshold
```

---

## Security Model

### Credential Storage

- Stored at `~/.config/open-data-agent/connections.yaml`
- Written atomically with `os.open(path, O_CREAT | O_WRONLY | O_TRUNC, 0o600)` — permissions set at creation, before any data is written
- Never in the project directory
- Password input via `click.prompt('Password', hide_input=True)` — never echoed

### Active Connection State

- Persisted in `~/.config/open-data-agent/active-connection` (single-line, connection name only)
- Survives shell restarts; updated by `oda connect <name>`

### DSN Sanitisation

DSNs are sanitised before logging:
```python
re.sub(r'(:)[^:@]+(@)', r'\1***\2', dsn)
```

### Secret Pattern Detection

`HistoryTracker.append()` logs a `WARNING` if SQL matches any of:
- `password\s*=`
- `secret\s*=`
- `token\s*=`
- `api_key\s*=`

---

## Query Safety

Every SQL query passes through `SafetyChecker.validate()` before execution. There is no bypass.

### Whitelist (per-adapter `safe_prefixes`)

| Adapter | Allowed prefixes |
|---------|-----------------|
| SQLite | `SELECT`, `WITH`, `EXPLAIN`, `PRAGMA` |
| PostgreSQL | `SELECT`, `WITH`, `EXPLAIN`, `SHOW`, `TABLE` |
| MySQL | `SELECT`, `WITH`, `EXPLAIN`, `SHOW`, `DESCRIBE` |

### Universal Blocked Prefixes

`INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE`, `ALTER`, `TRUNCATE`, `REPLACE`, `MERGE`, `GRANT`, `REVOKE`, `CALL`, `EXEC`, `EXECUTE`

### Dialect-Specific Dangerous Patterns (regex)

| Dialect | Patterns |
|---------|----------|
| All | `;\s*DROP`, `;\s*DELETE`, `;\s*UPDATE`, `;\s*INSERT`, `;\s*CREATE`, `;\s*ALTER` |
| PostgreSQL | `COPY\s+\w`, `CREATE\s+EXTENSION`, `ALTER\s+SYSTEM` |
| MySQL | `LOAD\s+DATA`, `INTO\s+OUTFILE`, `\bGRANT\b` |
| SQLite | `ATTACH\s+DATABASE`, `DETACH\s+(DATABASE\s+)?` |

### LIMIT Injection

`QueryEngine._inject_limit()` behaviour:
- No LIMIT in SQL → append `\nLIMIT {row_limit}` (default: 1000), set `truncated=True`
- LIMIT present and ≤ `max_row_limit` → pass through unchanged
- LIMIT present and > `max_row_limit` → clamp to `max_row_limit`, set `truncated=True`

LIMIT detection uses `_strip_literals_and_comments()` which blanks out single-quoted strings, `$$`-dollar-quoted strings (PostgreSQL), `/* */` block comments, and `--` line comments before pattern matching — preventing false positives from `LIMIT` appearing in string literals or comments.

### Timeout

Queries execute in a daemon thread. On timeout (`query_timeout_seconds`, default 30s):
- `conn.interrupt()` called (SQLite)
- `conn.cancel()` called (psycopg v3)
- No async cancel available for pymysql (daemon thread reaped at process exit)
- `result.error` set to `"Query timed out after {N}s"`
- `DiagnosticEngine` is **not** invoked on timeout (connection may be mid-query)

---

## CLI Command Surface

```
oda init                             # first-run: create ~/.config dirs + defaults

oda connect <name>                   # activate connection + render OpenCode rules file
oda connections list                 # list all connections (no passwords shown)
oda connections add                  # interactive prompt
oda connections remove <name>        # remove a connection

oda schemas                          # list schemas in active DB
oda tables [--schema X]              # list tables
oda describe <table>                 # columns + types
oda sample <table> [--limit N]       # sample rows

oda query "<sql>" [--format table|json|csv] [--strict]
                                     # execute SQL; auto-logged to history

oda docs generate [--enrich] [--schema X] [--skip-existing]
oda docs status                      # freshness report

oda memory add [--title T] [--category C] [--content X] [--tags t1,t2]
oda memory list
oda memory search <term>

oda history list [--n N]             # most recent N entries (default 20)
oda history search <term>
oda history stats

oda eval run [--domain X]
oda eval results [--last N]
oda eval add --id X --question "..." --sql "..." --dialects postgresql,sqlite
```

**Output conventions:**
- Results → `stdout`
- Errors and warnings → `stderr` (`Console(stderr=True)`)
- Success prefix: `[green]✓[/green]`
- Error prefix: `[red]✗[/red]`
- Warning prefix: `[yellow]⚠[/yellow]`
- All tabular output via `rich.table.Table`

---

## Data Flows

### User Query (end-to-end)

```
User natural language question
  → OpenCode reads .opencode/rules/data-agent.md
  → Agent reads docs/data-catalog/_index.md
  → Agent navigates to relevant table docs
  → Agent checks memory/ for known corrections
  → Agent calls: oda query "SELECT ..."
      → cli_query.py resolves active connection + builds adapter
      → QueryEngine.execute(sql)
          → SafetyChecker.validate(sql)       raises SafetyError if blocked
          → _inject_limit(sql)                adds/clamps LIMIT
          → daemon thread executes sql        timeout-protected
          → HistoryTracker.append_result()    writes to history.jsonl
          → if error: DiagnosticEngine.diagnose() → stderr (unless timeout)
          → if 0 rows: DiagnosticEngine.diagnose() → stderr
      → rich.table to stdout
  → Agent self-heals using diagnostic context if needed
```

### Schema Doc Generation

```
oda docs generate
  → ConnectionManager → active connection + adapter
  → SchemaInspector.get_schemas()          adapter.introspect_schemas_sql()
  → for each schema:
      SchemaInspector.get_tables(schema)   adapter.introspect_tables_sql(schema)
      for each table:
          SchemaInspector.get_columns()    adapter.introspect_columns_sql()
                                           adapter.normalize_column_row() → NormalizedColumn
          SchemaInspector.get_sample()     SELECT n+1 rows; truncated=True if >n exist
          [if --enrich] SchemaInspector.get_profile()
          DocGenerator._render_table_doc() → docs/data-catalog/{schema}/{table}.md
      DocGenerator._write_schema_index()   → docs/data-catalog/{schema}/_index.md
  → DocGenerator._write_catalog_index()   → docs/data-catalog/_index.md (with generated_at)
```

### `oda connect` (renders rules file)

```
oda connect <name>
  → ConnectionManager.verify_connection(name)    test live connection
  → write ~/.config/open-data-agent/active-connection
  → render .opencode/rules/data-agent.md.template
      substituting {connection_name} and {db_type}
  → write .opencode/rules/data-agent.md          (gitignored)
  → check docs/data-catalog/_index.md staleness  warn if stale or missing
  → rich success output
```

---

## Configuration System

Configuration resolves in four layers (later overrides earlier):

| Layer | Source | Typical use |
|-------|--------|-------------|
| 1 | Hardcoded defaults | `row_limit=1000`, `timeout=30s` |
| 2 | `~/.config/open-data-agent/config.yaml` | User global preferences |
| 3 | Per-connection `options:` block in `connections.yaml` | Connection-specific overrides |
| 4 | CLI flags | Runtime one-offs |

Always access via:
```python
from open_data_agent.config import get_config
config = get_config()
```

Never read YAML config files directly from other modules.

Config directory layout:

| Path | Purpose | Permissions |
|------|---------|-------------|
| `~/.config/open-data-agent/connections.yaml` | Named DB connections | `0o600` |
| `~/.config/open-data-agent/active-connection` | Current active connection name | standard |
| `~/.config/open-data-agent/config.yaml` | Global preferences | standard |
| `~/.config/open-data-agent/history.jsonl` | Query history log | standard |

---

## Dialect Adapter System

`DialectAdapter` (ABC in `db/dialect.py`) is the highest-complexity component. All dialect-specific SQL must live inside adapter subclasses — never inline in other modules.

### Abstract Interface

```python
class DialectAdapter(ABC):
    # Quoting
    def quote_identifier(self, name: str) -> str: ...

    # Date/Time SQL fragments
    def date_trunc(self, field: str, column: str) -> str: ...
    def current_timestamp(self) -> str: ...
    def interval(self, n: int, unit: str) -> str: ...

    # Safety
    @property
    def safe_prefixes(self) -> list[str]: ...
    @property
    def dangerous_patterns(self) -> list[str]: ...

    # Introspection
    def introspect_schemas_sql(self) -> str: ...
    def introspect_tables_sql(self, schema: str) -> str: ...
    def introspect_columns_sql(self, schema: str, table: str) -> str: ...
    def normalize_column_row(self, row: dict[str, Any]) -> NormalizedColumn: ...
```

### Adapter Implementations

| Adapter | Driver | Quote style | Schema source | Special notes |
|---------|--------|-------------|---------------|---------------|
| `SQLiteAdapter` | `sqlite3` (stdlib) | `"name"` | `sqlite_master` | Uses `PRAGMA table_info()`; no named schemas (returns `main`) |
| `PostgreSQLAdapter` | `psycopg` v3 | `"name"` | `information_schema` + `pg_catalog` | `autocommit=True` required; column comments from `pg_description` |
| `MySQLAdapter` | `pymysql` | `` `name` `` | `information_schema` | `COLUMN_COMMENT` mapped to `None` when empty string |

### Introspection SQL Pattern

`SchemaInspector` calls adapter methods to get SQL, then passes bind parameters separately to prevent SQL injection:

```python
# PostgreSQL / MySQL: bind params prevent schema/table name injection
cursor = conn.execute(adapter.introspect_tables_sql(schema), (schema,))

# SQLite: PRAGMA executed directly via adapter helper (no bind param API)
columns = adapter.execute_introspect_columns(conn, schema, table)
```

### Extending with a New Adapter

1. Subclass `DialectAdapter` in `db/dialect.py`
2. Implement all abstract methods
3. Register in `db/connection.py` driver construction block
4. Add to `__all__` in `dialect.py`
5. Add unit tests in `tests/unit/db/`

---

## Testing Strategy

### Unit Tests (no external DB required)

All unit tests use an in-memory SQLite database with the standard fixture schema:

```sql
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                         email TEXT, created_at TEXT);
CREATE TABLE orders    (id INTEGER PRIMARY KEY, customer_id INTEGER,
                         amount REAL, status TEXT, created_at TEXT);
CREATE TABLE products  (id INTEGER PRIMARY KEY, name TEXT,
                         price REAL, category TEXT);
```

CLI tests use `click.testing.CliRunner`. External DB calls are mocked.

### Integration Tests (require live DB)

Gated behind `@pytest.mark.integration`. Run locally only:

```bash
docker compose up -d        # start PostgreSQL + MySQL
uv run pytest -m integration
docker compose down
```

### Test Naming Convention

```
test_{unit_under_test}_{scenario}_{expected_outcome}
```

Examples:
- `test_safety_checker_drop_table_raises_safety_error`
- `test_inject_limit_existing_over_max_clamps_to_max_row_limit`
- `test_memory_search_reads_each_file_once`

### CI

GitHub Actions runs on every push:
1. `ruff check .`
2. `mypy src/`
3. `pytest tests/unit/` (SQLite in-memory only — no external services)

---

## Development Workflow

```bash
# First-time setup
uv sync                           # install all deps from uv.lock
uv run oda init                   # create ~/.config/open-data-agent/ + defaults
uv run oda connections add        # interactive: add first DB connection
uv run oda connect my-db          # activate connection + render rules file
uv run oda docs generate          # populate docs/data-catalog/

# Daily development
uv run pytest tests/unit/ -q      # unit tests
uv run ruff check .               # lint
uv run mypy src/                  # type check

# Integration testing
docker compose up -d
uv run pytest -m integration
docker compose down
```

---

## Coding Conventions

### Mandatory Rules

1. **`cli.py` is a registry only** — zero business logic; only `add_command()` calls
2. **`adapter.quote_identifier()`** for all DB object references — never raw string interpolation
3. **All dialect-specific SQL inside adapter** — never inline in other modules
4. **Safety check before every execution** — `SafetyChecker.validate(sql)` is not optional
5. **Rich for all terminal output** — never `print()` for results; use `console.print()`
6. **Errors to stderr** — `err_console = Console(stderr=True)`; never stdout for errors
7. **Logger namespaced** — `logging.getLogger("open_data_agent.{module}")`
8. **Config via `get_config()`** — never open YAML files directly in other modules
9. **Raise only from `exceptions.py`** — never invent new exception classes elsewhere
10. **Type annotations on all function signatures**
11. **`__all__` in every module**

### Patterns

**Connection handling — always guard with try/finally:**

```python
conn: Any = None
try:
    conn = driver.connect(...)
    # ... use conn ...
finally:
    if conn is not None:
        conn.close()
```

**Dialect SQL — never inline:**

```python
# Correct
sql = f"WHERE {adapter.current_timestamp()} > {adapter.interval(7, 'day')}"

# Wrong
sql = "WHERE NOW() > INTERVAL '7 days'"
```

**CLI output:**

```python
console = Console()
err_console = Console(stderr=True)

console.print("[green]✓[/green] Done")          # success → stdout
err_console.print("[red]✗[/red] Failed: ...")   # error → stderr
err_console.print("[yellow]⚠[/yellow] Warning") # warning → stderr
```

### OpenCode Rules File Structure

`.opencode/rules/data-agent.md` must follow this 6-block template:

```markdown
# Data Agent — {connection_name} ({db_type})

## 1. Identity
You are a data agent connected to {db_type} database '{connection_name}'.

## 2. Available Tools
[CLI commands the agent can invoke, with examples]

## 3. Knowledge Layer
Schema docs are at docs/data-catalog/.
Always read _index.md first, then navigate to specific table docs.
Warn the user if generated_at is older than 7 days.

## 4. Memory Layer
Curated knowledge is in memory/.
Check for corrections before writing SQL for any column with known issues.

## 5. Self-Healing
When queries return 0 rows or unexpected results:
1. Check diagnostic output for table row counts and column value samples
2. Verify date filter ranges against the column range shown
3. Check memory/ for known issues with these columns
4. Try a broader query first, then narrow down

## 6. Safety Rules
- Never execute INSERT, UPDATE, DELETE, DROP, or other write operations
- Never expose connection credentials
- Always confirm before running queries that affect >1000 rows
```
