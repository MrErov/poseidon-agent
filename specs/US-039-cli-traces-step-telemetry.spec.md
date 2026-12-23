---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-039
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-23
status: certified
goldfish_audit: specs/US-039-cli-traces-step-telemetry.audit.3.md
drift_report: specs/US-039-cli-traces-step-telemetry.drift.2.md
write_scope:
  - src/poseidon/utils.py
  - src/poseidon/delegator.py
  - src/poseidon/execution_engine.py
  - src/poseidon/core.py
  - tests/test_cli_traces.py
  - docs/context/shared_kernel.md
  - docs/context/execution.md
  - docs/context/orchestrator.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_cli_traces.py tests/test_antigravity_executor.py'
---

## 1. [M] User Story

**As a** Poseidon operator diagnosing local CLI runs
**I want** opt-in scrubbed CLI traces under `.poseidon/traces/<run_id>.jsonl` controlled by `POSEIDON_TRACE=1` (preserving partial stdout on timeout) and deterministic `step_count` telemetry from Antigravity `stream-json`
**so that** multi-step agent trajectories can be inspected offline with zero LLM token overhead and without leaking secrets or overloading `POSEIDON_LOG_JSON`

**Bounded context:** `shared_kernel`, `execution`, and `orchestrator` (references: `docs/context/shared_kernel.md`, `docs/context/execution.md`, `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Changing `antigravity` CLI argv flags (`--disable-slash-commands`), `config.yaml` timeout keys, or post-timeout artifact adoption (covered by US-040)
- Pre-turn context bootstrapping for Phases 1b/4 (covered by US-041) or slimming existing `docs/context/*.md` files (covered by US-042)
- Modifying `metrics.py`, `extract_usage`, `RunMetrics`, `ExecutionEngine.execute` signature, `POSEIDON_LOG_JSON` behavior, or `status.py`
- Parsing unverified token-count fields from Antigravity `result` payloads or adding dependencies

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `POSEIDON_TRACE` env var (`"1"` vs unset/other) and `POSEIDON_LOG_JSON="1"` | `is_trace_enabled()`, `LocalCLIDelegator.execute`, and `write_cli_trace(...)` run | `is_trace_enabled()` returns `True` iff `os.environ.get("POSEIDON_TRACE", "").strip() == "1"`; `LocalCLIDelegator.execute` gates trace writes solely on `is_trace_enabled()` (so `POSEIDON_LOG_JSON="1"` alone never writes traces), resolves `effective_run_id = run_id if run_id is not None else current_run_id()` and `effective_root = trace_root if trace_root is not None else get_working_dir()` (skipping silently if `effective_run_id` is `None` or blank without falling back when `run_id=""`); `write_cli_trace` does not inspect env vars, atomically writes/overwrites UTF-8 inside `<root>/.poseidon/traces/<run_id>.jsonl`, and returns `None` without raising on invalid `run_id` (`fullmatch` of `[A-Za-z0-9._-]+`, excluding `.`/`..`), `max_bytes` smaller than the truncation marker, or symlink/root escapes |
| AC-2 | raw CLI stdout containing JSON dicts/lists with sensitive keys (`token`, `api_key`, etc.), free-text secrets (`Bearer ...`, `sk-...`, `AIza...`, `ghp_...`, `glpat-...`, `xoxb-...`, `*_KEY=...`, single-line or multi-line PEM private keys), blank/scalar/non-JSON lines, or content exceeding `max_bytes` | `scrub_text_secrets(text)` and `write_cli_trace(root, run_id, raw_stdout, timed_out=..., max_bytes=...)` run | multi-line PEM private key blocks in `raw_stdout` are replaced with `[REDACTED]` before splitting lines so intermediate key-body lines never leak; blank lines are skipped; JSON dicts/lists pass through `redact_sensitive` and recursive `scrub_text_secrets` on string values; non-JSON or JSON-scalar lines are wrapped as `{"event": "raw_line", "line": <scrubbed>}`; when `timed_out=True` and all lines plus `{"event": "trace_timeout", "timed_out": true}\n` fit within `max_bytes`, that marker is appended; if any line or `trace_timeout` would exceed `max_bytes` (default `262144`), output stops and ends with `{"event": "trace_truncated", "timed_out": <bool>}\n` keeping total UTF-8 bytes `<= max_bytes` (returning `None` if `max_bytes` is smaller than that marker's UTF-8 byte length) |
| AC-3 | `LocalCLIDelegator._run` encounters `subprocess.TimeoutExpired` carrying partial `stdout`/`stderr` (`bytes` decoded UTF-8 `errors="replace"`, `str`, or `None`), a nonzero exit code, or a failing `write_cli_trace` | `LocalCLIDelegator.execute` runs with `POSEIDON_TRACE=1` | `_run` kills the process tree first and returns `(partial_stdout, partial_stderr, -1, True)`; `execute` computes `last_step_count` (for `antigravity`), writes traces on success, nonzero exit, and timeout (with `timed_out=True` emitting `trace_timeout` or `trace_truncated` with `timed_out: true`), isolates any trace-write exception so execution outcome is unchanged, and on timeout raises the exact `DelegationError(f"{normalized_cli} exceeded the {self.timeout_seconds}-second timeout.")` |
| AC-4 | Antigravity `stream-json` stdout with `{"event": "step_update", "step_update": {"step_index": <int>, "state": <str>}}` vs non-antigravity CLI | `LocalCLIDelegator.execute`, `ExecutionEngine.execute`, and `PhaseRunner._run_phase` run | `LocalCLIDelegator.last_step_count` counts distinct non-bool integer `step_index` values inside nested `step_update` dicts of `event == "step_update"` lines (falling back to count of `step_update` dicts with `state == "DONE"` when no integer `step_index` appears; `None` for non-antigravity CLIs); `ExecutionEngine.last_step_count` mirrors it (including on `DelegationError`) with `last_usage is None` and `ExecutionEngine.execute` signature unchanged; `PhaseRunner._run_phase` emits additive opaque `step_count` on `log_event("llm_response", ...)` (compatible with v1 `validate_event`) iff `step_count is not None` |
| AC-5 | implementation complete | targeted tests and docs assertions run | `tests/test_cli_traces.py` covers AC-1..AC-4; `tests/test_antigravity_executor.py` stays green; `docs/context/shared_kernel.md`, `docs/context/execution.md`, and `docs/context/orchestrator.md` each document `US-039`, `POSEIDON_TRACE`, and `step_count` |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/utils.py`:
  - `MAX_TRACE_BYTES: int = 262_144`
  - `is_trace_enabled() -> bool`: returns `os.environ.get("POSEIDON_TRACE", "").strip() == "1"`.
  - `current_run_id() -> str | None`: returns non-empty `str` `_STATE.context["run_id"]` when active, else `None`.
  - `scrub_text_secrets(text: str) -> str`: replaces PEM private key blocks, `Bearer <tok>`, known API key prefixes (`sk-`, `AIza`, `gh[pousr]_`, `glpat-`, `xox[baprs]-`), and `*_KEY|*_TOKEN|*_SECRET|*_PASSWORD` assignments with `[REDACTED]` (preserving `Bearer ` prefix and assignment key/separator).
  - `write_cli_trace(root: Path, run_id: str, raw_stdout: str, *, timed_out: bool = False, max_bytes: int = MAX_TRACE_BYTES) -> Path | None`: pure writer (does not check `POSEIDON_TRACE`); validates `run_id` (`re.fullmatch(r"[A-Za-z0-9._-]+", run_id)` and not `.`/`..`), `max_bytes >= len(truncated_marker_bytes)` (UTF-8 bytes including trailing `\n`), and rejects symlinks on `.poseidon`, `.poseidon/traces`, and `<run_id>.jsonl` relative to `Path(root).resolve()` with `resolved.is_relative_to(traces_dir.resolve())`; replaces multi-line PEM blocks in `raw_stdout` before splitting lines, atomically writes/overwrites UTF-8 (`newline="\n"`), and returns written `Path` or `None`; never raises.
- `src/poseidon/delegator.py`:
  - `LocalCLIDelegator.last_step_count: int | None` (initialized `None`, reset at start of `execute`).
  - `LocalCLIDelegator._antigravity_step_count(stdout: str) -> int`: parses JSON dict lines where `event == "step_update"` and `isinstance(event.get("step_update"), dict)`; returns count of distinct non-bool int `step_index` values if any, else count of nested dicts with `state == "DONE"`.
  - `LocalCLIDelegator.execute(self, prompt: str, cli_type: str, model: str | None = None, artifact_path: Path | None = None, phase_kind: str | None = None, *, trace_root: Path | None = None, run_id: str | None = None) -> str`.
  - `LocalCLIDelegator._run(self, command: list[str], prompt: str, normalized_cli: str) -> tuple[str, str, int, bool]` returns `(stdout, stderr, returncode, timed_out)` decoding `TimeoutExpired` `bytes` with `utf-8`, `errors="replace"`.
- `src/poseidon/execution_engine.py`:
  - `ExecutionEngine.last_step_count: int | None` (initialized `None`, reset at start of `execute`); `ExecutionEngine.execute(...)` signature unchanged.

### 3.2 Output contract / side effects

- When `is_trace_enabled()` is `False`, zero files or directories are created under `.poseidon/traces/`.
- When `is_trace_enabled()` is `True`, `LocalCLIDelegator.execute` resolves `effective_run_id = run_id if run_id is not None else current_run_id()` and `effective_root = trace_root if trace_root is not None else get_working_dir()`; if `effective_run_id` is `None` or blank it skips silently, otherwise calls `write_cli_trace` on success, nonzero exit, and timeout; trace write errors never alter execution outcome.
- `PhaseRunner._run_phase` emits `step_count` on `log_event("llm_response", ...)` only when `getattr(self.execution_engine, "last_step_count", None)` is not `None`; `ExecutionEngine.last_usage` remains `None` for local executors.
- `docs/context/shared_kernel.md`, `docs/context/execution.md`, and `docs/context/orchestrator.md` document `US-039`, `POSEIDON_TRACE`, and `step_count`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `is_trace_enabled` responds only to `POSEIDON_TRACE=1` (independent of `POSEIDON_LOG_JSON`); `current_run_id` and `trace_root`/`run_id` override precedence work (skipping silently when `None`); `write_cli_trace` writes/overwrites atomically inside `.poseidon/traces/`, rejects invalid `run_id` (`.`, `..`, `../x`, `a/b`, `"ok\n"`, `""`), tiny/non-positive `max_bytes`, and symlink escapes without raising |
| T-2 | AC-2 | unit | `scrub_text_secrets` and `write_cli_trace` redact JSON keys and free-text secret patterns (PEM, Bearer, `sk-`, `AIza`, `ghp_`, `glpat-`, `xoxb-`, `*_KEY=`), skip blanks, wrap scalar/non-JSON lines as `raw_line`, emit `trace_timeout` when `timed_out=True` without truncation, and enforce `max_bytes` with `trace_truncated` marker |
| T-3 | AC-3 | unit | `LocalCLIDelegator._run` and `execute` on `TimeoutExpired` (bytes/str/None partial stdout) kill process tree, compute partial `last_step_count`, write partial trace with `timed_out=True` (and on nonzero exit) when `POSEIDON_TRACE=1`, isolate trace write errors, and raise exact timeout `DelegationError` |
| T-4 | AC-4 | integration | `_antigravity_step_count` counts distinct int `step_index` (ignoring bools) or falls back to `state == "DONE"`; `ExecutionEngine.last_step_count` mirrors it (including on `DelegationError`) with `last_usage is None`; `PhaseRunner` logs `step_count` on `llm_response` for `antigravity` (passing `validate_event`) and omits it for `api` |
| T-5 | AC-5 | unit | `docs/context/shared_kernel.md`, `docs/context/execution.md`, and `docs/context/orchestrator.md` each contain `US-039`, `POSEIDON_TRACE`, and `step_count` |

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

- `us_id`: US-039
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-23
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
