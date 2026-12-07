---
effective_verdict: drifted
spec_id: US-002
spec_version_audited: 0.1.0
audit_path: specs/US-002-observability-otlp.audit.3.md
drift_round: 2
generated_at: 2026-12-07
generated_by: 05-drift-control
code_scope:
  type: git-diff
  base_sha: d01ff59
  head_sha: HEAD
  files:
    - src/poseidon/core.py
    - src/poseidon/utils.py
    - tests/test_observability_otlp.py
    - specs/US-002-observability-otlp.spec.md (metadata only)
---

# DRIFT CONTROL REPORT: US-002 — OTLP Export and Run Correlation

## 1. Gate Status

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Spec status ∈ {implemented, observed} | ✅ implemented |
| G2 | Audit effective_verdict: audited | ✅ audited (audit.3.md) |
| G3 | Code scope declared and Navigator-approved | ✅ git diff d01ff59..HEAD; two production files, one test file, spec metadata |
| G4 | Every AC in §2 appears in forward traceability | ✅ 5/5 ACs traced |
| G5 | Every production file appears in backward traceability | ✅ 2/2 files traced |
| G6 | Every test appears in test traceability | ✅ 16/16 tests traced |
| G7 | Every finding has category, location, one-sentence body | ✅ 1 finding |
| G8 | Verdict computed mechanically from §7 and §8 counts | ✅ B=1, O=0, A=1 |
| G9 | Spec metadata updated per verdict table | ✅ will leave status=implemented and set drift_report |
| G10 | No file outside specs/ and spec metadata modified | ✅ |
| G11 | Report body ≤ 250 lines | ✅ |
| G12 | No fix proposed, no code modified, no test modified | ✅ |

## 2. Forward Check: Spec → Code (§3)

### 2.1 Acceptance Criteria Traceability

| AC | Implementation (file:line) | Test ID | Test Assertion Matches AC | Verdict |
|----|----------------------------|---------|---------------------------|---------|
| AC-1 | core.py:160-242; utils.py:58-88,134-186 | T-1 | All eight fields, empty values, flush fatal_error, and conflicting run_id/phase_id values are asserted | match |
| AC-2 | core.py:181-242 `_build_run_context()` and helpers | T-2, T-3 | UUIDv4, aliases, attempts, hashes, config defaults, TRACEPARENT, executor/model and cross-run behavior are asserted | match |
| AC-3 | core.py:160-179; utils.py:58-110,134-170,749-821 | T-4, T-5, T-10 | Span order/attributes, draining, no-endpoint behavior and raising-run export are asserted, but T-4 does not execute its JSONL-write-failure scenario | **TEST_DRIFT (B1)** |
| AC-4 | utils.py:91-110,778-821 | T-6, T-7 | Retry budget/backoff/timeouts, false results, one fatal_error, retry success and unchanged phase outputs are asserted | match |
| AC-5 | utils.py:717-743,778-821; core.py:175-179 | T-8, T-9 | Fresh-process import/network prohibition, JSONL correlation, unavailable-OTel completion, flush False and fatal_error are asserted | match |

### 2.2 Interface Contract Traceability

| Contract Element | Implementation | Test Coverage | Verdict |
|------------------|----------------|---------------|---------|
| CLI/env inputs, resume, TRACEPARENT and config version | core.py:133-242 | T-2, T-3, T-8 | match |
| Thread-local eight-value context; clear after finally flush | core.py:160-179; utils.py:46-88 | T-1, T-9, T-10 | match |
| `log_event` context precedence and redaction once | utils.py:134-170; utils.py:758-760 | T-1, T-4 support test at lines 413-434 | match |
| JSONL and OTLP sinks independent; either sink failure does not block the other | utils.py:145-186 | T-4 mocks `_get_log_file`, but JSONL is disabled so that failure path is not called | **TEST_DRIFT (B1)** |
| `flush_otlp_events()` drain/clear, keyword controls, False on empty/failure, never raises | utils.py:91-110 | T-5, T-6, T-9, T-10 | match |
| `export_otlp_spans()` positional events, keyword defaults and bounded retry loop | utils.py:778-821 | T-5, T-6, T-7 | match |
| Events emitted while flushing are not buffered | utils.py:146-150; utils.py:799,820 | T-6 asserts no fatal_error span | match |
| JSONL/OTLP outputs, eight attributes, failure side effects and no disabled network | utils.py:158-186,749-821 | T-1, T-4, T-6, T-8 | match |

**Summary:** All five ACs and all contracts have implementations; one contract lacks the declared effective test coverage, producing B1. No CODE_DRIFT or CONTRACT_DRIFT was found.

## 3. Backward Check: Code → Spec (§4)

| Production File | Spec Anchor | Justification |
|-----------------|-------------|---------------|
| src/poseidon/core.py | §2 AC-1..3, AC-5; §3.1 context and run lifecycle | Run-scoped context construction, correlation derivations, `_run_phase` extraction for the required try/finally flush and context cleanup |
| src/poseidon/utils.py | §2 AC-1, AC-3..5; §3.1 logging, buffering, flush and export contracts; §3.2 side effects | Thread-local state, dual-sink logging, buffer lifecycle, lazy OTel probe, span creation and bounded retry behavior |

**Summary:** Both production files and their changed helpers have direct spec anchors; the extracted phase helper is justified by the required finally lifecycle. No UNJUSTIFIED production code or SPEC_DRIFT was found.

## 4. Test Traceability (§5)

| Test | File:line | Test ID / Mapped AC | Classification | Notes |
|------|-----------|---------------------|----------------|-------|
| test_build_run_context_values | tests/test_observability_otlp.py:166 | T-2 / AC-2 | match | Values, UUIDv4, hash, config, TRACEPARENT and executor/model |
| test_build_run_context_defaults_and_resume | tests/test_observability_otlp.py:187 | T-2 / AC-2 | match | Alias, resume, model fallback and malformed TRACEPARENT |
| test_spec_hash_missing_unreadable_and_bad_config | tests/test_observability_otlp.py:206 | T-2 / AC-2 | match | Hash/config fallback cases |
| test_all_events_have_context_and_context_wins | tests/test_observability_otlp.py:232 | T-1 / AC-1 | match | Event sequence, eight fields and conflict overrides |
| test_flush_fatal_error_has_all_fields_and_empty_values | tests/test_observability_otlp.py:265 | T-1 / AC-1 | match | Flush fatal_error fields and empty values |
| test_run_ids_attempts_and_missing_spec_hash | tests/test_observability_otlp.py:303 | T-3 / AC-2 | match | Cross-run identity, resume and pre-run hashes |
| test_spans_exported_with_jsonl_off_and_write_failure | tests/test_observability_otlp.py:345 | T-4 / AC-3 | **TEST_DRIFT (B1)** | JSONL-off export matches; the mocked write failure is unreachable with JSONL off |
| test_flush_clears_and_no_endpoint_is_noop | tests/test_observability_otlp.py:382 | T-5 / AC-3 | match | Drain, second flush, keywords and disabled buffer |
| test_buffered_events_are_redacted_once | tests/test_observability_otlp.py:413 | T-4 support / AC-3 | match | §3.1 redaction-once behavior for buffered export |
| test_fast_failure_retries_once_with_backoff | tests/test_observability_otlp.py:440 | T-6 / AC-4 | match | Two attempts, 1 s sleep, timeouts, one fatal_error and no fatal span |
| test_budget_consumed_means_single_attempt | tests/test_observability_otlp.py:470 | T-6 / AC-4 | match | Exhausted budget prevents retry and sleep |
| test_retry_success_has_no_fatal_error | tests/test_observability_otlp.py:491 | T-7 / AC-4 | match | True result and no fatal_error |
| test_failed_flush_does_not_change_phase_result | tests/test_observability_otlp.py:506 | T-6 / AC-4 | match | Result, stdout, artifact and final fatal_error |
| test_no_endpoint_fresh_subprocess | tests/test_observability_otlp.py:539 | T-8 / AC-5 | match | Fresh-process modules, blocked network and JSONL correlation |
| test_otel_unavailable_phase_completes | tests/test_observability_otlp.py:599 | T-9 / AC-5 | match | One flush returning False, normal phase result and fatal_error |
| test_raising_run_flushes_once | tests/test_observability_otlp.py:630 | T-10 / AC-3 | match | Original phase exception, one export, event order and drained buffer |

**Summary:** All 16 tests map to exactly one AC; none is skipped or commented. One test is weaker than its T-4/contract scenario (B1); no ORPHAN, OVERLOADED or DISABLED test was found.

## 5. Observation Traceability (§6)

Not applicable — spec status is `implemented`, not `observed`; the audited spec intentionally has no §6.

## 6. Findings Summary (§7)

| Category | Blocking | Overridden | Unaddressed |
|----------|----------|------------|-------------|
| SPEC_DRIFT | 0 | 0 | 0 |
| CODE_DRIFT | 0 | 0 | 0 |
| TEST_DRIFT | 1 | 0 | 1 |
| CONTRACT_DRIFT | 0 | 0 | 0 |
| OBSERVATION_DRIFT | 0 | 0 | 0 |
| **Total** | **1** | **0** | **1** |

### 6.1 Blocking Findings

- **B1 — TEST_DRIFT — `tests/test_observability_otlp.py:345-355` (spec §3.1 and §4 T-4):** The test mocks `_get_log_file` to raise but leaves `POSEIDON_LOG_JSON` unset, so `log_event` returns at `src/poseidon/utils.py:172-173` before calling that mock and the declared JSONL-write-failure/OTLP-independence behavior is never exercised or asserted.

## 7. Navigator Overrides (§8)

None.

## 8. Verdict (§9)

**B = 1** blocking finding, **O = 0** overridden, **A = 1** unaddressed.

| Condition | Verdict | New Spec Status |
|-----------|---------|-----------------|
| B > 0, A > 0 | **drifted** | **implemented (unchanged)** |

The implementation has spec anchors and matching AC/contract behavior, but certification is blocked by one test-traceability finding.

---

## Disposition

```yaml
us_id: US-002
drift_report: specs/US-002-observability-otlp.drift.2.md
verdict: drifted
status: implemented
blocking: 1
overridden: 0
unaddressed: 1
```
