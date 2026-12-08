# CONTEXT: shared_kernel

## Purpose
Shared types, utilities, exceptions, logging, and constants used by two or more bounded contexts.

## Responsibilities
- **types.py**: SpecStatus enum, VALID_TRANSITIONS, phase patterns, aliases, kind mappings, frontmatter splitting
- **utils.py**: `get_working_dir()` (handles PyInstaller frozen mode), structured JSONL logging and run-scoped OTLP buffering via `log_event`, plus the US-001 observability helpers (`redact_sensitive`, `export_otlp_spans`, `create_dashboard`, `evaluate_policy`); error events use `log_event("error", error=<message>, error_type=<type>, phase=<phase>)`, where the positional event type wins over any `event` key in the data payload
- **metrics.py**: centralized OTel instrument names, LiteLLM usage extraction, pure `RunMetrics` builder, meter recording and one-shot result-aware OTLP metric export (US-005); no top-level OpenTelemetry imports
- **exceptions.py**: Exception hierarchy (PoseidonError, InputValidationError, GateError, CompletionError, ArtifactSaveError, IllegalTransitionError, ConfigError, ConfigValidationError, DelegationError)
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
- `log_event(event_type, **data)` — JSONL logging to `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1`, with independent buffering when `POSEIDON_OTLP_ENDPOINT` is set
- `redact_sensitive(payload)`, `export_otlp_spans(events)`, `create_dashboard(output_path=None)`, `evaluate_policy(event, config)` — US-001 observability helpers (redaction, OTLP, dashboard, policies)
- `extract_usage(response)`, `build_run_metrics(...)`, `record_run_metrics(meter, metrics)`, `export_otlp_metrics(metrics, endpoint=None, timeout=5.0)` — US-005 usage extraction, pure run-metric construction, recording and best-effort one-shot export
- 12 event types: `llm_call`, `llm_response`, `phase_end`, `error`, `phase_start`, `phase_retry`, `phase_resume`, `state_transition`, `artifact_written`, `policy_decision`, `fatal_error`, `human_override`
- 15-field event schema: 9 base fields (`phase`, `executor`, `model`, `message_count`, `response_length`, `error`, `error_type`, `status`, `event`) plus 6 correlation fields (`run_id`, `phase_id`, `attempt`, `spec_hash`, `policy_version`, `parent_span_id`)
- Canonical phase ids: `0`, `1a`, `1b`, `2`, `3`, `4` (aliases: `context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`)
- Exception classes for typed error handling
- `configure_utf8_output()` — Call early on Windows
- `DEFAULT_FATAL_MARKERS`, `find_fatal_error(text, markers)` — Provider failure detection
- `ModelRouting`, `DEFAULT_MODEL_ROUTING`, `ModelRouter` — Model resolution

## Dependencies
- Internal: None (leaf context)
- External: enum, re, yaml, json, threading, time, pathlib, sys, os, dataclasses

## Persistence / State
- `utils._LOG_FILE`, `_LOG_LOCK` — Process-global log-file cache and write lock
- `utils._STATE` — Thread-local run context, OTLP buffer and flush guard
- `utils._get_log_file()` creates `.poseidon/logs/` directory on first use

## Commands
- Build: N/A (library modules)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_console.py tests/test_models_list.py` (partial)
- Run: Used by all other contexts

## Gotchas / Observed tech debt
- `log_event` uses a process-global file cache with `threading.Lock` and thread-local run state; it is not process-safe
- `POSEIDON_LOG_JSON=1` enables JSONL using the US-001 15-field schema; correlation fields are populated by the orchestrator (US-002)
- US-001 certifies the opt-in observability helpers; OpenTelemetry is imported lazily only when `POSEIDON_OTLP_ENDPOINT` is set. US-002 integrates run correlation and the terminal OTLP flush; US-003 integrates the phase-1a dashboard hook and terminal policy evaluation into the core run path
- US-005 certifies independent metrics through `POSEIDON_OTLP_METRICS_ENDPOINT`: no metrics SDK import when unset, bounded labels (`phase_id`, `executor`, configured `model`, `status`, `policy_version`, `kind`), one direct export with observed result and a monotonic 5-second budget; `create_dashboard()` preserves the eight certified panel IDs/titles and queries Prometheus `_total`/histogram series
- `find_fatal_error` markers are hardcoded English strings; provider-specific
- `_litellm.py` is a proxy module for test patching (`poseidon.core.litellm.completion`)
- `get_working_dir()` behaves differently in PyInstaller (`sys.executable.parent`) vs script (`Path.cwd()`)
- **US-004 (certified):** the six phase kinds for auto-export are the exact keys of `PHASE_ALIASES` / `PHASE_KINDS_BY_PREFIX`: `context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`; this context is the single source of truth — no new phase kind is added by the workspace story

## Last updated
2026-12-08 (skill 0.1.0)