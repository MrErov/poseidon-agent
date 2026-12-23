---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-034
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-034-odd-drift-audit-gates.audit.1.md
drift_report: specs/US-034-odd-drift-audit-gates.drift.1.md
write_scope:
  - src/poseidon/core.py
  - src/poseidon/spec_state_machine.py
  - tests/test_odd_drift_audit_gates.py
  - tests/test_core.py
  - tests/test_phase_state_validation.py
  - tests/test_artifact_contract.py
  - docs/context/orchestrator.md
  - docs/context/state_machine.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_odd_drift_audit_gates.py'
---

## 1. [M] User Story

**As a** Poseidon orchestrator
**I want** Phases 3 (`odd`) and 4 (`drift`) to enforce the fail-closed Goldfish audit evidence gate before reading phase files, calling any model, or saving artifacts
**so that** hand-edited `approved`, `implemented`, or `observed` statuses cannot bypass Goldfish audit verification in later lifecycle phases

**Bounded context:** `orchestrator` and `state_machine` (references: `docs/context/orchestrator.md`, `docs/context/state_machine.md`)

**Explicit out of scope:**
- Changing `SpecStateMachine.validate_gate` signature or `_ALLOWED_GATE_STATUSES` in `src/poseidon/types.py`
- Changing `verify_audit_evidence`, `_atomic_write`, `_set_frontmatter_field`, or `get_working_dir()` usage (covered by US-035)
- Changing `demo.py`, `status.py`, `artifact_contract.py`, `config.yaml`, dependencies, or docs outside `docs/context/orchestrator.md` and `docs/context/state_machine.md`
- Adding new CLI flags, config keys, or new exception classes

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `_EVIDENCE_REQUIRED_STATUSES` in `src/poseidon/spec_state_machine.py` | `SpecStateMachine.validate_gate(spec_path, {"implemented", "observed"})` runs on a spec with `status: observed` | `observed` is in `_EVIDENCE_REQUIRED_STATUSES`; `validate_gate` calls `verify_audit_evidence`, returning `SpecStatus.OBSERVED` when valid and raising `GateError` with the exact US-031 prefix/detail when audit evidence is missing or invalid |
| AC-2 | a spec with status outside `{"approved", "implemented"}` (e.g. `draft`, `audited`, `observed`, `certified`) or invalid audit evidence at `approved`/`implemented` | `PhaseRunner.run("3", ...)` or `PhaseRunner.run("odd", ...)` runs | `validate_gate` runs with `_ODD_GATE_STATUSES = {"approved", "implemented"}` before `_ensure_file`, model call, session save, or artifact write; raises `GateError`, leaves spec bytes unchanged, writes no observation artifact, and makes zero completion calls |
| AC-3 | a spec with status outside `{"implemented", "observed"}` (e.g. `draft`, `audited`, `approved`, `certified`) or invalid audit evidence at `implemented`/`observed` | `PhaseRunner.run("4", ...)` or `PhaseRunner.run("drift", ...)` runs | `validate_gate` runs with `_DRIFT_GATE_STATUSES = {"implemented", "observed"}` before `_ensure_file`, model call, session save, or artifact write; raises `GateError`, leaves spec bytes unchanged, writes no drift artifact, and makes zero completion calls |
| AC-4 | valid historical Goldfish report referenced by `goldfish_audit` | `odd` runs at `approved`/`implemented` or `drift` runs at `implemented`/`observed` | gate passes and existing phase behavior executes normally (observation saved, `observed` or `certified` transition applied as before); Phase 2 gate (`_ALLOWED_GATE_STATUSES == {"audited", "approved", "implemented"}`), `validate_gate` signature, and `test_demo.py` remain unchanged |
| AC-5 | legacy tests in `tests/test_core.py`, `tests/test_phase_state_validation.py`, and `tests/test_artifact_contract.py` that run `odd`/`drift` on temp specs without audit reports | test suite and docs checks run | fixtures add valid reports via `tests.goldfish_fixtures.write_audit_report` without weakening original assertions; `test_illegal_state_transition_draft_to_certified_raises` asserts `GateError` with zero model calls while a direct `SpecStateMachine.transition` test preserves `IllegalTransitionError` for `draft -> certified`; `docs/context/orchestrator.md` and `docs/context/state_machine.md` document the Phase 3/4 gates while keeping `US-031`, `verify_audit_evidence`, and `historical` |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/spec_state_machine.py`:
  - `_EVIDENCE_REQUIRED_STATUSES: frozenset[str] = frozenset({"audited", "approved", "implemented", "observed"})`.
  - `SpecStateMachine.validate_gate(self, spec_path: str | None, allowed_statuses: set[str]) -> SpecStatus` keeps its exact signature and error messages from US-031.
- `src/poseidon/core.py`:
  - `_ODD_GATE_STATUSES: set[str] = {"approved", "implemented"}`
  - `_DRIFT_GATE_STATUSES: set[str] = {"implemented", "observed"}`
  - `_ALLOWED_GATE_STATUSES` imported from `poseidon.types` remains `{"audited", "approved", "implemented"}` for `phase_kind == "tdd"`.
- In `PhaseRunner._run_phase`, immediately after resolving `phase_kind`:
  - `phase_kind == "tdd"` calls `self.state_machine.validate_gate(spec_path, _ALLOWED_GATE_STATUSES)`.
  - `phase_kind == "odd"` calls `self.state_machine.validate_gate(spec_path, _ODD_GATE_STATUSES)`.
  - `phase_kind == "drift"` calls `self.state_machine.validate_gate(spec_path, _DRIFT_GATE_STATUSES)`.

### 3.2 Output contract / side effects

- All three gates run before `_ensure_file`, cold-memory/spec reads, model invocation, session creation, or artifact writes.
- Gate failure raises existing `GateError` (CLI exit 1) with no files written and spec bytes unchanged; manifest records error status via existing `PhaseRunner.run` handler.
- Existing `SpecStateMachine.transition` validation (`draft -> certified` raises `IllegalTransitionError`) is unchanged.
- `docs/context/orchestrator.md` and `docs/context/state_machine.md` document `_ODD_GATE_STATUSES`, `_DRIFT_GATE_STATUSES`, and `observed` evidence enforcement while preserving US-031 required strings (`US-031`, `verify_audit_evidence`, `historical`).

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `validate_gate` on `status: observed` with missing/invalid audit report raises `GateError`; valid historical report returns `SpecStatus.OBSERVED` |
| T-2 | AC-2 | integration | `PhaseRunner.run("3"|"odd", ...)` blocks disallowed statuses (`draft`, `audited`, `observed`, `certified`) and missing/invalid evidence at `approved`/`implemented` before `_ensure_file` or completion call, writing nothing |
| T-3 | AC-3 | integration | `PhaseRunner.run("4"|"drift", ...)` blocks disallowed statuses (`draft`, `audited`, `approved`, `certified`) and missing/invalid evidence at `implemented`/`observed` before `_ensure_file` or completion call, writing nothing |
| T-4 | AC-4 | integration | `odd` passes with valid report at `approved`/`implemented`; `drift` passes with valid report at `implemented`/`observed`; `_ALLOWED_GATE_STATUSES` and `validate_gate` signature unchanged |
| T-5 | AC-5 | integration | legacy `odd`/`drift` fixtures updated with `write_audit_report`; `test_core.py` verifies `GateError` on `draft` drift run and `IllegalTransitionError` via direct `SpecStateMachine.transition(draft -> certified)` |
| T-6 | AC-5 | unit | `docs/context/orchestrator.md` and `docs/context/state_machine.md` reflect US-034 gates and preserve US-031 required terms; full targeted suite and `ruff check .` pass |

**Expected initial state:** all **RED** (`FAIL`).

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

- `us_id`: US-034
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
