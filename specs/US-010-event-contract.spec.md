---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-010
spec_version: 0.6.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-12
status: certified
goldfish_audit: specs/US-010-event-contract.audit.7.md
drift_report: specs/US-010-event-contract.drift.1.md
---

# SPEC: `US-010` — Versioned Event Contract v1 for the JSONL Run Journal

## 1. [M] User Story

**As a** Poseidon maintainer building audit tooling,
**I want** every new JSONL event to carry a schema version and a unique event id, and to be checkable by a public validator,
**so that** consumers can reconstruct a run from the append-only JSONL journal without ad-hoc field assumptions.

**Bounded context:** `shared_kernel` (reference: `docs/context/shared_kernel.md`)

**Explicit out of scope:**
- New CLI commands (`poseidon events`, `poseidon verify`) and TUI/Lens views
- Always-on journaling, a `POSEIDON_LOG_FILE` override, or changes to the `POSEIDON_LOG_JSON=1` opt-in behavior
- Human approval events, policy `observe`/`enforce`, OTLP schema/exporter changes
- Hash chains, signatures, run manifests; renaming/removing existing events or fields

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `POSEIDON_LOG_JSON=1` and `set_run_context(run_id="r1", phase_id="1a", attempt=1, spec_hash="abc123", executor="api", model="m1", policy_version="v1", parent_span_id="p1")` | `log_event("llm_call", message_count=2, executor="spoof", timestamp="spoof")` is called | The appended line is flat, with `event: "llm_call"`, generated numeric `timestamp` in epoch seconds (the per-call `spoof` does not win), `schema_version: 1`, a canonical lowercase UUIDv4 `event_id` (36 hyphenated characters), `message_count: 2`, `executor: "api"` (context wins over the per-call `spoof`), `model: "m1"`, and the six correlation fields `run_id`, `phase_id`, `attempt`, `spec_hash`, `policy_version`, `parent_span_id` from the active context; there is no `payload` wrapper. |
| AC-2 | `POSEIDON_LOG_JSON=1` and no active run context | `log_event("phase_start", phase="0")` is called | The line has `event`, numeric `timestamp` in epoch seconds, `schema_version: 1`, `event_id`, and `phase: "0"`; correlation fields are absent; `validate_event` returns `True`. |
| AC-3 | A consumer imports `validate_event` from `poseidon.utils` | `validate_event(line)` receives a valid v1 line, a legacy v0 line with `event` and `timestamp` but no `schema_version`, and a v1 line with an unknown `event` type and unknown top-level fields | Returns `True` for all; legacy is v0, unknown event types and fields are accepted, and `log_event("llm_call", new_field="x")` preserves `new_field` at top level. |
| AC-4 | A consumer imports `validate_event` from `poseidon.utils` | `validate_event(line)` receives malformed input | Returns `False` without raising for invalid JSON, non-object JSON, missing/non-string `event`, missing/non-numeric `timestamp` (required for v0 and v1), a present `schema_version` that is not the integer `1` (`0`, `2`, `"1"`, `1.0`, `null`, `true`), or a v1 line whose `event_id` is not a canonical lowercase UUIDv4 (36 hyphenated characters). |
| AC-5 | `POSEIDON_LOG_JSON` is unset and no OTLP endpoint is configured | `log_event("phase_start", phase="0")` is called | No JSONL file is created and no exception is raised; when an OTLP endpoint and run context are active instead, the event is buffered for OTLP and still no JSONL file is written. |
| AC-6 | `POSEIDON_LOG_JSON=1` | `log_event("llm_call", schema_version=99, event_id="spoof", api_key="a", token="t", password="p", prompt="hi", code="c", credentials="cr", secrets="s", meta={"token": "nested"})` is called | The line has `schema_version: 1`, a generated canonical lowercase UUIDv4 `event_id` (caller values do not win), the string values under all seven keys `prompt`, `code`, `credentials`, `secrets`, `api_key`, `token`, `password` as `"[REDACTED]"`, and `meta.token` also `"[REDACTED]"` (recursive redaction). |
| AC-7 | `POSEIDON_LOG_JSON=1`, `POSEIDON_OTLP_ENDPOINT` is set, and a run context is active | A JSONL append or OTLP buffer append raises during `log_event("error", error="boom", error_type="RuntimeError", phase="1a")` | No exception reaches the caller; a JSONL failure still leaves the event appended to the OTLP buffer, and an OTLP buffer failure still writes the JSONL line. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

```
log_event(event_type: str, **data: Any) -> None
set_run_context(*, run_id: str, phase_id: str, attempt: int, spec_hash: str, executor: str, model: str, policy_version: str, parent_span_id: str) -> None
validate_event(line: str) -> bool
```

Payload / parameters:

```
event_type: str — one of `llm_call`, `llm_response`, `phase_end`, `error`, `phase_start`, `phase_retry`, `phase_resume`, `state_transition`, `artifact_written`, `policy_decision`, `fatal_error`, `human_override`; unknown types are not rejected
data: dict — JSON-serializable; redacted with redact_sensitive; caller-supplied timestamp/event/schema_version/event_id are ignored
set_run_context: existing keyword-only API; all 8 arguments are required; stores/replaces the thread-local context that log_event injects
line: str — one JSONL object line, with or without the trailing newline
```

Responses:

```
log_event: None — best-effort; never raises
validate_event: bool — True/False; never raises
```

### 3.2 Output contract / side effects

- Appends one line to `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1`; `_get_log_file()` creates `.poseidon/logs/`.
- Flat entry: existing schema fields plus reserved `schema_version: 1` and `event_id`, generated with stdlib `uuid.uuid4()` (canonical lowercase UUIDv4, 36 hyphenated characters). `timestamp` is mandatory on every line and is always generated by `log_event` as `time.time()` epoch seconds; no ISO8601 change.
- Existing fields: `phase`, `executor`, `model`, `message_count`, `response_length`, `error`, `error_type`, `status`, `event` (base) plus `run_id`, `phase_id`, `attempt`, `spec_hash`, `policy_version`, `parent_span_id` (correlation).
- Precedence: generated `timestamp`, `event`, `schema_version` and `event_id` always win; otherwise run-context fields override same-named per-call data (context > data).
- `redact_sensitive` recurses through nested dicts and lists and redacts string values under `prompt`, `code`, `credentials`, `secrets`, `api_key`, `token`, `password` before reserved fields are added.
- Context and buffer are thread-local: `set_run_context` replaces any previous context, `clear_run_context()` removes it, and `log_event` reads only the calling thread's state; logging is not process-safe.
- JSONL and OTLP each append the same dict; a failure in one sink is swallowed and never prevents the other. With `POSEIDON_LOG_JSON` unset, JSONL is not written; with an OTLP endpoint and context, events go only to the OTLP buffer; with neither, `log_event` is a no-op.
- `validate_event` requires `event` to be a non-empty string but does not restrict it to the 12 known types; accepts v0 only when `schema_version` is absent (an explicit `0` is invalid); v0 still requires `event` and `timestamp`; any present `schema_version` other than integer `1` is invalid; v1 requires a canonical lowercase UUIDv4; unknown fields are opaque, ignored by validation, never override generated reserved fields, and may acquire meaning in a future schema version. Future versions are rejected until a new contract is specified.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Active context emits flat v1 line with UUIDv4 id, generated timestamp, context overrides per-call executor, and all six correlation fields |
| T-2 | AC-2 | unit | No context emits v1 line without correlation fields; validates True |
| T-3 | AC-3 | unit | `validate_event` accepts valid v1, legacy v0 with `event`/`timestamp`, and unknown event/field lines |
| T-4 | AC-4 | unit | `validate_event` returns False (no raise) for malformed JSON, field types, schema_version 2 and invalid event_id |
| T-5 | AC-5 | unit | JSONL disabled: no file/no raise; with OTLP endpoint and context, event is buffered only |
| T-6 | AC-6 | unit | Reserved fields cannot be spoofed; all seven redaction keys and nested `meta.token` are masked |
| T-7 | AC-7 | unit | Patched JSONL or OTLP append failure never escapes and leaves the other sink intact |
| T-8 | AC-1,AC-3 | integration | Emit two events, read JSONL, assert unique ids and validator acceptance |

**Expected initial state:** all **RED** (`FAIL`).

---

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
Return to the Navigator with the failing gate and the reason.
