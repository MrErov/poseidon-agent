---
audit: drift-control
version: 0.1.0
spec_id: US-038
spec_version_audited: 0.1.0
spec_status_at_load: implemented
goldfish_audit: specs/US-038-invalid-artifact-metrics.audit.1.md
verdict: drifted
effective_verdict: drifted
findings_blocking: 2
findings_overridden: 0
findings_unaddressed: 2
findings_warning: 1
audited_at: 2026-12-22
audited_by: 05-drift-control
drift_round: 1
---

# DRIFT CONTROL: US-038 — ArtifactValidationError counted in INVALID_ARTIFACTS

## 1. Gate Check (Step 1)

| Check | Result | Evidence |
|-------|--------|----------|
| `spec.status` in `{implemented, observed}` | PASS | `status: implemented` in `specs/US-038-invalid-artifact-metrics.spec.md` |
| Audit `effective_verdict: audited` | PASS | `effective_verdict: audited` in `specs/US-038-invalid-artifact-metrics.audit.1.md` |
| `spec.goldfish_audit` exists | PASS | `specs/US-038-invalid-artifact-metrics.audit.1.md` |
| Section 6 non-empty if `observed` | N/A | `spec.status` is `implemented` |
| `code_scope` declared | PASS | Frontmatter `write_scope` + `git diff HEAD` |

## 2. Code Scope (Step 2)

Derived from `specs/US-038-invalid-artifact-metrics.spec.md` frontmatter `write_scope` and verified against `git diff HEAD` (base `8ce1220`):

- `src/poseidon/metrics.py` — US-038 diff at lines 66–68 and 172 (production code).
- `tests/test_metrics.py` — US-038 diff at lines 158, 171, and 173–216 (unit tests; pre-existing US-005 tests in this file are unchanged baseline).
- `docs/context/shared_kernel.md` — US-038 diff at lines 9 and 76 (context documentation; uncommitted lines 10–11, 28, and other modified/untracked files in the dirty working tree belong to prior stories US-030/US-034–US-037 and are out of scope for US-038).

## 3. Forward Traceability: Spec -> Code (Step 3)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test (`Test ID` / symbol) | Verdict |
|----|------------------------------|---------------------------|---------|
| AC-1 | `src/poseidon/metrics.py:66-68,160-165,172-173` | T-1 / `tests/test_metrics.py:152-171` (`test_error_classification[ArtifactValidationError-...]`) | `match` |
| AC-2 | `src/poseidon/metrics.py:66-69,169-175` | T-2 / `tests/test_metrics.py:152-171` (`test_error_classification` for `ArtifactSaveError`, `IllegalTransitionError`, `CompletionError`, `DelegationError`) | `match` |
| AC-3 | `src/poseidon/metrics.py:26,149-156,172-173,194-216` | T-3 / `tests/test_metrics.py:191-204` (`test_artifact_validation_error_records_counter_without_forbidden_attrs`) | `TEST_DRIFT` (B2) |
| AC-4 | `docs/context/shared_kernel.md:9` | T-4 / `tests/test_metrics.py:206-216` (`test_shared_kernel_doc_documents_invalid_artifact_errors`) | `match` (see W1) |

### 3.2 Interface Contracts

| Contract | Spec Section | Implementation (`file:line`) | Verdict |
|----------|--------------|------------------------------|---------|
| `_INVALID_ARTIFACT_ERRORS = frozenset({"ArtifactSaveError", "ArtifactValidationError"})` | §3.1 | `src/poseidon/metrics.py:66-68` | `match` |
| `build_run_metrics` signature and return type (`RunMetrics`) unchanged | §3.1 | `src/poseidon/metrics.py:134-140` | `match` |
| `elif error_type in _INVALID_ARTIFACT_ERRORS:` sets `counters[INVALID_ARTIFACTS] = 1.0` | §3.2 | `src/poseidon/metrics.py:172-173` | `match` |
| Existing classifications (`IllegalTransitionError`, `_PROVIDER_ERRORS`) and forbidden-attribute exclusions unchanged | §3.2 | `src/poseidon/metrics.py:69,149-156,170-175` | `match` |
| `docs/context/shared_kernel.md` documents `ArtifactValidationError` under `INVALID_ARTIFACTS` | §3.2 | `docs/context/shared_kernel.md:9` | `match` |

## 4. Backward Traceability: Code -> Spec (Step 4)

| File in Scope | Changed Lines (US-038) | Spec Anchor | Verdict |
|---------------|------------------------|-------------|---------|
| `src/poseidon/metrics.py` | Lines 66–68 (`_INVALID_ARTIFACT_ERRORS`), line 172 (`elif error_type in _INVALID_ARTIFACT_ERRORS:`) | §3.1, §3.2 | `JUSTIFIED` |
| `docs/context/shared_kernel.md` | Line 9 (`metrics.py` entry), line 76 (`Last updated` tag `US-038`) | §3.2, AC-4 | `JUSTIFIED` |

No unjustified production code or scope creep found in `src/poseidon/metrics.py` or US-038 edits in `docs/context/shared_kernel.md`.

## 5. Test Traceability (Step 5)

Scoped to US-038 added/modified tests in `tests/test_metrics.py` (pre-existing unchanged US-005 tests in `tests/test_metrics.py` are baseline outside the US-038 diff):

| Test (`tests/test_metrics.py`) | Lines | Mapped AC | Verdict |
|--------------------------------|-------|-----------|---------|
| `TestBuildRunMetrics.test_error_classification[ArtifactValidationError-...]` | 152–171 | AC-1 | `match` |
| `TestBuildRunMetrics.test_error_classification[ArtifactSaveError/IllegalTransitionError/CompletionError/DelegationError]` | 152–171 | AC-2 | `match` |
| `TestBuildRunMetrics.test_non_artifact_errors_do_not_increment_invalid_artifacts` | 173–189 | None (0 ACs) | `ORPHAN (TEST_DRIFT)` (B1) |
| `TestBuildRunMetrics.test_artifact_validation_error_records_counter_without_forbidden_attrs` | 191–204 | AC-3 | `TEST_DRIFT` (B2) |
| `TestBuildRunMetrics.test_shared_kernel_doc_documents_invalid_artifact_errors` | 206–216 | AC-4 | `match` (see W1) |

## 6. Observation Traceability (Step 6)

Skipped — `spec.status` is `implemented` (Phase 3 not applicable).

## 7. Findings

### 7.1 Blocking Findings (2)

| ID | Category | Location | Finding |
|----|----------|----------|---------|
| B1 | `TEST_DRIFT` | `tests/test_metrics.py:173-189` | `TestBuildRunMetrics.test_non_artifact_errors_do_not_increment_invalid_artifacts` is an orphan test covering `GateError`, `InputValidationError`, `ScopeViolationError`, and `TestEvidenceError`, which appear only in §1 Explicit out of scope and have no acceptance criterion in §2 or test entry in §4. |
| B2 | `TEST_DRIFT` | `tests/test_metrics.py:191-204` | `TestBuildRunMetrics.test_artifact_validation_error_records_counter_without_forbidden_attrs` asserts forbidden-attribute absence only on pre-export `result.attributes` without seeding `"error"` in `_outcome(...)` and never inspects the exported `InMemoryMetricReader` data point's `attributes`, which is weaker than AC-3's exported-counter requirement. |

### 7.2 Non-Blocking Observations (1)

| ID | Category | Location | Finding |
|----|----------|----------|---------|
| W1 | `TEST_DRIFT` | `tests/test_metrics.py:206-216` | `TestBuildRunMetrics.test_shared_kernel_doc_documents_invalid_artifact_errors` checks whole-file substring presence in `docs/context/shared_kernel.md` rather than pairing both error names under `INVALID_ARTIFACTS` on the `metrics.py` entry, and AC-4's command-level checks (`tests/test_observability_metrics.py`, `ruff check .`) are outside unit-test assertions (matching audit W4). |

## 8. Navigator Overrides (0)

None.

## 9. Verdict Computation (Step 7)

- Blocking findings (`B`): `2` (B1, B2)
- Navigator overrides (`O`): `0`
- Unaddressed blocking findings (`A = B - O`): `2`
- Computed verdict (`B > 0`, `A > 0`): **`drifted`**
- Spec frontmatter: untouched (Poseidon validates this report and keeps spec state unchanged).
