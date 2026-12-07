---
effective_verdict: drifted
spec_id: US-002
spec_version_audited: 0.1.0
audit_path: specs/US-002-observability-otlp.audit.3.md
drift_round: 3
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
    - specs/US-002-observability-otlp.spec.md
---

# DRIFT CONTROL REPORT: US-002 — OTLP Export and Run Correlation

## 1. Gate Status

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Spec status ∈ {implemented, observed} | ✅ implemented |
| G2 | Audit effective_verdict: audited | ✅ audited (audit.3.md) |
| G3 | Code scope declared and Navigator-approved | ✅ git diff d01ff59..HEAD; four declared files |
| G4 | Every AC in §2 appears in forward traceability | ✅ 5/5 ACs traced |
| G5 | Every production file appears in backward traceability | ✅ 2/2 files traced |
| G6 | Every test appears in test traceability | ✅ 17/17 tests traced |
| G7 | Every finding has category, location, one-sentence body | ✅ 3 findings |
| G8 | Verdict computed mechanically from §7 and §8 counts | ✅ B=3, O=0, A=3 |
| G9 | Spec metadata updated per verdict table | ✅ status remains implemented; drift_report set |
| G10 | No file outside specs/ and spec metadata modified | ✅ |
| G11 | Report body ≤ 250 lines | ✅ |
| G12 | No fix proposed, no code modified, no test modified | ✅ |

## 2. Forward Check: Spec → Code (§3)

### 2.1 Acceptance Criteria Traceability

| AC | Implementation (file:line) | Test ID | Test Assertion Matches AC | Verdict |
|----|----------------------------|---------|---------------------------|---------|
| AC-1 | `core.py:160-179`; `utils.py:58-88,134-186` | T-1 | All run events carry eight fields, context overrides conflicts, and flush `fatal_error` retains empty values | match |
| AC-2 | `core.py:181-242` | T-2, T-3 | UUIDv4, canonical aliases, attempts, hashes, policy defaults/scalars, TRACEPARENT and executor/model values are asserted | match |
| AC-3 | `core.py:163-179`; `utils.py:46-110,134-186,749-821` | T-4, T-5, T-10 | Ordered spans and attributes, independent buffering, drain/clear, no-op second flush, no-endpoint behavior and raising-run flush | match |
| AC-4 | `utils.py:91-110,778-821` | T-6, T-7 | Two-attempt budget, per-attempt timeout/backoff, one exact `fatal_error`, no phase impact, `False` on failure and clean retry success | match |
| AC-5 | `utils.py:80,145-152,714-743,793-800`; `core.py:175-179` | T-8, T-9 | Fresh-process import/network checks and unavailable-OTel completion/`False`/fatal-event behavior | match |

### 2.2 Interface Contract Traceability

| Contract Element | Implementation | Test Coverage | Verdict |
|------------------|----------------|---------------|---------|
| CLI/environment correlation inputs | `core.py:133-242` | T-1, T-2, T-3, T-8 | match |
| Thread-local run context, finally flush and clear | `utils.py:46-88`; `core.py:160-179` | T-1, T-3, T-10 | match |
| `log_event` merge, redaction and independent sinks | `utils.py:134-186` | T-1, T-4; extra orphan test recorded as B2 | match |
| `flush_otlp_events()` drain and export controls | `utils.py:91-110` | T-5, T-6, T-7, T-10 | match |
| Events emitted while flushing are not buffered | `utils.py:146-150` | T-6 (`fatal_error` absent from all batches) | match |
| JSONL eight-field output without schema expansion | `utils.py:141-162` | T-1, T-8 | match |
| One ordered OTLP span/event with eight attributes | `utils.py:749-775` | T-4 | match |
| Export-failure side effects and no phase failure | `utils.py:91-110,797-821` | T-6, T-7, T-9 | match |
| US-001 positional/default helper behavior | `utils.py:778-821`; base diff at removed missing-OTel branch | No new default-call assertion; current default message differs from base | **CONTRACT_DRIFT (B3)** |

**Summary:** All five ACs have implementations and planned tests. The redaction-only test is not mapped to an AC (B2), and the default `export_otlp_spans(events)` missing-OpenTelemetry behavior does not preserve the base helper contract (B3).

## 3. Backward Check: Code → Spec (§4)

| Production File | Spec Anchor | Justification |
|-----------------|-------------|---------------|
| src/poseidon/core.py | §2 AC-1..3, AC-5; §3.1 run context lifecycle | Run-context construction, canonicalization, hashing, policy/TRACEPARENT extraction and the finally flush are directly anchored |
| src/poseidon/utils.py | §2 AC-1..5; §3.1 logging, buffering, flush and export contracts | Context/buffer state and export retry paths are anchored, except the unused `_CORRELATION_FIELDS` constant recorded as B1 |

**Summary:** Both production files have spec anchors, but `utils.py` also contains dead code with no behavioral use (B1).

## 4. Test Traceability (§5)

| Test | File:line | Test ID | Mapped AC | Classification | Notes |
|------|-----------|---------|-----------|----------------|-------|
| test_build_run_context_values | tests/test_observability_otlp.py:166 | T-2 | AC-2 | match | Values and valid TRACEPARENT |
| test_build_run_context_defaults_and_resume | tests/test_observability_otlp.py:187 | T-2 | AC-2 | match | Defaults, resume and model fallback |
| test_spec_hash_missing_unreadable_and_bad_config | tests/test_observability_otlp.py:206 | T-2 | AC-2 | match | Hash/config fallbacks and scalar handling |
| test_all_events_have_context_and_context_wins | tests/test_observability_otlp.py:232 | T-1 | AC-1 | match | Eight fields and conflict precedence |
| test_flush_fatal_error_has_all_fields_and_empty_values | tests/test_observability_otlp.py:265 | T-1 | AC-1 | match | Fatal-event fields and empty values |
| test_run_ids_attempts_and_missing_spec_hash | tests/test_observability_otlp.py:303 | T-3 | AC-2 | match | Run stability, new run id, resume and hash fallback |
| test_spans_exported_with_jsonl_off | tests/test_observability_otlp.py:345 | T-4 | AC-3 | match | Ordered spans and eight attributes |
| test_jsonl_write_failure_does_not_block_otlp | tests/test_observability_otlp.py:382 | T-4 | AC-3 | match | Independent JSONL/OTLP sinks |
| test_flush_clears_and_no_endpoint_is_noop | tests/test_observability_otlp.py:405 | T-5 | AC-3 | match | Drain, second flush and disabled buffer |
| test_buffered_events_are_redacted_once | tests/test_observability_otlp.py:436 | None | None | **ORPHAN (B2)** | Asserts only §3.1 redaction count, not an AC result |
| test_fast_failure_retries_once_with_backoff | tests/test_observability_otlp.py:463 | T-6 | AC-4 | match | Retry, timeouts, fatal event and no flush span |
| test_budget_consumed_means_single_attempt | tests/test_observability_otlp.py:493 | T-6 | AC-4 | match | Budget exhaustion prevents retry/sleep |
| test_retry_success_has_no_fatal_error | tests/test_observability_otlp.py:514 | T-7 | AC-4 | match | Successful retry returns `True` cleanly |
| test_failed_flush_does_not_change_phase_result | tests/test_observability_otlp.py:529 | T-6 | AC-4 | match | Result, stdout, artifact and fatal event |
| test_no_endpoint_fresh_subprocess | tests/test_observability_otlp.py:562 | T-8 | AC-5 | match | No OTel imports/network and correlated JSONL |
| test_otel_unavailable_phase_completes | tests/test_observability_otlp.py:622 | T-9 | AC-5 | match | Phase completes, flush `False`, one fatal event |
| test_raising_run_flushes_once | tests/test_observability_otlp.py:653 | T-10 | AC-3 | match | Finally flush, clear buffer and original exception |

**Summary:** 16 tests map to exactly one planned AC; one is ORPHAN. No DISABLED tests were found. The orphan is blocking TEST_DRIFT (B2).

## 5. Observation Traceability (§6)

Not applicable — spec status is `implemented`, not `observed`. Phase 3 was not executed for this story.

## 6. Findings Summary (§7)

### 6.1 Blocking Findings (§7.1)

- **B1 — SPEC_DRIFT — `src/poseidon/utils.py:34-43`:** `_CORRELATION_FIELDS` has no reference anywhere in the approved code/test scope, making it dead production code without a behavioral AC anchor.
- **B2 — TEST_DRIFT — `tests/test_observability_otlp.py:436-457`:** `test_buffered_events_are_redacted_once` has no test-plan ID and asserts only the §3.1 redaction-once mechanism, so it maps to zero ACs and is ORPHAN.
- **B3 — CONTRACT_DRIFT — `src/poseidon/utils.py:797-800`:** The default `export_otlp_spans(events)` missing-OpenTelemetry branch changes the base `fatal_error.error` from `OTLP export failed: opentelemetry not available` to `OTLP export failed`, contrary to §1 and §3.1's unchanged-default-helper contract.

| Category | Blocking | Overridden | Unaddressed |
|----------|----------|------------|-------------|
| SPEC_DRIFT | 1 | 0 | 1 |
| CODE_DRIFT | 0 | 0 | 0 |
| TEST_DRIFT | 1 | 0 | 1 |
| CONTRACT_DRIFT | 1 | 0 | 1 |
| OBSERVATION_DRIFT | 0 | 0 | 0 |
| **Total** | **3** | **0** | **3** |

## 7. Navigator Overrides (§8)

None.

## 8. Verdict (§9)

**B = 3** blocking findings, **O = 0** overridden, **A = 3** unaddressed.

| Condition | Verdict | New Spec Status |
|-----------|---------|-----------------|
| B > 0, A > 0 | **drifted** | **implemented (unchanged)** |

The implementation and tests do not exactly match the audited spec. Three blocking findings are unaddressed.
