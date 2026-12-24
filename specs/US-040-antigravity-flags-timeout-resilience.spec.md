---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-040
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-23
status: certified
goldfish_audit: specs/US-040-antigravity-flags-timeout-resilience.audit.1.md
drift_report: specs/US-040-antigravity-flags-timeout-resilience.drift.1.md
write_scope:
  - src/poseidon/config_manager.py
  - src/poseidon/delegator.py
  - src/poseidon/core.py
  - src/poseidon/main.py
  - tests/test_timeout_resilience.py
  - tests/test_antigravity_executor.py
  - docs/context/config.md
  - docs/context/execution.md
  - docs/context/orchestrator.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_timeout_resilience.py tests/test_antigravity_executor.py'
---

## 1. [M] User Story

**As a** Poseidon operator running phases via Antigravity (`agy`)
**I want** `antigravity` to pass `--disable-slash-commands` by default, `config.yaml` to support configurable local CLI timeouts (`role.timeout_seconds > cli_timeout_seconds > 300.0`), and `LocalCLIDelegator`/`PhaseRunner` to adopt a newly written valid artifact fail-closed after a timeout
**so that** local CLI runs avoid external slash-command prompt overhead, can tune phase timeouts cleanly, and never waste completed runs when a CLI times out after writing a valid artifact

**Bounded context:** `config`, `execution`, and `orchestrator` (references: `docs/context/config.md`, `docs/context/execution.md`, `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Adding a separate `roles.<r>.effort` config key or `--effort` CLI flag (`roles.<r>.model` remains the single source of truth because Antigravity model IDs already encode effort tiers)
- Automatic retries after timeout or changes to `HerdrDelegator` timeouts (`herdr.wait_timeout_seconds`, `herdr.total_timeout_seconds`, `herdr.phase_timeouts`)
- Pre-turn context bootstrapping (covered by US-041) or docs slimming (covered by US-042)
- Changing `ExecutionEngine.execute` or `PhaseRunner.run` signatures, or adding new dependencies

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `LocalCLIDelegator.execute(prompt, "antigravity", ...)` with or without a model | subprocess is spawned | argv is `[executable, "--input-format", "stream-json", "--output-format", "stream-json", "--disable-slash-commands"]` plus `["--model", model.strip()]` when a non-blank model is provided; no approval flags are added; all affected argv assertions in `tests/test_antigravity_executor.py` are updated and pass |
| AC-2 | `config.yaml` with optional top-level `cli_timeout_seconds` and/or `roles.<name>.timeout_seconds` | `ConfigManager.load()`, `ConfigManager.resolve(...)`, and `poseidon run` execute | valid finite `int`/`float > 0` (excluding `bool`) is accepted and coerced to `float`; invalid values (`bool`, `str`, `<= 0`, `NaN`, `inf`, list/dict) raise `ConfigValidationError`; `ExecutionConfig.timeout_seconds` resolves with precedence `role.timeout_seconds > cli_timeout_seconds > None` (including when no role is selected, falling back to `cli_timeout_seconds` or `None`); `poseidon run` constructs `LocalCLIDelegator(timeout_seconds=execution.timeout_seconds)` when `execution.timeout_seconds is not None` and `executor != "herdr"` |
| AC-3 | `LocalCLIDelegator.execute(..., artifact_path=..., phase_kind=..., timeout_seconds=...)` hits `TimeoutExpired` | `_run` times out | `_kill_process_tree(process)` runs before any artifact disk check and partial trace/step_count handling from US-039 still runs; if `artifact_path is not None` and `read_owned_artifact(artifact_path, phase_kind, modified_since=started_at)` returns `(path, content, _)`, `execute` sets `last_artifact_path = path`, sets `adopted_after_timeout = True`, and returns `content` without retrying; if `artifact_path is None`, missing, stale (`mtime < started_at`), or structurally invalid, `adopted_after_timeout` stays `False` and `execute` raises `DelegationError(f"{normalized_cli} exceeded the {effective_timeout}-second timeout.")`; invalid `timeout_seconds` passed to `execute` (`bool`, non-numeric, `<= 0`, non-finite) raises `ValueError` |
| AC-4 | `PhaseRunner._run_phase` receives content from a local executor with `delegator.adopted_after_timeout is True` | post-execution artifact handling runs | `PhaseRunner._validate_artifact` runs first (fail-closed: a semantically invalid artifact raises `ArtifactValidationError` without emitting `artifact_adopted_after_timeout`, printing adoption notice, or transitioning the spec); when `_validate_artifact` passes, `PhaseRunner` prints a yellow warning (`markup=False`), emits `log_event("artifact_adopted_after_timeout", phase=phase, executor=executor, artifact_path=self._display_path(artifact_path))` (passing `validate_event`), and proceeds with normal metadata transition |
| AC-5 | implementation complete | targeted tests and docs checks run | `tests/test_timeout_resilience.py` covers AC-1..AC-4; `tests/test_antigravity_executor.py` passes; `docs/context/config.md`, `docs/context/execution.md`, and `docs/context/orchestrator.md` document `US-040`, `--disable-slash-commands`, `cli_timeout_seconds`, and `artifact_adopted_after_timeout` (with `docs/context/config.md` noting `roles.<r>.model` as the single source of truth for effort) |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/config_manager.py`:
  - `ExecutionConfig` adds `timeout_seconds: float | None = None` (default `None` preserves positional/keyword compatibility).
  - `_TOP_LEVEL_KEYS` adds `"cli_timeout_seconds"`; `_ROLE_KEYS` adds `"timeout_seconds"`.
  - Both keys accept `None` (treated as unset) or finite `int | float > 0` (`not isinstance(v, bool)` and `math.isfinite(v)`), raising `ConfigValidationError` otherwise in both `load()` and `resolve()`.
- `src/poseidon/delegator.py`:
  - `LocalCLIDelegator.adopted_after_timeout: bool` (initialized `False`, reset to `False` at start of every `execute()` call before any validation).
  - `LocalCLIDelegator.execute(..., *, trace_root: Path | None = None, run_id: str | None = None, timeout_seconds: float | None = None) -> str`: when `timeout_seconds is not None`, validates finite `int | float > 0` (not `bool`), raising `ValueError` otherwise, and coerces to `float`; defaults to `self.timeout_seconds`.
  - `LocalCLIDelegator._run(self, command: list[str], prompt: str, normalized_cli: str, timeout_seconds: float | None = None) -> tuple[str, str, int, bool]`: uses `effective_timeout = self.timeout_seconds if timeout_seconds is None else timeout_seconds`.
- `src/poseidon/main.py`:
  - `run` passes `delegator=LocalCLIDelegator(timeout_seconds=execution.timeout_seconds)` to `PhaseRunner` when `execution.timeout_seconds is not None` and `executor != "herdr"`, else `delegator=None`.

### 3.2 Output contract / side effects

- Antigravity argv always includes `--disable-slash-commands` immediately after `--output-format stream-json`.
- Timeout recovery order is strictly: `_kill_process_tree` → partial `last_step_count` & opt-in `write_cli_trace(..., timed_out=True)` → `read_owned_artifact(artifact_path, phase_kind, modified_since=started_at)` (only when `artifact_path is not None`) → `PhaseRunner._validate_artifact` → yellow console warning + `log_event("artifact_adopted_after_timeout", ...)` → existing "Kept" + `_update_spec_metadata`.
- No automatic retries are performed on timeout.
- `docs/context/config.md`, `docs/context/execution.md`, and `docs/context/orchestrator.md` document `US-040`, `--disable-slash-commands`, `cli_timeout_seconds`, and `artifact_adopted_after_timeout`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `LocalCLIDelegator.execute` for `antigravity` passes `--disable-slash-commands` with and without `--model` and no approval flags; `tests/test_antigravity_executor.py` argv assertions updated |
| T-2 | AC-2 | unit/CLI | `ConfigManager.load` and `resolve` validate `cli_timeout_seconds` and `roles.<r>.timeout_seconds` (rejecting `bool`, `<= 0`, `NaN`, `inf`, strings), enforce `role > cli_timeout_seconds > None` (including role-less resolution), and `poseidon run` wires `execution.timeout_seconds` to `LocalCLIDelegator` |
| T-3 | AC-3 | unit | `LocalCLIDelegator.execute` on `TimeoutExpired` kills process tree first, adopts newly written valid artifact setting `adopted_after_timeout=True` and `last_artifact_path`, rejects missing/stale/invalid artifacts with exact `DelegationError` and `adopted_after_timeout=False`, resets `adopted_after_timeout` at start of next call, and validates per-call `timeout_seconds` |
| T-4 | AC-4 | integration | `PhaseRunner.run` adopts valid post-timeout artifact emitting yellow warning and `artifact_adopted_after_timeout` (passing `validate_event`) and transitions spec; semantically invalid post-timeout artifact fails closed with `ArtifactValidationError` without event or spec transition |
| T-5 | AC-5 | unit | `docs/context/config.md`, `docs/context/execution.md`, and `docs/context/orchestrator.md` document `US-040`, `--disable-slash-commands`, `cli_timeout_seconds`, `artifact_adopted_after_timeout`, and `roles.<r>.model` as single source of truth |

**Expected initial state:** all **RED** (`FAIL`).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Section 1 has As-a/I-want/So-that format | [x] |
| G2 | Out-of-scope list is non-empty | [x] |
| G3 | 3-7 acceptance criteria, all testable | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Section 3 is complete with all required signatures | [x] |
| G6 | Total file <= max_lines (200) | [x] |
| G7 | No sections added or reordered | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-040
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-23
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
