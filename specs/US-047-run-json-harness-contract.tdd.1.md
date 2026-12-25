---
phase: tdd
test_plan: "Execute US-047 T-1..T-6 tests-first - poseidon run --json canonical schema-v1 harness contract"
tests:
  - name: T-1 Non-interactive guard, strict pre-check ordering, canonical JSON stdout purity, and Rich/Markdown stderr routing
    path: tests/test_run_json.py
  - name: T-2 Success 19-key payloads across Phases 0..4, aliases/custom phases, effective_verdict precedence, artifacts/spec confinement, usage, and valid api/herdr --resume
    path: tests/test_run_json.py
  - name: T-3 Structured error matrix across pre-execution, pre-run_context, herdr.resume, and in-run failures + reused PhaseRunner reset
    path: tests/test_run_json.py
  - name: T-4 Secret/URL/ANSI/length sanitization, fixed static detail strings (incl. executor-failed with stderr diagnostic), and sanitize_usage validation
    path: tests/test_run_json.py
  - name: T-5 poseidon.run_output import isolation from core/litellm/opentelemetry and backward compatibility of non-json run and status.py
    path: tests/test_run_json.py
  - name: T-6 Documentation assertions for docs/harness-contract.md, trilingual docs/usage.md, and docs/context/{cli,orchestrator}.md
    path: tests/test_run_json.py
passed: true
timestamp: "2026-12-25T07:17:00Z"
---

# TDD: US-047

## RED Phase

Created `tests/test_run_json.py` covering T-1..T-6 before any production or documentation edits. Initial `test_command` failed with `12 failed` in `tests/test_run_json.py` and `0` failures across existing test suites.

## GREEN Phase

- `src/poseidon/run_output.py`: added isolated schema-v1 helpers (`SCHEMA_VERSION = 1`, `MAX_DETAIL_CHARS = 500`, `VALID_EXECUTORS`, `canonical_phase_for_output`, `sanitize_run_detail`, `sanitize_usage`, `classify_run_error`, `confined_relative_posix`, `build_run_payload`, `render_run_json`) with fixed static `detail` for `invalid-arguments`, `config-invalid`, `executor-failed` (`"executor execution failed"`), and `internal-error`, and case-insensitive URL/env/secret/ANSI redaction.
- `src/poseidon/core.py`: reset `_last_verdict` and `last_run_result` at `PhaseRunner.run()` entry, recorded `_last_verdict` before early returns in `_update_spec_metadata` (using `_extract_strict_verdict`), and populated `last_run_result` in `finally` after `run_context` initialization without altering `run(...) -> str`.
- `src/poseidon/main.py`: added `--json` to `run_phase` with strict non-interactive pre-checks before `resume`/dotenv/wizard/`ConfigManager`/auto-detect, stderr `Console` routing (including `herdr_delegator.console` post-construction without changing `from_settings`), `herdr --resume` timing and `classify_run_error` routing, `CompletionError`/`DelegationError` diagnostic output on `stderr`, and canonical 19-key JSON emission while leaving non-`--json` runs and `src/poseidon/status.py` untouched.
- Documentation: updated `docs/harness-contract.md`, `docs/{,es/,pt/}usage.md`, and `docs/context/{cli,orchestrator}.md` within the 5500-char budget.

## Verification

- `test_command` -> passed.
- Full `pytest tests/` -> passed.
- `.venv\Scripts\python.exe -m ruff check .` -> clean.
- `git diff --check` -> clean.
