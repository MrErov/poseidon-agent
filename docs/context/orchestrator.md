# CONTEXT: orchestrator

## Purpose
PhaseRunner coordinates the full Keel Nav phase lifecycle: validates gates, loads cold memory, builds prompts, executes via ExecutionEngine, saves artifacts, and transitions spec state.

## Responsibilities
- Resolve phase file from `.meta-skills/` using aliases and prefixes
- Validate Goldfish gate before TDD phase (phase 2)
- Build message list via PromptBuilder (cold memory + spec + context + graph context + artifact ownership)
- Execute via ExecutionEngine (API, local CLI, or Herdr)
- Save session for API executor resume capability
- Save artifacts atomically (spec, audit, drift, observation) after unified contract validation
- Update spec frontmatter status and report fields on phase completion (Poseidon is the single state owner; phase skills never edit spec metadata)
- Emit structured JSONL events via `utils.log_event`
- **US-003/US-011 (certified): dashboard hook and staged policy evaluation** — after a successful phase 1a artifact save, `create_dashboard()` is called once (best-effort; failure emits `fatal_error` and never changes the phase result). Policies are loaded once after run-context setup and before `_run_phase()`: `_has_policy_stage()` decides whether preflight and/or terminal evaluation runs. Preflight calls `evaluate_policy_stage(event, config, stage="preflight")` before `phase_start`; terminal builds the 15-field final event and calls the two-argument `evaluate_policy()` once before the OTLP flush. Decisions carry `stage`, `mode` and `enforced`; a binding deny raises `PolicyViolationError` (preflight before execution, terminal after the certified terminal steps and only on success).
- **US-002 (certified): run correlation and OTLP flush** — `run()` computes the six correlation fields plus resolved executor/model, sets a thread-local context before `phase_start`, and flushes the run's buffered events in `finally`; `log_event` merges that context into every event, and export failures never change the phase result
- **US-005 (certified): real run metrics** — monotonic duration starts before run-context construction; terminal order is terminal policy decision → possible outcome override → pure metrics build/one-shot export → trace flush → evidence manifest write → context cleanup → notification → deferred `PolicyViolationError`, with independent 5-second budgets. `human_override_reason="audit_limit"` is set only for an actual `--force` bypass of the Goldfish round limit, never for every forced run.
- **US-012 (certified): run evidence manifest** — after the best-effort trace flush and before cleanup/notify, `run()` snapshots the JSONL chain, hashes the input spec, effective config and saved artifact, and writes `.poseidon/evidence/<run_id>.json`; the builder is pure, the writer is atomic, and any failure logs one `error` mentioning the evidence manifest without changing the result, artifact or exit code. `spec_input_hash` is captured before phase execution (null for 1a/0); `spec_hash`/`artifact_hash` are captured at manifest time.
- **US-014 (certified): human decision provenance** — `_check_audit_limit` requires a non-blank `approved_by` for an actual `--force` bypass and rejects a provided blank reason before execution; it builds one 8-key override from the captured `spec_input_hash`, emits `human_override` after `phase_start` and before `llm_call`, and passes the same dict to the terminal manifest. Below the limit or without `--force` no provenance is created; `human_override_reason="audit_limit"` and the metrics counter remain limited to the actual bypass.
- **US-004 (certified): auto-export hook** — after `_update_spec_metadata` completes for phase kinds `context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`, if `workspace.auto: true` and `workspace.export != none`, run `workspace export` (not `check`); reads final frontmatter values after `_update_spec_metadata` so manifest `goldfish_audit`/`drift_report` reflect post-transition state; failure emits `log_event("error", error="workspace export failed", error_type="workspace_export", phase=<phase>)` and does not affect phase result or artifact
- **US-009 (certified): terminal notifications** — the last step of `run()`'s terminal `finally`, after US-003 policy → US-005 metrics → US-002 trace flush → cleanup, calls `notify_run_end()` once with the local run context; channels are opt-in via `POSEIDON_NOTIFY_DESKTOP=1` and nonempty `POSEIDON_NOTIFY_WEBHOOK_URL`, desktop uses native argv per platform and webhook one JSON POST (5 s, no retries); channel failures are isolated and sanitized and never change the phase result, artifact or exit code; validation before a run starts sends nothing
- **US-023 (certified): deterministic Phase 1b gates** — before any completion, session save or execution, `_run_phase` runs `validate_spec_for_goldfish(specification, root=get_working_dir(), today=date.today())` when the phase kind is `goldfish` and a spec is present; on save, `_save_artifact` keeps the base contract validator first and then validates the report against the spec's `us_id`/`spec_version` and `round_for_path(artifact_path)`, re-raising as `ArtifactValidationError("artifact invalid: ...")`. A failed preflight or save writes no artifact/directory and never transitions the spec.
- **US-028 (certified): single state owner and unified validation** — `_validate_artifact` is the single validation boundary: it reads spec frontmatter via `SpecStateMachine.read_frontmatter_fields` when the spec exists and calls `validate_phase_artifact(phase_kind, content, spec_id=..., spec_version=..., audit_round=round_for_path(artifact_path), today=date.today())`, wrapping failures as `ArtifactValidationError("artifact invalid: ...")`. `_save_artifact` strips one outer fence then validates before writing; owned local CLI/Herdr artifacts are validated as written after adoption and before the "Kept"/"Saved to" message, `_update_spec_metadata`, audit retention, dashboard, workspace export or manifest success. Failed owned validation leaves the agent-written file untouched and the spec unchanged; `_last_artifact_path` stays `None`.
- **US-029: opt-in write scope gate** — resolved mode is CLI override > config `scope_gate` > `off`; `off` never parses `write_scope`, snapshots or writes reports. Non-off resolves allowed patterns (built-in phase scope + sorted union of spec `write_scope`), calls `parse_write_scope` before `snapshot_workspace` and execution, then after a successful executor return evaluates `diff_snapshot`, always writes `.poseidon/scope-gate/<run_id>.json`, and in `enforce` raises `ScopeViolationError("scope violation: ...; report: ...")` before session save, artifact validation/adoption/save, Saved/Kept messages, metadata transition, retention, dashboard or auto-export. `observe` records violations and continues normally. Snapshot/report detection is post-hoc integrity evidence, not a sandbox; violation paths can feed `plan_rollback`/`apply_rollback` directly.
- **US-030: verifiable TDD evidence** — resolved `evidence_mode` is config `evidence_mode` > `off`. Only non-off `tdd` runs parse `test_command` (CLI `--test-command` > spec frontmatter > none) and validate `--allow-unverified-tdd`/`--approved-by`/`--override-reason` before snapshot or execution. After any scope-gate evaluation/report (so Poseidon's own evidence file is not a scope violation), Poseidon validates the fence-stripped TDD contract, extracts `tests[].path`, validates those paths, optionally runs `test_command` (timeout 300 s, output truncated to 8000 chars), and atomically writes `specs/<name>.tdd.<N>.evidence.json`. The US-012 manifest links `tdd_evidence_path`/`tdd_evidence_hash` on success and error runs; unverified evidence warns and continues in `warn`, allows with an explicit override, or raises `TestEvidenceError` before session save/spec transition in `enforce`. `off` never parses commands, validates paths, spawns subprocesses or writes evidence.

## Public interface
- `PhaseRunner.__init__` — Accepts optional console, delegator, herdr_delegator, model_router, model_routing
- `PhaseRunner.run(phase, spec_path, model_name, context_path, executor, herdr_agent, cancel_event, resume_session, force=False, approved_by=None, override_reason=None, scope_gate=None, test_command=None, allow_unverified_tdd=False)` — Main entry point; returns generated content. `force` bypasses the Goldfish audit-round limit for phase 1b only and then requires a non-blank `approved_by`; `override_reason` defaults to `audit limit override`; `scope_gate` overrides config `scope_gate` for this run; `test_command` overrides spec `test_command` and `allow_unverified_tdd` records an explicit TDD evidence override (US-030).
- `PhaseRunner._save_session` / `_load_session` — API session persistence
- `PhaseRunner._validate_artifact` — Shared strict validation boundary for API save and owned artifacts (US-028)
- `PhaseRunner._save_artifact` — Validates then writes the artifact atomically
- `PhaseRunner._update_spec_metadata` — Spec status transition + report linking
- `PhaseRunner._write_evidence_manifest` — Best-effort terminal manifest build/write (US-012)

## Dependencies
- Internal: config (ConfigManager), execution (ExecutionEngine), state_machine (SpecStateMachine), prompt (PromptBuilder), artifact_contract (validate_phase_artifact), artifacts (round_for_path), goldfish_contract (validate_spec_for_goldfish), model_router (ModelRouter), notifications (notify_run_end), scope_gate (builtin_scope, evaluate_scope, parse_write_scope, snapshot_workspace, write_scope_report), shared_kernel (types, utils, exceptions, console, evidence)
- External: rich (Console, Markdown), yaml, threading, pathlib

## Persistence / State
- Reads `.meta-skills/<phase>.md` cold memory
- Reads/writes `specs/<spec>.spec.md` and artifacts
- Reads/writes `.poseidon/sessions/session_<phase>_*.json` for API resume
- Writes `.poseidon/logs/poseidon.log.jsonl` via `log_event` (phase_start, llm_call, llm_response, phase_end, error)
- Writes `.poseidon/evidence/<run_id>.json` per run after the trace flush (US-012)
- Writes `.poseidon/scope-gate/<run_id>.json` after a successful executor return when `scope_gate` is `observe` or `enforce` (US-029)
- Thread-local run context, OTLP buffer and JSONL chain live in `utils.py`; `run()` clears both context and chain after the manifest write

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_core.py`
- Run: Via `poseidon run` CLI command

## Gotchas / Observed tech debt
- Goldfish limit: `core.py` defines `MAX_AUDIT_ROUNDS = 3` (module constant, not configurable). `_check_audit_limit` counts existing `specs/<base>.audit.*.md`; at/over the limit it raises `InputValidationError` unless `force=True` and `approved_by` is non-blank, which sets `human_override_reason="audit_limit"`, emits the US-014 event and stores the manifest object for that actual bypass only.
- 1201 lines; single `run()` method handles 6 phase kinds (`context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`) with branching logic
- Phase kind resolution via `_phase_kind()` uses filename prefix mapping and string matching
- Artifact path determination (`_artifact_path`) couples to spec naming convention
- Session resume for API executor saves full message history; no size limit
- `log_event` is called from several phase steps, but US-002 centralizes correlation and export through the run context and a single `finally` flush
- **US-004 auto-export hook (certified):** adds a new integration point after `_update_spec_metadata`; requires `workspace` config from `ConfigManager`; auto-export runs `export` only (not `check`) and reads spec frontmatter after metadata transition so manifest reflects final `goldfish_audit`/`drift_report`; failure is logged via `log_event` but does not change phase outcome

## Last updated
2026-12-20 (skill 0.1.0)