---
stepsCompleted: [1, 2, 3, 4]
inputDocuments:
  - '_bmad-output/planning-artifacts/architecture.md'
---

# open-data-agent - Epic Breakdown

## Overview

This document provides the complete epic and story breakdown for open-data-agent, decomposing the requirements from the Architecture document into implementable stories.

## Requirements Inventory

### Functional Requirements

FR1: Multi-database connectivity — support PostgreSQL, MySQL, and SQLite via a unified DialectAdapter interface; one database active at a time, switchable via configuration
FR2: Knowledge Layer — auto-generate schema documentation from DB introspection (information_schema, pg_catalog, sqlite_master, PRAGMA) in a uniform hierarchical markdown format with _index.md at catalog, schema, and table levels
FR3: Memory Layer — manage curated markdown files for query patterns, business context, corrections, and data quality notes; support search, add, and list operations
FR4: Tools/CLI Layer — Python CLI entry point `oda` covering: connection management, schema exploration (schemas, tables, describe, sample, profile), query execution, doc generation, memory management, history tracking, and evals
FR5: History Layer — auto-log every executed query to a JSONL file with metadata (id, timestamp, connection, db_type, sql, tables, row_count, duration_ms, question, error); support list, search, and stats commands
FR6: Evals Layer — golden SQL regression framework with dialect-aware query sets (dialects: field per entry); eval runner filters by active connection type; support run, results, and add commands
FR7: Agent Configuration — OpenCode-first rules file rendered from a 6-block template on `oda connect`; template substitutes 5 placeholders (connection_name, db_type, db_host, db_name, generated_at)
FR8: SQL Dialect Adaptation — DialectAdapter ABC with PostgreSQLAdapter, MySQLAdapter, SQLiteAdapter subclasses; auto-adapt quote_identifier, date_trunc, current_timestamp, interval, safe_prefixes, dangerous_patterns, introspect_* methods, normalize_column_row
FR9: Query Safety — read-only whitelist enforcement (SELECT/SHOW/DESCRIBE/EXPLAIN/WITH/PRAGMA); dialect-aware dangerous pattern detection; default 1,000-row LIMIT auto-injection; 10,000-row hard ceiling; 30-second timeout; --strict mode blocks queries when docs are stale
FR10: Secure Credential Management — named connections stored in ~/.config/open-data-agent/connections.yaml with atomic chmod 600 write; active connection persisted in ~/.config/open-data-agent/active-connection state file; interactive oda connections add prompt with hidden password input
FR11: First-Run Onboarding — `oda init` creates ~/.config/open-data-agent/ directory, connections.yaml, config.yaml with defaults, and prints structured next-steps guide
FR12: Self-Healing Diagnostics — DiagnosticEngine produces structured diagnostic output (table row counts, column value samples, NULL counts, suggested checks) to stderr when query returns zero rows or unexpected results

### Non-Functional Requirements

NFR1: Security — no plaintext credentials in project directory; connections.yaml written atomically with 0o600 permissions; DSNs sanitised (password masked) before logging; password input hidden via click.prompt hide_input=True; history warns on hardcoded secret patterns in SQL
NFR2: Portability — local execution only; no server deployment required; works on macOS, Linux, Windows; atomic os.open() credential write is cross-platform
NFR3: Extensibility — DialectAdapter ABC plugin pattern; new DB adapters added without modifying core logic; __all__ defined in every module
NFR4: Consistency — schema docs visually identical across all supported databases; NormalizedColumn dataclass normalises all DB introspection results to uniform format; Config dataclass field names consistent across all CLI modules
NFR5: Safety — hard read-only enforcement with dialect-aware dangerous pattern detection; SafetyChecker runs before every query execution; no exceptions
NFR6: IDE-agnosticism — OpenCode primary for v1; .opencode/rules/data-agent.md is gitignored (generated); template committed; README documents Cursor equivalent
NFR7: Testability — all unit tests use in-memory SQLite with standard fixture schema (customers/orders/products); integration tests gated behind @pytest.mark.integration; docker-compose.yml provides live PG + MySQL
NFR8: Code Quality — type annotations mandatory on all function signatures; ruff for lint + format; py.typed marker present; __all__ in every module

### Additional Requirements from Architecture

- **Project initialisation:** `uv init open-data-agent --python 3.12` + `uv add click==8.3.1 rich==14.3.3 pyyaml "psycopg[binary]" pymysql` + `uv add --dev pytest==9.0.2 pytest-cov ruff` — this is Epic 1 Story 1
- **src/ layout:** all source in `src/open_data_agent/`; entry point `oda = "open_data_agent.cli:cli"` in pyproject.toml [project.scripts]
- **config.py first:** Config dataclass with 6 fields (row_limit, max_row_limit, query_timeout_seconds, docs_staleness_days, log_level, strict_mode); merge order: global config.yaml < connection options < CLI flags
- **DialectAdapter before all consumers:** SQLiteAdapter first (unblocks in-memory unit tests), then PostgreSQLAdapter (discovers interface edge cases), then MySQLAdapter last (interface proven stable)
- **Shared dataclasses:** NormalizedColumn (7 fields incl. comment), QueryResult (8 fields incl. error), Config (6 fields) — all defined before modules that consume them
- **Exception hierarchy:** All custom exceptions in exceptions.py — ConnectionError, SafetyError, ConfigError, DialectError, EvalFailure, StaleDocsWarning
- **validate_path_component():** Path-safety-only validation used by DocGenerator for all schema/table names before filesystem path construction
- **CI/CD:** GitHub Actions — ruff check + pytest (unit only, SQLite in-memory); integration tests local-only via docker-compose
- **Golden query ID format:** {domain}-{sequence} (e.g., sales-001); IDs permanent; deprecated entries use active: false
- **Security threat model:** Trusts local user filesystem; memory files treated as trusted human-curated content

### FR Coverage Map

| FR | Epic | Brief description |
|----|------|-------------------|
| FR1 | Epic 2 | Multi-DB connectivity via unified DialectAdapter |
| FR2 | Epic 3 | Knowledge Layer — schema doc generation |
| FR3 | Epic 5 | Memory Layer — curated markdown knowledge |
| FR4 | Epics 1–6 | CLI `oda` entry point + all command groups (distributed across epics) |
| FR5 | Epic 5 | History Layer — JSONL query log |
| FR6 | Epic 6 | Evals Layer — golden SQL regression |
| FR7 | Epics 1+6 | OpenCode rules template (E1), full refinement (E6) |
| FR8 | Epic 2 | DialectAdapter ABC + PostgreSQL/MySQL/SQLite subclasses |
| FR9 | Epic 4 | Query safety — read-only, LIMIT, timeout, `--strict` |
| FR10 | Epic 2 | Secure credential management |
| FR11 | Epic 1 | `oda init` first-run onboarding |
| FR12 | Epic 4 | DiagnosticEngine — zero-row self-healing |

**NFR Coverage:**
- NFR1 (Security) → Epic 2 (credential write, DSN masking, hidden password input)
- NFR2 (Portability) → Epic 2 (atomic `os.open()`, cross-platform)
- NFR3 (Extensibility) → Epic 2 (`DialectAdapter` ABC plugin pattern)
- NFR4 (Consistency) → Epic 3 (uniform markdown format via `NormalizedColumn`)
- NFR5 (Safety) → Epic 4 (`SafetyChecker` on every query)
- NFR6 (IDE-agnosticism) → Epics 1+6 (template in E1, full rules in E6)
- NFR7 (Testability) → Epic 1 (test infrastructure, fixtures, docker-compose)
- NFR8 (Code Quality) → Epic 1 (type annotations, ruff, `py.typed`)

## Epic List

### Epic 1: Project Foundation & First-Run Experience
Users can install `oda`, run `oda init`, and have a properly configured, ready-to-use tool with all dependencies in place — including full test infrastructure and CI/CD pipeline.
**FRs covered:** FR11 (first-run onboarding), FR4-partial (oda init CLI command), FR7-partial (OpenCode rules template committed)
**NFRs addressed:** NFR7 (testability — fixtures, docker-compose), NFR8 (code quality — ruff, type annotations, py.typed)
**Architecture items:** uv project init, src/ layout, pyproject.toml entry point, config.py + Config dataclass, shared dataclasses (NormalizedColumn, QueryResult), exceptions.py hierarchy, py.typed, __all__ in all modules, GitHub Actions CI

### Epic 2: Database Connectivity & Credential Management
Users can securely add, list, test, and switch named database connections (PostgreSQL, MySQL, SQLite) and always know which database is active — with credentials stored safely and never exposed.
**FRs covered:** FR1 (multi-DB connectivity), FR8 (DialectAdapter ABC + all subclasses), FR10 (secure credential management)
**NFRs addressed:** NFR1 (security), NFR2 (portability), NFR3 (extensibility)
**Architecture items:** DialectAdapter ABC + SQLiteAdapter + PostgreSQLAdapter + MySQLAdapter, ConnectionManager, credentials.py, active-connection state file, oda connections add/list/remove/test commands

### Epic 3: Schema Exploration & Documentation Generation
Users can explore their database structure (schemas, tables, columns, samples, profiles) and auto-generate a rich hierarchical markdown data catalog that the AI agent reads as context.
**FRs covered:** FR2 (Knowledge Layer), FR4-partial (schemas, tables, describe, sample, profile CLI commands)
**NFRs addressed:** NFR4 (consistency — uniform markdown via NormalizedColumn), NFR6 (IDE-agnosticism — OpenCode rules file rendered on oda connect)
**Architecture items:** SchemaInspector, DocGenerator, hierarchical _index.md, staleness detection, --skip-existing, --enrich, validate_path_component(), oda docs generate/status commands, oda connect (renders OpenCode rules file)

### Epic 4: Safe Query Execution
Users can execute natural-language-driven SQL queries safely — with automatic read-only enforcement, LIMIT injection, timeout protection, and zero-row self-healing diagnostics to guide debugging.
**FRs covered:** FR9 (query safety), FR12 (self-healing diagnostics), FR4-partial (oda query CLI command)
**NFRs addressed:** NFR5 (hard read-only enforcement)
**Architecture items:** QueryEngine, SafetyChecker (safety.py), DiagnosticEngine (diagnostics.py), LIMIT auto-injection, 30s timeout, --strict mode, HistoryTracker auto-log on every execution, oda query command

### Epic 5: Query History & Memory Layer
Users can review past queries, search execution history with stats, and curate reusable business knowledge (query patterns, corrections, data quality notes) to improve AI agent responses over time.
**FRs covered:** FR5 (History Layer), FR3 (Memory Layer), FR4-partial (oda history and oda memory CLI commands)
**Architecture items:** HistoryTracker (JSONL append + lazy iteration), MemoryManager (flat memory/ dir + YAML frontmatter), oda history list/search/stats, oda memory search/add/list commands

### Epic 6: Golden SQL Evals & IDE Agent Refinement
Users can run a dialect-aware regression test suite of golden SQL queries to validate AI agent quality over time, and get a fully refined OpenCode rules file with complete command templates and self-healing guidance.
**FRs covered:** FR6 (Evals Layer), FR7 (Agent Configuration — full rules file refinement), FR4-partial (oda eval CLI commands)
**Architecture items:** EvalRunner, golden_queries.yaml with dialects: field, oda eval run/results/add commands, golden query ID format {domain}-{sequence}, active: false deprecation, final OpenCode rules refinement with full command templates

---

## Epic 1: Project Foundation & First-Run Experience

Users can install `oda`, run `oda init`, and have a properly configured, ready-to-use tool with all dependencies in place — including full test infrastructure and CI/CD pipeline.

### Story 1.1: Initialise Project Scaffold with uv

As a developer,
I want a properly scaffolded Python project using `uv` with all required dependencies declared,
So that I can immediately begin implementing features in a reproducible, standards-compliant environment.

**Acceptance Criteria:**

**Given** I have `uv` installed on my machine
**When** I run `uv init open-data-agent --python 3.12` and add all dependencies
**Then** `pyproject.toml` declares `python = ">=3.12"`, runtime deps (`click==8.3.1`, `rich==14.3.3`, `pyyaml`, `psycopg[binary]`, `pymysql`), and dev deps (`pytest==9.0.2`, `pytest-cov`, `ruff`)
**And** the entry point `oda = "open_data_agent.cli:cli"` is registered in `[project.scripts]`
**And** the `src/open_data_agent/` layout is in place with `__init__.py` in every package directory
**And** a `py.typed` marker file exists at `src/open_data_agent/py.typed`
**And** `ruff check .` and `ruff format --check .` pass with zero violations on an empty codebase
**And** a `.github/workflows/ci.yml` exists that runs `ruff check` + `pytest` (unit only, no integration marker) on push

### Story 1.2: Define Shared Dataclasses and Exception Hierarchy

As a developer,
I want all shared data contracts (`Config`, `NormalizedColumn`, `QueryResult`) and the custom exception hierarchy defined in a single place,
So that every subsequent module imports from a stable, typed contract without circular dependencies.

**Acceptance Criteria:**

**Given** the project scaffold from Story 1.1 exists
**When** I import from `open_data_agent.models` and `open_data_agent.exceptions`
**Then** `Config` dataclass has exactly 6 fields: `row_limit: int`, `max_row_limit: int`, `query_timeout_seconds: int`, `docs_staleness_days: int`, `log_level: str`, `strict_mode: bool`
**And** `NormalizedColumn` dataclass has exactly 7 fields: `name: str`, `data_type: str`, `nullable: bool`, `default: str | None`, `primary_key: bool`, `comment: str | None`, `ordinal_position: int`
**And** `QueryResult` dataclass has exactly 8 fields: `columns: list[str]`, `rows: list[tuple]`, `row_count: int`, `duration_ms: float`, `sql: str`, `truncated: bool`, `limit_applied: int`, `error: str | None`
**And** `exceptions.py` exports: `OdaError` (base), `ConnectionError`, `SafetyError`, `ConfigError`, `DialectError`, `EvalFailure`, `StaleDocsWarning` — each a subclass of `OdaError`
**And** every module has `__all__` listing all public names
**And** all function signatures have complete type annotations (mypy/pyright-clean)

### Story 1.3: Implement `config.py` with Merge Logic and Path Resolution

As a developer,
I want a `config.py` module that loads `~/.config/open-data-agent/config.yaml` and merges it with per-connection options and CLI flag overrides,
So that every module can retrieve a single resolved `Config` object with correct precedence (global < connection < CLI flag).

**Acceptance Criteria:**

**Given** a `config.yaml` exists at `~/.config/open-data-agent/config.yaml` with `row_limit: 500`
**When** the CLI flag `--row-limit 200` is also provided
**Then** the resolved `Config.row_limit` is `200` (CLI flag wins)
**And** if no `config.yaml` exists, `Config` is returned with documented defaults (`row_limit=1000`, `max_row_limit=10000`, `query_timeout_seconds=30`, `docs_staleness_days=7`, `log_level="INFO"`, `strict_mode=False`)
**And** `get_config_dir()` returns `~/.config/open-data-agent/` resolved via `pathlib.Path`
**And** `get_config_dir()` resolves correctly on macOS, Linux, and Windows
**And** unit tests cover: defaults, YAML override, CLI override, missing file graceful fallback

### Story 1.4: Implement `oda init` First-Run Onboarding Command

As a first-time user,
I want to run `oda init` once to create all required config directories and files with safe defaults,
So that I can immediately proceed to adding a database connection without manually creating any files or directories.

**Acceptance Criteria:**

**Given** `~/.config/open-data-agent/` does not exist
**When** I run `oda init`
**Then** the directory `~/.config/open-data-agent/` is created
**And** `connections.yaml` is created (empty mapping `{}`)
**And** `config.yaml` is created with all documented defaults
**And** the CLI prints a structured next-steps guide: "✓ Config directory created", "Next steps: 1. oda connections add  2. oda connect <name>  3. oda docs generate"
**And** if I run `oda init` a second time on an already-initialised directory, it prints "Already initialised." and exits `0` without overwriting existing files
**And** `oda init --help` shows a meaningful description of what the command does

### Story 1.5: Establish Test Infrastructure with Fixtures and CI Gate

As a developer,
I want a complete test infrastructure with a standard SQLite fixture schema, `pytest` markers, and a `docker-compose.yml` for integration tests,
So that all subsequent stories can immediately add unit tests against the in-memory SQLite fixture, and integration tests are clearly separated.

**Acceptance Criteria:**

**Given** the project scaffold from Story 1.1 exists
**When** I run `pytest` with no flags
**Then** only tests NOT marked `@pytest.mark.integration` are collected and run
**And** all tests pass (empty suite passes)
**And** `tests/fixtures/schema.sql` defines the standard fixture schema: `customers(id, name, email, created_at)`, `orders(id, customer_id, total, status, created_at)`, `products(id, name, price, stock)`
**And** a `conftest.py` provides a session-scoped `sqlite_db` fixture that creates an in-memory SQLite connection with the standard schema loaded from `tests/fixtures/schema.sql`
**And** `docker-compose.yml` at project root defines `postgres` and `mysql` services with standard test credentials documented in `README`
**And** `pytest.ini` (or `pyproject.toml [tool.pytest]`) registers `integration` as a custom marker and sets `testpaths = tests`

---

## Epic 2: Database Connectivity & Credential Management

Users can securely add, list, test, and switch named database connections (PostgreSQL, MySQL, SQLite) and always know which database is active — with credentials stored safely and never exposed.

### Story 2.1: Implement DialectAdapter ABC and SQLiteAdapter

As a developer,
I want a `DialectAdapter` abstract base class and a concrete `SQLiteAdapter` implementation,
So that all subsequent modules can execute queries and introspect schema against SQLite using a stable, typed interface — and unit tests can run entirely in-memory without external infrastructure.

**Acceptance Criteria:**

**Given** the project scaffold from Story 1.1 and shared dataclasses from Story 1.2 exist
**When** I import `open_data_agent.adapters`
**Then** `DialectAdapter` is an ABC with abstract methods: `quote_identifier()`, `date_trunc()`, `current_timestamp()`, `interval()`, `safe_prefixes()`, `dangerous_patterns()`, `introspect_schemas()`, `introspect_tables()`, `introspect_columns()`, `normalize_column_row()`
**And** `SQLiteAdapter` implements all abstract methods and passes `isinstance(adapter, DialectAdapter)`
**And** `SQLiteAdapter.quote_identifier("my table")` returns `'"my table"'`
**And** `SQLiteAdapter.introspect_columns()` returns a list of `NormalizedColumn` instances with all 7 fields populated
**And** `__all__` is defined in `adapters/__init__.py` listing all public names
**And** unit tests using the `sqlite_db` fixture from Story 1.5 cover: quote_identifier, introspect_schemas, introspect_tables, introspect_columns on the standard fixture schema

### Story 2.2: Implement PostgreSQLAdapter and MySQLAdapter

As a developer,
I want `PostgreSQLAdapter` and `MySQLAdapter` concrete implementations of `DialectAdapter`,
So that the system can introspect and query PostgreSQL and MySQL databases using the same interface as SQLite, with dialect-specific SQL handled transparently.

**Acceptance Criteria:**

**Given** `DialectAdapter` ABC and `SQLiteAdapter` from Story 2.1 exist
**When** I import `PostgreSQLAdapter` and `MySQLAdapter` from `open_data_agent.adapters`
**Then** both implement all abstract methods of `DialectAdapter` and pass `isinstance()` checks
**And** `PostgreSQLAdapter.quote_identifier("my col")` returns `'"my col"'`
**And** `MySQLAdapter.quote_identifier("my col")` returns `` '`my col`' ``
**And** `PostgreSQLAdapter.date_trunc("month", "created_at")` returns valid PostgreSQL `DATE_TRUNC('month', created_at)` syntax
**And** `MySQLAdapter.date_trunc("month", "created_at")` returns valid MySQL `DATE_FORMAT(created_at, '%Y-%m-01')` syntax (or equivalent)
**And** `PostgreSQLAdapter.introspect_columns()` uses `information_schema.columns` and returns `NormalizedColumn` instances
**And** `MySQLAdapter.introspect_columns()` uses `information_schema.columns` and returns `NormalizedColumn` instances
**And** integration tests (marked `@pytest.mark.integration`) cover both adapters against live docker-compose services
**And** unit tests cover dialect-specific SQL generation (quote_identifier, date_trunc, current_timestamp, interval) without a live DB

### Story 2.3: Implement Secure Credential Storage

As a user,
I want my database credentials stored securely in `~/.config/open-data-agent/connections.yaml` with file permissions that prevent other users from reading them,
So that I can confidently store production database passwords without risk of exposure via the filesystem.

**Acceptance Criteria:**

**Given** `~/.config/open-data-agent/` exists (created by `oda init`)
**When** a connection is saved via `ConnectionManager.save_connection(name, dsn_params)`
**Then** `connections.yaml` is written atomically using `os.open()` with `O_CREAT | O_WRONLY` and `mode=0o600`
**And** the resulting file has permissions `0o600` (owner read/write only) on macOS and Linux
**And** the DSN is stored in structured YAML (not as a raw connection string), with fields: `db_type`, `host`, `port`, `database`, `username`, `password`
**And** `ConnectionManager.list_connections()` returns all named connections without exposing passwords in the return value
**And** `ConnectionManager.get_dsn(name)` returns the full connection dict (including password) only when explicitly requested
**And** when a DSN is passed to logging, `sanitise_dsn(dsn)` masks the password field with `***`
**And** unit tests cover: save + reload round-trip, permission check (skip on Windows), sanitise_dsn masking

### Story 2.4: Implement `oda connections` CLI Commands

As a user,
I want to manage my database connections via `oda connections add`, `list`, `remove`, and `test` commands,
So that I can register new databases, verify connectivity, and remove stale connections — all from the command line without editing YAML files manually.

**Acceptance Criteria:**

**Given** `oda init` has been run and `ConnectionManager` from Story 2.3 is available
**When** I run `oda connections add` interactively
**Then** the CLI prompts for: `name`, `db_type` (choice: postgresql/mysql/sqlite), `host`, `port`, `database`, `username`, and `password` (hidden via `click.prompt(hide_input=True)`)
**And** the connection is saved to `connections.yaml` with `0o600` permissions
**And** `oda connections list` prints a table (via `rich`) showing all connection names and db_types, with NO passwords displayed
**And** `oda connections remove <name>` removes the named connection and prints confirmation; exits with error if name not found
**And** `oda connections test <name>` attempts a real connection using the appropriate adapter and prints `✓ Connection successful` or a clear error message
**And** `oda connections add --help` and all sub-command `--help` flags show meaningful descriptions
**And** unit tests cover: list output format, remove non-existent connection error, add validation (invalid db_type)

### Story 2.5: Implement `oda connect <name>` — Set Active Connection

As a user,
I want to run `oda connect <name>` to set my active database connection,
So that all subsequent `oda` commands operate against the correct database without requiring me to specify the connection on every command.

**Acceptance Criteria:**

**Given** at least one connection exists in `connections.yaml` (added via Story 2.4)
**When** I run `oda connect <name>`
**Then** the active connection name is written to `~/.config/open-data-agent/active-connection` as plain text
**And** `oda connect <name>` prints: `✓ Connected to <name> (<db_type> @ <host>/<database>)` — with password NOT shown
**And** if `<name>` does not exist in `connections.yaml`, the command exits with a clear error and non-zero exit code
**And** `ConnectionManager.get_active_connection()` reads `active-connection` file and returns the currently active connection name, or `None` if the file doesn't exist
**And** all subsequent CLI commands that require a DB connection call `get_active_connection()` and raise a user-friendly error if no active connection is set
**And** unit tests cover: set active + retrieve round-trip, missing connection name error, no active connection error message

---

## Epic 3: Schema Exploration & Documentation Generation

Users can explore their database structure (schemas, tables, columns, samples, profiles) and auto-generate a rich hierarchical markdown data catalog that the AI agent reads as context.

### Story 3.1: Implement SchemaInspector

As a developer,
I want a `SchemaInspector` class that uses the active `DialectAdapter` to uniformly introspect schemas, tables, and columns across all supported databases,
So that all higher-level features (CLI exploration, doc generation) share a single introspection layer returning consistently structured data.

**Acceptance Criteria:**

**Given** an active connection exists and the appropriate `DialectAdapter` is instantiated (Stories 2.1–2.2)
**When** I call `SchemaInspector(adapter).get_schemas()`
**Then** a list of schema names is returned as `list[str]`
**And** `SchemaInspector.get_tables(schema)` returns `list[str]` of table names in that schema
**And** `SchemaInspector.get_columns(schema, table)` returns `list[NormalizedColumn]` with all 7 fields populated
**And** `SchemaInspector.get_sample(schema, table, n=5)` returns a `QueryResult` with up to `n` rows
**And** `SchemaInspector.get_profile(schema, table)` returns a `dict` with per-column stats: `null_count`, `distinct_count`, `min`, `max`, `sample_values`
**And** all methods work identically across SQLite, PostgreSQL, and MySQL (unit tests for SQLite; integration tests for PG + MySQL)
**And** `__all__` is defined and all function signatures are fully type-annotated

### Story 3.2: Implement `oda schemas` and `oda tables` CLI Commands

As a user,
I want to run `oda schemas` and `oda tables <schema>` to list the available schemas and tables in my active database,
So that I can quickly orient myself to the database structure without writing any SQL.

**Acceptance Criteria:**

**Given** an active connection is set (Story 2.5) and `SchemaInspector` is available (Story 3.1)
**When** I run `oda schemas`
**Then** a `rich` table is printed listing all schema names in the active database
**And** when I run `oda tables <schema>`, a `rich` table lists all table names in that schema
**And** if no active connection is set, both commands exit with a user-friendly error message and non-zero exit code
**And** if the schema does not exist, `oda tables <schema>` prints a clear "schema not found" error
**And** both commands support `--help` with meaningful descriptions
**And** unit tests cover: output format, no-active-connection error, non-existent schema error (using `sqlite_db` fixture)

### Story 3.3: Implement `oda describe`, `oda sample`, and `oda profile` CLI Commands

As a user,
I want to run `oda describe <table>`, `oda sample <table>`, and `oda profile <table>` to inspect column definitions, preview data, and get column statistics,
So that I can understand any table's structure and data distribution without writing SQL.

**Acceptance Criteria:**

**Given** an active connection is set and `SchemaInspector` is available (Story 3.1)
**When** I run `oda describe <schema>.<table>`
**Then** a `rich` table is printed with columns: `name`, `data_type`, `nullable`, `primary_key`, `default`, `comment`
**And** when I run `oda sample <schema>.<table>` (default 5 rows), a `rich` table prints the first 5 rows; `--n <int>` overrides the row count (capped at `Config.max_row_limit`)
**And** when I run `oda profile <schema>.<table>`, a `rich` table prints per-column stats: `null_count`, `distinct_count`, `min`, `max`, and up to 3 `sample_values`
**And** all three commands accept `<table>` as either `<schema>.<table>` or plain `<table>` (defaulting to the primary schema for the DB type)
**And** all three commands print a user-friendly error if no active connection is set
**And** unit tests cover: describe output format, sample row count cap, profile stats structure (using `sqlite_db` fixture)

### Story 3.4: Implement DocGenerator — Hierarchical Markdown Catalog

As a developer,
I want a `DocGenerator` class that writes a hierarchical markdown data catalog to the filesystem,
So that the AI agent can read structured, up-to-date documentation about every schema, table, and column in the active database.

**Acceptance Criteria:**

**Given** `SchemaInspector` is available (Story 3.1) and an output directory is configured
**When** `DocGenerator.generate(output_dir, skip_existing=False)` is called
**Then** the output directory structure is: `<output_dir>/_index.md` (catalog level), `<output_dir>/<schema>/_index.md` (schema level), `<output_dir>/<schema>/<table>.md` (table level)
**And** each `_index.md` contains a list of child schemas or tables with relative links
**And** each `<table>.md` contains: table name, column list (name, type, nullable, PK, comment), a 5-row sample, and a generated timestamp
**And** all schema/table names are validated via `validate_path_component()` before use in filesystem paths; invalid names raise `SafetyError`
**And** `skip_existing=True` skips tables whose `.md` file already exists and is not stale
**And** `--enrich` flag (passed through DocGenerator) appends profile stats to each table doc
**And** unit tests cover: directory structure creation, `validate_path_component()` rejection of path traversal names, skip_existing logic (using `sqlite_db` fixture + tmp_path)

### Story 3.5: Implement `oda docs generate` and `oda docs status` Commands

As a user,
I want to run `oda docs generate` to build my data catalog and `oda docs status` to check if it's up to date,
So that I can keep the AI agent's context fresh and know when I need to regenerate docs after schema changes.

**Acceptance Criteria:**

**Given** an active connection is set and `DocGenerator` is available (Story 3.4)
**When** I run `oda docs generate`
**Then** the catalog is written to the configured docs output directory (default: `./docs/schema/`)
**And** a `rich` progress display shows each table being processed
**And** `oda docs generate --skip-existing` skips tables with existing, non-stale docs
**And** `oda docs generate --enrich` appends profile stats to each table doc
**And** when I run `oda docs status`, a summary table is printed showing: total tables, docs up-to-date, docs stale (older than `Config.docs_staleness_days`), docs missing
**And** `oda docs status` exits with code `1` if any docs are stale or missing (enabling CI checks)
**And** unit tests cover: status output format, stale detection based on `docs_staleness_days`, exit code behaviour

### Story 3.6: Render OpenCode Rules File on `oda connect`

As a user,
I want `oda connect <name>` to automatically render the OpenCode rules file for my active connection,
So that my AI coding agent immediately has the correct database context without any manual configuration.

**Acceptance Criteria:**

**Given** the OpenCode rules template exists at `src/open_data_agent/templates/data-agent.md.tmpl` (committed to repo)
**When** I run `oda connect <name>` and the connection succeeds
**Then** the template is rendered by substituting 5 placeholders: `{{connection_name}}`, `{{db_type}}`, `{{db_host}}`, `{{db_name}}`, `{{generated_at}}`
**And** the rendered file is written to `.opencode/rules/data-agent.md` in the current working directory
**And** `.opencode/rules/data-agent.md` is listed in `.gitignore` (generated file, not committed)
**And** if `.opencode/rules/` directory does not exist, it is created automatically
**And** `oda connect` prints: `✓ OpenCode rules written to .opencode/rules/data-agent.md`
**And** unit tests cover: template substitution correctness for all 5 placeholders, gitignore entry presence, directory auto-creation

---

## Epic 4: Safe Query Execution

Users can execute natural-language-driven SQL queries safely — with automatic read-only enforcement, LIMIT injection, timeout protection, and zero-row self-healing diagnostics to guide debugging.

### Story 4.1: Implement SafetyChecker — Read-Only Enforcement

As a developer,
I want a `SafetyChecker` class that validates every SQL query before execution to enforce read-only access and reject dangerous patterns,
So that no destructive SQL (INSERT, UPDATE, DELETE, DROP, etc.) can ever be executed through `oda`, regardless of what the AI agent generates.

**Acceptance Criteria:**

**Given** a `SafetyChecker` instance is initialised with the active `DialectAdapter`
**When** `SafetyChecker.validate(sql)` is called with a SELECT statement
**Then** validation passes and no exception is raised
**And** when called with any statement starting with INSERT, UPDATE, DELETE, DROP, CREATE, ALTER, TRUNCATE, REPLACE, or MERGE, a `SafetyError` is raised with a descriptive message
**And** the whitelist of allowed prefixes is: SELECT, SHOW, DESCRIBE, EXPLAIN, WITH, PRAGMA (case-insensitive)
**And** `SafetyChecker` uses `DialectAdapter.dangerous_patterns()` to run dialect-aware regex checks against the full SQL body (e.g. catching `; DROP TABLE` injected after a SELECT)
**And** `SafetyChecker.validate()` runs on every query without exception — there is no bypass or override flag
**And** unit tests cover: all allowed prefixes pass, all blocked prefixes raise `SafetyError`, dialect-aware dangerous pattern detection, case-insensitive matching

### Story 4.2: Implement QueryEngine — LIMIT Injection and Timeout

As a developer,
I want a `QueryEngine` class that executes validated SQL with automatic LIMIT injection and a configurable timeout,
So that queries never return unbounded result sets or hang indefinitely, protecting both system resources and user experience.

**Acceptance Criteria:**

**Given** `SafetyChecker` from Story 4.1 and an active `DialectAdapter` (Stories 2.1–2.2) are available
**When** `QueryEngine.execute(sql)` is called with a SELECT with no LIMIT clause
**Then** `SafetyChecker.validate(sql)` is called first; if it raises `SafetyError`, execution is aborted and the error is re-raised
**And** a `LIMIT 1000` clause is automatically appended (using `Config.row_limit`, default 1000)
**And** if the query already contains a LIMIT clause exceeding `Config.max_row_limit` (10,000), it is clamped to `Config.max_row_limit`
**And** the query is executed with a `Config.query_timeout_seconds` (default 30s) timeout; if exceeded, a `TimeoutError` is raised with a clear message
**And** a `QueryResult` is returned with all 8 fields populated (including `truncated=True` if LIMIT was injected/clamped, `limit_applied` set to the effective limit)
**And** unit tests cover: LIMIT injection, LIMIT clamping, timeout simulation, SafetyError propagation (using `sqlite_db` fixture)

### Story 4.3: Implement `--strict` Mode and Staleness Guard

As a user,
I want `oda query` to refuse to run when my schema docs are stale if I pass `--strict`,
So that I can enforce a workflow where the AI agent only operates with up-to-date database context.

**Acceptance Criteria:**

**Given** `QueryEngine` from Story 4.2 and `oda docs status` staleness detection from Story 3.5 are available
**When** I run `oda query "<sql>" --strict` and docs are stale (older than `Config.docs_staleness_days`)
**Then** the query is blocked and the CLI prints: `✗ Docs are stale. Run 'oda docs generate' to refresh.` and exits with non-zero code
**And** when docs are up-to-date, `--strict` has no effect and the query executes normally
**And** when `--strict` is NOT passed, stale docs emit a `StaleDocsWarning` to stderr but the query still executes
**And** `Config.strict_mode=True` in `config.yaml` behaves identically to always passing `--strict`
**And** unit tests cover: strict mode blocks stale docs, warning emitted without strict mode, strict mode passes with fresh docs

### Story 4.4: Implement DiagnosticEngine — Zero-Row Self-Healing

As a user,
I want `oda query` to automatically emit diagnostic information to stderr when my query returns zero rows or an error,
So that I can understand why the query produced no results and get actionable suggestions to fix it.

**Acceptance Criteria:**

**Given** `QueryEngine` from Story 4.2 is available and a query returns zero rows or a `QueryResult` with `error` set
**When** `DiagnosticEngine.diagnose(sql, query_result, adapter)` is called
**Then** for zero-row results, the engine emits to stderr: row counts for each table referenced in the SQL, up to 3 sample values for each filter column, NULL counts for filter columns, and at least one suggested check (e.g. "Column 'status' values seen: ['active', 'pending'] — your filter used 'closed'")
**And** for error results, the engine emits the raw error message plus dialect-specific hints (e.g. quoting style, reserved words)
**And** `DiagnosticEngine` output is clearly delimited from normal output (e.g. prefixed with `[diagnostic]` and written to stderr only)
**And** `DiagnosticEngine` is invoked automatically by `QueryEngine` — users do not need to call it explicitly
**And** unit tests cover: zero-row diagnostic output structure, error diagnostic hints, stderr-only output (stdout unaffected), using `sqlite_db` fixture

### Story 4.5: Implement `oda query` CLI Command with History Auto-Log

As a user,
I want to run `oda query "<question or SQL>"` to safely execute a query and see results formatted in a rich table, with every execution automatically logged to history,
So that I can retrieve data from my database safely and review past queries later.

**Acceptance Criteria:**

**Given** an active connection is set (Story 2.5), `QueryEngine` (Story 4.2), `DiagnosticEngine` (Story 4.4), and `HistoryTracker` (to be fully implemented in Epic 5) are available
**When** I run `oda query "SELECT * FROM customers"`
**Then** `SafetyChecker` validates the SQL, LIMIT is injected, the query executes, and results are displayed as a `rich` table
**And** the execution is automatically appended to the JSONL history file with all required metadata: `id`, `timestamp`, `connection`, `db_type`, `sql`, `tables` (parsed from SQL), `row_count`, `duration_ms`, `question` (raw user input), `error`
**And** if the query returns zero rows, `DiagnosticEngine` output appears on stderr below the (empty) results table
**And** `oda query --strict "<sql>"` enforces staleness guard (Story 4.3)
**And** if no active connection is set, a user-friendly error is shown and exit code is non-zero
**And** unit tests cover: happy-path output format, history log entry structure, zero-row diagnostic trigger, safety error display (using `sqlite_db` fixture)

---

## Epic 5: Query History & Memory Layer

Users can review past queries, search execution history with stats, and curate reusable business knowledge (query patterns, corrections, data quality notes) to improve AI agent responses over time.

### Story 5.1: Implement HistoryTracker — JSONL Query Log

As a developer,
I want a `HistoryTracker` class that appends every executed query to a JSONL file with full metadata,
So that the complete query history is persisted reliably and can be read back lazily without loading the entire file into memory.

**Acceptance Criteria:**

**Given** the JSONL history file path is configured (default: `~/.config/open-data-agent/history.jsonl`)
**When** `HistoryTracker.append(entry)` is called after a query executes
**Then** a single JSON line is appended to the file containing all required fields: `id` (UUID), `timestamp` (ISO-8601), `connection`, `db_type`, `sql`, `tables` (list[str] parsed from SQL), `row_count`, `duration_ms`, `question`, `error` (null if none)
**And** if the history file does not exist, it is created automatically on first append
**And** `HistoryTracker.iter_entries()` lazily yields parsed history entries as dicts without loading the full file into memory
**And** the JSONL file is never fully loaded into RAM — iteration uses a generator/line-by-line approach
**And** `HistoryTracker` warns to stderr if a SQL entry contains patterns matching hardcoded secrets (e.g. `password=`, `secret=`, `token=`)
**And** unit tests cover: append + read round-trip, lazy iteration, file auto-creation, secret pattern warning, all 10 required fields present

### Story 5.2: Implement `oda history list`, `search`, and `stats` Commands

As a user,
I want to run `oda history list`, `oda history search <term>`, and `oda history stats` to review and analyse my past queries,
So that I can recall what I've run before, find relevant past queries by keyword, and understand my query patterns at a glance.

**Acceptance Criteria:**

**Given** `HistoryTracker` from Story 5.1 is available and the history file exists
**When** I run `oda history list`
**Then** a `rich` table is printed showing the most recent 20 entries (newest first) with columns: `id` (truncated), `timestamp`, `connection`, `sql` (truncated to 60 chars), `row_count`, `duration_ms`
**And** `oda history list --n <int>` overrides the default 20-entry limit
**And** when I run `oda history search <term>`, entries whose `sql` or `question` field contains `<term>` (case-insensitive) are printed in the same table format
**And** when I run `oda history stats`, a summary is printed: total queries, queries per connection, average duration_ms, most-queried tables (top 5), error rate (% of entries with non-null error)
**And** if the history file does not exist or is empty, all three commands print "No history found." and exit 0
**And** unit tests cover: list truncation, search case-insensitivity, stats calculations, empty history message

### Story 5.3: Implement MemoryManager — Curated Knowledge Files

As a developer,
I want a `MemoryManager` class that manages a flat directory of curated markdown knowledge files with YAML frontmatter,
So that users and AI agents can store and retrieve reusable query patterns, business context, corrections, and data quality notes.

**Acceptance Criteria:**

**Given** the memory directory is configured (default: `./memory/`)
**When** `MemoryManager.add(title, content, category)` is called
**Then** a new markdown file is created in the memory directory named `<slugified-title>.md`
**And** the file has YAML frontmatter with fields: `title`, `category` (one of: query_pattern, business_context, correction, data_quality), `created_at` (ISO-8601), `tags` (list, default empty)
**And** the file body contains the provided `content` as markdown
**And** `MemoryManager.list_entries()` returns a list of dicts with frontmatter fields for all `.md` files in the memory directory
**And** `MemoryManager.search(term)` returns entries whose `title`, `content`, or `tags` contain `<term>` (case-insensitive), loading each file's body only when matched
**And** the memory directory is created automatically if it does not exist
**And** unit tests cover: add + list round-trip, search matching and non-matching, invalid category rejection, slug collision handling (using tmp_path)

### Story 5.4: Implement `oda memory add`, `list`, and `search` Commands

As a user,
I want to run `oda memory add`, `oda memory list`, and `oda memory search <term>` to curate and retrieve my knowledge base,
So that I can build up a library of reusable business context that the AI agent draws on for better query generation.

**Acceptance Criteria:**

**Given** `MemoryManager` from Story 5.3 is available
**When** I run `oda memory add`
**Then** the CLI prompts interactively for: `title`, `category` (choice menu: query_pattern/business_context/correction/data_quality), and `content` (multi-line input, terminated by Ctrl-D or a sentinel line)
**And** the memory file is created and the CLI prints: `✓ Memory saved to memory/<slug>.md`
**And** `oda memory add --title "..." --category query_pattern --content "..."` supports non-interactive mode via flags
**And** when I run `oda memory list`, a `rich` table is printed with columns: `title`, `category`, `created_at`, `tags`
**And** when I run `oda memory search <term>`, matching entries are printed in the same table format with the matched field highlighted
**And** if the memory directory is empty, `oda memory list` prints "No memory entries found." and exits 0
**And** unit tests cover: interactive add simulation, list output format, search highlighting, empty memory message

---

## Epic 6: Golden SQL Evals & IDE Agent Refinement

Users can run a dialect-aware regression test suite of golden SQL queries to validate AI agent quality over time, and get a fully refined OpenCode rules file with complete command templates and self-healing guidance.

### Story 6.1: Implement Golden Queries Data Format and EvalRunner Core

As a developer,
I want a `golden_queries.yaml` format and an `EvalRunner` class that loads and filters golden SQL queries by active dialect,
So that the regression suite can be maintained in a single file and run only the queries relevant to the currently connected database type.

**Acceptance Criteria:**

**Given** a `golden_queries.yaml` file exists at `./evals/golden_queries.yaml`
**When** `EvalRunner.load(path)` is called
**Then** each entry is parsed with required fields: `id` (`{domain}-{sequence}` format e.g. `sales-001`), `question`, `sql`, `dialects` (list[str]: one or more of `postgresql`, `mysql`, `sqlite`), `active` (bool, default `true`)
**And** `EvalRunner.filter_for_dialect(db_type)` returns only entries where `db_type` is in the entry's `dialects` list and `active: true`
**And** entries with `active: false` are silently skipped — IDs are never reused
**And** `EvalRunner.run(entries, adapter, query_engine)` executes each SQL via `QueryEngine`, captures `QueryResult`, and returns a list of `EvalResult` dicts with fields: `id`, `question`, `sql`, `passed` (bool), `row_count`, `duration_ms`, `error`
**And** a query is considered `passed` if it executes without error and returns at least one row (configurable via `min_rows` param, default 1)
**And** unit tests cover: YAML parsing, dialect filtering, active filtering, pass/fail determination (using `sqlite_db` fixture)

### Story 6.2: Implement `oda eval run` and `oda eval results` Commands

As a user,
I want to run `oda eval run` to execute my golden query suite and `oda eval results` to review the latest run output,
So that I can validate that my AI agent is still generating correct SQL after schema changes or agent updates.

**Acceptance Criteria:**

**Given** `EvalRunner` from Story 6.1 is available, an active connection is set, and `golden_queries.yaml` exists
**When** I run `oda eval run`
**Then** `EvalRunner` filters golden queries for the active dialect, executes each via `QueryEngine`, and writes results to `./evals/results/latest.json` (JSON array of `EvalResult` dicts)
**And** a `rich` summary table is printed showing: `id`, `question` (truncated), `passed` (✓/✗), `row_count`, `duration_ms`, `error` (truncated)
**And** the final line prints: `Passed: X / Y` where X is passing count and Y is total run
**And** `oda eval run` exits with code `1` if any query fails (enabling CI integration)
**And** when I run `oda eval results`, the contents of `./evals/results/latest.json` are printed in the same rich table format
**And** if no results file exists, `oda eval results` prints "No eval results found. Run 'oda eval run' first." and exits 0
**And** unit tests cover: results file written correctly, exit code on failure, empty results message, pass/fail summary counts

### Story 6.3: Implement `oda eval add` Command

As a user,
I want to run `oda eval add` to add a new golden query to my eval suite from the command line,
So that I can capture known-good queries as regression tests without manually editing YAML files.

**Acceptance Criteria:**

**Given** `golden_queries.yaml` exists (or is to be created) at `./evals/golden_queries.yaml`
**When** I run `oda eval add`
**Then** the CLI prompts interactively for: `domain` (e.g. `sales`), `question` (natural language), `sql` (the golden SQL), and `dialects` (multi-select: postgresql/mysql/sqlite)
**And** a new entry is appended to `golden_queries.yaml` with: `id` auto-generated as `{domain}-{sequence}` (sequence = next unused number in that domain, zero-padded to 3 digits), `active: true`, and all prompted fields
**And** `oda eval add --id sales-005 --question "..." --sql "..." --dialects postgresql sqlite` supports non-interactive mode via flags
**And** if the generated or provided `id` already exists in `golden_queries.yaml`, the command aborts with an error: "ID already exists. IDs are permanent."
**And** if `golden_queries.yaml` does not exist, it is created with a valid YAML header comment
**And** unit tests cover: ID auto-generation sequencing, duplicate ID rejection, non-interactive mode, file creation on first add

### Story 6.4: Refine OpenCode Rules File with Full Command Templates

As a user,
I want the generated `.opencode/rules/data-agent.md` to contain complete, ready-to-use command templates for all `oda` commands with self-healing guidance,
So that my AI coding agent has a comprehensive, always-current reference that enables it to generate correct `oda` commands and debug queries autonomously.

**Acceptance Criteria:**

**Given** the OpenCode rules template at `src/open_data_agent/templates/data-agent.md.tmpl` (initially created in Story 3.6 with basic connection info)
**When** this story updates the template to its final form
**Then** the template's 6 blocks contain:
  - **Block 1 — Connection context:** `{{connection_name}}`, `{{db_type}}`, `{{db_host}}`, `{{db_name}}`, `{{generated_at}}`
  - **Block 2 — Schema exploration commands:** full syntax for `oda schemas`, `oda tables`, `oda describe`, `oda sample`, `oda profile` with examples
  - **Block 3 — Query execution commands:** full syntax for `oda query` including `--strict` flag and LIMIT behaviour
  - **Block 4 — Docs management commands:** full syntax for `oda docs generate` (with `--skip-existing`, `--enrich`) and `oda docs status`
  - **Block 5 — Memory commands:** full syntax for `oda memory add`, `list`, `search` with usage guidance
  - **Block 6 — Self-healing guidance:** step-by-step instructions for zero-row diagnostics, stale docs resolution, and eval run workflow
**And** the rendered file is identical in structure to the template with all 5 dynamic placeholders substituted on `oda connect`
**And** `.opencode/rules/data-agent.md` remains gitignored; the `.tmpl` source remains committed
**And** the README is updated to document the Cursor equivalent configuration (a `cursor.rules` or `.cursorrules` section pointing to the same rendered content)
**And** unit tests cover: all 6 blocks present in rendered output, all 5 placeholders substituted, no unresolved `{{` tokens remaining
