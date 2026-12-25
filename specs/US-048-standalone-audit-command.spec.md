---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-048
spec_version: 0.1.1
created_by: 01-sdd-spec-writer
created_at: 2026-12-25
status: certified
goldfish_audit: specs/US-048-standalone-audit-command.audit.2.md
drift_report: specs/US-048-standalone-audit-command.drift.1.md
write_scope:
  [src/poseidon/main.py, docs/harness-contract.md,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, tests/test_audit_command.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_audit_command.py tests/test_run_json.py tests/test_cli.py tests/test_core.py tests/test_status.py tests/test_session_resume.py tests/test_human_override.py tests/test_timeout_resilience.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

## 1. [M] User Story

**As a** harness integrator or CI operator running blind specification audits
**I want** a dedicated non-interactive `poseidon audit` command that executes Phase 1b (`goldfish`) without exposing `--context`, `--resume`, or interactive flags, reusing the engine and canonical 19-key schema-v1 JSON output
**so that** external harnesses and developers invoke blind spec audits through a safe first-class entry point that cannot leak prior context or session state

**Bounded context:** `cli` and `orchestrator` (references: `docs/context/cli.md`, `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Adding harness driver skills (`US-049`), adding a non-mutating `--standalone` mode that bypasses `SpecStateMachine`, or adding new keys (such as `command`) to the 19-key `run_output.py` schema-v1 envelope
- Modifying `src/poseidon/core.py`, `src/poseidon/run_output.py`, `src/poseidon/status.py`, `poseidon run --json`, `poseidon status --json`, `README{,.es,.pt}.md`, or `CHANGELOG.md` (pinned empty under `## [Unreleased]` by `tests/test_docs_sync.py`)
- Creating git tags or publishing releases

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | the Typer CLI app | `poseidon audit --help` or `poseidon audit` with disallowed flags runs | `audit_command` calls `_configure_utf8_output()` and exposes only `--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug/--no-debug`, `--force`, `--approved-by`, `--override-reason`, and `--json`; `--phase`, `--context`, `--resume`, `-i`/`--interactive`, `--scope-gate`, `--test-command`, and `--allow-unverified-tdd` are absent from `--help` and rejected natively by Click/Typer with empty `stdout`, Typer error on `stderr`, and `exit 2`; `audit` never calls `questionary` or `_wizard_defaults` in either plain or `--json` mode |
| AC-2 | a workspace with `0`, `1`, or `> 1` `*.spec.md` files in `specs/`, blank/missing/symlinked/outside-workspace `--spec`, symlinked unique auto-detected spec, or invalid CLI `--executor` | `poseidon audit [--spec PATH] [--executor X] [--json]` runs | invalid CLI `--executor` (not in `VALID_EXECUTORS`), blank `--spec`, omitted `--spec` with `0` or `> 1` specs, or a spec failing `poseidon.status.resolve_confined_spec(candidate, root)` (both explicit `--spec` and unique auto-detected candidate) fails closed before `load_dotenv`/`ConfigManager`/`PhaseRunner`: with `--json` emits the full 19-key canonical JSON per §3.1 (`error: "invalid-arguments"`, `exit_code: 2`, empty `stderr`); without `--json` prints error on `stderr` and exits `2`; when a unique valid auto-detected spec passes pre-check, `audit_command` delegates with `spec=None` so `--json` prints the auto-detect notice to `stderr` after `ConfigManager` while plain preserves `_run_phase_plain`'s existing `stdout` notice order before `ConfigManager` |
| AC-3 | a valid workspace (with or without `config.yaml` and local `.meta-skills/` when `--executor <cli>` is passed) and a confined regular spec | `poseidon audit [--spec PATH] [--executor ...] [--model ...] [--role ...] [--herdr-agent ...] [--debug] [--force --approved-by ... --override-reason ...] [--json]` runs | delegates through shared `_run_phase_json` (when `--json`) or `_run_phase_plain` (extracted from `run_phase`, when plain) with hardcoded `phase="1b"`, `context=None`, `resume=None`, `interactive=False`, `scope_gate=None`, `test_command=None`, `allow_unverified_tdd=False`; executes the exact Phase 1b `PhaseRunner.run` pipeline unchanged (bundled `02-egm-goldfish-audit.md` fallback, `MAX_AUDIT_ROUNDS` + human override provenance, `validate_spec_for_goldfish` preflight, deterministic `audit_round` + `docs/context/*.md` bootstrapping, report validation, and `SpecStateMachine` transitions); with `--debug --json`, Herdr debug output routes exclusively to `stderr` |
| AC-4 | Phase 1b succeeds (`audited`, `effective_verdict: audited` override, or `rejected` including round-3 limit) or fails post-precheck (`config-invalid`, missing/blank API `--model`, audit-limit reached or `--force` without `--approved-by`, `validate_spec_for_goldfish` preflight failure, missing cold memory, local `.meta-skills` symlink conflict, `artifact-invalid`, `policy-violation`, `executor-failed`, `internal-error`) | `poseidon audit ... --json` runs | emits the exact canonical 19-key `schema_version: 1` envelope from `run_output.py` on `stdout` (`phase: "1b"`, zero ANSI) with Rich/Markdown/debug/executor diagnostics on `stderr`; both `audited` and `rejected` exit `0` with `ok: true`, `verdict` set to `effective_verdict` when present else `verdict`, `artifacts: ["specs/<name>.audit.<N>.md"]`, and post-run `spec_status`/`gate`/`next_action`/`blockers`/`requires_navigator_approval` via `poseidon.status.spec_status_entry(collect_spec_info(...))` (falling back to spec-less defaults `spec: null, spec_status: null, gate: "pass", next_action: "none", blockers: [], requires_navigator_approval: false` if post-run spec is absent/unconfined); round-3 `rejected` exits `0` with `blockers: ["audit-limit-reached"]`, `gate: "blocked"`, `requires_navigator_approval: true`; errors match `US-047` exit codes and `detail` rules per §3.2 |
| AC-5 | existing `poseidon run` (plain and `--json`) and `poseidon status --json` commands | existing CLI, runner, status, and parity suites run | extracting `_run_phase_plain` preserves `poseidon run` stdout/stderr, auto-detect ordering, exit codes, wizard, `PhaseRunner` constructor kwargs (`tests/test_timeout_resilience.py`), and `HerdrDelegator.from_settings` calls (`tests/test_cli.py`, `tests/test_human_override.py`) verbatim; `core.py`, `run_output.py`, and `status.py` are not modified |
| AC-6 | documentation updated | doc assertions in `tests/test_audit_command.py` plus budget, link, and sync suites run | `docs/harness-contract.md` adds `## \`poseidon audit\`` (reused 19-key schema-v1 envelope, disallowed flags, confined spec & single-spec auto-detect policy, exit/error codes) and updates the `"future poseidon audit"` sentence to present tense; trilingual `docs/{,es/,pt/}usage.md` document `poseidon audit`; `docs/context/cli.md` adds `audit` and `US-048` while staying `<= 5500` chars and passing `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` |

## 3. [M] Interface Contracts

### 3.1 Input contract

- CLI command `poseidon audit` registered on `app` (`src/poseidon/main.py`) calls `_configure_utf8_output()` and accepts only `--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug/--no-debug`, `--force`, `--approved-by`, `--override-reason`, and `--json`. Disallowed options (`--phase`, `--context`, `--resume`, `-i`/`--interactive`, `--scope-gate`, `--test-command`, `--allow-unverified-tdd`) are not registered and fail natively via Click/Typer (empty `stdout`, Typer error on `stderr`, `exit 2`). `--force` without non-blank `--approved-by` is NOT pre-checked here; it flows into `PhaseRunner._check_audit_limit` (failing as `invalid-input`, `exit 1` when `audit_rounds >= 3`, matching `poseidon run --phase 1b`).
- Strict pre-check order in `audit_command` (before `load_dotenv()`, `ConfigManager`, `_resolve_spec_default`, or `PhaseRunner`, with `root = get_working_dir().resolve()`): (1) `executor is not None` and `executor.strip().lower() not in VALID_EXECUTORS` → `invalid-arguments` (`"invalid --executor value"`, exit `2`); (2) `spec is not None` and not `spec.strip()` → `invalid-arguments` (`"--spec must not be blank"`, exit `2`); (3) if `spec is None`: `candidates = _discover_specs()`, if `len(candidates) != 1` → `invalid-arguments` (`"audit requires --spec when specs/ does not contain exactly one spec"`, exit `2`), else `candidate_str = str(candidates[0])`; if `spec is not None`: `candidate_str = spec`; (4) `_, spec_err = resolve_confined_spec(candidate_str, root)` (reusing existing `US-044` `poseidon.status.resolve_confined_spec`, which returns `"spec-outside-workspace"` for absolute paths outside `root`, `..` traversal, or escaping symlinks, and `"spec-not-found"` for missing paths, non-regular entries, or confined symlinks): if `spec_err is not None` → `invalid-arguments` with `detail = build_status_error_payload(spec_err)["detail"]` (`"spec path is outside workspace"` or `"spec not found or not a regular file"`, exit `2`). In `--json` mode each pre-check emits the complete 19-key canonical JSON on `stdout` (`schema_version: 1, ok: false, exit_code: 2, phase: "1b", executor: null, model: null, spec: null, spec_status: null, verdict: null, gate: "blocked", next_action: "none", blockers: [], requires_navigator_approval: false, artifacts: [], run_id: null, duration_seconds: 0.0, usage: null, error: "invalid-arguments", detail: <static_str>`, empty `stderr`); in plain mode prints to `error_console` (`stderr`) and exits `2`.
- Shared helpers in `src/poseidon/main.py`: extract `_run_phase_plain(...)` from `run_phase`'s non-JSON post-wizard body without reordering `_resolve_spec_default` before `ConfigManager` or changing `PhaseRunner(delegator=..., herdr_delegator=..., model_routing=...)` kwargs. After pre-checks pass, `audit_command` delegates with original `spec` (`None` when auto-detected — assuming single-process workspace stability, same as `run_phase` — or explicit string) to `_run_phase_json(...)` (if `json_output`, where `herdr_delegator.console = Console(stderr=True)` keeps `--debug` output off `stdout`) or `_run_phase_plain(...)` (if plain) with fixed `phase="1b"`, `context=None`, `resume=None`, `interactive=False`, `scope_gate=None`, `test_command=None`, `allow_unverified_tdd=False`.

### 3.2 Output contract / side effects

- With `--json`: reuses `run_output.py`'s exact 19-key `schema_version: 1` canonical JSON on `stdout` (`phase: "1b"`, zero ANSI) and `Console(stderr=True)` for Rich/Markdown/auto-detect/`--debug`/executor diagnostics; exit codes `0` (`audited`/`rejected`), `1` (post-precheck `invalid-input`/`artifact-invalid`/`policy-violation` with `sanitize_run_detail` engine message; `executor-failed` with static `"executor execution failed"` on `stdout` and raw diagnostic on `stderr`; `internal-error` with static `"unexpected run failure"`), `2` (`invalid-arguments` or `config-invalid` with static `"invalid config.yaml"` and empty `stderr`, or Click/Typer unknown-option parse errors with empty `stdout` and Typer error on `stderr`).
- Without `--json`: matches `poseidon run --phase 1b` human output (`exit 0` on `audited`/`rejected`, `exit 1` on `ConfigError`/`PoseidonError`/`GateError`, `exit 2` on pre-check or Click/Typer parse errors). Side effects match `PhaseRunner.run("1b", ...)` unchanged (`specs/<name>.audit.<N>.md`, spec frontmatter update, evidence manifest).

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | `poseidon audit --help` lists only allowed flags; passing `--phase`, `--context`, `--resume`, `-i`, `--interactive`, `--scope-gate`, `--test-command`, or `--allow-unverified-tdd` exits `2` with empty `stdout` and Typer error on `stderr`; zero `questionary` and `_wizard_defaults` calls in plain and `--json` modes; `_configure_utf8_output()` called |
| T-2 | AC-2 | integration | Pre-checks in plain and `--json` modes: unique valid auto-detect (`stderr` after `ConfigManager` in `--json`; `stdout` before `ConfigManager` in plain), `0` and `> 1` specs without `--spec`, blank `--spec`, missing/non-regular/confined-symlink explicit `--spec` (`"spec not found or not a regular file"`), outside-workspace/escaping-symlink `--spec` (`"spec path is outside workspace"`), symlinked unique auto-detected spec, and invalid CLI `--executor` fail closed with `exit 2` before `load_dotenv`/`ConfigManager` (all 19 canonical keys + empty `stderr` in `--json`) |
| T-3 | AC-3 | integration | `poseidon audit` works without `config.yaml` or local `.meta-skills/` (bundled fallback with `--executor claude-code`), forwards `--role`, `--herdr-agent`, `--debug` (with `--debug --json` keeping `stdout` pure JSON and debug/progress on `stderr`), and `--force --approved-by --override-reason` for round-4 override provenance, always passes `context_path=None` and `resume_session=None` to `PhaseRunner.run`, and transitions spec state |
| T-4 | AC-4 | integration | `poseidon audit --json` verifies canonical 19-key payload (`phase: "1b"`) on `audited`, `effective_verdict: audited` override (`"verdict": "audited"`), `rejected` (incl. round-3 `exit 0` with `blockers: ["audit-limit-reached"]`, `gate: "blocked"`, `requires_navigator_approval: true`), post-run absent-spec fallback defaults, parity with `spec_status_entry(collect_spec_info(...))`, `config-invalid` (`exit 2`, static `"invalid config.yaml"`, empty `stderr`), missing/blank API `--model` (`invalid-input`, `exit 1`), audit-limit / `--force` without `--approved-by` (`invalid-input`), `validate_spec_for_goldfish` preflight failure (`invalid-input`), missing cold memory (`invalid-input`), local `.meta-skills` symlink conflict (`invalid-input`), `artifact-invalid`, `policy-violation`, `executor-failed` (static `"executor execution failed"` on `stdout`, raw diagnostic on `stderr`), and `internal-error` (`"unexpected run failure"`) |
| T-5 | AC-5 | integration | New parity test in `tests/test_audit_command.py` verifies `_run_phase_plain` keeps `poseidon run` non-JSON wiring intact; existing regression suites (`test_run_json.py`, `test_cli.py`, `test_core.py`, `test_status.py`, `test_session_resume.py`, `test_human_override.py`, `test_timeout_resilience.py`) pass unchanged |
| T-6 | AC-6 | unit | Doc assertions in `tests/test_audit_command.py` verify `docs/harness-contract.md` `poseidon audit` section (and removal of `"future poseidon audit"`), trilingual `docs/{,es/,pt/}usage.md`, and `docs/context/cli.md` (`audit`, `US-048`); `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

**Expected initial state:** new tests in `tests/test_audit_command.py` (T-1..T-6) are **RED** (`FAIL`); pre-existing regression suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-044` (Phase 1b `--resume` guard, `status.py`), `US-046` (bundled skills fallback), `US-047` (`run_output.py`, `_run_phase_json`). Unblocks `US-049` (harness driver).
- **Main risk:** Breaking `poseidon run` non-JSON tests when extracting `_run_phase_plain` or pushing `docs/context/cli.md` (`5214` chars) past the `5500`-char budget.
- **Mitigation:** Keep `run_phase` non-JSON auto-detect ordering and constructor/delegator wiring identical inside `_run_phase_plain`, keep `cli.md` additions under `220` chars, and run `test_context_docs_budget.py` + `test_timeout_resilience.py`.

## 6. [O] Observation Notes (ODD)

- **Observed (Navigator approved 2026-12-25, see `specs/US-048-standalone-audit-command.observation.md`):**
  - Cases 1–5 (`--help`, disallowed flags `--context`/`--resume`/`-i`, empty dir, outside/missing `--spec`, broken `config.yaml`) verified exact allowlist/denylist, `exit 0`/`2`, empty `stderr` on `--json` pre-checks/`config-invalid`, and canonical 19-key JSON (T-1/T-2/T-4).
  - Case 6a (incomplete spec preflight) exited `1` (`invalid-input`, real `run_id`, auto-detect notice on `stderr`) (T-4).
  - Case 6b (real `poseidon audit --executor antigravity --model gemini-helium-medium --json` with zero `config.yaml` and zero `.meta-skills/`) exited `0` (`ok: true`, `19` keys, `CANONICAL=True`, `ANSI=False`, `verdict: "audited"`, `spec_status: "audited"`, `artifacts: ["specs/US-901-greeter.audit.1.md"]`, progress/Markdown on `stderr`) (T-2/T-3/T-4).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Interface contracts complete or N/A justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-048
- `spec_version`: 0.1.1
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-25
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
