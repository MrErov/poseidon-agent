---
phase: tdd
test_plan: "Execute US-041 T-1..T-5 tests-first - deterministic pre-turn bootstrapping for Phase 1b (Goldfish) and Phase 4 (Drift)"
tests:
  - name: T-1 Explicit --context preserved verbatim in Phase 1b/4 and Phases 0/1a/2/3 pass context=None
    path: tests/test_preturn_bootstrapping.py
  - name: T-2 Phase 1b bootstrapping exports CONTEXT_DOC_PATTERN and pre-loads confined referenced docs + audit_round
    path: tests/test_preturn_bootstrapping.py
  - name: T-3 Phase 4 bootstrapping pre-loads drift_round, confined goldfish_audit report, and bounded write_scope inventory
    path: tests/test_preturn_bootstrapping.py
  - name: T-4 PromptBuilder adds pre-loaded context instruction only for goldfish/drift with artifact_path and non-blank context
    path: tests/test_preturn_bootstrapping.py
  - name: T-5 Context docs orchestrator.md and prompt.md reflect US-041
    path: tests/test_preturn_bootstrapping.py
passed: true
timestamp: "2026-12-24T05:11:30Z"
---

# TDD: US-041

## RED Phase

Wrote 10 test cases in `tests/test_preturn_bootstrapping.py` covering T-1..T-5 before production edits. Initial run produced `6 failed, 4 passed in 0.97s`.

## GREEN Phase

- `src/poseidon/goldfish_contract.py`: exported `CONTEXT_DOC_PATTERN` in `__all__` while keeping `_CONTEXT_DOC_PATTERN = CONTEXT_DOC_PATTERN`.
- `src/poseidon/core.py`: added `MAX_BOOTSTRAPPED_SCOPE_FILES = 25`, `_read_confined_file()`, `_bootstrap_goldfish_context()`, and `_bootstrap_drift_context()`, wired in `_run_phase` only when `context is None` for `goldfish` and `drift` phases (strictly preserving explicit `--context`, skipping `poseidon.snapshots.EXCLUDED_DIRS`, `.env*`, and symlinks, capping inventory at 25 files with overflow footer, omitting inventory on `InputValidationError`, and never dumping code/test contents).
- `src/poseidon/prompt_builder.py`: added the pre-loaded context instruction inside `--- POSEIDON ARTIFACT OWNERSHIP ---` only when `artifact_path is not None`, `phase_kind in {"goldfish", "drift"}`, and `context` is non-blank.
- `docs/context/orchestrator.md`, `docs/context/prompt.md`: documented US-041, `CONTEXT_DOC_PATTERN`, `MAX_BOOTSTRAPPED_SCOPE_FILES`, `--context` precedence, the read-only inventory clarification for US-029, and the pre-loaded context instruction.

## Verification

- `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q tests/test_preturn_bootstrapping.py tests/test_prompt_builder.py tests/test_goldfish_contract.py tests/test_core.py tests/test_phase_state_validation.py tests/test_antigravity_executor.py tests/test_scope_gate.py tests/test_hygiene.py tests/test_docs_links.py` -> **543 passed in 18.81s**
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
