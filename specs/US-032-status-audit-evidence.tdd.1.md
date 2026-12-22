---
phase: tdd
test_plan: "Execute US-032 T-1..T-4 tests-first - audit evidence status in poseidon status"
tests:
  - name: T-1 SpecInfo audit_evidence field validation and collect_spec_info verifier classification
    path: tests/test_status.py
  - name: T-2 CLI status detail appends audit=ok missing invalid preserving legacy prefix placeholders and config error
    path: tests/test_status.py
  - name: T-3 evidence matrix for historical valid missing unsafe filename rejected incoherent malformed and unreadable specs read-only isolation
    path: tests/test_status.py
  - name: T-4 docs and full verification contract
    path: tests/test_status.py
passed: true
timestamp: "2026-12-22T05:28:09Z"
---

# TDD: US-032

## RED Phase

Tests T-1 through T-4 were written to `tests/test_status.py` before any production code changes. The test suite was executed with `.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_status.py` and all 40 tests failed as expected. Failures included:
- Missing `SpecInfo.audit_evidence` field (AttributeError/TypeError)
- Absent `audit=` detail in CLI output
- Missing classification logic in `status.py`
- Absent documentation markers in the four write_scope docs files
- Updated malformed-metadata test assertion failing with `AttributeError: 'SpecInfo' object has no attribute 'audit_evidence'`

The 19 pre-existing tests continued to pass, confirming no regression in legacy behavior.

## GREEN Phase

Implementation proceeded test-by-test in Section 4 order:

**T-1** — `src/poseidon/status.py`: Added final field `audit_evidence: Literal["ok", "missing", "invalid"]` to frozen `SpecInfo` dataclass with `__post_init__` raising `ValueError("invalid audit_evidence")` for invalid values. Implemented `_audit_evidence(spec_path, root)` calling unchanged `verify_audit_evidence(spec_path, root=root)` and catching `Exception` (not `BaseException`): success → `ok`; `GateError` with exact message `GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: goldfish audit report not found` → `missing`; all other exceptions → `invalid`. `collect_spec_info` calls verifier with `(spec_path, root=root)`, keeps signature and read-only behavior, imports only `verify_audit_evidence`, `GateError`, `Literal`.

**T-2** — `src/poseidon/main.py`: Updated status detail string to `f"{info.status} · audits={info.audit_rounds}/3 · drift={info.drift} · audit={info.audit_evidence}"` preserving existing prefix, U+00B7 separator, empty-workspace placeholder, and config-error exit 1.

**T-3** — `tests/test_status.py`: Evidence matrix tests covering historical valid `audited` report (`audited_at` ≠ today), `goldfish_audit: pending`/nonexistent, unsafe/traversal paths, wrong `.drift.`/non-positive round filenames, rejected/incoherent reports, malformed metadata, unreadable specs; read-only/network/PhaseRunner/import isolation verified.

**T-4** — Documentation: Added `audit=ok|missing|invalid` markers and meanings to `docs/context/cli.md`, `docs/usage.md`, `docs/es/usage.md`, `docs/pt/usage.md`. Updated existing malformed-metadata test to assert `audit_evidence == "invalid"`.

No changes to `verify_audit_evidence`, `goldfish_contract.py`, `spec_state_machine.py`, `core.py`, `checks.py`, `evidence.py`, config keys, CLI flags, gate/transitions, demo behavior, README, CHANGELOG, dependencies, or files outside write_scope.

## Verification

- `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q tests/test_status.py` → **59 passed**
- Full suite `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q --disable-warnings` → **1605 passed, 12 skipped, 1 warning** (includes docs guards `tests/test_docs_links.py` and `tests/test_hygiene.py`)
- `.venv\Scripts\python.exe -X utf8 -m ruff check .` → **All checks passed**
- `git diff --check` → **clean exit 0** (no whitespace errors)

Spec status remains `audited`; Poseidon will apply the transition to `implemented` upon artifact validation. Working tree not committed.