---
phase: tdd
test_plan: "Execute US-035 T-1..T-6 tests-first - SpecStateMachine hardening"
tests:
  - name: T-1 _atomic_write uses mkstemp in destination dir and leaves no temp file
    path: tests/test_state_machine_hardening.py
  - name: T-2 _atomic_write cleans temp file, closes fd on fdopen failure, and raises ArtifactSaveError
    path: tests/test_state_machine_hardening.py
  - name: T-3 _set_frontmatter_field ignores indented nested keys and matches column-0 keys only
    path: tests/test_state_machine_hardening.py
  - name: T-4 _set_frontmatter_field handles quoted hashes, escapes, and trailing inline comments
    path: tests/test_state_machine_hardening.py
  - name: T-5 validate_gate and _display_path use get_working_dir(); verify_audit_evidence defaults remain keyword-only
    path: tests/test_state_machine_hardening.py
  - name: T-6 transition to AUDITED resets stale drift_report on non-draft re-audit and preserves draft/absent/explicit cases
    path: tests/test_state_machine_hardening.py
passed: true
timestamp: "2026-12-22T22:43:15Z"
---

# TDD: US-035

## RED Phase

Tests T-1..T-6 were written in `tests/test_state_machine_hardening.py` before production edits. All 7 tests failed against the pre-change `SpecStateMachine`.

## GREEN Phase

- `src/poseidon/spec_state_machine.py`:
  - Imported `tempfile` and `poseidon.utils.get_working_dir`.
  - Updated `validate_gate` and `_display_path` to use `get_working_dir()` while keeping `verify_audit_evidence` defaults (`Path.cwd()` / `date.today()`) and keyword-only arguments unchanged.
  - Replaced fixed `<path>.tmp` in `_atomic_write` with `tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")`, closing `fd` if `os.fdopen` fails, cleaning temp files on failure, and wrapping `OSError` in `ArtifactSaveError`.
  - Hardened `_set_frontmatter_field` to anchor at column 0 and added `_split_value_and_comment` / `_unquote_scalar` / `_get_top_level_field` for quote-safe inline comment preservation (`\` escapes in double quotes, `''` in single quotes; quote opens only at start of scalar value).
  - Updated `transition(..., SpecStatus.AUDITED)` to reset an existing non-`pending` top-level `drift_report` to `pending` when `current != SpecStatus.DRAFT` and `report_field != "drift_report"`.
- `docs/context/state_machine.md`: documented US-035 while keeping US-031 terms.

## Verification

- Full suite `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q` -> **1786 passed, 14 skipped, 1 warning**
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
