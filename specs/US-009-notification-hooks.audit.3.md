---
audit: goldfish
version: 0.1.0
spec_id: US-009
spec_version_audited: 0.3.0
verdict: rejected
effective_verdict: rejected
findings_blocking: 2
findings_warning: 3
findings_info: 2
audited_at: 2026-12-09
audited_by: 02-egm-goldfish-audit
audit_round: 3
---

# GOLDFISH AUDIT: US-009 — Notification Hooks on Terminal Phase Runs

## Verdict

**rejected** — 2 blocking, 3 warning, 2 info.

## Blocking findings (2)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | HIDDEN_ASSUMPTION | AC-4, Test T-5 | AC-4 and Test T-5 assume a specific execution order (auto-export → policy → metrics → trace flush → cleanup → notify) that is not explicitly guaranteed by the context doc; US-004 auto-export runs "after `_update_spec_metadata`" while US-005 terminal pipeline is "policy evaluation → pure metrics build/one-shot export → trace flush → context cleanup" but the relative ordering between auto-export and the terminal pipeline is unspecified in the context. |
| B2 | GAP | AC-1, §3.1 Input contract | AC-1 requires "Exactly one `notify_run_end` call per started run" but neither AC-1 nor the interface contract specifies a mechanism (e.g., idempotency guard, single call site) to ensure this invariant when `PhaseRunner.run()` has multiple terminal paths (success, error, exception). |

## Warnings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | AC-3 | AC-3 lists `linux`/`linux2` as supported platforms; `linux2` is a legacy Python 2 `sys.platform` value (Python 3 uses `linux`), creating ambiguity about whether both must be handled or only `linux`. |
| W2 | HIDDEN_ASSUMPTION | Test T-7 | Test T-7 claims "runtime hygiene is asserted by T-2 and T-5" but T-2 and T-5 are unit/integration tests that may not exercise all import paths; a static AST check (T-7) cannot rely on runtime tests to assert import hygiene. |
| W3 | HIDDEN_ASSUMPTION | AC-6 | AC-6 references "the logger's fixed US-002 correlation context" but neither the spec nor the context doc enumerates the six correlation fields, making it unverifiable what "beyond the logger's fixed context" includes. |

## Info (2)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | AMBIGUITY | AC-2, §3.1 Input contract | AC-2 webhook payload includes `event:"run_end"` as a literal string but the interface contract does not document this field in the `run_context` Mapping or parameters; it is implicitly added by the implementation. |
| I2 | AMBIGUITY | §3.1 Input contract | `run_context` requires `phase_id` but AC-2 payload includes both `phase` (from `phase` parameter) and `phase_id` (from `run_context`); the relationship between `phase` and `phase_id` is not clarified in the contract. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
|   | None. |   |   |   |   |

## Auditor's note

Two blocking findings: an unverified execution-order assumption against the context doc, and a missing single-call guarantee for the notification hook. Both must be resolved before Phase 2.

VERDICT: rejected
