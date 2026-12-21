---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-030
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-20
status: certified
goldfish_audit: specs/US-030-verifiable-tdd-evidence.audit.1.md
drift_report: specs/US-030-verifiable-tdd-evidence.drift.1.md
write_scope:
  - src/poseidon/tdd_evidence.py
  - src/poseidon/exceptions.py
  - src/poseidon/config_manager.py
  - src/poseidon/core.py
  - src/poseidon/evidence.py
  - src/poseidon/main.py
  - templates/spec.template.md
  - tests/test_tdd_evidence.py
  - tests/test_evidence_manifest.py
  - docs/context/cli.md
  - docs/context/config.md
  - docs/context/orchestrator.md
  - docs/context/artifacts.md
  - docs/adr/0001-phase-governed-execution.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_tdd_evidence.py'
---

# SPEC: `US-030` - Verifiable TDD evidence

## 1. [M] User Story

**As a** Navigator running Phase 2 (TDD) with any executor,
**I want** Poseidon to optionally run a declared test command, validate the tests cited by the TDD response and record verifiable JSON evidence linked into the US-012 manifest,
**so that** `status: implemented` can be backed by executed tests while remaining opt-in and auditable.

**Bounded context:** `orchestrator` (reference: `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Sandboxing, OS-level isolation, changing US-016/US-017 snapshots, new spec statuses/transitions or policy changes
- README/asset changes, new dependencies, LLM judging or automatic test generation/repair
- Enabling evidence by default; existing configs/CLI/phase behavior when `evidence_mode` is absent

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Optional config key `evidence_mode`, absent in existing configs; template spec frontmatter | Config is loaded or `poseidon run --phase 2` runs (normal or API `--resume`) | Absent `evidence_mode` resolves to `off`; valid modes are `off`, `warn`, `enforce`; invalid value/type raises `ConfigValidationError("'evidence_mode' must be 'off', 'warn' or 'enforce', got: <repr>")`; key is in `_TOP_LEVEL_KEYS` and absent from `create_default_config`; template declares `test_command: ""`; `PhaseRunner.run` gains trailing keyword args `test_command: str \| None = None` and `allow_unverified_tdd: bool = False`; CLI adds `--test-command TEXT` and `--allow-unverified-tdd` forwarded in normal and API `--resume`; `off` never parses `test_command`, validates paths, spawns a subprocess or writes evidence, and existing CLI/configs behave unchanged |
| AC-2 | Spec `test_command` and/or CLI `--test-command`; config `evidence_mode` is `warn` or `enforce` for a `tdd` phase | Poseidon resolves the command and override flags before snapshot/execution | Command precedence is CLI `--test-command` > spec frontmatter `test_command` > `None`; `parse_test_command(spec_path, override)` returns `None` for missing spec/key/null/blank, returns the stripped command for non-blank strings, and raises `InputValidationError` starting `invalid test_command: ` for blank override, non-string spec value, unreadable file or invalid frontmatter; `--allow-unverified-tdd` requires non-blank `--approved-by` and any provided `--override-reason` must be non-blank else `InputValidationError` before any model call; CLI errors print `Error: ...` and exit 1 |
| AC-3 | Non-off `tdd` run with a valid TDD response | Executor returns successfully | After any US-029 scope-gate evaluation/report (so Poseidon's own evidence file is never a scope violation), Poseidon validates the fence-stripped TDD contract first (`ArtifactValidationError("artifact invalid: ...")` unchanged); `extract_test_paths` reads `tests[].path`; `validate_test_paths` requires safe relative POSIX paths inside root pointing to existing regular files and returns sorted unique `(valid, invalid)`; `run_test_command` runs `subprocess.run(command, shell=True, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300.0)` and returns frozen `TestCommandResult(exit_code, stdout, stderr, timed_out)` with stdout/stderr truncated to 8000 chars and timeout mapped to `exit_code=None, timed_out=True`; invalid paths skip execution (`invalid-paths`), missing command skips execution (`missing-command`), else status is `passed` iff `exit_code == 0 and not timed_out` else `failed`; evidence is atomically written at `specs/<name>.tdd.<N>.evidence.json` (`evidence_path_for_artifact`, temp sibling + `os.replace`, cleanup on failure, `indent=2`, `sort_keys=True`, trailing newline, invalid `run_id` raises `InputValidationError`) with exact keys `schema_version=1`, `kind="tdd-evidence"`, `run_id`, raw `phase`, relative POSIX `spec_path` or null, `tdd_artifact_path`, `test_command` or null, sorted unique `test_paths`, sorted unique `invalid_paths`, `status`, `verified` (`status=="passed"`), `exit_code` int or null, `timed_out`, `stdout`, `stderr`, `override` null or object, `generated_at` UTC `YYYY-MM-DDTHH:MM:SSZ`; US-012 manifest adds nullable `tdd_evidence_path` and `tdd_evidence_hash` (always present in builder output, validated/verified when set) and core links relative path plus SHA-256 for written evidence on success and error runs |
| AC-4 | Non-off `tdd` run whose evidence is unverified (`missing-command`, `invalid-paths` or `failed`) | Evidence is evaluated in `warn` or `enforce` mode | Reason string is exactly `missing test_command`, `invalid test paths: <sorted invalid joined by ', '>`, `test command failed with exit code <code>` or `test command timed out`; `warn` writes evidence, prints `Unverified TDD evidence: <reason>; evidence: <relative path>`, then proceeds with normal artifact save/transition and success manifest linked to evidence; `enforce` without override writes evidence then raises `TestEvidenceError("unverified TDD evidence: <reason>; evidence: <relative path>")` before session save, console content, artifact validation/save/Saved-or-Kept, spec metadata transition, dashboard or export, leaving spec bytes unchanged, `_last_artifact_path` None and manifest `status="error"`, `error_type="TestEvidenceError"`, `artifact_path=None` while still linking evidence; with `--allow-unverified-tdd --approved-by NAME` (reason default `unverified TDD evidence`) evidence records `override={"approved_by": NAME, "reason": reason}`, prints `Unverified TDD allowed by <NAME>: <reason>; evidence: <relative path>`, proceeds in `warn` and `enforce`, and if evidence is verified `override` is null with no override message; `TestEvidenceError(PoseidonError)` lives in `poseidon.exceptions` |
| AC-5 | CLI and PhaseRunner invocations with config `evidence_mode` in `warn`/`enforce` and spec/CLI command combinations | `poseidon run --phase 2` runs normal or API `--resume` path | CLI forwards `--test-command` and `--allow-unverified-tdd` (plus existing `--approved-by`/`--override-reason`) through `PhaseRunner.run`; CLI `--test-command` overrides spec command; unverified enforce failure prints `Error: unverified TDD evidence: ...` and exits 1 with no TDD artifact or spec transition; warn continues and exits 0; missing `--approved-by` on `--allow-unverified-tdd` fails before any completion call with exit 1; verified evidence proceeds in both modes |
| AC-6 | Implementation complete | Verification runs | `tdd_evidence.py` imports only stdlib (`__future__`, `collections.abc`, `dataclasses`, `datetime`, `json`, `os`, `pathlib`, `re`, `subprocess`, `tempfile`, `typing`), `yaml` and `poseidon.exceptions`/`poseidon.types` (no config/core/network/LLM); docs `docs/context/{cli,config,orchestrator,artifacts}.md` and `docs/adr/0001-phase-governed-execution.md` updated; full pytest suite, `ruff check .` and template/docs guards pass; legacy `tests/test_evidence_manifest.py` exact-field fixture is updated only for the two intentional nullable manifest fields; no README/asset changes |

## 3. [M] Interface Contracts
### 3.1 Input contract
```
parse_test_command(spec_path: Path | None, override: str | None = None) -> str | None
evidence_path_for_artifact(artifact_path: Path) -> Path
extract_test_paths(content: str) -> list[str]
validate_test_paths(root: Path, paths: Iterable[str]) -> tuple[list[str], list[str]]
run_test_command(command: str, *, cwd: Path, timeout: float = 300.0) -> TestCommandResult
write_tdd_evidence(root: Path, evidence_path: Path, payload: dict[str, Any]) -> Path
```
- Frozen dataclass `TestCommandResult(exit_code: int | None, stdout: str, stderr: str, timed_out: bool)` exported from `poseidon.tdd_evidence`; constants `DEFAULT_TEST_TIMEOUT_SECONDS = 300.0`, `MAX_OUTPUT_CHARS = 8000`, `DEFAULT_OVERRIDE_REASON = "unverified TDD evidence"`.
- `PhaseRunner.run` trailing args: `test_command: str | None = None`, `allow_unverified_tdd: bool = False`; CLI `--test-command`, `--allow-unverified-tdd`; existing `approved_by`/`override_reason` reused; mode resolution is config `evidence_mode` > `off` with no CLI mode override.
- Evidence payload exact keys as AC-3; `override` object keys `approved_by`, `reason`; `generated_at` formatted `%Y-%m-%dT%H:%M:%SZ` in UTC; `write_tdd_evidence` validates `payload["run_id"]` with `^[A-Za-z0-9._-]+$` else `InputValidationError("invalid run_id: <repr>")`.
- `evidence.py`: `build_run_manifest` adds optional keyword params `tdd_evidence_path: str | None = None`, `tdd_evidence_hash: str | None = None` and always emits those keys; `verify_run_manifest`/`historical_changes` treat `tdd_evidence` like `spec`/`config`/`artifact` when present, and legacy manifests without the keys still verify cleanly; `checks.py` `_ALLOWED_FIELDS` unchanged.
- Msg/exit contracts: `TestEvidenceError` inherits `PoseidonError`; `main.run_phase` catches it via `PoseidonError` printing `Error: <msg>` and exit 1.
### 3.2 Output contract / side effects
- `evidence_mode=off` is a complete no-op for evidence: no spec `test_command` parse, no path validation, no subprocess, no evidence file; new manifest fields are null. Existing core artifact validation/transition behavior is unchanged.
- Non-off `tdd` order: scope gate (if non-off) -> fence-stripped TDD `_validate_artifact` -> extract paths -> validate paths -> run command if paths valid and command present -> build/write evidence -> enforce error/override/warn/proceed -> existing session/console/artifact save/transition/dashboard/export flow. Enforce failures leave owned files and spec untouched; evidence is written before raising and linked in the error manifest.
- Only non-off `tdd` spawns a subprocess; other phase kinds and off mode never spawn one. No automatic rollback, no test retries, no output streaming to console beyond truncated evidence fields.
## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Config `evidence_mode` defaults/validation, `_TOP_LEVEL_KEYS`, no default-config key, template `test_command: ""`, `PhaseRunner.run` signature/flag validation |
| T-2 | AC-2 | unit | `parse_test_command` precedence/absent/blank/override/invalid spec errors; off never parses invalid `test_command` |
| T-3 | AC-3 | unit | `extract_test_paths`, `validate_test_paths` safety/existence/symlink, `run_test_command` success/failure/timeout/truncation, evidence path/payload/atomic write/run_id, manifest builder-verifier link |
| T-4 | AC-4 | integration | Non-off TDD verified pass, warn continues, enforce raises exact `TestEvidenceError` with spec/artifact/manifest guarantees, override in warn/enforce, override null when verified, invalid TDD contract still `ArtifactValidationError` |
| T-5 | AC-5 | e2e | CLI normal and API `--resume` with config warn/enforce, `--test-command` override, `--allow-unverified-tdd` missing `--approved-by` fails before model call, exit codes/stdout/stderr |
| T-6 | AC-6 | e2e | AST import isolation for `tdd_evidence.py`, exception hierarchy, docs/ADR updated, template/README guards, full pytest and `ruff check .` |
| T-7 | AC-3,AC-4 | integration | Scope gate + TDD evidence enabled together: evidence file created after scope evaluation is not a violation; enforce scope violation still blocks before evidence |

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

- `us_id: US-030`
- `spec_version: 0.1.0`
- `created_by: 01-sdd-spec-writer`
- `created_at: 2026-12-20`
- `status: draft`
- `goldfish_audit: pending`
- `drift_report: pending`
