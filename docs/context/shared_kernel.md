# CONTEXT: shared_kernel

## Purpose
Leaf context providing shared types, logging, observability, evidence manifests, declarative checks, Goldfish contract validators, exceptions, and routing constants used across bounded contexts.

## Responsibilities
- **types.py**: `SpecStatus` enum, `VALID_TRANSITIONS`, `PHASE_ALIASES`, `PHASE_KINDS_BY_PREFIX`, `_PHASE_PATTERN`, `_split_frontmatter`
- **utils.py**: `get_working_dir()` (PyInstaller-aware), JSONL/OTLP `log_event` with v1 envelope (`schema_version: 1`, UUIDv4 `event_id`) and non-raising `validate_event`, thread-local run context/event-chain, `redact_sensitive`, `create_dashboard`, `evaluate_policy`/`evaluate_policy_stage`, and **US-039** opt-in CLI trace helpers (`POSEIDON_TRACE=1`, scrubbing, atomic confined `.poseidon/traces/<run_id>.jsonl`, `step_count` compatible with v1 `validate_event`)
- **metrics.py**: OTel instrument names, `extract_usage`, pure `RunMetrics` builder, meter recording, and one-shot OTLP export (lazy OTel import); US-038 counts both `ArtifactSaveError` and `ArtifactValidationError` under `INVALID_ARTIFACTS` (`poseidon_invalid_artifacts_rejected`)
- **evidence.py**: streaming non-raising `hash_file` (follows symlinks to regular files), event-chain hashing, schema-v1 manifest builder/atomic writer/verifier, `build_human_override`, `historical=True` / `historical_changes`, and **US-036** path confinement inside `root.resolve()` for `spec_path`, `config_path`, `artifact_path`, and `tdd_evidence_path`
- **checks.py**: read-only `specs/<base>.checks.yaml` loader and non-raising verifier (`include_manifest_check` opt-out for Lens); **US-036** includes `tdd_evidence_path` in `_ALLOWED_FIELDS`/`_unsafe_manifest_field` and rejects empty, `.`, `..`, and NUL segments
- **goldfish_contract.py**: pure Phase 1b validators (`validate_spec_for_goldfish`, `validate_goldfish_report`) and exported `CONTEXT_DOC_PATTERN`
- **exceptions.py / console.py / failures.py / model_router.py / _litellm.py**: typed exception hierarchy, Windows UTF-8 console helper, fatal provider error markers, `ModelRouting`/`ModelRouter`, and lazy LiteLLM proxy

## Public interface
- `SpecStatus`, `VALID_TRANSITIONS`, `PHASE_ALIASES`, `PHASE_KINDS_BY_PREFIX`, `_split_frontmatter`
- `get_working_dir()`, `log_event(event_type, **data)`, `validate_event(line)`, `set_run_context(...)`, `clear_run_context()`, `event_chain_snapshot()`, `flush_otlp_events()`
- `redact_sensitive(payload)`, `export_otlp_spans(events)`, `create_dashboard(output_path=None)`, `evaluate_policy(event, config)`, `evaluate_policy_stage(event, config, *, stage="terminal")`
- `is_trace_enabled()`, `current_run_id()`, `scrub_text_secrets(text)`, `write_cli_trace(root, run_id, raw_stdout, *, timed_out=False, max_bytes=262144)` (US-039)
- `extract_usage`, `build_run_metrics`, `record_run_metrics`, `export_otlp_metrics`
- `hash_file`, `hash_event_chain`, `build_run_manifest`, `write_run_manifest`, `verify_run_manifest(..., historical=False)`, `historical_changes`, `build_human_override`
- `checks_path_for_spec`, `load_checks`, `verify_checks`, `CheckResult`
- `CONTEXT_DOC_PATTERN`, `validate_spec_for_goldfish`, `validate_goldfish_report`
- `configure_utf8_output`, `DEFAULT_FATAL_MARKERS`, `find_fatal_error`, `ModelRouting`, `DEFAULT_MODEL_ROUTING`, `ModelRouter`

## Dependencies
- Internal: None (leaf context)
- External: stdlib (`enum`, `re`, `json`, `threading`, `time`, `uuid`, `pathlib`, `sys`, `os`, `dataclasses`), `pyyaml` (lazy OpenTelemetry only when OTLP endpoint is set)

## Persistence / State
- `utils._LOG_FILE` / `_LOG_LOCK` (process-global JSONL cache) and `utils._STATE` (thread-local run context, OTLP buffer, event-chain `(count, head)`)
- Writes `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1`, `.poseidon/traces/<run_id>.jsonl` when `POSEIDON_TRACE=1`, and `.poseidon/evidence/<run_id>.json` via orchestrator

## Commands
- Build: N/A (library modules)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_console.py tests/test_models_list.py tests/test_utils.py`
- Run: Imported by all other contexts

## Gotchas / Observed tech debt
- `log_event` is thread-safe (`_LOG_LOCK`) but not multi-process safe; reserved keys (`timestamp`, `event`, `schema_version`, `event_id`) cannot be overridden by caller data; with neither `POSEIDON_LOG_JSON=1` nor OTLP configured, `log_event` is a no-op
- `verify_run_manifest` and `verify_checks` never raise; `historical=True` skips only `spec`/`config`/`artifact`/`tdd_evidence` hash mismatches while rejecting unsafe/root-escaping paths
- `get_working_dir()` returns `sys.executable.parent` when frozen (PyInstaller) vs `Path.cwd()` in script mode; `_litellm.py` is kept as a test-patching proxy

## Last updated
2026-12-24 (US-042)
