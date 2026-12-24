---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-043
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-24
status: certified
goldfish_audit: specs/US-043-public-docs-sync.audit.3.md
drift_report: specs/US-043-public-docs-sync.drift.1.md
write_scope:
  - CHANGELOG.md
  - README.md
  - README.es.md
  - README.pt.md
  - docs/observability.md
  - docs/es/observability.md
  - docs/pt/observability.md
  - docs/executors.md
  - docs/es/executors.md
  - docs/pt/executors.md
  - docs/usage.md
  - docs/es/usage.md
  - docs/pt/usage.md
  - docs/architecture.md
  - docs/es/architecture.md
  - docs/pt/architecture.md
  - docs/context/00-overview.md
  - docs/context/01-dependency-map.md
  - docs/context/02-risk-register.md
  - tests/test_docs_sync.py
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_docs_sync.py tests/test_docs_links.py tests/test_status.py tests/test_context_docs_budget.py'
---

## 1. [M] User Story

**As a** Poseidon user or contributor reading the repository documentation
**I want** `CHANGELOG.md`, the trilingual `README*.md` files, the trilingual guides (`observability`, `executors`, `usage`, `architecture`), and the high-level context docs (`00-overview.md`, `01-dependency-map.md`, `02-risk-register.md`) synchronized with shipped capabilities through `US-042`
**so that** public and internal documentation reflects Antigravity flags, configurable CLI timeouts, fail-closed timeout adoption, opt-in CLI traces, audit evidence gates, and pre-turn bootstrapping

**Bounded context:** public documentation and context architecture overview (references: `docs/context/00-overview.md`, `docs/context/01-dependency-map.md`, `docs/context/02-risk-register.md`, `docs/context/cli.md`, `docs/context/orchestrator.md`, `docs/context/execution.md`, `docs/context/config.md`, `docs/context/shared_kernel.md`)

**Explicit out of scope:**
- Modifying any production Python source file under `src/poseidon/` or any `.meta-skills/*.md` file
- Bumping version numbers (`pyproject.toml`, `src/poseidon/version.py`, `uv.lock`) or adding any release heading newer than `## [4.7.0]`
- Modifying SVG diagrams under `docs/assets/diagrams/`, `.readmex/`, external websites (Apposters), or other guides (`quickstart`, `installation`, `workspace`, `known-limitations`)
- Modifying any existing test file under `tests/`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `CHANGELOG.md` and `pyproject.toml` | headings and `## [Unreleased]` bullets are parsed | the first `## ` heading in `CHANGELOG.md` is `## [Unreleased]`, the immediately following `## ` heading starts with `## [4.7.0]` (no intervening release heading), every ID `US-031` through `US-042` inclusive appears in a bullet line (`- **...`) inside `## [Unreleased]`, and `pyproject.toml` retains `version = "4.7.0"` |
| AC-2 | `README.md`, `README.es.md`, and `README.pt.md` | each locale README is parsed | each README contains `v4.7.0`, the three language switcher labels (`English`, `Español`, `Português`), and the verbatim tokens `POSEIDON_TRACE=1`, `--disable-slash-commands`, `cli_timeout_seconds`, `artifact_adopted_after_timeout`, `audit_round`, `drift_round`, and `write_scope`; `tests/test_docs_links.py` passes |
| AC-3 | `docs/observability.md`, `docs/es/observability.md`, and `docs/pt/observability.md` | each locale observability guide is parsed | each guide contains the verbatim tokens `POSEIDON_TRACE=1`, `.poseidon/traces/<run_id>.jsonl`, `[REDACTED]`, `256 KiB`, `step_count`, `llm_response`, and `artifact_adopted_after_timeout` |
| AC-4 | trilingual `executors.md`, `usage.md`, and `architecture.md` (en/es/pt) | each locale guide is parsed | `executors.md` contains `--disable-slash-commands`, `roles.<r>.timeout_seconds`, `cli_timeout_seconds`, `300.0`, and `artifact_adopted_after_timeout`; `usage.md` contains `cli_timeout_seconds`, `poseidon checks verify`, `POSEIDON_TRACE=1`, `audit=ok|missing|invalid`, `audit_round`, `drift_round`, `goldfish_audit`, and `write_scope`; `architecture.md` contains `Antigravity` both inside its `mermaid` fenced block and in its prose/table outside that block, plus `verify_audit_evidence`, `US-031`, `US-034`, `US-041`, `CONTEXT_DOC_PATTERN`, and `MAX_BOOTSTRAPPED_SCOPE_FILES` |
| AC-5 | `docs/context/00-overview.md`, `01-dependency-map.md`, `02-risk-register.md`, and `tests/test_docs_sync.py` | `test_command` runs | `00-overview.md` lists `goldfish_contract.py`, `evidence.py`, `checks.py` under `shared_kernel`, `scope_gate.py` under `orchestrator`, and `snapshots.py` under `cli`; `01-dependency-map.md` lists `.poseidon/traces/<run_id>.jsonl`, `.poseidon/evidence/`, and `.poseidon/scope-gate/` under `## Data stores` and references `goldfish_contract`, `scope_gate`, `evidence`, `checks`, `snapshots`; `02-risk-register.md` appends 5-column rows `R12` (`shared_kernel`, `POSEIDON_TRACE`, `low`), `R13` (`execution`, `cli_timeout_seconds`, `low`), and `R14` (`orchestrator`, `artifact_adopted_after_timeout`, `low`); `tests/test_docs_sync.py` asserts AC-1..AC-5 and `test_command` passes all four suites |

## 3. [M] Interface Contracts

### 3.1 Input contract

- Target files: the 19 markdown files and 1 new test file (`tests/test_docs_sync.py`) enumerated in `write_scope`; read-only verification inputs: `pyproject.toml`, `tests/test_docs_links.py`, `tests/test_status.py`, `tests/test_context_docs_budget.py`.
- Verbatim technical identifiers preserved across all three locales (`en`, `es`, `pt`): `POSEIDON_TRACE=1`, `.poseidon/traces/<run_id>.jsonl`, `[REDACTED]`, `256 KiB`, `step_count`, `llm_response`, `artifact_adopted_after_timeout`, `--disable-slash-commands`, `roles.<r>.timeout_seconds`, `cli_timeout_seconds`, `300.0`, `poseidon checks verify`, `audit=ok|missing|invalid`, `audit_round`, `drift_round`, `goldfish_audit`, `write_scope`, `Antigravity`, `verify_audit_evidence`, `CONTEXT_DOC_PATTERN`, `MAX_BOOTSTRAPPED_SCOPE_FILES`, `US-031`, `US-034`, `US-041`.
- `CHANGELOG.md` `## [Unreleased]` covers `US-031`..`US-042`; `docs/context/02-risk-register.md` table schema `| ID | Context | Risk | Evidence | Severity |` appends `R12`, `R13`, `R14`.

### 3.2 Output contract / side effects

- Documentation-only edits plus `tests/test_docs_sync.py`; zero changes to `src/poseidon/`, `.meta-skills/`, SVGs, `pyproject.toml`, or existing tests.
- All relative links, diagram embeds, and TUI embeds continue passing `tests/test_docs_links.py`, `tests/test_status.py`, and `tests/test_context_docs_budget.py`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Verifies `CHANGELOG.md` starts with `## [Unreleased]` followed immediately by `## [4.7.0]`, has `- **...` bullets for every `US-031`..`US-042`, and `pyproject.toml` has `version = "4.7.0"` |
| T-2 | AC-2 | unit | Verifies `README.md`, `README.es.md`, and `README.pt.md` each contain `v4.7.0`, switcher labels (`English`, `Español`, `Português`), `POSEIDON_TRACE=1`, `--disable-slash-commands`, `cli_timeout_seconds`, `artifact_adopted_after_timeout`, `audit_round`, `drift_round`, and `write_scope`, and `test_docs_links.py` passes |
| T-3 | AC-3 | unit | Verifies `docs/{,es/,pt/}observability.md` each contain `POSEIDON_TRACE=1`, `.poseidon/traces/<run_id>.jsonl`, `[REDACTED]`, `256 KiB`, `step_count`, `llm_response`, and `artifact_adopted_after_timeout` |
| T-4 | AC-4 | unit | Verifies trilingual `executors.md`, `usage.md`, and `architecture.md` each contain all AC-4 verbatim tokens, including `Antigravity` both inside and outside the `mermaid` fenced block of `architecture.md`, plus `CONTEXT_DOC_PATTERN` and `MAX_BOOTSTRAPPED_SCOPE_FILES` |
| T-5 | AC-5 | unit/regression | Verifies `00-overview.md` (bounded-context module placement), `01-dependency-map.md`, and `02-risk-register.md` (`R12`, `R13`, `R14` 5-column rows) match AC-5, and `test_command` passes all four suites |

**Expected initial state:** T-1..T-5 **RED** (`FAIL`) before documentation updates.

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Section 1 has As-a/I-want/So-that format | [x] |
| G2 | Out-of-scope list is non-empty | [x] |
| G3 | 3-7 acceptance criteria, all testable | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Section 3 is complete with all required signatures | [x] |
| G6 | Total file <= max_lines (200) | [x] |
| G7 | No sections added or reordered | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-043
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-24
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
