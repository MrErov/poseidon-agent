---
phase: tdd
test_plan: "Execute US-042 T-1..T-4 tests-first - slim cli.md, orchestrator.md, and shared_kernel.md to <=5500 chars each while preserving structure and contract literals"
tests:
  - name: T-1 Each target context doc within [1000, 5500] chars and combined <= 16500 chars
    path: tests/test_context_docs_budget.py
  - name: T-2 Each target context doc preserves # CONTEXT header, 8 ordered sections, and 2026-12-24 (US-042)
    path: tests/test_context_docs_budget.py
  - name: T-3 Each target context doc preserves all enumerated contract literals including single metrics.py line
    path: tests/test_context_docs_budget.py
  - name: T-4 All eleven existing regression suites pass unmodified alongside test_context_docs_budget.py
    path: tests/test_context_docs_budget.py
passed: true
timestamp: "2026-12-24T06:13:00Z"
---

# TDD: US-042

## RED Phase

Wrote 10 test cases in `tests/test_context_docs_budget.py` covering T-1..T-3 before slimming the three context docs. Initial run produced `7 failed, 3 passed in 0.31s` (`cli.md`: 15,130 chars; `orchestrator.md`: 15,410 chars; `shared_kernel.md`: 14,012 chars; combined: 44,552 chars).

## GREEN Phase

- `docs/context/cli.md`: slimmed from `15,130` to `4,541` chars (-70.0%), preserving all 8 sections, public CLI commands, read-only boundaries, and required contract literals.
- `docs/context/orchestrator.md`: slimmed from `15,410` to `4,639` chars (-69.9%), preserving all 8 sections, phase lifecycle/gates/bootstrapping contracts, and required literals.
- `docs/context/shared_kernel.md`: slimmed from `14,012` to `4,761` chars (-66.0%), preserving all 8 sections, public APIs, single `- **metrics.py**:` line, and required literals.
- Combined reduction: `44,552` -> `13,941` chars (**-68.7%**).

## Verification

- `test_command` (all 12 suites): **430 passed, 1 skipped in 28.68s**
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
