---
audit: goldfish
version: 0.1.0
spec_id: US-002
spec_version_audited: 0.1.0
verdict: rejected
effective_verdict: rejected
findings_blocking: 1
findings_warning: 8
findings_info: 5
audited_at: 2026-12-07
audited_by: 02-egm-goldfish-audit
audit_round: 2
---

# GOLDFISH AUDIT: US-002 — OTLP Export and Run Correlation

## Verdict

**rejected** — 1 blocking, 8 warning, 5 info.

## Blocking findings (1)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | AC-1, §3.2 (with §3.1) | AC-1 and §3.2 call `executor` and `model` two of the "eight correlation fields already defined by the 15-field schema", but `docs/context/shared_kernel.md` defines six correlation fields and classifies `executor`/`model` as base fields, so §3.1's "context wins over per-call correlation fields" rule has no agreed field set. |

## Warnings (8)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | UNTESTABLE | AC-2, T-2 | AC-2 requires `policy_version` to be `"0.0.0"` when `config.yaml.version` is "invalid" but never defines invalid, and T-2 exercises only the default/absent case. |
| W2 | GAP | AC-4, T-6 | AC-4 requires the phase result, artifact and stdout to be unchanged after a failed export, but T-6 asserts only the `fatal_error`, `False` and no exception, and T-10 covers a different (raising-run) condition. |
| W3 | CONTRADICTION | §3.2, AC-4, AC-5 | §3.2 states that every export failure produces one `fatal_error` JSONL event and no new files, while AC-4/AC-5 make that event conditional on JSONL being enabled and the log write itself can create a new log file. |
| W4 | GAP | AC-2, T-2, T-3 | AC-2's `spec_hash` branches for a missing/unreadable spec and for "computed once at run start" are not asserted by T-2 (12 hex only) or T-3 (phase 0 only). |
| W5 | GAP | §3.1, T-1 | §3.1 says the active run context wins over per-call correlation fields, but no test passes a conflicting per-call value to check that precedence (T-1 checks presence only). |
| W6 | GAP | §3.1, T-4 | §3.1 says a failure in one sink never blocks the other, but T-4 only tests JSONL being off and no test injects a JSONL-write failure while OTLP is active (or vice versa). |
| W7 | AMBIGUITY | AC-3, §3.1 | AC-3 requires one span per event while §3.1 says events emitted during the flush (including the failure `fatal_error`) are not buffered, leaving unstated whether that `fatal_error` should produce an OTLP span. |
| W8 | AMBIGUITY | T-10, AC-3 | T-10 asserts that a raising `run()` leaves artifacts and stdout unchanged, an outcome AC-3 does not require and that can be false when the phase writes an artifact before raising. |

## Info (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | AMBIGUITY | AC-4, T-6 | AC-4's "only if at least 1 s remains" permits a 1 s sleep when exactly 1 s remains, after which the retry's `min(5 s, remaining)` timeout is 0 s, a boundary T-6 does not exercise. |
| I2 | HIDDEN_ASSUMPTION | AC-2, T-2 | AC-2 stringifies `config.yaml.version` with `str()`, so YAML numeric versions such as `1.10` become `1.1`, and T-2 has no numeric-version case. |
| I3 | GAP | AC-5, T-8 | T-8 checks for no `opentelemetry.*` entries in `sys.modules`, while AC-5 requires no module whose name starts with `opentelemetry`, so a bare `opentelemetry` import would not be caught. |
| I4 | GAP | AC-2, T-2 | T-2 checks that `spec_hash` is 12 hex characters but not that they are lowercase as AC-2 requires. |
| I5 | HIDDEN_ASSUMPTION | AC-3, AC-4 | AC-4's retry can re-send spans after a timeout or non-2xx response, so AC-3's "one span per event" is not guaranteed at the collector and the delivery semantics are unstated. |

## 8. Navigator overrides

None.

> Emptiness certifies no override needed.

## Auditor's note

Blind audit: only the protocol, the spec and `docs/context/shared_kernel.md` were read; no prior audit, implementation or chat history was consulted. Spec metadata was left unchanged per the dispatch instruction.
