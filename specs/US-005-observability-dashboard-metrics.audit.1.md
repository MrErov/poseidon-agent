# GOLDFISH AUDIT — US-005 Real Metrics for the Grafana Dashboard

- **Spec:** `specs/US-005-observability-dashboard-metrics.spec.md`
- **Round:** 1
- **Verdict:** `changes-required`
- **Date:** 2026-12-07

## Summary

The spec follows the repository template and the certified-spec convention, defines 6 ACs and 6 tests, and stays under the 120-line limit. The audit found no contradiction with the certified 15-field event schema or US-002 trace behavior. However, several contracts are too vague to implement deterministically: AC-1 mixes four independent behaviors, the `--force` override signal is not defined, LiteLLM `usage` extraction is not defined, and the OTel-to-Prometheus name/suffix mapping is ambiguous. These are fixable in the spec.

Two reported blockers were rejected as false positives:

1. **New deliverables do not exist yet.** `poseidon.metrics`, `build_run_metrics`, `export_otlp_metrics`, `last_usage`, `POSEIDON_OTLP_METRICS_ENDPOINT` and `examples/observability/` are the deliverables of US-005. Their current absence is expected and is not evidence of an unimplementable spec.
2. **Section 8 is repository convention.** US-001, US-002, US-003 and US-004 all include `## 8. Traceability Metadata`, although `templates/spec.template.md` ends at section 7. US-005 follows the certified specs; this is not a G7 violation.

## Accepted findings

### Blocker

| ID | Finding | Evidence | Required correction |
|----|---------|----------|---------------------|
| B-1 | AC-1 bundles four independent behaviors: disabled import/export, enabled one-shot export, failure isolation, and metrics/traces independence. It cannot be verified as one TDD unit. | Spec AC-1; template G4. | Split into two ACs (disabled; enabled/failure/independence) and map each to a test. |
| B-2 | The `poseidon_human_overrides` signal is not defined. `_check_audit_limit` returns early on `force=True` and emits no event, so the metric has no deterministic source. | `src/poseidon/core.py` `_check_audit_limit`. | Define a per-run internal flag set only when the audit limit is actually reached and `force=True`; derive the counter from that flag. Do not add a new event type or change `--force` semantics. |
| B-3 | LiteLLM `usage` / `response_cost` extraction is not defined: object vs mapping, missing fields, invalid values, and when `last_usage` is set. | `src/poseidon/execution_engine.py` `_execute_api`. | Define `extract_usage(response)`, the accepted fields, validation rules, and the exact point where `ExecutionEngine.last_usage` is set/reset. |
| B-4 | Metric names and Prometheus suffixes are ambiguous, and the first-attempt success rate denominator is wrong if it uses all runs (including resumes). | Spec AC-2/AC-4; current dashboard expressions. | Publish an explicit OTel instrument → Prometheus series table; add `poseidon_first_attempt_runs` and use it as the denominator. |

### Major

| ID | Finding | Required correction |
|----|---------|---------------------|
| M-1 | Metrics import isolation is not specified. | Require a lazy, metrics-only import guarded by `POSEIDON_OTLP_METRICS_ENDPOINT`; no trace exporter import in that path; add a fresh-subprocess test. |
| M-2 | The order of metrics export vs the US-002 trace flush in `run()` is not specified. | Export metrics after policy evaluation and before `flush_otlp_events()`, with independent 5 s budgets; a metrics failure must not skip the trace flush. |
| M-3 | `RunMetrics` and `build_run_metrics()` are named but not structurally defined. | Define the dataclass fields and the pure-builder inputs/outputs in §3.1. |
| M-4 | First-attempt error behavior is undefined. | `poseidon_first_attempt_runs` increments for every `attempt == 1` run (success or error); `poseidon_first_attempt_successes` only for success. |
| M-5 | `model` as a label can grow unbounded. | State that only configured model names are allowed; no raw provider error text or paths in labels. |
| M-6 | The spec is at 118/120 lines, leaving no room for the fixes. | Compress the AC table and interface contract while keeping all mandatory content. |

### Minor

| ID | Finding | Correction |
|----|---------|------------|
| m-1 | Section 8 duplicates frontmatter. | Keep for repo consistency; no action. |
| m-2 | `poseidon_phase_runs` scope is ambiguous. | Define it as one increment per `PhaseRunner.run()` invocation (one phase execution), not per CLI process. |
| m-3 | `poseidon_tokens` `total` kind risks double counting. | Emit only `prompt` and `completion`; `total` is derivable and is not emitted. |

## AC → test coverage after the corrections

| AC | Test(s) | Status |
|----|---------|--------|
| AC-1 (disabled) | T-1 | Planned |
| AC-2 (enabled, failure, independence) | T-2 | Planned |
| AC-3 (outcome metrics) | T-3 | Planned |
| AC-4 (tokens/cost) | T-4 | Planned |
| AC-5 (dashboard contract) | T-5 | Planned |
| AC-6 (registry/cardinality/purity) | T-6 | Planned |
| AC-7 (example stack, static) | T-7 | Planned |

## Required actions before re-audit

1. Split AC-1 and renumber the ACs/tests.
2. Define the `--force` audit-limit flag and the override counter source.
3. Define `extract_usage`, `last_usage`, and invalid-value handling.
4. Publish the OTel → Prometheus name/suffix table and the first-attempt denominator.
5. Define lazy metrics import, flush order, `RunMetrics`, and first-attempt error semantics.
6. Re-check G6 (≤120 lines) after the edits.
