---
stepsCompleted: [1, 2, 3, 4, 5, 6]
inputDocuments:
  - '_bmad-output/planning-artifacts/architecture.md'
  - '_bmad-output/planning-artifacts/epics.md'
---

# Implementation Readiness Assessment Report

**Date:** 2026-03-09
**Project:** open-data-agent

## Document Inventory

| Document Type | File | Status |
|---------------|------|--------|
| PRD | — | ⚠️ Not found |
| Architecture | `_bmad-output/planning-artifacts/architecture.md` | ✅ Found |
| Epics & Stories | `_bmad-output/planning-artifacts/epics.md` | ✅ Found |
| UX Design | — | ℹ️ Not applicable (no UI) |

## PRD Analysis

**Note:** No separate PRD document exists. Requirements were authored directly in the Architecture document and extracted into `epics.md`. The Requirements Inventory in `epics.md` serves as the authoritative requirements source.

### Functional Requirements

FR1: Multi-database connectivity — support PostgreSQL, MySQL, and SQLite via a unified DialectAdapter interface; one database active at a time, switchable via configuration
FR2: Knowledge Layer — auto-generate schema documentation from DB introspection in a uniform hierarchical markdown format with _index.md at catalog, schema, and table levels
FR3: Memory Layer — manage curated markdown files for query patterns, business context, corrections, and data quality notes; support search, add, and list operations
FR4: Tools/CLI Layer — Python CLI entry point `oda` covering connection management, schema exploration, query execution, doc generation, memory management, history tracking, and evals
FR5: History Layer — auto-log every executed query to a JSONL file with metadata; support list, search, and stats commands
FR6: Evals Layer — golden SQL regression framework with dialect-aware query sets; eval runner filters by active connection type; support run, results, and add commands
FR7: Agent Configuration — OpenCode-first rules file rendered from a 6-block template on `oda connect`; template substitutes 5 placeholders
FR8: SQL Dialect Adaptation — DialectAdapter ABC with PostgreSQLAdapter, MySQLAdapter, SQLiteAdapter subclasses; auto-adapt all dialect-specific methods
FR9: Query Safety — read-only whitelist enforcement; dialect-aware dangerous pattern detection; default 1,000-row LIMIT; 10,000-row hard ceiling; 30-second timeout; --strict mode
FR10: Secure Credential Management — named connections stored in ~/.config with atomic chmod 600 write; active connection state file; hidden password input
FR11: First-Run Onboarding — `oda init` creates config directory structure with defaults and next-steps guide
FR12: Self-Healing Diagnostics — DiagnosticEngine produces structured diagnostic output to stderr when query returns zero rows or unexpected results

**Total FRs: 12**

### Non-Functional Requirements

NFR1: Security — no plaintext credentials in project directory; 0o600 permissions; DSNs sanitised before logging; hidden password input; history warns on hardcoded secrets
NFR2: Portability — local execution only; works on macOS, Linux, Windows; atomic cross-platform credential write
NFR3: Extensibility — DialectAdapter ABC plugin pattern; new DB adapters added without modifying core logic; __all__ in every module
NFR4: Consistency — schema docs visually identical across all supported databases; NormalizedColumn normalises all introspection results
NFR5: Safety — hard read-only enforcement with dialect-aware dangerous pattern detection; SafetyChecker runs before every query; no exceptions
NFR6: IDE-agnosticism — OpenCode primary for v1; generated rules file is gitignored; template committed; README documents Cursor equivalent
NFR7: Testability — all unit tests use in-memory SQLite with standard fixture schema; integration tests gated behind @pytest.mark.integration; docker-compose.yml for live PG + MySQL
NFR8: Code Quality — type annotations mandatory on all function signatures; ruff for lint + format; py.typed marker; __all__ in every module

**Total NFRs: 8**

### Additional Requirements (from Architecture)

- uv project initialisation with specific dependency versions
- src/ layout with pyproject.toml entry point
- config.py with 6-field Config dataclass and merge order
- DialectAdapter build order: SQLite → PostgreSQL → MySQL
- Shared dataclasses defined before all consumers
- Exception hierarchy in exceptions.py
- validate_path_component() for filesystem path safety
- GitHub Actions CI (ruff + pytest unit only)
- Golden query ID format {domain}-{sequence}, active: false deprecation
- Security threat model: trusts local user filesystem

## Epic Coverage Validation

### Coverage Matrix

| FR | Requirement Summary | Epic Coverage | Stories | Status |
|----|-------------------|---------------|---------|--------|
| FR1 | Multi-database connectivity via unified DialectAdapter | Epic 2 | 2.1, 2.2 | ✅ Covered |
| FR2 | Knowledge Layer — hierarchical markdown schema docs | Epic 3 | 3.4, 3.5 | ✅ Covered |
| FR3 | Memory Layer — curated markdown knowledge files | Epic 5 | 5.3, 5.4 | ✅ Covered |
| FR4 | CLI `oda` entry point + all command groups | Epics 1–6 | 1.4, 2.4, 2.5, 3.2, 3.3, 3.5, 4.5, 5.2, 5.4, 6.2, 6.3 | ✅ Covered |
| FR5 | History Layer — JSONL query log with metadata | Epic 5 | 5.1, 5.2 | ✅ Covered |
| FR6 | Evals Layer — golden SQL regression framework | Epic 6 | 6.1, 6.2, 6.3 | ✅ Covered |
| FR7 | Agent Configuration — OpenCode rules file from template | Epics 3+6 | 3.6, 6.4 | ✅ Covered |
| FR8 | SQL Dialect Adaptation — DialectAdapter ABC + subclasses | Epic 2 | 2.1, 2.2 | ✅ Covered |
| FR9 | Query Safety — whitelist, LIMIT, timeout, --strict | Epic 4 | 4.1, 4.2, 4.3 | ✅ Covered |
| FR10 | Secure Credential Management — atomic 0o600 write | Epic 2 | 2.3, 2.4, 2.5 | ✅ Covered |
| FR11 | First-Run Onboarding — `oda init` | Epic 1 | 1.4 | ✅ Covered |
| FR12 | Self-Healing Diagnostics — DiagnosticEngine | Epic 4 | 4.4, 4.5 | ✅ Covered |

### Missing Requirements

**None identified.** All 12 FRs have traceable coverage in epics and stories.

### Coverage Statistics

- Total FRs: 12
- FRs covered in epics: 12
- Coverage percentage: **100%**
- Total NFRs: 8 — all addressed across Epics 1–4 (see NFR Coverage Map in epics.md)

## UX Alignment Assessment

### UX Document Status

Not Found — intentionally absent.

### Assessment

`open-data-agent` is a **CLI-only tool** with no web or mobile UI. Review of the Architecture document confirms:
- All user interaction is via the `oda` CLI (Click-based)
- Output is rendered via `rich` tables to the terminal
- No browser, frontend framework, or mobile component is mentioned anywhere
- NFR6 addresses IDE-agnosticism (OpenCode/Cursor rules file) — this is developer tooling, not a UI

**Conclusion:** No UX document is required or implied. This is not a gap.

### Alignment Issues

None.

### Warnings

None.

## Epic Quality Review

### A. User Value Focus Check

| Epic | Title | User-Centric? | Verdict |
|------|-------|--------------|---------|
| Epic 1 | Project Foundation & First-Run Experience | Borderline — "foundation" is technical, but goal is "users can install and run `oda init`" — user outcome stated | ✅ Pass |
| Epic 2 | Database Connectivity & Credential Management | ✅ User can add, test, switch connections safely | ✅ Pass |
| Epic 3 | Schema Exploration & Documentation Generation | ✅ User can explore DB structure and generate data catalog | ✅ Pass |
| Epic 4 | Safe Query Execution | ✅ User can execute SQL safely with diagnostics | ✅ Pass |
| Epic 5 | Query History & Memory Layer | ✅ User can review history and curate knowledge | ✅ Pass |
| Epic 6 | Golden SQL Evals & IDE Agent Refinement | ✅ User can validate AI agent quality over time | ✅ Pass |

**Note on Epic 1:** For a developer tooling project (CLI, no end-users), "Project Foundation" is a legitimate first epic. The goal statement correctly describes the user outcome (developer installing and initialising `oda`). This is acceptable for a greenfield CLI project. No violation.

---

### B. Epic Independence Validation

| Check | Result |
|-------|--------|
| Epic 1 stands alone | ✅ — Pure scaffold, no upstream dependencies |
| Epic 2 uses only Epic 1 output | ✅ — Requires shared dataclasses (Story 1.2) and scaffold (Story 1.1) only |
| Epic 3 uses only Epics 1+2 output | ✅ — Requires DialectAdapter (Epic 2) for SchemaInspector |
| Epic 4 uses only Epics 1+2 output | ✅ — Requires DialectAdapter (Epic 2) for QueryEngine; independent of Epic 3 |
| Epic 5 uses only Epics 1+4 output | ✅ — HistoryTracker wires into oda query (Epic 4); Memory is standalone |
| Epic 6 uses only Epics 1+4 output | ✅ — EvalRunner uses QueryEngine (Epic 4); independent of Epics 3, 5 |
| No circular dependencies | ✅ — Flow is strictly 1→2→(3,4)→(5,6) |
| No epic requires a later epic | ✅ — Confirmed |

---

### C. Story Sizing Validation

All 29 stories reviewed. Key findings:

| Story | Assessment | Verdict |
|-------|-----------|---------|
| 1.1 — Initialise Project Scaffold | Well-scoped: uv init + deps + entry point + CI. Single dev session. | ✅ |
| 1.2 — Shared Dataclasses + Exceptions | Well-scoped: models.py + exceptions.py. Pure definition work. | ✅ |
| 1.3 — config.py with Merge Logic | Well-scoped: single module with clear inputs/outputs. | ✅ |
| 1.4 — `oda init` Command | Well-scoped: one CLI command with idempotency. | ✅ |
| 1.5 — Test Infrastructure | Well-scoped: conftest + fixtures + docker-compose + pytest config. Slightly broad but cohesive. | ✅ |
| 2.1 — DialectAdapter ABC + SQLiteAdapter | Well-scoped: ABC definition + one concrete implementation. | ✅ |
| 2.2 — PostgreSQL + MySQL Adapters | Well-scoped: two adapters sharing proven interface. | ✅ |
| 2.3 — Secure Credential Storage | Well-scoped: ConnectionManager + atomic write + sanitise. | ✅ |
| 2.4 — `oda connections` Commands | Well-scoped: 4 subcommands, all share same ConnectionManager. | ✅ |
| 2.5 — `oda connect` Active Connection | Well-scoped: single command + state file pattern. | ✅ |
| 3.1 — SchemaInspector | Well-scoped: single class wrapping DialectAdapter introspection. | ✅ |
| 3.2 — `oda schemas` + `oda tables` | Well-scoped: 2 read-only display commands. | ✅ |
| 3.3 — `oda describe` + `oda sample` + `oda profile` | 3 commands in one story — slightly broad but all read from SchemaInspector with no cross-dependencies. Acceptable. | ⚠️ Minor |
| 3.4 — DocGenerator | Well-scoped: single class writing markdown files. | ✅ |
| 3.5 — `oda docs generate` + `oda docs status` | 2 closely related commands sharing DocGenerator. Acceptable grouping. | ✅ |
| 3.6 — OpenCode Rules Render on Connect | Well-scoped: template substitution + file write. | ✅ |
| 4.1 — SafetyChecker | Well-scoped: single validation class. | ✅ |
| 4.2 — QueryEngine LIMIT + Timeout | Well-scoped: single execution class wrapping SafetyChecker. | ✅ |
| 4.3 — `--strict` Mode + Staleness Guard | Well-scoped: guard logic + config flag. | ✅ |
| 4.4 — DiagnosticEngine | Well-scoped: one diagnostic class invoked on zero-row results. | ✅ |
| 4.5 — `oda query` + History Auto-Log | Well-scoped: wires existing components into one CLI command. | ✅ |
| 5.1 — HistoryTracker JSONL | Well-scoped: one class, append + lazy-iterate. | ✅ |
| 5.2 — `oda history` Commands | Well-scoped: 3 read commands sharing HistoryTracker. | ✅ |
| 5.3 — MemoryManager | Well-scoped: one class managing flat markdown dir. | ✅ |
| 5.4 — `oda memory` Commands | Well-scoped: 3 commands sharing MemoryManager. | ✅ |
| 6.1 — EvalRunner Core + Data Format | Well-scoped: YAML format + filter + run logic. | ✅ |
| 6.2 — `oda eval run` + `oda eval results` | Well-scoped: run + read-back pair sharing EvalRunner. | ✅ |
| 6.3 — `oda eval add` Command | Well-scoped: single add command with ID generation. | ✅ |
| 6.4 — OpenCode Rules Full Refinement | Well-scoped: template enhancement + README update. | ✅ |

---

### D. Acceptance Criteria Review

All stories use Given/When/Then/And BDD format. Spot-checking for completeness and specificity:

| Check | Finding |
|-------|---------|
| Happy path covered | ✅ All stories cover the primary success path |
| Error conditions covered | ✅ Key error paths covered (e.g., missing connection, invalid name, SafetyError, TimeoutError) |
| Measurable/specific outcomes | ✅ Field counts, permission values (0o600), exit codes, exact CLI output strings all specified |
| Edge cases | ✅ Notable coverage: duplicate `oda init` (Story 1.4), LIMIT clamping (Story 4.2), strict mode with fresh vs stale docs (Story 4.3), duplicate eval ID rejection (Story 6.3) |
| Non-vague criteria | ✅ No vague criteria like "user can login" found — all ACs reference specific field names, values, or behaviours |
| Windows/cross-platform edge case | ⚠️ Minor — Story 2.3 mentions "skip permission check on Windows" but the mechanism for the skip is unspecified in the AC. This is minor and can be resolved during story preparation. |

---

### E. Dependency Analysis — Within-Epic Story Order

| Epic | Forward Dependency Check | Result |
|------|--------------------------|--------|
| Epic 1 | 1.1→1.2→1.3→1.4→1.5: each builds cleanly on prior | ✅ |
| Epic 2 | 2.1→2.2→2.3→2.4→2.5: ABC before adapters, manager before CLI | ✅ |
| Epic 3 | 3.1→3.2→3.3→3.4→3.5→3.6: inspector before commands before generator before CLI | ✅ |
| Epic 4 | 4.1→4.2→4.3→4.4→4.5: safety before engine before guard before diagnostics before CLI | ✅ |
| Epic 5 | 5.1→5.2→5.3→5.4: tracker before commands, manager before commands | ✅ |
| Epic 6 | 6.1→6.2→6.3→6.4: core before CLI before add before refinement | ✅ |

**⚠️ Cross-epic forward reference flagged in Story 4.5:**
> *"HistoryTracker (to be fully implemented in Epic 5)"*

Story 4.5 references a component (`HistoryTracker`) that is formally implemented in Epic 5. However, reviewing the AC carefully: Story 4.5 only requires that the query execution *logs to a JSONL file* — it doesn't depend on Epic 5's `oda history` CLI commands. The `HistoryTracker.append()` call is self-contained and can be implemented as a stub/minimal version within Story 4.5's scope. This is a **documentation clarity issue**, not a structural dependency violation. The parenthetical note should be clarified during story preparation to state: "HistoryTracker minimal implementation (append-only) included in this story; full iteration and CLI commands in Epic 5."

---

### F. Database / Entity Creation Timing

Not applicable — `open-data-agent` does not manage application database tables. It *reads* from user databases and writes to the local filesystem (YAML, JSONL, markdown). The architecture uses no ORM or application-side schema migrations. ✅

---

### G. Greenfield / Starter Template Check

- No starter template specified in Architecture — `uv init` is the scaffold method.
- Story 1.1 correctly covers project initialisation as the first story of Epic 1.
- CI/CD (GitHub Actions) is established in Story 1.1 — early and correct.
- Docker-compose for integration test infrastructure is in Story 1.5 — appropriate timing.

✅ All greenfield requirements properly sequenced.

---

### Best Practices Compliance Checklist

| Check | E1 | E2 | E3 | E4 | E5 | E6 |
|-------|----|----|----|----|----|----|
| Delivers user value | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Independently functional | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Stories appropriately sized | ✅ | ✅ | ⚠️ | ✅ | ✅ | ✅ |
| No forward dependencies | ✅ | ✅ | ✅ | ⚠️ | ✅ | ✅ |
| DB tables created when needed | N/A | N/A | N/A | N/A | N/A | N/A |
| Clear acceptance criteria | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| FR traceability maintained | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

---

### Quality Violation Summary

#### 🔴 Critical Violations
None.

#### 🟠 Major Issues
None.

#### 🟡 Minor Concerns

1. **Story 3.3 — Slight breadth:** Groups `oda describe`, `oda sample`, `oda profile` into one story. All share SchemaInspector with no internal dependencies — acceptable grouping, but a dev agent could reasonably split it. No action required; flag for story preparation review.

2. **Story 4.5 — Documentation ambiguity:** The parenthetical "(to be fully implemented in Epic 5)" regarding `HistoryTracker` could mislead a dev agent into thinking they cannot complete Story 4.5. **Recommended fix during story preparation:** Clarify that `HistoryTracker.append()` is implemented minimally within Story 4.5, with full `iter_entries()` and CLI commands deferred to Epic 5.

3. **Story 2.3 — Windows permission skip mechanism:** AC states "skip on Windows" without specifying how (e.g., `sys.platform` check, `pytest.mark.skipif`). Minor — resolved during story preparation.

#### Overall Quality Rating: 🟢 HIGH — Ready for Implementation

---

## Summary and Recommendations

### Overall Readiness Status

# ✅ READY FOR IMPLEMENTATION

### Critical Issues Requiring Immediate Action

**None.** No critical or major violations were found.

### Minor Items to Address During Story Preparation

The following 3 minor concerns should be addressed when the Scrum Master prepares each story (not blockers for starting implementation):

1. **Story 4.5 — HistoryTracker wording clarification**
   - **Action:** During `Create Story` for Story 4.5, add a dev note: *"Implement `HistoryTracker` as a minimal append-only class within this story. Full `iter_entries()` iteration and `oda history` CLI commands are deferred to Epic 5."*
   - **Why:** Prevents a dev agent from blocking on a perceived Epic 5 dependency.

2. **Story 3.3 — Optional story split consideration**
   - **Action:** During `Create Story` for Story 3.3, the SM may optionally split `oda profile` into its own story if profiling queries prove complex. The current grouping is acceptable as-is.
   - **Why:** Profile queries involve per-column stats across potentially wide tables — could expand in scope.

3. **Story 2.3 — Windows permission skip specificity**
   - **Action:** During `Create Story` for Story 2.3, add to AC: *"The 0o600 permission assertion uses `pytest.mark.skipif(sys.platform == 'win32', ...)`"*
   - **Why:** Makes the test implementation unambiguous for the dev agent.

### Recommended Next Steps

1. **Proceed to Sprint Planning** — Run `/bmad-bmm-sprint-planning` to generate the sprint plan. All 6 epics and 29 stories are ready to be sequenced into sprints.

2. **Carry minor notes into story preparation** — When the Scrum Master runs `Create Story` for Stories 4.5, 3.3, and 2.3, apply the clarifications above.

3. **Begin implementation with Epic 1** — Stories are correctly sequenced; Epic 1 establishes the full foundation for all subsequent epics.

### Assessment Statistics

| Category | Count |
|----------|-------|
| Documents assessed | 2 (Architecture + Epics) |
| FRs validated | 12 / 12 — 100% covered |
| NFRs validated | 8 / 8 — 100% addressed |
| Epics reviewed | 6 |
| Stories reviewed | 29 |
| 🔴 Critical violations | 0 |
| 🟠 Major issues | 0 |
| 🟡 Minor concerns | 3 |

### Final Note

This assessment identified **3 minor concerns** across **2 categories** (documentation clarity, story sizing). All are addressable during the story preparation phase and none block the start of implementation. The epics and stories are logically structured, requirements are fully traceable, dependencies flow correctly, and acceptance criteria are specific and testable.

**The open-data-agent project is cleared to proceed to Phase 4: Implementation.**

---
*Assessment completed: 2026-03-09 | Assessor: Implementation Readiness Workflow*
