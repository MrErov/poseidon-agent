# CONTEXT: shared_kernel

## Purpose
Shared types, utilities, exceptions, logging, and constants used by two or more bounded contexts.

## Responsibilities
- **types.py**: SpecStatus enum, VALID_TRANSITIONS, phase patterns, aliases, kind mappings, frontmatter splitting
- **utils.py**: `get_working_dir()` (handles PyInstaller frozen mode), structured JSONL logging and run-scoped OTLP buffering via `log_event`, plus the US-001 observability helpers (`redact_sensitive`, `export_otlp_spans`, `create_dashboard`, `evaluate_policy`); error events use `log_event("error", error=<message>, error_type=<type>, phase=<phase>)`, where the positional event type wins over any `event` key in the data payload; US-010 adds the v1 envelope (`schema_version`, `event_id`) and the public `validate_event`; US-011 adds `evaluate_policy_stage(event, config, *, stage)` and keeps `evaluate_policy` as the terminal default
- **metrics.py**: centralized OTel instrument names, LiteLLM usage extraction, pure `RunMetrics` builder, meter recording and one-shot result-aware OTLP metric export (US-005); no top-level OpenTelemetry imports; US-038 counts both `ArtifactSaveError` and `ArtifactValidationError` under `INVALID_ARTIFACTS` (`poseidon_invalid_artifacts_rejected`)
- **evidence.py**: pure SHA-256 hashing, ordered event-chain recurrence, schema-v1 manifest builder, atomic writer and non-raising verifier (US-012), plus the validated `build_human_override` provenance record (US-014); US-021 adds optional historical verification and `historical_changes` for mutable inputs; US-030 adds nullable `tdd_evidence_path`/`tdd_evidence_hash`; US-036 confines `spec_path`/`config_path`/`artifact_path`/`tdd_evidence_path` inside `root.resolve()` in `verify_run_manifest` and `historical_changes` (keeping `hash_file` symlink following unchanged); `core.py` is its only production consumer and `shared_kernel` gains no outbound context dependency
- **checks.py**: declarative `specs/<base>.checks.yaml` sidecar loader and non-raising verifier for file, spec-status and manifest assertions (US-013); US-021 adds an opt-out of the synthetic `manifest` result for Lens; US-036 adds `tdd_evidence_path` to `_ALLOWED_FIELDS` and `_unsafe_manifest_field` and rejects empty, `.`, `..`, and NUL segments in `_is_relative_posix`; read-only, never executes commands and imports only `poseidon.evidence`, `poseidon.types`, `poseidon.utils` plus stdlib/PyYAML
- **goldfish_contract.py**: pure Phase 1b validators `validate_spec_for_goldfish` (frontmatter/metadata, dates, `max_lines`, template boilerplate, exact sections, G1–G5, referenced `docs/context` existence) and `validate_goldfish_report` (identity/version/round/date, verdict-findings coherence, findings tables, override coverage); only `(root / reference).is_file()` touches the filesystem and nothing is written (US-023)
- **exceptions.py**: Exception hierarchy (PoseidonError, InputValidationError, GateError, PolicyViolationError, CompletionError, ArtifactSaveError, IllegalTransitionError, ConfigError, ConfigValidationError, DelegationError)
- **console.py**: `configure_utf8_output()` for Windows legacy console UTF-8 reconfiguration
- **failures.py**: `DEFAULT_FATAL_MARKERS` tuple, `strip_ansi()`, `find_fatal_error()` for detecting unrecoverable provider failures
- **model_router.py**: ModelRouting dataclass, DEFAULT_MODEL_ROUTING, PHASE_ALIASES, PHASE_TO_ROLE, ModelRouter class
- **_litellm.py**: Lazy litellm proxy module (re-exported for test patching)

## Public interface
- `SpecStatus` enum (DRAFT, AUDITED, APPROVED, IMPLEMENTED, OBSERVED, CERTIFIED)
- `VALID_TRANSITIONS` — Allowed state transitions map
- `PHASE_ALIASES`, `PHASE_KINDS_BY_PREFIX` — Phase resolution constants (`context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`)
- `_split_frontmatter(content)` — Returns (opening, body, closing) or None
- `get_working_dir()` — Returns workspace Path (handles frozen binary)
- `log_event(event_type, **data)` — JSONL logging to `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1`, with independent buffering when `POSEIDON_OTLP_ENDPOINT` is set; always emits `timestamp`, `event`, `schema_version: 1` and a UUIDv4 `event_id`, and never lets caller data override them
- `validate_event(line)` — Parses one JSONL line and returns `True`/`False` without raising; accepts v1 and legacy v0 (only when `schema_version` is absent), unknown event types and unknown fields, and rejects non-canonical UUIDv4 ids or any present version other than integer `1`
- `set_run_context(*, run_id, phase_id, attempt, spec_hash, executor, model, policy_version, parent_span_id)`, `clear_run_context()`, `event_chain_snapshot()`, `flush_otlp_events()` — Thread-local run correlation, JSONL event-chain snapshot `(count, head)`, and OTLP lifecycle; context fields override same-named per-call data except for the internal US-014 `_preserve_event_data` flag, and both chain and context reset on `clear_run_context()`
- `hash_file(path)`, `hash_event_chain(events)`, `build_run_manifest(..., human_override=None)`, `write_run_manifest(manifest, evidence_dir=None)`, `verify_run_manifest(manifest, *, root, events=None, historical=False)`, `historical_changes(manifest, *, root)` — US-012/US-021/US-030/US-036 evidence API: streaming SHA-256 that never raises (follows symlinks to regular files), ordered chain recurrence (`sha256(prev_head + canonical)`), pure schema-v1 builder, atomic `<run_id>.json` writer and non-raising verifier; `verify_run_manifest` rejects unsafe or root-escaping paths (including `historical=True`) with `invalid manifest: unsafe path: <name>`, `historical=True` omits only `spec`/`config`/`artifact`/`tdd_evidence` `hash mismatch` results, `historical_changes` skips unsafe/escaping paths and lists changed names in fixed order `spec, config, artifact, tdd_evidence`; `human_override` is `null` by default and absent legacy fields are accepted
- `build_human_override(*, actor, reason, spec_path, spec_hash, audit_rounds, limit, created_at=None)` — US-014 pure validated 8-key provenance record (`decision="override_audit_limit"`); strips actor/reason, requires a 64-hex hash and relative POSIX path, and raises `ValueError` on invalid fields
- `checks_path_for_spec(spec_path)`, `load_checks(path)`, `verify_checks(checks, *, root, spec_path, manifest=None, events=None, include_manifest_check=True)`, `CheckResult(id, ok, detail)` — US-013/US-021 sidecar API: sibling path computation, schema-v1 structural validation (`ChecksError`), read-only evaluation in sidecar order plus at most one synthetic result (`manifest` problems or `checks` internal error) when `include_manifest_check=True` (default), and never raising
- `validate_spec_for_goldfish(content, *, root, today)`, `validate_goldfish_report(content, *, spec_id, spec_version, audit_round, today)` — US-023 pure validators that raise `InputValidationError`/`ArtifactValidationError`; report validation is bound to the spec frontmatter and the artifact path round
- `redact_sensitive(payload)`, `export_otlp_spans(events)`, `create_dashboard(output_path=None)`, `evaluate_policy(event, config)`, `evaluate_policy_stage(event, config, *, stage="terminal")` — US-001/observability helpers (redaction, OTLP, dashboard, policies); the two-argument `evaluate_policy` keeps its signature and delegates to the terminal stage
- `is_trace_enabled()`, `current_run_id()`, `scrub_text_secrets(text)`, `write_cli_trace(root, run_id, raw_stdout, *, timed_out=False, max_bytes=262144)` — **US-039** opt-in CLI trace helpers gated by `POSEIDON_TRACE=1` (independent of `POSEIDON_LOG_JSON`); scrubs multi-line PEM blocks, Bearer tokens, API key prefixes, and secret assignments, confines writes atomically under `.poseidon/traces/<run_id>.jsonl`, and never raises; `llm_response` accepts additive `step_count` under v1 `validate_event`
- `extract_usage(response)`, `build_run_metrics(...)`, `record_run_metrics(meter, metrics)`, `export_otlp_metrics(metrics, endpoint=None, timeout=5.0)` — US-005 usage extraction, pure run-metric construction, recording and best-effort one-shot export
- 12 event types: `llm_call`, `llm_response`, `phase_end`, `error`, `phase_start`, `phase_retry`, `phase_resume`, `state_transition`, `artifact_written`, `policy_decision`, `fatal_error`, `human_override`
- 15-field event schema: 9 base fields (`phase`, `executor`, `model`, `message_count`, `response_length`, `error`, `error_type`, `status`, `event`) plus 6 correlation fields (`run_id`, `phase_id`, `attempt`, `spec_hash`, `policy_version`, `parent_span_id`); every new line also carries the reserved envelope `schema_version: 1` and `event_id` (canonical lowercase UUIDv4), both generated by `log_event`. US-011 adds `stage`, `mode` and `enforced` to `policy_decision`; they are additive and `validate_event` treats them as opaque fields.
- Policy stages: `policy_mode` is top-level (`observe` default, `enforce`); each rule's `stage` is `preflight` (default terminal). A `deny` is enforced only in `enforce` mode and only when it changes the outcome: always preflight, terminal only when the phase succeeded.
- Canonical phase ids: `0`, `1a`, `1b`, `2`, `3`, `4` (aliases: `context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`)
- Exception classes for typed error handling
- `configure_utf8_output()` — Call early on Windows
- `DEFAULT_FATAL_MARKERS`, `find_fatal_error(text, markers)` — Provider failure detection
- `ModelRouting`, `DEFAULT_MODEL_ROUTING`, `ModelRouter` — Model resolution

## Dependencies
- Internal: None (leaf context)
- External: enum, re, yaml, json, threading, time, uuid, pathlib, sys, os, dataclasses

## Persistence / State
- `utils._LOG_FILE`, `_LOG_LOCK` — Process-global log-file cache and write lock
- `utils._STATE` — Thread-local run context, OTLP buffer, flush guard and JSONL event-chain `(count, head)`
- `utils._get_log_file()` creates `.poseidon/logs/` directory on first use
- Evidence manifests are written by the orchestrator to `.poseidon/evidence/<run_id>.json`

## Commands
- Build: N/A (library modules)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_console.py tests/test_models_list.py` (partial)
- Run: Used by all other contexts

## Gotchas / Observed tech debt
- `log_event` uses a process-global file cache with `threading.Lock` and thread-local run state; it is not process-safe
- `POSEIDON_LOG_JSON=1` enables JSONL using the US-001 15-field schema; correlation fields are populated by the orchestrator (US-002)
- US-010 certifies the versioned event contract: `log_event` always wins for `timestamp`, `event`, `schema_version` and `event_id`; legacy lines without `schema_version` remain valid v0; `validate_event` never raises and treats unknown fields as opaque
- With `POSEIDON_LOG_JSON` unset, JSONL is not written; with an OTLP endpoint and run context, events go only to the thread-local OTLP buffer; with neither, `log_event` is a no-op
- US-001 certifies the opt-in observability helpers; OpenTelemetry is imported lazily only when `POSEIDON_OTLP_ENDPOINT` is set. US-002 integrates run correlation and the terminal OTLP flush; US-003 integrates the phase-1a dashboard hook and terminal policy evaluation into the core run path; US-011 separates preflight/terminal stages and makes `deny` binding in `enforce` mode via `PolicyViolationError`
- US-005 certifies independent metrics through `POSEIDON_OTLP_METRICS_ENDPOINT`: no metrics SDK import when unset, bounded labels (`phase_id`, `executor`, configured `model`, `status`, `policy_version`, `kind`), one direct export with observed result and a monotonic 5-second budget; `create_dashboard()` preserves the eight certified panel IDs/titles and queries Prometheus `_total`/histogram series
- US-012 certifies the tamper-evident chain: it advances only after a successful JSONL append inside `_LOG_LOCK`, so with JSONL disabled it stays `(0, 64 zeros)` even when OTLP is active; `log_event` still emits unchanged events/envelopes, and `verify_run_manifest` never raises
- US-013 certifies the checks sidecar as an integrity/audit layer, not tamper prevention: `load_checks` rejects invalid structure and path syntax, `verify_checks` enforces resolution-time confinement (`resolve(strict=False)` + `is_relative_to(root)`), and an unsafe manifest path fails the `manifest_*` checks plus the single synthetic result without calling the verifier; TOCTOU and sidecar co-editing remain accepted limitations
- US-014 certifies human decision provenance: an actual Goldfish limit bypass emits one `human_override` event and stores the same 8-key object in the run manifest, bound by string equality to `spec_path` and the captured `spec_input_hash`; old manifests without the field verify as before, and `verify_run_manifest` returns deterministic `human_override: ...` problems without raising
- US-021 certifies historical evidence as informational for mutable content only: `historical=True` suppresses only spec/config/artifact `hash mismatch` results, while structure, `human_override`, missing files/hashes and the event chain remain strict; `historical_changes` is non-raising and read-only, and `verify_checks(..., include_manifest_check=False)` leaves only declared checks for Lens
- US-023 certifies deterministic Phase 1b gates: spec preflight runs before completion and report validation runs before any write; both raise typed errors and leave the artifact, directory and spec state untouched
- `find_fatal_error` markers are hardcoded English strings; provider-specific
- `_litellm.py` is a proxy module for test patching (`poseidon.core.litellm.completion`)
- `get_working_dir()` behaves differently in PyInstaller (`sys.executable.parent`) vs script (`Path.cwd()`)
- **US-004 (certified):** the six phase kinds for auto-export are the exact keys of `PHASE_ALIASES` / `PHASE_KINDS_BY_PREFIX`: `context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`; this context is the single source of truth — no new phase kind is added by the workspace story

## Last updated
2026-12-23 (US-039)