# CONTEXT: orchestrator

## Purpose
`PhaseRunner` coordinates the Keel Nav phase lifecycle: validates preflight/audit gates, bootstraps deterministic context, builds prompts, delegates execution via `ExecutionEngine`, enforces post-hoc integrity checks, validates/saves artifacts, transitions spec state, and emits telemetry/evidence.

## Responsibilities
- Resolve phase cold memory via **US-046** unified local-first `.meta-skills/` + bundled `provision.resolve_effective_skill` fallback (failing closed on local symlinks/non-regular conflicts; preserving gate-before-cold-memory for absent aliases), enforce Goldfish round limits (`MAX_AUDIT_ROUNDS = 3`; `--force` bypass requires non-blank `approved_by` and records `human_override` provenance), and **US-044** reject `resume_session is not None` on Phase 1b fail-closed before cold memory, audit limits, preflight, sessions, or model calls
- Enforce fail-closed audit gates before cold-memory load or model calls: **US-031** Phase 2 (`tdd`, `_ALLOWED_GATE_STATUSES`) and **US-034** Phase 3 (`odd`, `_ODD_GATE_STATUSES = {"approved", "implemented"}`) and Phase 4 (`drift`, `_DRIFT_GATE_STATUSES = {"implemented", "observed"}`) call `SpecStateMachine.validate_gate` → read-only `verify_audit_evidence(Path(spec_path), root=get_working_dir(), today=date.today())` with `historical=True`
- Run deterministic Phase 1b spec preflight (`validate_spec_for_goldfish`) before execution; **US-041** deterministic pre-turn bootstrapping when `--context` is omitted (preserving explicit `--context` verbatim): Phase 1b pre-loads `audit_round` and confined referenced `docs/context/*.md` via `goldfish_contract.CONTEXT_DOC_PATTERN`; Phase 4 pre-loads `drift_round`, confined `goldfish_audit`, and a read-only `write_scope` inventory skipping `poseidon.snapshots.EXCLUDED_DIRS`, `.env*`, and symlinks, capped at `MAX_BOOTSTRAPPED_SCOPE_FILES` (25) without dumping source contents
- Execute via `ExecutionEngine` (`api`, local CLIs, `herdr`), save API resume sessions, and emit **US-039** additive `step_count` on `log_event("llm_response", ...)` (raw scrubbed traces written only when `POSEIDON_TRACE=1`)
- Enforce **US-029** opt-in `scope_gate` (`off|observe|enforce`; `off` never snapshots, writes `.poseidon/scope-gate/<run_id>.json`, or enforces — US-041 Phase 4 read-only inventory is purely informational), **US-030** `evidence_mode` (`off|warn|enforce`) writing `tdd_evidence` (`specs/<name>.tdd.<N>.evidence.json`) linked in run manifests, and **US-055** zero-LLM `verify_only=True` (`--verify-only`) Phase 2 gate + read-only `stdout` prompt fallback for `goldfish`/`drift`
- Validate all API and owned local/Herdr artifacts through `_validate_artifact` before saving/keeping or updating spec frontmatter (Poseidon is single state owner); **US-040** fail-closed post-timeout adoption validates first and only then prints a yellow notice and emits `log_event("artifact_adopted_after_timeout", ...)`; recognizes `observation-blocked` for Phase 4 (`drift`) leaving spec unchanged
- Run post-phase hooks and terminal `finally` order: Phase 1a `create_dashboard()`, auto-export (`workspace.auto`), staged policy evaluation (`preflight`/`terminal` → `PolicyViolationError`), `RunMetrics` OTLP export, OTLP trace flush, atomic `.poseidon/evidence/<run_id>.json` manifest, context cleanup, and opt-in terminal notifications

## Public interface
- `PhaseRunner(console, delegator, herdr_delegator, model_router, model_routing)`
- `PhaseRunner.run(...) -> str` (resets `_last_verdict`/`last_run_result` on entry; **US-047** populates `last_run_result` in `finally` after `run_context` init with `run_id`, `phase`, `executor`, `model`, `spec_path`, `artifact_path`, `tdd_evidence_path`, `verdict`, `duration_seconds`, `usage`)
- `PhaseRunner._validate_artifact`, `_save_artifact`, `_update_spec_metadata`, `_write_evidence_manifest`, `_save_session` / `_load_session`

## Dependencies
- Internal: `config`, `execution`, `state_machine`, `prompt`, `artifact_contract`, `artifacts`, `goldfish_contract`, `model_router`, `notifications`, `scope_gate`, `snapshots`, `tdd_evidence`, `shared_kernel`
- External: `rich`, `yaml`, `threading`, `pathlib`

## Persistence / State
- Reads `.meta-skills/<phase>.md` and `specs/<spec>.spec.md`; writes validated artifacts, `.poseidon/sessions/`, `.poseidon/logs/poseidon.log.jsonl`, `.poseidon/evidence/<run_id>.json`, `.poseidon/scope-gate/<run_id>.json`, and `tdd_evidence` JSON
- Clears thread-local run context and JSONL event chain in `finally`

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_core.py`
- Run: Via `poseidon run`

## Gotchas / Observed tech debt
- `src/poseidon/core.py` handles all six phase kinds (`context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`) in one large orchestrator module; API session resume has no size cap
- Failure in best-effort hooks (dashboard, workspace auto-export, OTLP flush, metrics, evidence manifest, notifications) logs an error and never alters phase output or exit code; failed owned-artifact validation leaves agent-written files and spec untouched

## Last updated
2026-12-24 (US-042) · 2026-12-24 (US-044) · 2026-12-25 (US-046) · 2026-12-25 (US-047) · 2026-12-29 (US-055)
