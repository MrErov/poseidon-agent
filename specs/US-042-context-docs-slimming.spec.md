---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 1500-3000
max_lines: 200
us_id: US-042
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-24
status: certified
goldfish_audit: specs/US-042-context-docs-slimming.audit.2.md
drift_report: specs/US-042-context-docs-slimming.drift.1.md
write_scope:
  - docs/context/cli.md
  - docs/context/orchestrator.md
  - docs/context/shared_kernel.md
  - tests/test_context_docs_budget.py
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_audit_evidence_gate.py tests/test_odd_drift_audit_gates.py tests/test_checks.py tests/test_metrics.py tests/test_status.py tests/test_scope_gate.py tests/test_tdd_evidence.py tests/test_cli_traces.py tests/test_timeout_resilience.py tests/test_preturn_bootstrapping.py'
---

## 1. [M] User Story

**As a** Poseidon operator whose Phase 1b and Phase 4 prompts load referenced `docs/context/*.md` files
**I want** `docs/context/cli.md`, `docs/context/orchestrator.md`, and `docs/context/shared_kernel.md` slimmed into concise living contracts (each `<= 5500` characters) without losing their standard section structure or any contract literal asserted by existing tests
**so that** pre-turn bootstrapped prompts and manual context loads consume ~65% fewer input tokens while keeping all behavioral contracts and regression tests green

**Bounded context:** `cli`, `orchestrator`, and `shared_kernel` documentation (references: `docs/context/cli.md`, `docs/context/orchestrator.md`, `docs/context/shared_kernel.md`)

**Explicit out of scope:**
- Modifying any production Python source files under `src/poseidon/` or any `.meta-skills/*.md` files
- Slimming other context docs (`config.md`, `execution.md`, `prompt.md`, `state_machine.md`, `artifacts.md`) or user-facing guides (`README*.md`, `docs/architecture*.md`)
- Altering existing test assertions in any existing test file
- Adding new dependencies or CLI commands

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `docs/context/cli.md`, `docs/context/orchestrator.md`, and `docs/context/shared_kernel.md` after slimming | `Path.read_text(encoding="utf-8")` character counts are measured (universal newlines normalized by Python) | each of the three files has `1000 <= len(text) <= 5500` characters (combined `<= 16500` characters) |
| AC-2 | the three slimmed context docs | markdown headings are inspected | each file starts with `# CONTEXT: <name>`, contains exact `## ` headings matching the eight standard sections in order (`## Purpose`, `## Responsibilities`, `## Public interface`, `## Dependencies`, `## Persistence / State`, `## Commands`, `## Gotchas / Observed tech debt`, `## Last updated`), and has `2026-12-24 (US-042)` under `## Last updated` |
| AC-3 | the three slimmed context docs | living contract content is checked | every enumerated contract literal remains intact: `cli.md` (`US-036`, `tdd_evidence_path`, `--scope-gate`, `audit=ok|missing|invalid`, `--test-command`, `--allow-unverified-tdd`), `orchestrator.md` (`US-029`, `US-031`, `verify_audit_evidence`, `historical`, `US-034`, `_ODD_GATE_STATUSES`, `_DRIFT_GATE_STATUSES`, `scope_gate`, `evidence_mode`, `tdd_evidence`, `US-039`, `POSEIDON_TRACE`, `step_count`, `US-040`, `artifact_adopted_after_timeout`, `US-041`, `CONTEXT_DOC_PATTERN`, `MAX_BOOTSTRAPPED_SCOPE_FILES`, `--context`), and `shared_kernel.md` (`US-036`, `tdd_evidence_path`, `US-039`, `POSEIDON_TRACE`, `step_count`, plus exactly one line starting with `- **metrics.py**:` containing `US-038`, `ArtifactSaveError`, `ArtifactValidationError`, and `INVALID_ARTIFACTS`) |
| AC-4 | `tests/test_context_docs_budget.py` and the eleven existing regression suites | `test_command` runs | `tests/test_context_docs_budget.py` enforces AC-1..AC-3 deterministically, and all eleven existing suites (`test_docs_links`, `test_audit_evidence_gate`, `test_odd_drift_audit_gates`, `test_checks`, `test_metrics`, `test_status`, `test_scope_gate`, `test_tdd_evidence`, `test_cli_traces`, `test_timeout_resilience`, `test_preturn_bootstrapping`) pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- Target files (exact set): `docs/context/cli.md`, `docs/context/orchestrator.md`, `docs/context/shared_kernel.md`.
- Budget constant in `tests/test_context_docs_budget.py`: `MAX_CONTEXT_DOC_CHARS = 5500`, `MIN_CONTEXT_DOC_CHARS = 1000`.
- Required ordered section headings in each target file:
  1. `## Purpose`
  2. `## Responsibilities`
  3. `## Public interface`
  4. `## Dependencies`
  5. `## Persistence / State`
  6. `## Commands`
  7. `## Gotchas / Observed tech debt`
  8. `## Last updated`

### 3.2 Output contract / side effects

- No runtime code behavior changes; no files outside `write_scope` are modified.
- Each of the three target context docs is `1000 <= len(text) <= 5500` characters, valid UTF-8, with all 8 ordered sections and `2026-12-24 (US-042)` under `## Last updated`.
- `tests/test_context_docs_budget.py` guards against future unbounded growth of these three context docs and verifies section structure and contract literals.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Each of `cli.md`, `orchestrator.md`, and `shared_kernel.md` is UTF-8 readable with `1000 <= len(text) <= 5500` characters |
| T-2 | AC-2 | unit | Each of the three docs has its `# CONTEXT: <name>` title, all eight standard `## ` sections in exact order, and `2026-12-24 (US-042)` under `## Last updated` |
| T-3 | AC-3 | unit | All required contract literals (including the single `- **metrics.py**:` line in `shared_kernel.md`) are present in the slimmed docs |
| T-4 | AC-4 | regression | `test_command` runs `tests/test_context_docs_budget.py` alongside `test_docs_links`, `test_audit_evidence_gate`, `test_odd_drift_audit_gates`, `test_checks`, `test_metrics`, `test_status`, `test_scope_gate`, `test_tdd_evidence`, `test_cli_traces`, `test_timeout_resilience`, and `test_preturn_bootstrapping`, all passing |

**Expected initial state:** T-1 and T-2 (`2026-12-24 (US-042)`) **RED** (`FAIL`) before slimming.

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

- `us_id`: US-042
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-24
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
