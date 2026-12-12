---
audit: goldfish
version: 0.1.0
spec_id: US-010
spec_version_audited: 0.6.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 7
findings_info: 3
audited_at: 2026-12-12
audited_by: 02-egm-goldfish-audit
audit_round: 6
---

# GOLDFISH AUDIT: US-010 — Versioned Event Contract v1 for the JSONL Run Journal

## Verdict

**audited** — 0 blocking, 7 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.2, AC-1 | Base field `phase` vs correlation field `phase_id` relationship not specified; when context is active and per-call data lacks `phase`, the base `phase` may be absent while correlation `phase_id` is present. |
| W2 | GAP | §3.1 | `set_run_context` validation behavior not specified (e.g., non-string args, missing args); since `log_event` never raises, `set_run_context` should probably not raise either, but this is not stated. |
| W3 | GAP | §3.2 | `clear_run_context()` behavior not fully specified; what `log_event` does after context is cleared is implied (like no context per AC-2) but not explicit. |
| W4 | HIDDEN_ASSUMPTION | §3.2, AC-6 | `redact_sensitive` is assumed to not raise; if it raises, `log_event` would raise (violating "never raises" in AC-5/AC-7) unless caught internally. |
| W5 | AMBIGUITY | §3.2, AC-1 | `timestamp` precision not specified (float vs integer); `time.time()` returns float, validation accepts any numeric, but consumers may expect integer seconds. |
| W6 | GAP | §2, AC-5 | Scenario with both `POSEIDON_LOG_JSON=1` and OTLP endpoint active not explicitly covered in ACs (output contract covers it, but AC-5 only describes the two mutually-exclusive cases). |
| W7 | AMBIGUITY | §3.2 | Which base fields are required vs optional in output not specified; validation only requires `event` and `timestamp` (plus v1 fields), but output contract lists 9 base fields. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | §2 | Use of "spoof" as test value in multiple ACs suggests security-minded author; not a spec issue. |
| I2 | INFO | §3.2 | "Future versions are rejected until a new contract is specified" is a good explicit constraint. |
| I3 | INFO | §4 | Test plan T-4 description is narrower than AC-4 (only mentions schema_version 2 and invalid event_id, but AC-4 has 7 rejection cases); not a spec bug, but test plan could be more comprehensive. |

## 8. Navigator overrides

None.

## Auditor's note

Spec is internally consistent and detailed. All seven warnings are clarifications that would improve implementer confidence but do not prevent entering Phase 2. No blocking findings.