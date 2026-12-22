---
phase: tdd
test_plan: "Execute US-031 T-1..T-6 tests-first - audit evidence gate in Phase 2"
tests:
  - name: T-1 historical mode contract in validate_goldfish_report
    path: tests/test_goldfish_contract.py
  - name: T-1 historical mode unit coverage and keyword-only today
    path: tests/test_audit_evidence_gate.py
  - name: T-2 verify_audit_evidence valid invalid metadata path report round verdict and error details
    path: tests/test_audit_evidence_gate.py
  - name: T-3 unsafe paths symlink escape defaults and read-only behavior
    path: tests/test_audit_evidence_gate.py
  - name: T-4 Phase 2 gate integration and CLI exit on invalid evidence
    path: tests/test_audit_evidence_gate.py
  - name: T-5 legacy missing and disallowed status messages allowlist signature unchanged
    path: tests/test_audit_evidence_gate.py
  - name: T-6 docs contract and legacy fixture suite
    path: tests/test_audit_evidence_gate.py
passed: true
timestamp: "2026-12-22T08:58:10Z"
---

# TDD: US-031

## RED Phase

Tests written first in `tests/test_audit_evidence_gate.py` (T-1..T-6, 46 collected cases) and `tests/test_goldfish_contract.py` (6 historical-mode cases). Ran `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q tests/test_audit_evidence_gate.py`; collection failed with `ImportError: cannot import name 'verify_audit_evidence' from 'poseidon.spec_state_machine'` before any implementation existed. All tests RED as expected.

## GREEN Phase

- **src/poseidon/goldfish_contract.py**: `validate_goldfish_report` gained keyword-only `historical: bool = False`. Default `False` keeps stale `audited_at != today` check; `True` skips only that equality while still rejecting malformed/absent `audited_at` with `invalid audited_at` and enforcing all other section 3.1 checks. `today` remains required keyword-only; error messages unchanged.
- **src/poseidon/spec_state_machine.py**: Added read-only `verify_audit_evidence(spec_path, *, root=None, today=None) -> None`. Validates spec frontmatter (`us_id`, `spec_version`, `goldfish_audit` non-blank strings), requires `goldfish_audit` as safe workspace-relative POSIX path (no backslash, leading `/`, drive prefix, empty/`.`/`..` segment, symlink escape) resolving to existing regular file inside `root.resolve()`, basename `<name>.audit.<N>.md` with `round_for_path` N>0, calls `validate_goldfish_report(..., historical=True)`, requires report `effective_verdict == "audited"`. Failures raise `GateError` with exact prefix `GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: ` plus contract detail. `validate_gate` unchanged signature; for allowed `audited`/`approved`/`implemented` statuses calls `verify_audit_evidence(Path(spec_path), root=Path.cwd(), today=date.today())` before returning `read_status` result; invalid evidence raises before any model call, file write, or spec byte change. `_ALLOWED_GATE_STATUSES`, demo behavior, CLI exit 1 on `GateError` unchanged.
- **tests/goldfish_fixtures.py**: Added `write_audit_report(...)` helper writing valid Goldfish report for spec fixture, defaulting to yesterday's date so Phase 2 gate must use historical mode.
- **Legacy Phase 2 fixtures** updated minimally in `tests/test_core.py`, `tests/test_phase2_evidence_gate.py`, `tests/test_scope_gate.py`, `tests/test_tdd_evidence.py`, `tests/test_artifact_contract.py`: each writes valid historical Goldfish report at referenced `goldfish_audit` path and adds required `us_id`/`spec_version` where missing; original assertions intact; tests omitting/invalidating evidence still expect `GateError`.
- **tests/test_goldfish_contract.py**: Added 6 historical-mode cases (accepts other valid dates, rejects malformed dates with `historical=True`, still enforces other checks such as spec_id mismatch).

## Verification

- `pytest -o addopts="" -q tests/test_audit_evidence_gate.py` → 45 passed, 1 skipped (symlink-escape on Windows).
- `pytest -o addopts="" -q tests/test_goldfish_contract.py tests/test_audit_evidence_gate.py` → 227 passed, 1 skipped.
- Full suite `pytest -o addopts="" -q --disable-warnings` → 1566 passed, 12 skipped, 1 warning (includes docs guards `tests/test_docs_links.py` and `tests/test_hygiene.py`).
- `python -m ruff check .` → All checks passed.
- `git diff --check` → clean exit (no whitespace errors).

Spec status remains `audited`; Poseidon will apply the transition to `implemented` upon artifact validation. Working tree not committed.