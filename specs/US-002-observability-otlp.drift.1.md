---
effective_verdict: drifted
spec_id: US-002
spec_version_audited: 0.1.0
audit_path: specs/US-002-observability-otlp.audit.3.md
drift_round: 1
generated_at: 2026-12-07
generated_by: 05-drift-control
code_scope:
  type: git-diff
  base_sha: d01ff59
  head_sha: 491ceeabf2dae43272bfe7a5fd3012c44b83ca6a
  files:
    - src/poseidon/core.py
    - src/poseidon/utils.py
    - tests/test_observability_otlp.py
    - specs/US-002-observability-otlp.spec.md
---

# DRIFT CONTROL REPORT: US-002 — OTLP Export and Run Correlation

## 1. Gate Status

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Spec status ∈ {implemented, observed} | ✅ implemented |
| G2 | Audit effective_verdict: audited | ✅ audited (audit.3.md) |
| G3 | Code scope declared and Navigator-approved | ✅ git diff d01ff59..HEAD, four declared files |
| G4 | Every AC in §2 appears in forward traceability | ✅ 5/5 ACs traced |
| G5 | Every production file appears in backward traceability | ✅ 2/2 files traced |
| G6 | Every test appears in test traceability | ✅ 14/14 tests traced |
| G7 | Every finding has category, location, one-sentence body | ✅ 8 findings |
| G8 | Verdict computed mechanically from §7 and §8 counts | ✅ B=8, O=0, A=8 |
| G9 | Spec metadata updated per verdict table | ✅ status remains implemented; drift_report set |
| G10 | No file outside specs/ and spec metadata modified | ✅ |
| G11 | Report body ≤ 250 lines | ✅ |
| G12 | No fix proposed, no code modified, no test modified | ✅ |

## 2. Forward Check: Spec → Code (§3)

### 2.1 Acceptance Criteria Traceability

| AC | Implementation (file:line) | Test ID | Test Assertion Matches AC | Verdict |
|----|----------------------------|---------|---------------------------|---------|
| AC-1 | core.py:160-179,181-199; utils.py:134-184 | T-1, T-6 | Normal events assert all eight fields and context precedence; flush `fatal_error` checks only `run_id`, not all eight fields/empty values | TEST_DRIFT (B-04, B-08) |
| AC-2 | core.py:181-242 | T-2, T-3 | UUID, aliases, attempts, hashes, ordinary scalar versions, TRACEPARENT and model fallback are asserted; boolean scalars are rejected by code and not tested | CONTRACT_DRIFT (B-01); TEST_DRIFT (B-08) |
| AC-3 | core.py:175-179; utils.py:46-110,134-184,747-817 | T-4, T-5, T-10 | Span order/attributes, drain, second-flush no-op and raising-run flush are covered; disabled runs still allocate a buffer, buffered events are redacted twice, and T-5 does not assert buffer absence | CONTRACT_DRIFT (B-02, B-03); TEST_DRIFT (B-05) |
| AC-4 | utils.py:91-110,774-817 | T-6, T-7 | Retry count, backoff, final failure, successful retry and phase preservation are asserted; per-attempt timeout values are not | TEST_DRIFT (B-06, B-08) |
| AC-5 | utils.py:113-184,715-741,789-796; core.py:133-179 | T-8, T-9 | Implementation has lazy import and unavailable-OTel handling; T-8 does not execute a phase run and T-9 checks a later empty flush | TEST_DRIFT (B-07) |

### 2.2 Interface Contract Traceability

| Contract Element | Implementation | Test Coverage | Verdict |
|------------------|----------------|---------------|---------|
| CLI phase/spec/resume signature and lifecycle | core.py:133-179,244-367 | T-1, T-3, T-10 | match |
| Empty/unset OTLP endpoint disables buffering/export | utils.py:46-55,58-110,146-150,789-791 | T-5, T-8 | CONTRACT_DRIFT / TEST_DRIFT (B-02, B-05) |
| JSONL enablement independent of OTLP | utils.py:113-184 | T-1, T-4 | match |
| TRACEPARENT parsing | core.py:236-242 | T-2 | match |
| Non-empty scalar `config.yaml.version` stringification | core.py:226-234 | T-2 | CONTRACT_DRIFT (B-01) |
| Resume sets attempt 2 | core.py:190-199,312-326 | T-2, T-3 | match |
| Thread-local eight-value context; clear after flush | utils.py:46-88; core.py:160-179 | T-1, T-10 | match |
| `log_event` merges, redacts once and independently writes/buffers | utils.py:134-184,754-756 | T-1, T-4 | CONTRACT_DRIFT (B-03) |
| `flush_otlp_events()` drains, clears, calls exporter and never raises | utils.py:91-110 | T-5, T-6, T-10 | match |
| Exporter keyword controls and bounded retry loop | utils.py:774-817 | T-5, T-6, T-7 | TEST_DRIFT (B-06) |
| Events emitted while flushing are not buffered | utils.py:146-150,795,816 | T-6 | match |
| JSONL contains six correlation fields plus executor/model | utils.py:141-166 | T-1, T-6 | TEST_DRIFT (B-04) |
| Ordered OTLP spans with eight attributes | utils.py:747-771 | T-4, T-10 | match |
| Failure `fatal_error`, unchanged phase result, no disabled network | utils.py:789-817; core.py:175-179 | T-6, T-7, T-8, T-9 | TEST_DRIFT (B-07) |

## 3. Backward Check: Code → Spec (§4)

| Production File | Spec Anchor | Justification |
|-----------------|-------------|---------------|
| src/poseidon/core.py | §2 AC-1..3, AC-5; §3.1 CLI/context contracts | Run wrapper, correlation derivation, alias/hash/version/TRACEPARENT helpers and finally flush implement declared PhaseRunner wiring |
| src/poseidon/utils.py | §1 scope note; §2 AC-1, AC-3..5; §3.1/§3.2 logging and OTLP contracts | Thread-local state, context merge, buffer/flush, lazy import and retrying span exporter implement declared helper wiring; pre-existing helpers retain their US-001 anchor |

**Summary:** Both production files and every changed production block have spec anchors; no UNJUSTIFIED scope-creep finding.

## 4. Test Traceability (§5)

| Test | File:line | Mapped AC | Classification | Notes |
|------|-----------|-----------|----------------|-------|
| test_build_run_context_values | tests/test_observability_otlp.py:166 | AC-2 | match | Concrete UUID, alias, hash, numeric version, TRACEPARENT, executor/model assertions |
| test_build_run_context_defaults_and_resume | tests/test_observability_otlp.py:187 | AC-2 | match | Resume, alias, model/config/TRACEPARENT defaults |
| test_spec_hash_missing_unreadable_and_bad_config | tests/test_observability_otlp.py:206 | AC-2 | match | Missing/unreadable/phase-zero hashes and bad config |
| test_all_events_have_context_and_context_wins | tests/test_observability_otlp.py:229 | AC-1, AC-2 | OVERLOADED (B-08) | Also leaves flush-fatal field coverage incomplete (B-04) |
| test_run_ids_attempts_and_missing_spec_hash | tests/test_observability_otlp.py:271 | AC-2 | match | Cross-run IDs, resume attempt and empty hashes |
| test_spans_exported_with_jsonl_off_and_write_failure | tests/test_observability_otlp.py:307 | AC-3 | match | Ordered spans, eight attributes and sink independence |
| test_flush_clears_and_no_endpoint_is_noop | tests/test_observability_otlp.py:344 | AC-3 | TEST_DRIFT (B-05) | Disabled branch does not assert that no buffer exists |
| test_fast_failure_retries_once_with_backoff | tests/test_observability_otlp.py:377 | AC-4, AC-1 | OVERLOADED (B-08) | Retry/final-failure checks plus AC-1 fatal correlation; no timeout assertions (B-06) |
| test_budget_consumed_means_single_attempt | tests/test_observability_otlp.py:400 | AC-4 | match | One attempt and no sleep after budget consumption |
| test_retry_success_has_no_fatal_error | tests/test_observability_otlp.py:420 | AC-4 | match | Successful retry returns True without fatal event |
| test_failed_flush_does_not_change_phase_result | tests/test_observability_otlp.py:435 | AC-4 | match | Result, stdout, artifact and one final fatal event |
| test_no_endpoint_fresh_subprocess | tests/test_observability_otlp.py:468 | AC-5 | TEST_DRIFT (B-07) | Manually drives utils rather than executing `poseidon run` |
| test_otel_unavailable_phase_completes | tests/test_observability_otlp.py:508 | AC-5 | TEST_DRIFT (B-07) | Post-run second flush does not establish the run-end flush return |
| test_raising_run_flushes_once | tests/test_observability_otlp.py:530 | AC-3 | match | One export, original exception and cleared buffer |

**Summary:** 14/14 tests traced; 9 match, 2 are OVERLOADED and 3 have weaker assertions than their mapped AC; no ORPHAN or DISABLED tests.

## 5. Observation Traceability (§6)

Not applicable — spec status is `implemented`, not `observed`; Section 6 is intentionally absent.

## 6. Findings Summary (§7)

### 6.1 Blocking Findings

| ID | Category | Location | One-sentence finding |
|----|----------|----------|----------------------|
| B-01 | CONTRACT_DRIFT | core.py:226-234; tests/test_observability_otlp.py:166-223 | `_policy_version()` rejects YAML booleans although AC-2/§3.1 require every non-empty scalar to be stringified, and T-2 has no boolean-scalar assertion. |
| B-02 | CONTRACT_DRIFT | utils.py:46-55,58-88 | Buffer lists are allocated and reset regardless of `POSEIDON_OTLP_ENDPOINT`, contrary to AC-3's requirement that no buffer be created without the endpoint. |
| B-03 | CONTRACT_DRIFT | utils.py:154-166,754-756 | Buffered events are redacted in `log_event()` and again in `_export_otlp_once()`, while §3.1 requires one redaction before the JSONL/OTLP sinks and no in-scope test asserts a single redaction. |
| B-04 | TEST_DRIFT | tests/test_observability_otlp.py:229-269,394-398 | T-1 checks all eight keys only on non-fatal events and T-6 checks only `run_id` on `fatal_error`, leaving AC-1's all-eight-fields/empty-value requirement for a flush `fatal_error` unasserted. |
| B-05 | TEST_DRIFT | tests/test_observability_otlp.py:367-371 | T-5's no-endpoint branch checks only a `False` return and unchanged export count, not AC-3's requirement that no buffer be created. |
| B-06 | TEST_DRIFT | tests/test_observability_otlp.py:115-119,377-418 | T-6 verifies retry count/backoff but never inspects exporter `timeout` values, so AC-4's `min(5 s, remaining)` per-attempt timeout is unasserted. |
| B-07 | TEST_DRIFT | tests/test_observability_otlp.py:468-524 | T-8 manually drives utils instead of executing `poseidon run`, and T-9 asserts `False` from a second post-run flush rather than the run-end flush, making both weaker than AC-5. |
| B-08 | TEST_DRIFT | tests/test_observability_otlp.py:229-269,377-398 | `test_all_events_have_context_and_context_wins` asserts AC-1 and AC-2 behavior while `test_fast_failure_retries_once_with_backoff` asserts AC-4 and AC-1 behavior, so both are OVERLOADED under the exactly-one-AC rule. |

### 6.2 Counts

| Category | Blocking | Overridden | Unaddressed |
|----------|----------|------------|-------------|
| SPEC_DRIFT | 0 | 0 | 0 |
| CODE_DRIFT | 0 | 0 | 0 |
| TEST_DRIFT | 5 | 0 | 5 |
| CONTRACT_DRIFT | 3 | 0 | 3 |
| OBSERVATION_DRIFT | 0 | 0 | 0 |
| **Total** | **8** | **0** | **8** |

## 7. Navigator Overrides (§8)

None.

## 8. Verdict (§9)

**B = 8** blocking findings, **O = 0** overridden, **A = 8** unaddressed.

| Condition | Verdict | New Spec Status |
|-----------|---------|-----------------|
| B > 0, A > 0 | **drifted** | **implemented (unchanged)** |

The implementation and tests do not match the audited spec exactly; certification is withheld.
