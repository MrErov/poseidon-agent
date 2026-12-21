---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-029
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-20
status: certified
goldfish_audit: specs/US-029-write-scope-snapshot-gate.audit.1.md
drift_report: specs/US-029-write-scope-snapshot-gate.drift.1.md
write_scope:
  - src/poseidon/scope_gate.py
  - src/poseidon/exceptions.py
  - src/poseidon/config_manager.py
  - src/poseidon/core.py
  - src/poseidon/main.py
  - templates/spec.template.md
  - tests/test_scope_gate.py
  - docs/context/cli.md
  - docs/context/config.md
  - docs/context/orchestrator.md
---

# SPEC: `US-029` - Opt-in write scope gate with post-hoc workspace snapshot detection

## 1. [M] User Story

**As a** Navigator running Poseidon phases with API, local CLI or Herdr executors,
**I want** an opt-in scope gate that snapshots the workspace before execution, detects changes outside declared write scope afterwards, reports them and can block the run,
**so that** out-of-scope edits are detectable and selectively rollback-able without pretending Poseidon is a sandbox.

**Bounded context:** `orchestrator` (reference: `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Sandboxing, pre-execution write prevention, filesystem permissions or new rollback semantics
- Automatic rollback, new spec statuses/transitions, policy rule changes, new dependencies
- README/asset changes; US-030 TDD test evidence

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Optional config keys `scope_gate` and `scope_gate_ignore`, absent in existing configs | Config is loaded or `poseidon run --scope-gate MODE` runs (normal or API `--resume` path) | Absent `scope_gate` defaults to `off` and absent `scope_gate_ignore` to `[]`; valid modes are `off`, `observe`, `enforce`; invalid config value/type raises `ConfigValidationError` naming the key; CLI `--scope-gate` overrides config in normal and API resume paths; invalid CLI/run mode raises `InputValidationError` before any model call and CLI exits 1; existing configs and CLI behave unchanged when the keys are absent |
| AC-2 | `templates/spec.template.md` has `write_scope: []`; specs may declare optional `write_scope` | Gate mode is not `off` and scope is resolved | `parse_write_scope(spec_path)` returns `[]` when absent/empty and validates each non-empty relative POSIX glob (rejects backslash, leading `/`, absolute path, empty/`.`/`..` segment) raising `InputValidationError("invalid write_scope: ...")` before snapshot/execution; `builtin_scope` adds `docs/context/**` (context), `specs/<name>.spec.md` (spec), `specs/<name>.audit.<N>.md` (goldfish), `tests/**`, `src/**`, `specs/<name>.tdd.<N>.md` (tdd), `tests/**`, `src/**`, `specs/<name>.observation.md` (odd), `specs/<name>.drift.<N>.md` (drift), none (unknown); allowed patterns are the sorted unique union of built-ins and `write_scope`, matched workspace-relative POSIX paths case-sensitively with `fnmatch.fnmatchcase`; mode `off` never parses `write_scope` |
| AC-3 | Gate mode is `off`, `observe` or `enforce` | `PhaseRunner` executes a phase | `off`: no snapshot, no report, no write_scope parse and no behavior change; non-off: workspace snapshot via US-016 `create_snapshot` before executor call (`snapshot_workspace` enumerates top-level non-excluded non-symlink entries), then `diff_snapshot` after successful executor return and before artifact validation/adoption/save/messages/Saved-or-Kept/`_update_spec_metadata`/retention/dashboard/export; a report is always written (even zero changes) at `.poseidon/scope-gate/<run_id>.json` atomically/cleanly (`indent=2`, `sort_keys=True`, trailing newline) with exact keys `schema_version=1`, `kind="scope-gate"`, `run_id` (`[A-Za-z0-9._-]+`), raw `phase`, `phase_kind`, `mode`, `snapshot_id`, sorted unique `allowed`, sorted unique config `ignored`, path-sorted `changes` of `{path,status,allowed,ignored}` with independent flags, and sorted `violations` (not allowed and not ignored; ignored paths never violate) |
| AC-4 | Report has violations in `observe` or `enforce` mode | `PhaseRunner` finishes the phase | `observe`: run does not fail and artifact/spec handling continues normally; `enforce`: report is written then `ScopeViolationError("scope violation: <sorted violation paths joined by ', '>; report: .poseidon/scope-gate/<run_id>.json")` is raised before artifact validation/adoption/save or Saved/Kept messages, so spec state stays unchanged, `_last_artifact_path` stays `None`, agent-written owned files remain untouched, dashboard/export do not run, CLI prints `Error: <message>` and exits 1, and US-012 manifest records `error_type="ScopeViolationError"`; zero violations proceed normally in both modes; `ScopeViolationError(PoseidonError)` lives in `poseidon.exceptions` |
| AC-5 | An `observe` or `enforce` report with violations and its `snapshot_id` | Existing `plan_rollback(root, report["snapshot_id"], report["violations"])` then `apply_rollback(root, plan)` are called | Only violation paths are restored, recreated or deleted according to US-017; allowed changes and unrelated files survive; no automatic rollback is performed and no US-017 behavior changes |
| AC-6 | Implementation complete | Verification runs | `scope_gate.py` imports only stdlib, `yaml` and `poseidon` `snapshots`/`exceptions`/`types` (no config/core/network/subprocess/LLM, no new dependency); `ScopeViolationError` is importable from `poseidon.exceptions`; full pytest suite, `ruff check .` and template/README guards pass; `docs/context/{cli,config,orchestrator}.md` updated; no README/asset/other-module changes |

## 3. [M] Interface Contracts
### 3.1 Input contract
```
parse_write_scope(spec_path: Path) -> list[str]
builtin_scope(phase_kind: str, artifact_path: Path | None, root: Path) -> set[str]
snapshot_workspace(root: Path) -> str
evaluate_scope(root: Path, snapshot_id: str, *, allowed: Iterable[str], ignored: Iterable[str]) -> ScopeEvaluation
write_scope_report(root: Path, *, run_id: str, phase: str, phase_kind: str, mode: str, evaluation: ScopeEvaluation) -> str
```
- Frozen dataclasses: `ScopeChange(path: str, status: str, allowed: bool, ignored: bool)` and `ScopeEvaluation(snapshot_id: str, allowed: tuple[str, ...], ignored: tuple[str, ...], changes: tuple[ScopeChange, ...], violations: tuple[str, ...])`; exported from `poseidon.scope_gate`.
- Config: `scope_gate` in `{off, observe, enforce}` (absent -> `off`; invalid raises `ConfigValidationError("'scope_gate' must be 'off', 'observe' or 'enforce', got: <repr>")`); `scope_gate_ignore` list of validated relative POSIX glob patterns (absent -> `[]`; invalid type/pattern raises `ConfigValidationError` naming `'scope_gate_ignore'`). Both keys added to `_TOP_LEVEL_KEYS`.
- CLI: `poseidon run --scope-gate MODE` passes the override into `PhaseRunner.run(..., scope_gate: str | None = None)` for normal and API `--resume`; resolution is CLI override > config `scope_gate` > `off`; invalid mode raises `InputValidationError("invalid scope_gate: <repr>; expected off, observe or enforce")` before model/snapshot/execution.
- `parse_write_scope` reads spec YAML frontmatter; missing spec returns `[]`; unparsable frontmatter or invalid pattern raises `InputValidationError` with message starting `invalid write_scope: `; patterns keep exact strings, validated (string, non-empty, no `\`, no leading `/`, not absolute including drive prefix, no empty/`.`/`..` path segment).
- `snapshot_workspace(root)` calls `create_snapshot(root, sources)` with top-level workspace entries excluding `EXCLUDED_DIRS` names, `.env*` files and symlinks, and returns `snapshot_id`.
- `evaluate_scope` calls `diff_snapshot`, normalizes `allowed`/`ignored` to sorted unique tuples, computes `allowed` and `ignored` booleans independently via `fnmatch.fnmatchcase(path, pattern)`, changes sorted by path and `violations` sorted where neither flag is true.
- `write_scope_report` validates `run_id` against `[A-Za-z0-9._-]+` (invalid raises `InputValidationError`), writes JSON atomically via temp sibling + `os.replace` (temp removed on failure) and returns relative POSIX path `.poseidon/scope-gate/<run_id>.json`; exact JSON keys: `schema_version` (`1`), `kind` (`"scope-gate"`), `run_id`, `phase`, `phase_kind`, `mode`, `snapshot_id`, `allowed`, `ignored`, `changes` (`{path,status,allowed,ignored}`), `violations`.
- `PhaseRunner._run_phase` resolves allowed before snapshot when mode is non-off; report writing/evaluation occurs right after executor success and before any artifact handling; `_write_evidence_manifest` records success/error outcome and `error_type` unchanged.
### 3.2 Output contract / side effects
- Only non-off mode touches snapshots/reports/scope parsing; off mode keeps today's exact behavior. Existing US-016/US-017 snapshot APIs remain unchanged and the scope report snapshot can feed `plan_rollback`/`apply_rollback` directly.
- `observe` never raises for violations; `enforce` always writes the report first and then raises the exact `ScopeViolationError` before spec transition/artifact handling; owned files written by agents are never deleted by Poseidon.
- No new dependencies, network calls, subprocesses or LLM imports in `scope_gate.py`; docs updates are limited to `docs/context/{cli,config,orchestrator}.md`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Config keys/defaults/validation for `scope_gate`/`scope_gate_ignore`, `_TOP_LEVEL_KEYS`, CLI/run override precedence, invalid CLI mode fails before model call |
| T-2 | AC-2 | unit | Template `write_scope: []`, `parse_write_scope` valid/absent/invalid patterns, `builtin_scope` all phase table rows and artifact paths, sorted unique union, `fnmatchcase` matching, off never parses |
| T-3 | AC-3 | integration | Workspace snapshot before execution, post-execution diff/evaluation, ignored exemption, independent flags, report path/JSON schema/sort/newline/atomic clean write for zero and violating changes, off no-op |
| T-4 | AC-4 | integration | `observe` continues artifact/spec transition; `enforce` writes report then raises exact `ScopeViolationError`, spec unchanged, `_last_artifact_path` None, owned file untouched, no Saved/Kept/metadata/dashboard/export; manifest error_type; zero violations normal |
| T-5 | AC-5 | integration | Gate report `snapshot_id` + `violations` roundtrip through `plan_rollback`/`apply_rollback` restores/removes violations only while allowed/unrelated changes survive; no auto-rollback |
| T-6 | AC-6 | e2e | Source/AST import isolation for `scope_gate.py`, `ScopeViolationError` inheritance, docs updated, full pytest and `ruff check .` clean, README/asset/template guards |
| T-7 | AC-1,AC-4 | e2e | CLI `--scope-gate` invalid/off/observe/enforce and API `--resume` override exit codes, stdout/stderr exact `Error: scope violation...` message, no model call on invalid mode |

**Expected initial state:** all **RED** (`FAIL`).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3-7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

- `us_id: US-029`
- `spec_version: 0.1.0`
- `created_by: 01-sdd-spec-writer`
- `created_at: 2026-12-20`
- `status: draft`
- `goldfish_audit: pending`
- `drift_report: pending`
