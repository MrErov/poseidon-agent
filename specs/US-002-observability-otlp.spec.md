---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-002
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2025-12-04
status: implemented
goldfish_audit: specs/US-002-observability-otlp.audit.3.md
drift_report: specs/US-002-observability-otlp.drift.1.md
---

# SPEC: US-002 — OTLP Export and Run Correlation

## 1. [M] User Story

**As a** platform engineer using Poseidón,
**I want** every phase run to stamp its events with the six correlation fields and the resolved executor/model, and, when `POSEIDON_OTLP_ENDPOINT` is set, export them as OTLP/HTTP spans,
**so that** Jaeger, Tempo or Datadog can correlate traces with JSONL events without overhead when OTLP is disabled.

**Bounded context:** shared_kernel (reference: `docs/context/shared_kernel.md`); touchpoints: orchestrator (`docs/context/orchestrator.md`), config (`docs/context/config.md`).

**Scope note:** US-001 certifies the helper contracts (`log_event`, `redact_sensitive`, `export_otlp_spans`, 15-field schema) and the 12 event types, which already include `fatal_error`; US-002 adds no event type or field. It wires the helpers into `PhaseRunner`: correlation context, event buffer and flush. Helpers may gain backward-compatible keyword parameters; their default behavior and US-001 tests remain unchanged.

**Explicit out of scope:**
- Dashboard generation and policy evaluation (US-003).
- Alerting/SLOs, hallucination scores, non-HTTP OTLP transports.
- Multi-phase orchestration sharing a `run_id`; retry accounting beyond one resume step.
- Full W3C trace-context propagation (trace-id/span parenting); only the 16-hex parent-id is recorded as an attribute.
- Changes to the 12 event types, the 15-field schema or the JSONL format.

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `POSEIDON_LOG_JSON=1` | any phase run emits events | Every event emitted during one `PhaseRunner.run()` (`phase_start`, `llm_call`, `llm_response`, `phase_end`, `error`, and `fatal_error` when applicable) contains the six correlation fields (`run_id`, `phase_id`, `attempt`, `spec_hash`, `policy_version`, `parent_span_id`) plus the resolved `executor` and `model`; all eight values are present even when empty, and the run context wins over conflicting per-call values. |
| AC-2 | A run with `--spec`, optional `--resume <api-session>`, `TRACEPARENT` and `config.yaml.version` | correlation fields are populated | `run_id` is a UUIDv4, identical for all events of one `run()` and different across runs; `phase_id` is the canonical id (`0`, `1a`, `1b`, `2`, `3`, `4`) after alias resolution; `attempt` is `1`, or `2` when `resume_session` is provided, and stable for the run; `spec_hash` is the first 12 lowercase hex chars of SHA-256 over the `--spec` bytes, computed once at run start, and `""` for phase `0` or a missing/unreadable spec; `policy_version` is `str(config.yaml.version)` when config loads and the value is a non-empty scalar, otherwise `"0.0.0"` (quote YAML versions to preserve trailing zeros); `parent_span_id` is the 16-hex parent-id from `TRACEPARENT` (`00-<32hex>-<16hex>-<2hex>`) or `""` when absent/malformed; `executor` is the resolved executor (`api`, `herdr`, `claude-code`, `codex`, `opencode`) and `model` is the resolved model string, or `""` for executors without one. |
| AC-3 | `POSEIDON_OTLP_ENDPOINT` is set | a phase run finishes successfully or raises | Events are buffered for that run independently of `POSEIDON_LOG_JSON` and flushed exactly once in a `finally` path, one OTLP/HTTP protobuf span per buffered event per export attempt, in emission order, each with the eight `poseidon.*` attributes (`run_id`, `phase_id`, `attempt`, `spec_hash`, `executor`, `model`, `policy_version`, `parent_span_id`); the buffer is drained before export and cleared even on failure, so a second flush exports nothing. A retry may duplicate spans at the collector (at-least-once delivery). Without the endpoint no buffer is created and no span is exported. |
| AC-4 | Endpoint set but export fails (HTTP non-2xx, connection/timeout/SSL/DNS, OpenTelemetry missing or broken) | the run-end flush executes | The flush deadline is 5 s from the first attempt; each attempt uses `min(5 s, remaining)` as its timeout, at most two attempts run, and a failed first attempt sleeps 1 s before the retry only if more than 1 s remains. It never raises out of the phase. One `fatal_error` JSONL event with `error="OTLP export failed"` is emitted after the final failure when JSONL is enabled; the phase result, artifact and stdout are unchanged. A retry that succeeds returns success and emits no `fatal_error`. |
| AC-5 | Endpoint unset, or endpoint set but OpenTelemetry unavailable | `poseidon run` executes | With no endpoint, no module whose name equals or starts with `opentelemetry` is imported and no request is sent to the OTLP collector (provider HTTP calls are unrelated and may occur); JSONL correlation still works. With an endpoint but OpenTelemetry unavailable, the run does not crash: it emits `fatal_error` (when JSONL is enabled), returns `False` from the flush and completes the phase. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

`poseidon run --phase <phase> [--spec <path>] [--resume <api-session>]`. Parameters and environment:
- `POSEIDON_OTLP_ENDPOINT`: optional absolute HTTP(S) URL; empty/unset disables OTLP.
- `POSEIDON_LOG_JSON=1`: optional; enables JSONL independently of OTLP.
- `TRACEPARENT`: optional W3C `00-<32hex>-<16hex>-<2hex>`; malformed values yield `""`.
- `config.yaml.version`: optional scalar; stringified into `policy_version`, default `"0.0.0"`.
- `--resume`: optional API session; sets `attempt=2`. Herdr terminal resume bypasses `run()` and is out of scope.

Internal contract:
- A thread-local run context is set at the start of `run()` and cleared in `finally` after the flush; it holds the six correlation fields plus the resolved executor/model (the eight values), and wins over per-call values.
- `log_event(event_type, **data)` merges the active context, redacts once, writes JSONL when enabled and appends to the OTLP buffer when the endpoint is set and a run context is active; the two sinks are independent and a failure in one never blocks the other.
- `flush_otlp_events() -> bool` drains and clears the buffer and calls `export_otlp_spans(events, timeout=5.0, attempts=2, backoff_seconds=1.0, budget_seconds=5.0)`; it never raises and returns `False` for an empty buffer or failure.
- `export_otlp_spans(events, *, timeout=5.0, attempts=1, backoff_seconds=0.0, budget_seconds=None) -> bool` keeps US-001's positional contract and default behavior; `budget_seconds` bounds the whole retry loop (`None` means one attempt bounded by `timeout`) and the keyword controls are required by `flush_otlp_events`.
- Events emitted while flushing (for example the failure `fatal_error`) are not buffered and therefore produce no OTLP span.

### 3.2 Output contract / side effects

- JSONL events carry the six correlation fields plus the resolved executor/model, all already defined by the 15-field schema; no field or type is added.
- OTLP/HTTP protobuf spans: one per buffered event per export attempt, with the eight `poseidon.*` attributes; retries are at-least-once.
- On export failure: one `fatal_error` event when JSONL is enabled (the write may create the log file), no phase failure, no artifact changes, and no network when the endpoint is unset.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | Every JSONL event from one `PhaseRunner.run()` contains the six correlation fields plus executor/model, including empty values and a flush `fatal_error`; a conflicting per-call value is overridden by the context. |
| T-2 | AC-2 | unit | UUIDv4 run id, canonical phase id, `spec_hash` (12 lowercase hex), numeric `version: 2` → `"2"`, absent/unreadable config or non-scalar version → `"0.0.0"`, valid/malformed `TRACEPARENT`, resolved `executor`/`model` and the `""` model fallback. |
| T-3 | AC-2 | integration | One run shares `run_id`/`attempt`; a second run gets a new `run_id`; `--resume` yields `attempt=2`; phase `0` and a missing/unreadable spec yield empty `spec_hash`; all events share the pre-run hash. |
| T-4 | AC-3 | integration | With endpoint set and JSONL off, mocked exporter receives one span per event in order with the eight attributes; a JSONL write failure still buffers and exports. |
| T-5 | AC-3 | unit | Flush drains and clears the buffer; a second flush is a no-op; no endpoint creates no buffer and exports nothing. |
| T-6 | AC-4 | integration | A fast first failure sleeps 1 s and retries; a budget-consuming first attempt yields one attempt; one `fatal_error` with `error="OTLP export failed"`; phase result, artifact and stdout unchanged; `False`; no exception. |
| T-7 | AC-4 | unit | First attempt fails, retry succeeds: `True`, no `fatal_error`. |
| T-8 | AC-5 | integration | Fresh subprocess without endpoint: no module equal to or starting with `opentelemetry` in `sys.modules` and no connection attempt to the OTLP collector; JSONL still carries correlation fields. |
| T-9 | AC-5 | integration | Endpoint set with OpenTelemetry unavailable: the phase completes normally, `fatal_error` is logged and the flush returns `False`. |
| T-10 | AC-3 | integration | A raising `run()` still flushes once in `finally`, clears the buffer, and propagates the original error. |

---

## 5. [O] Dependencies and Risks

- **Depends on:** US-001 helpers, event schema and 12 types; `config.yaml.version`; `PhaseRunner.run()` lifecycle. US-001's named spec files are examples; US-002 hashes the actual `--spec` input. `run_id` is scoped to one `run()` invocation because the CLI executes one phase per process; multi-phase sharing is out of scope.
- **Main risk:** buffer leaks or duplicate flushes, hidden import latency, retry delaying phase completion. **Mitigation:** drain-before-export plus `finally` clear, lazy import probe, patchable budget/backoff constants, one `fatal_error` after the last attempt, at-least-once retry documented.
- Wire-level protobuf encoding is US-001's helper responsibility and is not re-tested here; the template's §6 is intentionally absent.

---

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3-7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
Return to the Navigator with the failing gate and the reason.

---

## 8. [M] Traceability Metadata

- us_id: US-002 · spec_version: 0.1.0 · created_by: 01-sdd-spec-writer · created_at: 2025-12-04 · status: implemented · goldfish_audit: specs/US-002-observability-otlp.audit.3.md · drift_report: pending
