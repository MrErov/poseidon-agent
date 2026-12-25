---
phase: tdd
test_plan: "Execute US-044 T-1..T-6 tests-first - poseidon status --json [--spec] schema v1 contract and fail-closed Phase 1b --resume guard"
tests:
  - name: T-1 poseidon status --json (0/1/N specs) and --spec inside/outside specs/ with deterministic ordering and plain Rich fallback
    path: tests/test_status.py
  - name: T-2 Exhaustive SpecStatus + unknown x audit_evidence x audit_rounds state-machine matrix
    path: tests/test_status.py
  - name: T-3 Error codes, config precedence, confined/escaping symlinks, unreadable boundary, and static safe details
    path: tests/test_status.py
  - name: T-4 Import isolation, MAX_AUDIT_ROUNDS parity with core, SpecInfo immutability, and read-only verification
    path: tests/test_status.py
  - name: T-5 Fail-closed Phase 1b --resume rejection across api and herdr before preflight/cold-memory/sessions
    path: tests/test_session_resume.py
  - name: T-5b CLI Herdr --resume rejection on Phase 1b across 1b/goldfish/02-egm-goldfish-audit
    path: tests/test_cli.py
  - name: T-6 Contract assertions for docs/harness-contract.md, docs/context/state_machine.md, and trilingual docs/usage.md
    path: tests/test_status.py
passed: true
timestamp: "2026-12-25T00:05:00Z"
---

# TDD: US-044

## RED Phase

Added 45 failing test cases across `tests/test_status.py`, `tests/test_cli.py`, and `tests/test_session_resume.py` covering T-1..T-6 before any production or documentation edits. Initial `test_command` run failed with `45 failed`.

## GREEN Phase

- `src/poseidon/status.py`: added `SCHEMA_VERSION = 1`, `MAX_AUDIT_ROUNDS = 3`, `resolve_confined_spec()` (workspace confinement without following symlinks for reads), `spec_status_entry()` (deterministic `next_action`, lexicographically sorted `blockers`, state-machine `gate`, and separate `requires_navigator_approval`), `build_status_payload()`, `build_status_error_payload()` (static safe `detail` messages), and `render_status_json()` while keeping `SpecInfo` fields and read-only import isolation unchanged.
- `src/poseidon/main.py`: added `--json` and `--spec` options to `status_command` with `config.yaml` validation precedence (`exit 2` JSON on stdout with empty stderr; plain `ConfigError` keeps `exit 1` and invalid `--spec` exits `2` on stderr) and added fail-closed Phase 1b `--resume` rejection for `executor == "herdr"` before `herdr_delegator.resume()`.
- `src/poseidon/core.py`: added fail-closed `InputValidationError` in `PhaseRunner.run` when `resume_session is not None` and canonical phase is `"1b"`, immediately after executor/cancel validation and before audit-limit, cold-memory, preflight, session load, or model calls (preserving `tests/test_human_override.py` mocked-runner forwarding).
- `docs/harness-contract.md`: documented schema v1 success/error JSON envelopes, exit codes, deterministic ordering, `gate` vs `requires_navigator_approval`, Phase 1b `--resume` guard and `--context` escape hatch, and the engine-owned `.meta-skills/02..05` Keel Nav variant.
- `docs/usage.md`, `docs/es/usage.md`, `docs/pt/usage.md`: documented `poseidon status --json` and updated the Herdr `--resume` example from `--phase 1b` to `--phase 2`.
- `docs/context/cli.md`, `docs/context/orchestrator.md`, `docs/context/state_machine.md`: updated living contracts within the `5500`-char budget and documented `certified` in `state_machine.md`.

## Verification

- `test_command` (`tests/test_status.py`, `tests/test_cli.py`, `tests/test_session_resume.py`, `tests/test_human_override.py`, `tests/test_context_docs_budget.py`, `tests/test_docs_links.py`) -> all passed.
- `.venv\Scripts\python.exe -m ruff check .` -> clean.
- `git diff --check` -> clean.
