---
audit: goldfish
version: 0.1.0
spec_id: US-021
spec_version_audited: 0.4.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 7
findings_info: 3
audited_at: 2026-12-16
audited_by: 02-egm-goldfish-audit
audit_round: 4
---

# GOLDFISH AUDIT: US-021 — Historical evidence and Lens CI signal

## Verdict

**audited** — 0 blocking, 7 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | GAP | §2 AC-5, AC-6 | AC-5 (no sibling sidecar) and AC-6 (malformed sidecar) both assume "valid evidence" but do not cover the case where `spec_path` fails the US-018 §3.5 guard, which produces `CHECKS skipped` per §3.3 regardless of sidecar presence/validity. |
| W2 | GAP | §2 AC-7 | AC-7 (no evidence manifest) specifies only `EVIDENCE missing`; it does not specify the `CHECKS` output line, which per §3.3 would be `CHECKS skipped` when manifest is None. |
| W3 | GAP | §2 AC-1–AC-7 | No acceptance criterion covers historical evidence (`EVIDENCE ok historical:`) combined with `CHECKS failed`, `CHECKS invalid`, or `CHECKS missing` — the exit contract in §3.4 defines these combinations but they are unverified by ACs. |
| W4 | HIDDEN_ASSUMPTION | §2 AC-2 | AC-2 requires `EVIDENCE invalid: <detail>` "using the current verifier strings" but does not enumerate them; the spec depends on `evidence.py` error strings remaining stable (e.g., `missing file: <path>`, `hash mismatch: <name>`, `event count mismatch: expected N, got M`). |
| W5 | HIDDEN_ASSUMPTION | §2 AC-6 | AC-6 requires `CHECKS invalid: <detail>` where detail is "the unchanged `ChecksError` string" but does not normatively define the error format; the example `schema_version must be 1: 2` is illustrative only. |
| W6 | HIDDEN_ASSUMPTION | §3.3 | The `CHECKS skipped` guard references "the existing US-018 §3.5 guard" without reproducing it; if US-018 changes, this spec's behavior changes implicitly. |
| W7 | SCOPE_CREEP | §3.1 `historical_changes` | The contract includes implementation rationale: "each file is hashed once per call and the result reflects the bytes read during that call, so concurrent writers are outside the contract" — this is not a behavioral requirement and belongs in implementation docs. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | AMBIGUITY | §4 T-4 vs §2 | Test T-4 covers `CHECKS skipped` (unsafe `spec_path: ../escape.spec.md`) but no AC specifies this output; the test plan is more complete than the acceptance criteria. |
| I2 | BIAS | Implementation Evidence | The "Implementation Evidence" section references dogfood findings (F4, F7, F8) and specific test files — this is context for the spec writer, not normative spec content, and signals the spec was written to match existing implementation. |
| I3 | INFO | Metadata | `spec_version: 0.4.0` with `audit_round: 4` and prior audit at `specs/US-021-lens-evidence-signal.audit.3.md` — consistent versioning. |

## 8. Navigator overrides

None.

## Auditor's note

The interface contracts (§3) are unusually complete and internally consistent; the gaps are in the acceptance criteria (§2) not covering all user-visible behaviors that the contracts define. No blocking findings — the spec is implementable as written.