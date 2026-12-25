---
phase: tdd
test_plan: "Execute US-048 T-1..T-6 tests-first - standalone poseidon audit command"
tests:
  - name: T-1 CLI option surface (--help allowlist/denylist), disallowed flag rejection (exit 2), zero wizard/questionary calls, and UTF-8 output configuration
    path: tests/test_audit_command.py
  - name: T-2 Pre-checks in plain and --json modes (unique auto-detect ordering, 0/>1 specs, blank/missing/confined-symlink/outside-workspace specs, symlinked auto-detect, invalid CLI --executor)
    path: tests/test_audit_command.py
  - name: T-3 Zero-config bundled fallback (--executor claude-code), option forwarding (--role, --model, --herdr-agent, --debug stderr purity, --force/--approved-by/--override-reason), context=None/resume=None blind isolation, and SpecStateMachine transitions
    path: tests/test_audit_command.py
  - name: T-4 Canonical 19-key schema-v1 JSON payloads for audited, effective_verdict override, rejected (incl. round-3 audit-limit-reached), absent-spec fallback, spec_status_entry parity, and full post-precheck error matrix (config-invalid, blank API model, audit-limit, --force without --approved-by, Goldfish preflight, missing cold memory, local .meta-skills symlink, artifact-invalid, policy-violation, executor-failed static detail + stderr diagnostic, internal-error)
    path: tests/test_audit_command.py
  - name: T-5 Parity of extracted _run_phase_plain for poseidon run non-JSON wiring and unchanged existing regression suites
    path: tests/test_audit_command.py
  - name: T-6 Documentation assertions for docs/harness-contract.md, trilingual docs/{,es/,pt/}usage.md, and docs/context/cli.md within the 5500-char budget
    path: tests/test_audit_command.py
passed: true
timestamp: "2026-12-25T09:33:00Z"
---

# TDD: US-048

## RED Phase

Created `tests/test_audit_command.py` covering T-1..T-6 before any production or documentation edits. Initial `test_command` failed with `5 failed` in `tests/test_audit_command.py` (T-1, T-2, T-3, T-4, T-6) and `0` failures across all pre-existing regression suites.

## GREEN Phase

- `src/poseidon/main.py`: extracted `_run_phase_plain(...)` from `run_phase` without reordering `_resolve_spec_default` before `ConfigManager` or changing `PhaseRunner`/`HerdrDelegator.from_settings` wiring; added `@app.command("audit") def audit_command(...)` calling `_configure_utf8_output()`, exposing only `--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug/--no-debug`, `--force`, `--approved-by`, `--override-reason`, and `--json`, running strict pre-checks before `load_dotenv`/`ConfigManager`/`PhaseRunner` (validating CLI `--executor`, non-blank `--spec`, unique single-spec discovery when omitted, and `resolve_confined_spec(candidate, root)`), and delegating with fixed `phase="1b"`, `context=None`, `resume=None`, `interactive=False`, `scope_gate=None`, `test_command=None`, `allow_unverified_tdd=False` to `_run_phase_json` or `_run_phase_plain`.
- Documentation: updated `docs/harness-contract.md` (`## \`poseidon audit\`` and present-tense blind-isolation note), `docs/{,es/,pt/}usage.md`, and `docs/context/cli.md` (`5373` chars `<= 5500`).
- Out-of-scope modules untouched: `src/poseidon/core.py`, `src/poseidon/run_output.py`, `src/poseidon/status.py`, `docs/context/orchestrator.md`, `README{,.es,.pt}.md`, `CHANGELOG.md`.

## Verification

- `test_command` -> passed (`exit 0`).
- Full `pytest tests/` -> verified below.
- `.venv\Scripts\python.exe -m ruff check .` -> clean (`exit 0`).
- `git diff --check` -> clean (`exit 0`).
