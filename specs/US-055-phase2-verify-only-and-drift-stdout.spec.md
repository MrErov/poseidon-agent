---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-055
spec_version: 0.1.3
created_by: 01-sdd-spec-writer
created_at: 2026-12-29
status: certified
goldfish_audit: specs/US-055-phase2-verify-only-and-drift-stdout.audit.4.md
drift_report: specs/US-055-phase2-verify-only-and-drift-stdout.drift.2.md
write_scope:
  [src/poseidon/core.py, src/poseidon/main.py, src/poseidon/prompt_builder.py,
   skills/poseidon-harness-driver/SKILL.md, docs/harness-contract.md,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, docs/context/orchestrator.md,
   tests/test_phase2_verify_only.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_phase2_verify_only.py tests/test_harness_driver_skill.py tests/test_bundled_driver_skill.py tests/test_phase2_evidence_gate.py tests/test_tdd_evidence.py tests/test_prompt_builder.py tests/test_run_json.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-055` — Zero-LLM Phase 2 `--verify-only` Gate & Read-Only Phase 4 Drift Prompt

## 1. [M] User Story

**As a** coding agent (Antigravity, Claude Code, Codex, OpenCode) driving Poseidon in an active session
**I want** a zero-LLM `poseidon run --phase 2 --verify-only` gate that verifies `test_command` and emits `specs/<name>.tdd.<N>.md` plus `specs/<name>.tdd.<N>.evidence.json` without spawning a nested LLM CLI, alongside a read-only `stdout` prompt fallback for Phase 4 (`drift`)
**so that** interactive coding agents implement Phase 2 directly without double token burn, 300-second nested-CLI timeouts, or headless `write_file` permission failures while preserving every deterministic Poseidon gate

**Bounded context:** `cli` and `orchestrator` (references: `docs/context/cli.md`, `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Changing the 19-key `schema_version: 1` `run`/`audit` JSON envelope, `VALID_EXECUTORS`, or adding a new top-level CLI subcommand
- Allowing `--verify-only` on Phases `0`, `1a`, `1b`, `3`, or `4` (Phase `1b` Goldfish and Phase `4` Drift remain independent LLM judges)
- Modifying `.meta-skills/00..05`, `pyproject.toml`, `build.spec`, or `CHANGELOG.md`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `poseidon run` invoked (plain or `--json`) or `PhaseRunner.run(..., verify_only=True)` called with invalid options | `--verify-only` is combined on CLI with `-i`/`--interactive`, missing or non-Phase-2 `--phase`, `--resume`, `--allow-unverified-tdd`, `--scope-gate` not strictly in `(None, "off")`, or `--executor` outside `VALID_EXECUTORS` | CLI pre-checks fail closed with exit `2` in exact §3.1 order before `load_dotenv`, `_wizard_defaults`, `ConfigManager`, or `PhaseRunner` (`--json` without `--phase` emits existing `"--json requires --phase"`; plain without `--phase` or with non-Phase-2 phase emits `"--verify-only requires --phase 2"`; invalid `--executor` emits existing `"invalid --executor value"`; `--json` emits 19-key `error: "invalid-arguments"` with empty `stderr`; plain writes to `stderr` with zero wizard prompts); programmatic `PhaseRunner.run(..., verify_only=True)` (which has no `interactive` arg) raises `InputValidationError` on the 5 programmatic guards in §3.1; `poseidon audit` does not expose `--verify-only` |
| AC-2 | an `audited`, `approved`, or `implemented` spec with valid `goldfish_audit`, valid or omitted `write_scope`, existing confined test files, and passing `test_command` (or `--test-command` override), with no API keys or local CLI binaries required | `poseidon run --phase 2 --verify-only [--json] --spec <path>` runs | `main.py` resolves `executor` in `VALID_EXECUTORS` via `ConfigManager().resolve(...)` (invalid `config.yaml` fails closed via `ConfigError`: `--json` exit `2` `config-invalid` with empty `stderr`, plain exit `1` on `stderr`), `PhaseRunner.run(..., verify_only=True)` forces `model_name = None` and `usage = None`, bypasses `.meta-skills/03-tdd-cycle.md` cold-memory read and never calls `ExecutionEngine.execute()`, checks `resolve_confined_spec` then `validate_gate`, runs `run_test_command`, atomically writes `specs/<name>.tdd.<N>.evidence.json` (`verified: true`, `exit_code: 0`) and validated `specs/<name>.tdd.<N>.md`, transitions `status` to `implemented`, writes run manifest (`artifact_path` + `tdd_evidence_path`), returns the `.tdd.<N>.md` Markdown string (plain exits `0` printing Markdown/status to `stdout`; `--json` exits `0` with 19-key payload on `stdout`, progress on `stderr`, `model: null`, `usage: null`, `verdict: null`, `spec_status: "implemented"`, both artifacts listed) |
| AC-3 | an unconfined/symlinked/missing spec, a spec in `draft` (or invalid `goldfish_audit`), malformed `write_scope`, blank `--test-command` override, missing `test_command`, zero confined regular test files, or failing/timed-out `test_command` | `poseidon run --phase 2 --verify-only [--json] --spec <path>` runs | `resolve_confined_spec` runs before `validate_gate` so unconfined, symlinked, or missing specs raise `InputValidationError`, `draft` or bad audit raises `GateError`, and malformed `write_scope` or blank `--test-command` raises `InputValidationError` without running `test_command`; in strict §3.2 precedence, missing `test_command` (`status: "missing-command"`), zero confined test files (`status: "invalid-paths"`), or non-zero/timed-out test run (`status: "failed"`) writes `specs/<name>.tdd.<N>.evidence.json` (`verified: false`), raises `TestEvidenceError`, never writes `specs/<name>.tdd.<N>.md`, and leaves `spec.status` unchanged (all runtime failures exit `1`: `--json` emits `invalid-input`, `gate-blocked`, or `tdd-evidence-failed`; plain prints error to `stderr`) |
| AC-4 | `PromptBuilder.build_messages` called for `phase_kind == "drift"` with `artifact_path` | Phase 4 prompt is built and `PhaseRunner.run("4", ...)` runs with either `stdout`-only drift report or pre-written `owned_path` | `POSEIDON ARTIFACT OWNERSHIP` instructs returning the complete drift report directly in the response (or writing `artifact_path` if permitted) without failing when file-writing tools are unavailable; existing `core.py` Phase 4 handling saves `specs/<name>.drift.<N>.md` atomically from `stdout` when no file was pre-written, and keeps the executor-written file when `owned_path` exists |
| AC-5 | driver skill and documentation updated | `test_command` runs | `skills/poseidon-harness-driver/SKILL.md` (`<= 250` lines, preserving 8-item `consumes_commands`) documents `--verify-only` for in-session coding-agent Phase 2 and the 5 new `--verify-only` `invalid-arguments` details; `docs/harness-contract.md`, `docs/{,es/,pt/}usage.md`, `docs/context/cli.md` (`<= 5500` chars), and `docs/context/orchestrator.md` (`<= 5500` chars) document `US-055` and pass all doc/skill suites |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/main.py` (`poseidon run`): adds `verify_only: Annotated[bool, typer.Option("--verify-only", help="Verify Phase 2 TDD evidence directly without invoking an LLM executor.")] = False`. Strict pre-checks evaluated when `json_output or verify_only` is `True` before `load_dotenv`, `_wizard_defaults`, `ConfigManager`, or spec auto-detect (`VALID_EXECUTORS = {"api", "antigravity", "claude-code", "codex", "opencode", "herdr"}`; checks 0, 2, 7 reuse existing US-047 details, while checks 1, 3, 4, 5, 6 add the 5 new `--verify-only` details):
  0. `json_output and interactive` -> `"--json cannot be combined with --interactive"` (exit `2`)
  1. `verify_only and interactive` -> `"--verify-only cannot be combined with --interactive"` (exit `2`)
  2. `json_output and (phase is None or not phase.strip())` -> `"--json requires --phase"` (exit `2`)
  3. `verify_only and canonical_phase_for_output(phase) != "2"` (where `"2"`, `tdd`-containing strings, and `"03-*"` map to `"2"`, and `None`/blank/other values map to non-`"2"`) -> `"--verify-only requires --phase 2"` (exit `2`)
  4. `verify_only and resume is not None` -> `"--verify-only cannot be combined with --resume"` (exit `2`)
  5. `verify_only and allow_unverified_tdd` -> `"--verify-only cannot be combined with --allow-unverified-tdd"` (exit `2`)
  6. `verify_only and scope_gate not in (None, "off")` -> `"--verify-only cannot be combined with --scope-gate"` (exit `2`)
  7. `executor is not None and executor.strip().lower() not in VALID_EXECUTORS` -> `"invalid --executor value"` (exit `2`); after pre-checks, `ConfigManager().resolve(...)` resolves `executor` in `VALID_EXECUTORS` (raising `ConfigError` on invalid `config.yaml`).
- `src/poseidon/core.py` (`PhaseRunner.run` and `_run_phase` gain keyword `verify_only: bool = False`):
  - Programmatic guards in `run()` raising `InputValidationError`: (1) `executor.strip().lower()` outside `VALID_EXECUTORS`; and when `verify_only` is `True`: (2) `self._canonical_phase_id(phase) != "2"` (same `"2"`/`tdd`/`03-*` mapping as `canonical_phase_for_output`), (3) `resume_session is not None`, (4) `allow_unverified_tdd is True`, (5) `scope_gate not in (None, "off")`. Forces `model_name = None` (ignoring `--model`/configured model and skipping `executor == "api"` model requirement), `self.execution_engine.last_usage = None`, `scope_gate_mode = "off"`, and `evidence_mode = "enforce"`.
  - In `_run_phase(..., verify_only=True)` (ordered strictly): (1) verifies `self._canonical_phase_id(phase) == "2"` (bypassing `_resolve_phase_file` and `.meta-skills/03-tdd-cycle.md` cold-memory read); (2) validates `spec_path` via `resolve_confined_spec(spec_path or "", root)` (rejecting missing, outside-`root`, backslash/drive/absolute, or `os.lstat`-symlinked paths with `InputValidationError` **before** gate check); (3) calls `state_machine.validate_gate(str(resolved_spec), _ALLOWED_GATE_STATUSES)` (`GateError` on `draft` or invalid `goldfish_audit`); (4) validates `write_scope_patterns = parse_write_scope(resolved_spec)` (returns `[]` when `write_scope` key is omitted or `null`; raises `InputValidationError` if non-list or any item is not a non-empty relative POSIX glob string free of `\`, leading `/`, `X:` drive prefix, empty segments, `.`, or `..`) and `tdd_test_command = parse_test_command(resolved_spec, override=test_command)` (raises `InputValidationError` if `--test-command` override is blank/whitespace or frontmatter `test_command` is non-string; returns `None` if omitted/blank in frontmatter).
  - Test-file predicate `is_test_rel(rel_posix)` (no shell-token parsing of `tdd_test_command`): `not rel_posix.endswith((".spec.md", ".evidence.json"))` and `basename` (`rel_posix.rsplit("/", 1)[-1]`) matches `fnmatch.fnmatchcase` against any of `("test_*.py", "*_test.py", "*.test.*", "*.spec.*")` (excluding `conftest.py`, `__init__.py`, and fixtures). Confined non-symlink discovery (`os.walk(root, followlinks=False)` pruning `EXCLUDED_DIRS`, `.env*`, and symlinks via `os.lstat`) runs when `tdd_test_command is not None`: if `write_scope_patterns` is non-empty, `valid_paths` is the sorted unique list of confined regular files matching any `write_scope_patterns` glob (`fnmatch.fnmatchcase`) and `is_test_rel`; if `write_scope_patterns` is `[]`, `valid_paths` is the sorted unique list of confined regular files with `rel_posix.startswith("tests/")` and `is_test_rel`.
- `src/poseidon/prompt_builder.py`: for `artifact_path is not None` and `phase_kind in {"goldfish", "drift"}`, `ownership_instruction` says `"Return the complete audit report directly in your response ..."` (`goldfish`) or `"Return the complete drift report directly in your response ..."` (`drift`), followed by `"(or write it to '<path>' if permitted); do not fail if file-writing tools are unavailable — Poseidon saves the report atomically from your response."` (existing `core.py` Phase 4 logic retains pre-written `owned_path` files for `"herdr"` and local executors `{"antigravity", "claude-code", "codex", "opencode"}`, falls back to saving from `stdout` for those 4 local executors when `owned_path is None`, and always saves from response for `"api"`).

### 3.2 Output contract / side effects

- Round `<N>` for `specs/<name>.tdd.<N>.md` and `specs/<name>.tdd.<N>.evidence.json` uses `_next_tdd_number` (`max` existing `*.tdd.<k>.md` round `+ 1`): failed `--verify-only` runs write only `specs/<name>.tdd.<N>.evidence.json` (intentionally overwritten on retry of unpromoted round `<N>`, while each run's `.poseidon/evidence/<run_id>.json` records the SHA-256 at that run's completion), whereas an already-`implemented` spec with `.tdd.1.md` writes round `2`.
- Strict `verify_only` evaluation precedence: (1) `tdd_test_command is None` -> `status: "missing-command"`, `test_paths: []`, `invalid_paths: []`; (2) `valid_paths` empty -> `status: "invalid-paths"`, `test_paths: []`, `invalid_paths: ["<no-confined-test-files>"]`; (3) `run_test_command(tdd_test_command, cwd=root, timeout=DEFAULT_TEST_TIMEOUT_SECONDS)` (`300.0`s) -> `status: "passed"` iff `exit_code == 0 and not timed_out`, else `"failed"`. Any non-`"passed"` status writes `specs/<name>.tdd.<N>.evidence.json` (`verified: false`) and raises `TestEvidenceError` without writing `specs/<name>.tdd.<N>.md` or changing `spec.status` (exit `1` in both `--json` and plain modes).
- On `"passed"`: writes `specs/<name>.tdd.<N>.evidence.json` (`verified: true`, `exit_code: 0`) and deterministic `specs/<name>.tdd.<N>.md` (`phase: tdd`, `test_plan: <spec_rel>`, `tests: [{"name": Path(p).stem, "path": p}, ...]`, `passed: true`, `timestamp: YYYY-MM-DDTHH:MM:SSZ` from `utc_timestamp()`), transitions `spec.status` to `implemented`, returns the `.tdd.<N>.md` Markdown string from `PhaseRunner.run()`, and exits `0` (plain prints Markdown/status to `stdout`; `--json` emits the 19-key JSON envelope on `stdout` and progress on `stderr`).

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit/integration | Verifies all `--verify-only` CLI pre-check errors in exact §3.1 order exit `2` (plain `stderr` and `--json` 19-key `invalid-arguments` with empty `stderr`, zero wizard prompts, including `--scope-gate OFF`, missing `--phase`, and invalid `--executor`), all 5 programmatic `PhaseRunner.run(..., verify_only=True)` `InputValidationError` guards, and `--verify-only` absence on `poseidon audit --help` (`test_phase2_verify_only.py`) |
| T-2 | AC-2 | integration | Verifies `poseidon run --phase 2 --verify-only` (both `--json` and plain) on `audited`, `approved`, and `implemented` (`<N>=2`) specs (plus omitted `write_scope` `tests/` fallback, Windows-style `--test-command` override, ignored `--model`, invalid `config.yaml` failing closed with exit `2` on `--json` and exit `1` in plain mode, missing `.meta-skills/`, no API keys, and `ExecutionEngine.execute` patched to raise): runs tests, writes `.tdd.<N>.evidence.json` + `.tdd.<N>.md` + run manifest, transitions `status` to `implemented`, and returns `.tdd.<N>.md` content (`test_phase2_verify_only.py`) |
| T-3 | AC-3 | unit/integration | Verifies fail-closed order & precedence: symlinked/outside-workspace/missing spec exits `1` (`invalid-input` before gate), `draft` or bad `goldfish_audit` exits `1` (`gate-blocked`), malformed `write_scope` or blank `--test-command ""` exits `1` (`invalid-input`), missing `test_command` (`missing-command` even with zero tests), zero confined test files (`conftest.py`/`__init__.py` and symlinked tests ignored via `os.lstat` -> `invalid-paths` before `run_test_command`), and failing or timed-out `test_command` (`failed`, `tdd-evidence-failed` exit `1` in `--json` and plain, `spec.status` unchanged, retry reuses round `1`) (`test_phase2_verify_only.py`) |
| T-4 | AC-4 | unit/integration | Verifies `PromptBuilder` drift ownership prompt allows direct `stdout` response without `write_file`, and `PhaseRunner.run("4", ..., executor="antigravity")` both saves `specs/<name>.drift.1.md` from `stdout` when no file was pre-written and keeps an executor-written `owned_path` file when present (`test_phase2_verify_only.py`) |
| T-5 | AC-5 | unit | Verifies `SKILL.md` (`<= 250` lines, unchanged 8-item `consumes_commands`), `docs/harness-contract.md`, `docs/{,es/,pt/}usage.md`, and `docs/context/{cli,orchestrator}.md` (`<= 5500` chars) document `--verify-only` and `US-055`, and all doc/skill suites pass (`test_phase2_verify_only.py`) |

**Expected initial state:** all tests in `tests/test_phase2_verify_only.py` (T-1..T-5) are **RED** (`FAIL`); existing suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-030` (`tdd_evidence.py`), `US-047` (`run_output.py`), `US-049`/`US-051` (`SKILL.md`).
- **Main risk:** `--verify-only` rubber-stamping a spec without running real tests or breaking `SKILL.md` / context doc budgets (`5500` chars).
- **Mitigation:** `verify_only` unconditionally enforces `test_command` execution (`exit 0`) and non-empty confined non-symlink test files before writing `specs/<name>.tdd.<N>.md` or transitioning `status`; T-5 and `test_context_docs_budget.py` guard budgets.

## 6. [O] Observation Notes (ODD)

- Navigator runs `.venv\Scripts\poseidon.exe run --phase 2 --verify-only --json --spec <spec>` in a temporary workspace outside the repo with an `audited` spec and no API keys configured: verifies failing `pytest` exits `1` (`tdd-evidence-failed`, on-disk `status` stays `audited`, only `specs/<name>.tdd.1.evidence.json` written) and passing retry exits `0` (`spec_status: "implemented"`, `specs/<name>.tdd.1.md` + `specs/<name>.tdd.1.evidence.json` created with zero LLM calls).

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

- `us_id`: US-055
- `spec_version`: 0.1.3
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-29
- `status`: draft
- `goldfish_audit`: specs/US-055-phase2-verify-only-and-drift-stdout.audit.3.md
- `drift_report`: pending
