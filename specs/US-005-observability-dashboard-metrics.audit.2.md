---
audit: goldfish
version: 0.1.0
spec_id: US-005
spec_version_audited: 0.2.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 0
findings_info: 2
audited_at: 2026-12-07
audited_by: 02-egm-goldfish-audit
audit_round: 2
---

# GOLDFISH AUDIT — US-005 Real Metrics for the Grafana Dashboard

- **Spec:** `specs/US-005-observability-dashboard-metrics.spec.md`
- **Round:** 2
- **Verdict:** `approved` (`effective_verdict: audited`)
- **Date:** 2026-12-07

## Summary

US-005 v0.2.0 resolves all accepted blockers and majors from `audit.1`. The spec keeps the certified US-001/US-002/US-003 contracts, defines 7 verifiable ACs with one test each, and stays within the 120-line limit (119 lines). It is ready for the TDD cycle.

The absence of `poseidon.metrics` and `examples/observability/` is not a finding: both are deliverables of US-005. Section 8 is the repository's certified-spec convention and is not a G7 violation.

## Resolution of audit.1 findings

| Finding | Status | Evidence in v0.2.0 |
|---------|--------|--------------------|
| B-1 / M-2: AC-1 overloaded | Resolved | AC-1 covers disabled metrics; AC-2 covers enabled export, failure isolation and endpoint independence. |
| B-2: `--force` override undefined | Resolved | §3.1 defines a per-run `human_override_reason="audit_limit"` set only when the round limit is reached and `force=True`; no new event type. |
| B-3: LiteLLM usage extraction undefined | Resolved | §3.1 defines `last_usage`, `extract_usage()`, reset/set points and invalid-value handling. |
| B-4 / M-4: metric names, suffixes, first-attempt denominator | Resolved | §3.2 lists OTel instruments and Prometheus series; AC-3 uses `first_attempt_runs` as the denominator and defines first-attempt errors. |
| M-1: lazy metrics import | Resolved | §3.1 requires lazy import in `export_otlp_metrics`; §5 mitigates metrics-only import. |
| M-2: flush order | Resolved | §3.1 fixes `_evaluate_run_policies` → metrics → `flush_otlp_events` → `clear_run_context`, with independent 5 s budgets. |
| M-3: `RunMetrics` undefined | Resolved | §3.1 defines the five fields. |
| M-5: model cardinality | Resolved | AC-6 limits `model` to the configured model name and forbids run-specific fields. |
| M-6: line limit | Resolved | 119 lines. |
| m-3: token `total` double counting | Resolved | Only `prompt` and `completion` kinds are emitted. |

## Implementer notes (non-blocking)

1. `_check_audit_limit()` currently returns early when `force=True`. It must inspect the round count first and set `human_override_reason` only on an actual bypass. This changes no event sequence and no `--force` behavior.
2. `create_dashboard()` must use the histogram bucket query (`histogram_quantile(0.95, ...)`) and the `first_attempt_successes_total / first_attempt_runs_total` ratio, not the legacy `poseidon_first_attempt_success_rate` or `poseidon_tokens_cost_total` expressions.
3. Because Poseidón is a CLI and each run creates a fresh OTel provider, dashboard panels show the latest exported values per series. Multi-run aggregation is explicitly out of scope; document this in the example README.
4. Keep the metrics module free of top-level OpenTelemetry imports so AC-1's "no metrics SDK import when disabled" remains true.

## AC → test

| AC | Test | Type | Viable offline |
|----|------|------|----------------|
| AC-1 | T-1 | integration | Yes |
| AC-2 | T-2 | integration | Yes |
| AC-3 | T-3 | integration | Yes |
| AC-4 | T-4 | unit/integration | Yes |
| AC-5 | T-5 | unit | Yes |
| AC-6 | T-6 | unit | Yes |
| AC-7 | T-7 | static | Yes |

## Verdict

**Approved for `03-tdd-cycle`.** No blockers or majors remain.
