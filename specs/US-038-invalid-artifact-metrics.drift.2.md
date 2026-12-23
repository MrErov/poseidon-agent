---
drift: control
version: 0.1.0
spec_id: US-038
spec_version_checked: 0.1.0
audit_file: specs/US-038-invalid-artifact-metrics.audit.1.md
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
findings_info: 2
checked_at: 2026-12-22
checked_by: 05-drift-control
drift_round: 2
---

# DRIFT CONTROL: US-038 — ArtifactValidationError counted in INVALID_ARTIFACTS

## 1. Gate Check

| Check | Status | Evidence |
|-------|--------|----------|
| `spec.status` ∈ {`implemented`, `observed`} | PASS | `status: implemented` (`specs/US-038-invalid-artifact-metrics.spec.md` frontmatter) |
| Audit `effective_verdict: audited` | PASS | `effective_verdict: audited` (0 blocking, 6 warnings, 4 info) |
| `spec.goldfish_audit` exists | PASS | `specs/US-038-invalid-artifact-metrics.audit.1.md` |
| If `observed`, §6 non-empty | N/A | `status` is `implemented`; Phase 3 observation not required |
| `code_scope` established | PASS | Spec `write_scope` + `git diff HEAD` against base `8ce1220` |

## 2. Code Scope

Derived from `write_scope` in `specs/US-038-invalid-artifact-metrics.spec.md` and `git diff 8ce1220 -- <write_scope>`:

| File | Role | US-038 Delta |
|------|------|--------------|
| `src/poseidon/metrics.py` | production | +4/-1 lines: adds `_INVALID_ARTIFACT_ERRORS` (lines 66–68) and updates `build_run_metrics` branch (line 172) |
| `docs/context/shared_kernel.md` | context doc | Line 9 (`metrics.py` bullet) and line 76 (`US-038` in `Last updated`); lines 10, 11, 28 hold concurrent uncommitted US-030/US-036 edits outside US-038 |
| `tests/test_metrics.py` | unit tests | +42 lines: extends `test_error_classification` (lines 158, 171) and adds two tests (lines 173–211) |

## 3. Forward Traceability (Spec → Code)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test (`Test ID` / symbol) | Verdict |
|----|------------------------------|---------------------------|---------|
| AC-1 | `src/poseidon/metrics.py:66-68,157-160,172-173` | T-1: `TestBuildRunMetrics.test_error_classification[ArtifactValidationError-...]` (`tests/test_metrics.py:158,162-171`) asserts `result.counters[metrics.INVALID_ARTIFACTS] == 1` and `metrics.FIRST_ATTEMPT_SUCCESSES not in result.counters` on attempt 1 | `match` |
| AC-2 | `src/poseidon/metrics.py:66-69,170-175` | T-2: `TestBuildRunMetrics.test_error_classification` parametrized cases `IllegalTransitionError`, `ArtifactSaveError`, `CompletionError`, `DelegationError` (`tests/test_metrics.py:156-157,159-160,162-171`) assert each counter `== 1` | `match` |
| AC-3 | `src/poseidon/metrics.py:26,66-68,148-155,172-173,194-217` | T-3: `TestBuildRunMetrics.test_artifact_validation_error_records_counter_without_forbidden_attrs` (`tests/test_metrics.py:173-194`) records into `InMemoryMetricReader` and asserts `INVALID_ARTIFACTS` `point.value == 1` with all 5 forbidden attributes absent from `result.attributes` and `point.attributes` | `match` |
| AC-4 | `docs/context/shared_kernel.md:9,76` | T-4: `TestBuildRunMetrics.test_shared_kernel_doc_documents_invalid_artifact_errors` (`tests/test_metrics.py:196-211`) asserts the single `- **metrics.py**:` line contains `ArtifactSaveError`, `ArtifactValidationError`, `INVALID_ARTIFACTS`, and `US-038` | `match` |

### 3.2 Interface Contracts (§3)

| Contract | Implementation (`file:line`) | Verdict |
|----------|------------------------------|---------|
| §3.1 `_INVALID_ARTIFACT_ERRORS = frozenset({"ArtifactSaveError", "ArtifactValidationError"})` | `src/poseidon/metrics.py:66-68` matches verbatim | `match` |
| §3.1 `build_run_metrics` signature and `RunMetrics` return type unchanged | `src/poseidon/metrics.py:132-138` untouched in diff | `match` |
| §3.2 `elif error_type == "ArtifactSaveError":` replaced with `elif error_type in _INVALID_ARTIFACT_ERRORS:` | `src/poseidon/metrics.py:172` matches verbatim | `match` |
| §3.2 `counters[INVALID_ARTIFACTS] = 1.0` for both errors | `src/poseidon/metrics.py:172-173` sets `1.0` | `match` |
| §3.2 existing classifications and forbidden-attribute exclusions unchanged | `src/poseidon/metrics.py:69,148-155,170-175` untouched; out-of-scope errors (`GateError`, `InputValidationError`, `ScopeViolationError`, `TestEvidenceError`) excluded | `match` |
| §3.2 `docs/context/shared_kernel.md` documents `ArtifactValidationError` under `INVALID_ARTIFACTS` | `docs/context/shared_kernel.md:9` documents both errors under `INVALID_ARTIFACTS` (`poseidon_invalid_artifacts_rejected`) | `match` |

## 4. Backward Traceability (Code → Spec)

| Production File | Changed Lines | Spec Anchor | Verdict |
|-----------------|---------------|-------------|---------|
| `src/poseidon/metrics.py` | 66–68, 172 | §3.1 (`_INVALID_ARTIFACT_ERRORS`), §3.2 (`build_run_metrics` branch), AC-1, AC-2 | `match` |
| `docs/context/shared_kernel.md` | 9, 76 (`US-038`) | AC-4, §3.2 bullet 4 (context doc maintenance) | `match` |

No unjustified production code, dead helpers, or out-of-scope edits exist in the US-038 delta.

## 5. Test Traceability

| Test (`tests/test_metrics.py`) | Mapped AC | Assertion Summary | Verdict |
|--------------------------------|-----------|-------------------|---------|
| `TestBuildRunMetrics.test_error_classification[ArtifactValidationError-...]` (`:158,162-171`) | AC-1 (T-1) | Asserts `result.counters[metrics.INVALID_ARTIFACTS] == 1` and `metrics.FIRST_ATTEMPT_SUCCESSES not in result.counters` for attempt 1 | `match` |
| `TestBuildRunMetrics.test_error_classification[IllegalTransitionError\|ArtifactSaveError\|CompletionError\|DelegationError]` (`:156-157,159-160,162-171`) | AC-2 (T-2) | Asserts existing 4 error-type-to-counter mappings remain `== 1` | `match` |
| `TestBuildRunMetrics.test_artifact_validation_error_records_counter_without_forbidden_attrs` (`:173-194`) | AC-3 (T-3) | Asserts exported `metrics.INVALID_ARTIFACTS` `point.value == 1` and all 5 forbidden attributes absent on `result.attributes` and `point.attributes` | `match` |
| `TestBuildRunMetrics.test_shared_kernel_doc_documents_invalid_artifact_errors` (`:196-211`) | AC-4 (T-4) | Asserts `- **metrics.py**:` line in `docs/context/shared_kernel.md` documents `ArtifactSaveError`, `ArtifactValidationError`, `INVALID_ARTIFACTS`, and `US-038` | `match` |

Remaining 18 pre-existing US-005 test methods in `tests/test_metrics.py` are untouched, enabled, and outside the US-038 delta; zero tests are skipped, disabled, or orphaned.

## 6. Observation Traceability

Not applicable (`spec.status: implemented`; no §6 observations declared).

## 7. Findings

### 7.1 Blocking Findings (0)

None.

### 7.2 Informational Notes (2)

| # | Category | Location | Note |
|---|----------|----------|------|
| I1 | TEST_TRACEABILITY | `tests/test_metrics.py:171,173-194` vs spec §4 T-1/T-3 | The `FIRST_ATTEMPT_SUCCESSES` absence assertion was placed in `test_error_classification` (aligning T-1 directly with AC-1 and keeping T-3 scoped to AC-3) rather than duplicated in T-3. |
| I2 | SCOPE_NOTE | `docs/context/shared_kernel.md:10-11,28` | The dirty working tree contains concurrent uncommitted US-030/US-036 edits in `docs/context/shared_kernel.md` unrelated to US-038; only lines 9 and 76 (`US-038`) belong to US-038. |

## 8. Navigator Overrides

None (`O = 0`).

## 9. Verdict & Quality Gates

- Counts: `B = 0`, `O = 0`, `A = B - O = 0`.
- Computed `effective_verdict`: **`no-drift`**.
- Quality gates G1–G12: all passed (report body ≤ 250 lines; only this drift report written; code, tests, and spec untouched; no fixes proposed).
