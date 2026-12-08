---
effective_verdict: drifted
spec_id: US-005
spec_version_audited: 0.2.0
audit_path: specs/US-005-observability-dashboard-metrics.audit.2.md
drift_round: 2
generated_at: 2026-12-08
generated_by: 05-drift-control
code_scope:
  type: files
  base_sha: ad3ad14
  certified_candidate: 972f786
findings_blocking: 5
findings_overridden: 0
findings_unaddressed: 5
---

# DRIFT CONTROL REPORT: US-005 — Independent Re-review

## Verdict

**drifted** — B=5, O=0, A=5. This independent review supersedes the premature `no-drift` verdict in `drift.1.md`. The spec returns to `implemented`; certification is blocked until all findings are closed and a later drift round passes.

The supplied evidence (533 passed, 9 skipped; Ruff and Compose static validation) is accepted. This review is static and does not rerun tests or start containers. `config.yaml` remains excluded.

## Blocking findings

### B-1 — CONTRACT_DRIFT — AC-2 export result and deadline

`src/poseidon/metrics.py:277-298` delegates export to `PeriodicExportingMetricReader` and returns `True` after `provider.shutdown()` without observing the exporter result. The reader can consume exporter failures internally, so real HTTP failure can return `True` without the required Poseidón `error`. Separate exporter/reader/shutdown timeouts do not establish one monotonic deadline, and `_try_import_otel_metrics()` is outside the best-effort `try`.

Required behavior: an explicit one-shot collection/export path that observes `MetricExportResult`, uses one monotonic 5-second budget, guarantees cleanup, includes import failures in the guard, logs one error per failure and returns `True` only after observed success.

### B-2 — TEST_DRIFT — AC-2/T-2 weak export assertions

`tests/test_metrics.py:283-357` asserts shutdown rather than exporter invocation/result and covers only a raised shutdown failure. `tests/test_observability_metrics.py:220-240` does not assert unchanged artifact/stdout. The tests cannot detect B-1.

Required coverage: success, exporter-returned failure, exporter exception, timeout, configured URL, exactly-once invocation and one error; phase-level artifact/stdout preservation.

### B-3 — CONTRACT_DRIFT — AC-3 context setup excluded from duration

`src/poseidon/core.py:163-167` captures `run_started` after `_build_run_context()`, excluding UUID/spec-hash/policy-version setup despite the contract requiring duration from run-context setup. The non-negative assertion cannot detect this.

Required behavior: capture the monotonic start immediately before `_build_run_context()` and verify setup time with a controlled clock.

### B-4 — TEST_DRIFT — AC-3/T-3 missing negative override cases

Only the positive at-limit `force=True` integration is asserted. Builder tests with an arbitrary reason do not prove the actual guard. Add below-limit `force=True` and at-limit `force=False` integrations asserting no human-override counter.

### B-5 — TEST_DRIFT — AC-4/T-4 missing local/invalid run behavior

The reset test uses two API calls, and absent usage is not invalid usage passed through a run. Add API→local reset/no-metric coverage for local executors and invalid-usage execution/build/export coverage proving no token/cost metrics and no phase failure.

## Forward traceability summary

| AC | Result |
|----|--------|
| AC-1 | match |
| AC-2 | B-1, B-2 |
| AC-3 | B-3, B-4 |
| AC-4 | implementation match; B-5 test drift |
| AC-5 | match; eight certified panels and byte-identical generated artifact |
| AC-6 | match |
| AC-7 | match; static-only example validation |

## Backward scope traceability

All scoped production changes have spec anchors: `metrics.py` (AC-1..AC-6), the US-005 hunks in `core.py` (AC-1..AC-4), `execution_engine.py` (AC-4), `utils.py` (AC-5), and `examples/observability/**` (AC-7). No unanchored production addition was found. The 15-field event schema, 12 event types, trace flush and dashboard hook remain intact.

## Mechanical result and routing

| Category | Blocking | Overridden | Unaddressed |
|----------|----------|------------|-------------|
| CONTRACT_DRIFT | 2 | 0 | 2 |
| TEST_DRIFT | 3 | 0 | 3 |
| **Total** | **5** | **0** | **5** |

**B=5, O=0, A=5 → drifted.** Route to Phase 2 for implementation/tests, then run a new independent drift round. No Navigator overrides are recorded.
