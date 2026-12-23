---
phase: tdd
test_plan: "Execute US-038 T-1..T-4 tests-first - count ArtifactValidationError in INVALID_ARTIFACTS"
tests:
  - name: T-1 test_error_classification maps ArtifactValidationError to INVALID_ARTIFACTS and omits FIRST_ATTEMPT_SUCCESSES
    path: tests/test_metrics.py
  - name: T-2 test_error_classification preserves ArtifactSaveError, IllegalTransitionError, CompletionError, and DelegationError mappings
    path: tests/test_metrics.py
  - name: T-3 record_run_metrics exports poseidon_invalid_artifacts_rejected == 1 without forbidden attributes; non-artifact errors leave INVALID_ARTIFACTS unset
    path: tests/test_metrics.py
  - name: T-4 docs/context/shared_kernel.md documents ArtifactSaveError and ArtifactValidationError under INVALID_ARTIFACTS
    path: tests/test_metrics.py
passed: true
timestamp: "2026-12-22T22:43:15Z"
---

# TDD: US-038

## RED Phase

Added `ArtifactValidationError` case, non-artifact error checks, and `record_run_metrics` verification in `tests/test_metrics.py`. Both new `ArtifactValidationError` tests failed before editing `metrics.py`.

## GREEN Phase

- `src/poseidon/metrics.py`: introduced `_INVALID_ARTIFACT_ERRORS = frozenset({"ArtifactSaveError", "ArtifactValidationError"})` and changed `elif error_type == "ArtifactSaveError":` to `elif error_type in _INVALID_ARTIFACT_ERRORS:`.
- `docs/context/shared_kernel.md`: documented both `ArtifactSaveError` and `ArtifactValidationError` under `INVALID_ARTIFACTS`.

## Verification

- Full suite `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q` -> **1786 passed, 14 skipped, 1 warning**
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
