---
phase: tdd
test_plan: "Execute US-036 T-1..T-6 tests-first - manifest path confinement and checks tdd_evidence_path"
tests:
  - name: T-1 verify_run_manifest rejects unsafe paths across spec/config/artifact/tdd_evidence including historical=True
    path: tests/test_evidence_manifest.py
  - name: T-2 verify_run_manifest rejects symlink escapes and handles root.resolve() errors without raising
    path: tests/test_evidence_manifest.py
  - name: T-3 historical_changes skips unsafe paths and preserves fixed order
    path: tests/test_evidence_manifest.py
  - name: T-4 hash_file continues following symlinks to regular files
    path: tests/test_evidence_manifest.py
  - name: T-5 checks._is_relative_posix, _unsafe_manifest_field, and _ALLOWED_FIELDS cover tdd_evidence_path and dot/empty/NUL segments
    path: tests/test_checks.py
  - name: T-6 docs/context/shared_kernel.md and docs/context/cli.md updated; lens/tdd evidence tests pass
    path: tests/test_checks.py
passed: true
timestamp: "2026-12-22T22:43:15Z"
---

# TDD: US-036

## RED Phase

New tests in `tests/test_evidence_manifest.py` and `tests/test_checks.py` failed before production edits because `verify_run_manifest`/`historical_changes` joined `root / path` without confinement and `checks.py` omitted `tdd_evidence_path` and empty/`.`/NUL segment rejection.

## GREEN Phase

- `src/poseidon/evidence.py`: added `_safe_relative_posix` (rejects empty, NUL, `\`, leading `/`, drive prefix, and empty/`.`/`..` segments) and `_resolve_confined` (catches `OSError`/`RuntimeError`/`ValueError`, checks `is_relative_to(base_resolved)`). Updated `verify_run_manifest` and `historical_changes` to operate on confined resolved paths without touching `hash_file()`, returning `invalid manifest: unsafe path: <name>` in `verify_run_manifest` (including `historical=True`) and skipping in `historical_changes`. Updated `verify_run_manifest` docstring from "three" to "four" (`spec/config/artifact/tdd_evidence`).
- `src/poseidon/checks.py`: added `"tdd_evidence_path"` to `_ALLOWED_FIELDS` and `_unsafe_manifest_field`, and tightened `_is_relative_posix` to reject `"\x00"`, `""`, `"."`, and `".."`.
- `docs/context/shared_kernel.md`, `docs/context/cli.md`: documented US-036 confinement and `tdd_evidence_path`.

## Verification

- Full suite `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q` -> **1786 passed, 14 skipped, 1 warning** (includes 2 platform symlink skips)
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
