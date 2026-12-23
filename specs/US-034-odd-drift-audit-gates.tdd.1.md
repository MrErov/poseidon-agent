---
phase: tdd
test_plan: "Execute US-034 T-1..T-6 tests-first - fail-closed Goldfish audit evidence gates for Phases 3 (odd) and 4 (drift)"
tests:
  - name: T-1 validate_gate enforces audit evidence on status observed
    path: tests/test_odd_drift_audit_gates.py
  - name: T-2 odd blocks disallowed statuses, missing spec_path, and missing evidence before _ensure_file or model call
    path: tests/test_odd_drift_audit_gates.py
  - name: T-3 drift blocks disallowed statuses, missing spec_path, and missing evidence before _ensure_file or model call
    path: tests/test_odd_drift_audit_gates.py
  - name: T-4 odd and drift pass with valid audit reports; Phase 2 allowlist and validate_gate signature unchanged
    path: tests/test_odd_drift_audit_gates.py
  - name: T-5 legacy odd/drift fixtures updated with write_audit_report; direct transition draft->certified raises IllegalTransitionError
    path: tests/test_core.py
  - name: T-6 docs/context/orchestrator.md and docs/context/state_machine.md reflect US-034 and keep US-031 terms
    path: tests/test_odd_drift_audit_gates.py
passed: true
timestamp: "2026-12-22T22:43:15Z"
---

# TDD: US-034

## RED Phase

Tests T-1..T-6 were written in `tests/test_odd_drift_audit_gates.py` before production edits. Initial pytest run failed on 30 tests (missing `observed` in `_EVIDENCE_REQUIRED_STATUSES`, missing `odd`/`drift` pre-inference gates, and missing US-034 docs updates).

## GREEN Phase

- `src/poseidon/spec_state_machine.py`: added `"observed"` to `_EVIDENCE_REQUIRED_STATUSES`.
- `src/poseidon/core.py`: added `_ODD_GATE_STATUSES = {"approved", "implemented"}` and `_DRIFT_GATE_STATUSES = {"implemented", "observed"}` and called `self.state_machine.validate_gate(...)` in `_run_phase` for `odd` and `drift` before `_ensure_file`. `_ALLOWED_GATE_STATUSES` and `validate_gate` signature remain unchanged.
- `tests/test_core.py`, `tests/test_phase_state_validation.py`, `tests/test_artifact_contract.py`: added valid Goldfish audit reports via `write_audit_report` to legacy odd/drift fixtures without weakening original assertions; updated `test_illegal_state_transition_draft_to_certified_raises` to assert `GateError` with zero completion calls and added `test_direct_state_transition_draft_to_certified_raises_illegal` for `IllegalTransitionError`.
- `docs/context/orchestrator.md`, `docs/context/state_machine.md`: documented US-034 while keeping `US-031`, `verify_audit_evidence`, and `historical`.

## Verification

- Full suite `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q` -> **1786 passed, 14 skipped, 1 warning**
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
