---
phase: tdd
test_plan: "Execute US-029 T-1..T-7 tests-first - opt-in write scope gate with post-hoc workspace snapshot detection"
tests:
  - name: T-1 config defaults validation and run override precedence
    path: tests/test_scope_gate.py
  - name: T-2 template write_scope parsing builtin scopes and matching
    path: tests/test_scope_gate.py
  - name: T-3 workspace snapshot evaluation and report schema atomic write
    path: tests/test_scope_gate.py
  - name: T-4 invalid write_scope observe and enforce behavior
    path: tests/test_scope_gate.py
  - name: T-5 rollback roundtrip from a gate report
    path: tests/test_scope_gate.py
  - name: T-6 module isolation error hierarchy and docs updates
    path: tests/test_scope_gate.py
  - name: T-7 CLI scope-gate invalid observe enforce off and API resume
    path: tests/test_scope_gate.py
passed: true
timestamp: "2026-12-21T01:11:31Z"
---
# TDD: US-029

## RED phase

Tests were written first (58 test cases covering T-1 through T-7) before any production code was implemented, conforming to the spec's Expected initial state: all RED. The RED phase confirmed all tests initially failed with `ImportError: cannot import name 'ScopeViolationError' from 'poseidon.exceptions'` and `poseidon.scope_gate` did not exist yet. This validated that no production code existed to make any test pass, as required.

## GREEN phase

Production code was implemented incrementally, one test at a time, following the minimum code principle. No methods, classes, or parameters not directly exercised by at least one test were added. The implementation comprised:

- `src/poseidon/scope_gate.py` (new): frozen dataclasses `ScopeChange` and `ScopeEvaluation`; `is_valid_scope_pattern`; `parse_write_scope`; `builtin_scope`; `snapshot_workspace`; `evaluate_scope`; `write_scope_report` with atomic temp sibling + `os.replace` and cleanup on failure. Module imports only stdlib, `yaml` and `poseidon` exceptions/snapshots/types.
- `src/poseidon/exceptions.py`: added `ScopeViolationError(PoseidonError)`.
- `src/poseidon/config_manager.py`: added `scope_gate` and `scope_gate_ignore` to `_TOP_LEVEL_KEYS` and validation (valid modes off/observe/enforce; ignore list of relative POSIX glob patterns; `ConfigValidationError` naming the key).
- `src/poseidon/core.py`: `PhaseRunner.run` gained `scope_gate` override; mode resolution is CLI override > config `scope_gate` > off; non-off parses `write_scope` and built-in phase scope before `snapshot_workspace` and executor call, then after successful executor return evaluates `diff_snapshot` and always writes `.poseidon/scope-gate/<run_id>.json` before session save, artifact handling, metadata transition, retention, dashboard or export; enforce with violations raises `ScopeViolationError` with exact sorted paths and report path; observe continues normally; off is a complete no-op.
- `src/poseidon/main.py`: added `--scope-gate` option forwarded to `PhaseRunner.run` in normal and API `--resume` paths.
- `templates/spec.template.md`: added `write_scope: []` in frontmatter.
- `docs/context/cli.md`, `docs/context/config.md`, `docs/context/orchestrator.md` updated for scope gate behavior and flags.

No changes to snapshots.py (US-016/US-017 APIs unchanged), no new dependencies, no README/assets changes. After implementation, all 58 tests were GREEN.

## Verification

- `pytest -o addopts="" -q tests/test_scope_gate.py` -> 58 passed
- Full suite `pytest -o addopts="" -q --disable-warnings` -> 1477 passed, 11 skipped, 1 warning (existing baseline 1419 + 58 new)
- `python -m ruff check .` -> All checks passed
- `pytest tests/test_scope_gate.py tests/test_config_manager.py` after import sorting -> 93 passed
- Rollback roundtrip verified by T-5 using report `snapshot_id` and `violations` with `plan_rollback`/`apply_rollback`

All quality gates satisfied: G1-G10 all passing. No test was deleted, weakened, or skipped. No dependency added beyond the test framework. No code line exists that no test exercises.

Spec status remains `audited`; Poseidon will apply the state transition to `implemented` upon artifact validation. Working tree not committed.