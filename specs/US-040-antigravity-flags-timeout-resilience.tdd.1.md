---
phase: tdd
test_plan: "Execute US-040 T-1..T-5 tests-first - Antigravity --disable-slash-commands, configurable CLI timeouts, and fail-closed timeout adoption"
tests:
  - name: T-1 Antigravity passes --disable-slash-commands with and without --model and no approval flags
    path: tests/test_timeout_resilience.py
  - name: T-2 ConfigManager validates and resolves role > cli_timeout_seconds > None and CLI run wires timeout_seconds
    path: tests/test_timeout_resilience.py
  - name: T-3 LocalCLIDelegator kills process tree first, adopts newly written valid artifact on timeout, rejects missing/stale/invalid artifacts, resets state, and validates timeout_seconds
    path: tests/test_timeout_resilience.py
  - name: T-4 PhaseRunner validates adopted post-timeout artifact fail-closed and emits yellow notice + artifact_adopted_after_timeout
    path: tests/test_timeout_resilience.py
  - name: T-5 Context docs config.md, execution.md, and orchestrator.md reflect US-040
    path: tests/test_timeout_resilience.py
passed: true
timestamp: "2026-12-23T08:47:00Z"
---

# TDD: US-040

## RED Phase

Wrote 8 tests in `tests/test_timeout_resilience.py` covering T-1..T-5 before production edits. Initial run produced `8 failed in 2.05s`.

## GREEN Phase

- `src/poseidon/config_manager.py`: added `timeout_seconds: float | None = None` to `ExecutionConfig`, `"cli_timeout_seconds"` to `_TOP_LEVEL_KEYS`, `"timeout_seconds"` to `_ROLE_KEYS`, `_validate_timeout_seconds()` (rejects `bool`, non-numeric, `<= 0`, `NaN`, `inf` in both `load()` and `resolve()`), and resolved precedence `role.timeout_seconds > cli_timeout_seconds > None` (including role-less resolution).
- `src/poseidon/delegator.py`: added `--disable-slash-commands` to Antigravity argv, `adopted_after_timeout` state reset at start of `execute()`, per-call keyword-only `timeout_seconds` validation/propagation into `_run()`, and fail-closed post-timeout `read_owned_artifact(..., modified_since=started_at)` adoption after `_kill_process_tree()` without retrying.
- `src/poseidon/core.py`: in local-executor owned-artifact handling, validated via `_validate_artifact()` first and only then printed the yellow timeout-adoption warning and emitted `log_event("artifact_adopted_after_timeout", ...)` when `delegator.adopted_after_timeout` is `True`.
- `src/poseidon/main.py`: wired `LocalCLIDelegator(timeout_seconds=execution.timeout_seconds)` into `PhaseRunner` when `execution.timeout_seconds is not None and executor != "herdr"`.
- `tests/test_antigravity_executor.py`: updated the 3 exact Antigravity argv assertions to include `--disable-slash-commands`.
- `docs/context/config.md`, `docs/context/execution.md`, `docs/context/orchestrator.md`: documented US-040, `cli_timeout_seconds`, `roles.<r>.model` as single source of truth for effort, `--disable-slash-commands`, and `artifact_adopted_after_timeout`.

## Verification

- `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q tests/test_timeout_resilience.py tests/test_antigravity_executor.py tests/test_config_manager.py tests/test_cli.py tests/test_delegator.py tests/test_cli_traces.py tests/test_core.py tests/test_hygiene.py tests/test_docs_links.py` -> **266 passed in 15.47s**
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
