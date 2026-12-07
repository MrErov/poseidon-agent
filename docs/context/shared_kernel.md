# CONTEXT: shared_kernel

## Purpose
Shared types, utilities, exceptions, logging, and constants used by two or more bounded contexts.

## Responsibilities
- **types.py**: SpecStatus enum, VALID_TRANSITIONS, phase patterns, aliases, kind mappings, frontmatter splitting
- **utils.py**: `get_working_dir()` (handles PyInstaller frozen mode), structured JSONL logging (`log_event` with `POSEIDON_LOG_JSON=1`); error events use `log_event("error", error=<message>, error_type=<type>, phase=<phase>)`, where the event type is positional and `error`/`error_type`/`phase` are keyword-only data fields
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
- `log_event(event_type, **data)` — JSONL logging to `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1`
- Exception classes for typed error handling
- `configure_utf8_output()` — Call early on Windows
- `DEFAULT_FATAL_MARKERS`, `find_fatal_error(text, markers)` — Provider failure detection
- `ModelRouting`, `DEFAULT_MODEL_ROUTING`, `ModelRouter` — Model resolution

## Dependencies
- Internal: None (leaf context)
- External: enum, re, yaml, json, threading, time, pathlib, sys, os, dataclasses

## Persistence / State
- `utils._LOG_ENABLED`, `_LOG_FILE`, `_LOG_LOCK` — Global mutable logging state
- `utils._get_log_file()` creates `.poseidon/logs/` directory on first use

## Commands
- Build: N/A (library modules)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_console.py tests/test_models_list.py` (partial)
- Run: Used by all other contexts

## Gotchas / Observed tech debt
- `log_event` uses global mutable state with `threading.Lock`; not process-safe
- `POSEIDON_LOG_JSON=1` enables JSONL but no structured fields standard (timestamp, event, arbitrary data)
- No OTLP/OpenTelemetry integration in the core logging path; `POSEIDON_OTLP_ENDPOINT` and `export_otlp_spans` are opt-in helpers and OpenTelemetry is imported lazily only when that path is used
- `find_fatal_error` markers are hardcoded English strings; provider-specific
- `_litellm.py` is a proxy module for test patching (`poseidon.core.litellm.completion`)
- `get_working_dir()` behaves differently in PyInstaller (`sys.executable.parent`) vs script (`Path.cwd()`)
- **US-004 (certified):** the six phase kinds for auto-export are the exact keys of `PHASE_ALIASES` / `PHASE_KINDS_BY_PREFIX`: `context`, `spec`, `goldfish`, `tdd`, `odd`, `drift`; this context is the single source of truth — no new phase kind is added by the workspace story

## Last updated
2026-12-06 (skill 0.1.0)