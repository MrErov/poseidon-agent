---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-005
spec_version: 0.2.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-07
status: certified
goldfish_audit: specs/US-005-observability-dashboard-metrics.audit.2.md
drift_report: specs/US-005-observability-dashboard-metrics.drift.1.md
---

# SPEC: US-005 — Real Metrics for the Grafana Dashboard

## 1. [M] User Story

**As a** platform engineer using Poseidón,
**I want** each phase run to emit OTLP metrics derived from its outcome and LiteLLM usage, and the generated dashboard to query those metrics,
**so that** the eight panels show real data after a run without changing the certified event schema or trace behavior.

**Bounded context:** shared_kernel (`docs/context/shared_kernel.md`); touchpoints: orchestrator (`docs/context/orchestrator.md`), execution engine.

**Explicit out of scope:**
- SLOs, alerts, Grafana/Loki/Tempo provisioning, and a metrics HTTP server inside Poseidón.
- Changes to the 15-field event schema, 12 event types, or US-002 trace sequences.
- Token/cost metrics for local executors (`claude-code`, `codex`, `opencode`, `herdr`) that expose no usage.
- Historical backfill, multi-process aggregation, or dashboard redesign (8 panels and IDs preserved).

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `POSEIDON_OTLP_METRICS_ENDPOINT` is unset | a phase run ends | No metrics export occurs and Poseidón does not import the metrics SDK; JSONL and US-002 trace behavior are unchanged. |
| AC-2 | `POSEIDON_OTLP_METRICS_ENDPOINT` is set | a phase run ends | Exactly one export is attempted to that URL within a 5 s budget; a missing exporter or export failure logs one `error` and never changes the phase result, artifact, stdout or trace flush. Metrics and traces work independently: either endpoint can be set alone. |
| AC-3 | A phase run reaches a terminal state | metrics are enabled | One `poseidon_phase_duration` observation and one `poseidon_phase_runs` increment are recorded with labels `phase_id`, `executor`, `model`, `status`, `policy_version`. `poseidon_first_attempt_runs` increments for every `attempt == 1` run (success or error); `poseidon_first_attempt_successes` only for `attempt == 1` and success; `poseidon_retries_resumes` only for `attempt > 1`. `poseidon_illegal_transitions_blocked`, `poseidon_invalid_artifacts_rejected`, `poseidon_provider_fatal_errors` and `poseidon_human_overrides` increment only for `IllegalTransitionError`, `ArtifactSaveError`, `CompletionError`/`DelegationError`, and an actual `--force` bypass of the Goldfish audit limit. Duration is monotonic seconds from run-context setup to the terminal `finally`, never negative. |
| AC-4 | An API-executor response exposes LiteLLM `usage` | the run ends | `poseidon_tokens` increments by `kind` (`prompt`, `completion`) for each non-negative integer present, and `poseidon_cost_usd` increments when `response_cost` is a non-negative finite number. Local executors, missing usage, or invalid values emit no token/cost metric and never fail the run. |
| AC-5 | `create_dashboard()` is called | the JSON is written | It still has exactly 8 panels with the US-001 IDs and titles, every target uses the Prometheus names in §3.2, and the dashboard declares a `DS_PROMETHEUS` input used by every panel. No dead metric name remains. |
| AC-6 | Metrics are built and exported | attributes are inspected | Only `phase_id`, `executor`, the configured `model`, `status`, `policy_version` and `kind` appear; `run_id`, `spec_hash`, `parent_span_id`, `error`, paths and provider text never appear. All names live once in `poseidon.metrics`; `build_run_metrics()` is pure and testable without OpenTelemetry. |
| AC-7 | `examples/observability/` is inspected | it is parsed statically | It defines an OTLP/HTTP collector on 4318, Prometheus scraping it, and Grafana on 3000 with a provisioned Prometheus datasource; the README documents both OTLP variables and dashboard import. Tests do not start containers. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

- `POSEIDON_OTLP_METRICS_ENDPOINT` (optional URL, full OTLP/HTTP path such as `http://localhost:4318/v1/metrics`): unset disables metrics completely; set enables at most one best-effort export per `PhaseRunner.run()`.
- `PhaseRunner.run(...)` and the CLI keep their signatures; `--force` keeps its certified meaning. `_check_audit_limit()` sets a per-run `human_override_reason="audit_limit"` only when the round limit is actually reached and `force=True`; no new event type is emitted.
- `ExecutionEngine.execute(...)` keeps its signature. `last_usage` is internal: reset to `None` at call start; `_execute_api()` sets it immediately after `litellm.completion()` returns and before content extraction; local executors leave it `None`.
- `extract_usage(response) -> dict | None`: reads `usage` as a mapping or object (`prompt_tokens`, `completion_tokens`) and `response_cost` from `_hidden_params` or the response attribute. Only non-negative finite numbers are kept; returns the present keys or `None`.
- `RunMetrics` fields: `duration_seconds: float`, `attributes: dict[str, str]`, `counters: dict[str, float]`, `token_counts: dict[str, int]`, `cost_usd: float | None`.
- `build_run_metrics(outcome, run_context, usage=None, duration_seconds=0.0, human_override_reason=None) -> RunMetrics`: pure. `record_run_metrics(meter, metrics) -> None`: records. `export_otlp_metrics(metrics, endpoint=None, timeout=5.0) -> bool`: lazy import, never raises.
- Lifecycle order in `run()`: `_evaluate_run_policies` → build/export metrics → `flush_otlp_events` → `clear_run_context`; both exports have independent 5 s budgets and one failing never skips the other.

### 3.2 Output contract / side effects

Counters (OTel name → Prometheus `_total`): `poseidon_phase_runs`, `poseidon_first_attempt_runs`, `poseidon_first_attempt_successes`, `poseidon_retries_resumes`, `poseidon_illegal_transitions_blocked`, `poseidon_invalid_artifacts_rejected`, `poseidon_provider_fatal_errors`, `poseidon_human_overrides`, `poseidon_cost_usd`. `poseidon_phase_duration` (histogram, unit `s`) → `poseidon_phase_duration_seconds_bucket/_sum/_count`; `poseidon_tokens` → `poseidon_tokens_total{kind="prompt"|"completion"}`.

The collector sets `add_metric_suffixes: true` (suffix-enabled `UnderscoreEscapingWithSuffixes`): counters gain `_total`, the histogram gains `_seconds` and `_bucket/_sum/_count`. The dashboard uses the right-hand names, with `histogram_quantile(0.95, ...)` for duration and `first_attempt_successes_total / first_attempt_runs_total` for the rate. No schema, artifact, stdout or trace change; a metrics failure emits one `error` with `error="OTLP metrics export failed: ..."`. `docs/observability/grafana-dashboard.json` keeps the 8 panels, gains the `DS_PROMETHEUS` input, and `examples/observability/` holds the compose, collector, Prometheus and Grafana files.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | Disabled metrics import/export nothing; JSONL and US-002 traces are unchanged. |
| T-2 | AC-2 | integration | Enabled metrics export once; missing exporter/failure logs one error and leaves phase result, artifact, stdout and trace flush unchanged; either endpoint works alone. |
| T-3 | AC-3 | integration | Terminal-state matrix (success, first-attempt error, resume, illegal transition, artifact error, provider error, audit-limit override) produces the expected duration, counters and labels; duration is non-negative. |
| T-4 | AC-4 | unit/integration | Usage from object and mapping; prompt/completion tokens and cost; missing usage, local executor and invalid values emit no token/cost metric and do not fail. |
| T-5 | AC-5 | unit | 8 panels, US-001 IDs/titles, `DS_PROMETHEUS`, and every `expr` resolves to §3.2; no dead names. |
| T-6 | AC-6 | unit | Pure builder; allowed labels only; forbidden high-cardinality fields absent; unique centralized names. |
| T-7 | AC-7 | static | Compose, collector, Prometheus and Grafana files parse; ports/services match; README mentions both variables and dashboard import. |

**Expected initial state:** all **RED** (`FAIL`).

---

## 5. [O] Dependencies and Risks

- **Depends on:** US-001 `log_event`/redaction; US-002 run context and flush order; US-003 dashboard hook; LiteLLM `usage`/`response_cost`.
- **Main risk:** OTel metrics API and collector suffix differences; cost unavailable from some providers; export blocking; label cardinality; flaky integration tests.
- **Mitigation:** lazy metrics-only import; zero cost when disabled; 5 s budget; best-effort export; pure builder; `InMemoryMetricReader`; bounded labels; suffix table covered by T-5.

---

## 6. [O] Observation Notes (ODD)

- Manual stack: `docker compose -f examples/observability/docker-compose.yml up -d`; run a real phase with `POSEIDON_LOG_JSON=1`, `POSEIDON_OTLP_ENDPOINT=http://localhost:4318/v1/traces` and `POSEIDON_OTLP_METRICS_ENDPOINT=http://localhost:4318/v1/metrics`; query `poseidon_phase_runs_total` in Prometheus; import the generated dashboard in Grafana at `http://localhost:3000`.
- Panels whose event has not occurred display `0` or "No data"; this is expected. The `provider_fatal_errors` title retains "& Detection Time" from US-001, but US-005 emits only the error count; detection time is not claimed.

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

---

## 8. [M] Traceability Metadata

- us_id: US-005 · spec_version: 0.2.0 · created_by: 01-sdd-spec-writer · created_at: 2026-12-07 · status: certified · goldfish_audit: specs/US-005-observability-dashboard-metrics.audit.2.md · drift_report: specs/US-005-observability-dashboard-metrics.drift.1.md
