---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-038
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-038-invalid-artifact-metrics.audit.1.md
drift_report: specs/US-038-invalid-artifact-metrics.drift.2.md
write_scope:
  - src/poseidon/metrics.py
  - tests/test_metrics.py
  - docs/context/shared_kernel.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_metrics.py'
---

## 1. [M] User Story

**As a** Poseidon operator monitoring run observability
**I want** `ArtifactValidationError` failures to increment the `INVALID_ARTIFACTS` metric counter alongside `ArtifactSaveError`
**so that** rejected malformed or invalid-contract phase artifacts are accurately reflected in `poseidon_invalid_artifacts_rejected`

**Bounded context:** `shared_kernel` (reference: `docs/context/shared_kernel.md`)

**Explicit out of scope:**
- Renaming or adding new metric names or attributes in `src/poseidon/metrics.py`
- Changing `core.py` error recording, `IllegalTransitionError`, `CompletionError`, or `DelegationError` classifications
- Changing `INVALID_ARTIFACTS` behavior for `GateError`, `InputValidationError`, `ScopeViolationError`, or `TestEvidenceError`
- Adding dependencies or modifying dashboards/OTLP exporters

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `metrics.build_run_metrics(outcome, run_context, duration_seconds=...)` with `outcome={"status": "error", "error_type": "ArtifactValidationError"}` | `build_run_metrics` runs | `result.counters[metrics.INVALID_ARTIFACTS] == 1.0`, while `FIRST_ATTEMPT_SUCCESSES` is absent on attempt 1 |
| AC-2 | `outcome["error_type"]` is `"ArtifactSaveError"`, `"IllegalTransitionError"`, `"CompletionError"`, or `"DelegationError"` | `build_run_metrics` runs | `ArtifactSaveError` still increments `INVALID_ARTIFACTS`, `IllegalTransitionError` still increments `ILLEGAL_TRANSITIONS`, and `CompletionError`/`DelegationError` still increment `PROVIDER_FATAL_ERRORS` |
| AC-3 | `metrics.record_run_metrics(meter, result)` receives a `RunMetrics` built from an `ArtifactValidationError` outcome | recorded into an `InMemoryMetricReader` | counter `poseidon_invalid_artifacts_rejected` (`metrics.INVALID_ARTIFACTS`) is exported with value `1` and without forbidden high-cardinality attributes (`run_id`, `spec_hash`, `parent_span_id`, `error`, `error_type`) |
| AC-4 | implementation complete | targeted tests and `ruff check .` run | `tests/test_metrics.py`, `tests/test_observability_metrics.py`, and `ruff check .` pass; `docs/context/shared_kernel.md` documents both `ArtifactSaveError` and `ArtifactValidationError` under `INVALID_ARTIFACTS` |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/metrics.py`:
  - `_INVALID_ARTIFACT_ERRORS = frozenset({"ArtifactSaveError", "ArtifactValidationError"})`
  - `build_run_metrics` signature and return type (`RunMetrics`) are unchanged.

### 3.2 Output contract / side effects

- In `build_run_metrics`, replace `elif error_type == "ArtifactSaveError":` with `elif error_type in _INVALID_ARTIFACT_ERRORS:`.
- `counters[INVALID_ARTIFACTS]` is set to `1.0` for both `ArtifactSaveError` and `ArtifactValidationError`.
- Existing classifications (`IllegalTransitionError` -> `ILLEGAL_TRANSITIONS`, `_PROVIDER_ERRORS` -> `PROVIDER_FATAL_ERRORS`) and forbidden-attribute exclusions are unchanged.
- `docs/context/shared_kernel.md` documents `ArtifactValidationError` as counted in `INVALID_ARTIFACTS`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `test_error_classification` asserts `ArtifactValidationError` maps to `metrics.INVALID_ARTIFACTS == 1` |
| T-2 | AC-2 | unit | `test_error_classification` preserves `ArtifactSaveError`, `IllegalTransitionError`, `CompletionError`, and `DelegationError` mappings |
| T-3 | AC-3 | unit | `build_run_metrics` for `ArtifactValidationError` excludes `FIRST_ATTEMPT_SUCCESSES` and forbidden attributes, and `record_run_metrics` records `poseidon_invalid_artifacts_rejected == 1` |
| T-4 | AC-4 | unit | `docs/context/shared_kernel.md` reflects `ArtifactValidationError` under `INVALID_ARTIFACTS`; `tests/test_metrics.py`, `tests/test_observability_metrics.py`, and `ruff check .` pass |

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

- `us_id`: US-038
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
