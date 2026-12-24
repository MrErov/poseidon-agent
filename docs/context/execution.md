# CONTEXT: execution

## Purpose
ExecutionEngine and delegators run inference through LiteLLM API or delegate to local CLIs (Claude Code, Codex, OpenCode, Antigravity) and persistent Herdr terminals, with timeout, cancellation, and artifact capture.

## Responsibilities
- **ExecutionEngine** (`execution_engine.py`): Routes to API (`_execute_api`) or delegators (`_execute_delegator`); extracts content from LiteLLM response; US-005 resets and captures best-effort `last_usage` (prompt/completion tokens and cost) immediately after API completion, before content validation; local executors leave it `None`
- **LocalCLIDelegator** (`delegator.py`): Spawns CLI subprocesses without shell; kills process tree on timeout while preserving partial stdout/stderr; adopts CLI-written artifacts; for `antigravity` invokes `agy` with stream-json stdin/argv and `--disable-slash-commands` (US-040), parses the last `result` event, computes `last_step_count` (`step_count`) from `step_update` events, and resolves the binary via mapping, env override, PATH, or `~/.gemini/bin/agy(.exe)`; **US-039** writes opt-in scrubbed traces under `.poseidon/traces/<run_id>.jsonl` when `POSEIDON_TRACE=1` (mirrored as `ExecutionEngine.last_step_count`, keeping `last_usage=None`); **US-040** supports per-call `timeout_seconds` and fail-closed post-timeout adoption of newly written valid artifacts (`adopted_after_timeout=True`) after `_kill_process_tree` without retrying
- **HerdrDelegator** (`herdr_delegator.py`): Manages persistent JSON-RPC connection to `hc connect`; runs agents in persistent, headless, or headless-in-terminal modes; reuses live terminals; detects fatal provider errors; supports resume

## Public interface
- `ExecutionEngine.execute(messages, executor, model_name, herdr_agent, phase_kind, artifact_path, cancel_event)` — Returns response content
- `LocalCLIDelegator.execute(prompt, cli_type, model, artifact_path, phase_kind, *, trace_root=None, run_id=None, timeout_seconds=None)` — Returns CLI stdout
- `HerdrDelegator.execute(prompt, cli_type, phase_kind, artifact_path, cancel_event)` — Returns agent output
- `HerdrDelegator.resume(terminal)` — Resume existing Herdr terminal
- `HerdrDelegator.kill_terminal(address)` — Force kill terminal (used by TUI Ctrl+X)
- `HerdrDelegator.from_settings(settings, debug)` — Factory from config.yaml herdr section

## Dependencies
- Internal: shared_kernel (types, utils, exceptions, console, failures), artifacts (read_owned_artifact, was_written_since), prompt_builder (PromptBuilder.format_for_cli)
- External: litellm (optional, lazy import), subprocess, threading, queue, json, base64, uuid, signal, atexit

## Persistence / State
- **LocalCLIDelegator**: No persistent state; `last_artifact_path` set after successful artifact adoption
- **HerdrDelegator**: Spawns `hc connect` subprocess per session; writes prompt files to `.poseidon/tmp/*.prompt.md`; tracks `last_terminal_address`, `last_artifact_path`, `audit_round`, `last_findings`; cleans stale prompts on startup/exit

## Commands
- Build: N/A (library modules)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_delegator.py tests/test_herdr_delegator.py tests/test_execution_engine.py`
- Run: Via `poseidon run` with `--executor api|claude-code|codex|opencode|antigravity|herdr`

## Gotchas / Observed tech debt
- **HerdrDelegator** is 947 lines with three execution modes (persistent, headless, headless_in_terminal) and complex terminal lifecycle
- JSON-RPC protocol with `hc connect` is external dependency; no version pinning
- Fatal error detection (`failures.find_fatal_error`) uses hardcoded markers; provider-specific
- Local CLI command lines hardcoded (`claude -p`, `codex exec -`, `opencode run`, `agy --input-format stream-json --output-format stream-json --disable-slash-commands`); CLI updates may break
- `HerdrDelegator._wait_for_turn` polls with progress reporting; total timeout per phase configurable
- Execution emits JSONL events through `utils.log_event`; the orchestrator adds run correlation and exports buffered OTLP spans when `POSEIDON_OTLP_ENDPOINT` is set

## Last updated
2026-12-23 (US-040)