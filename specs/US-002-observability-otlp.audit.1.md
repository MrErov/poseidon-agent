---
audit: goldfish
version: 0.1.0
spec_id: US-002
spec_version_audited: 0.1.0
verdict: rejected
effective_verdict: rejected
findings_blocking: 2
findings_warning: 10
findings_info: 3
audited_at: 2026-12-07
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-002 — OTLP Export and Run Correlation

## Verdict

**rejected** — 2 blocking, 10 warning, 3 info.

## Blocking findings (2)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | AC-5 / T-8 | AC-5 and T-8 require that no socket/HTTP call is made when the endpoint is unset, but a phase run itself performs provider HTTP calls, so the criterion is either impossible for a real run or ambiguous about whether it covers only OTLP traffic. |
| B2 | SCOPE_CREEP | §1 (Explicit out of scope) / AC-4 / AC-5 | §1 freezes the 12 event types, but AC-4 and AC-5 require a `fatal_error` event and neither the spec nor shared_kernel establishes that `fatal_error` is one of the 12. |

## Warnings (10)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §1 (out of scope) / §3.2 / AC-1 | §3.2 says JSONL events "gain" the eight correlation fields while §1 freezes the 15-field schema and the scope note says US-001 already certifies it, so it is unclear whether the eight fields are new schema additions or existing fields being populated. |
| W2 | GAP | §3.1 / AC-4 / T-6 | §3.1 says `export_otlp_spans` "may add" timeout/attempts/backoff keyword parameters while AC-4 and T-6 require a 5 s budget and two attempts, so the contract does not guarantee the controls the AC depends on. |
| W3 | GAP | AC-2 / T-2 | AC-2 requires `executor` and `model` to keep their resolved values but §3.1 defines no source, format, or default for either and T-2 does not test them, leaving two of the eight fields unspecified. |
| W4 | HIDDEN_ASSUMPTION | AC-2 / AC-3 | AC-2 extracts only the 16-hex parent-id from `TRACEPARENT` and AC-3 exports it as a span attribute, so the 32-hex trace-id is discarded and exported spans cannot actually be parented to the caller's trace. |
| W5 | UNTESTABLE | AC-4 / T-6 | AC-4 states a 5 s budget with at most two attempts and a 1 s backoff but never defines the per-attempt timeout or how the budget is divided, so T-6's "at most two attempts" can pass with a single attempt and the timing behavior is not deterministically verifiable. |
| W6 | GAP | AC-3 / T-4 | AC-3 requires flushing when the run raises and clearing the buffer even on failure, but T-4 covers only a successful run and T-6/T-7 exercise the exporter, not a raising `run()`, so the raise-path guarantee is untested. |
| W7 | GAP | AC-4 / T-6 | AC-4 requires the phase result, artifact, and stdout to be unchanged and the `fatal_error` error string to be exactly `OTLP export failed`, but T-6 asserts only attempts, one event, `False`, and no exception. |
| W8 | GAP | AC-5 / T-9 | AC-5 requires the run to continue after OpenTelemetry is unavailable, but T-9 asserts only the flush result and `fatal_error`, not that the phase completes normally. |
| W9 | CONTEXT_DRIFT | §1 (scope note) / shared_kernel.md Gotchas | The spec relies on a 15-field schema and OTLP wiring, while the bounded-context doc still states JSONL has "no structured fields standard" and no OTLP integration in the core logging path. |
| W10 | HIDDEN_ASSUMPTION | AC-2 / shared_kernel.md Public interface | AC-2's canonical phase ids (`0`, `1a`, `1b`, `2`, `3`, `4`) are not defined in shared_kernel.md, which lists six phase kinds but no numeric/letter mapping, so the expected `phase_id` values are unverifiable from the given context. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | §7 G5 | G5 is marked [x] even though §3.1 leaves the export timeout/retry parameters optional and does not define the executor/model source, which weakens the self-check. |
| I2 | GAP | §7 | The section numbering jumps from §5 to §7, so the template's §6 is absent. |
| I3 | GAP | T-4 | T-4 uses a mocked exporter, so the OTLP/HTTP protobuf encoding promised by AC-3 and §3.2 is not exercised by any US-002 test. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| — | None | — | — | — | — |

## Auditor's note

Blind audit; only the protocol, the spec, and `shared_kernel.md` were read. No fixes are proposed, and the spec body and metadata were left unchanged per the dispatch instruction, so the Navigator owns the `status:`/`goldfish_audit:` update.
