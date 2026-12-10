---
audit: goldfish
version: 0.1.0
spec_id: US-009
spec_version_audited: 0.4.0
verdict: rejected
effective_verdict: audited
findings_blocking: 1
findings_warning: 4
findings_info: 3
audited_at: 2026-12-09
audited_by: 02-egm-goldfish-audit
audit_round: 4
---

# GOLDFISH AUDIT: US-009 — Notification Hooks on Terminal Phase Runs

## Verdict

**rejected** — 1 blocking, 4 warning, 3 info.

## Blocking findings (1)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | HIDDEN_ASSUMPTION | AC-4, Output contract §3.2 | The spec assumes US-004 auto-export "lives inside _run_phase" (output contract) and that "_run_phase returns or raises (so US-004 auto-export completed or was skipped)" (AC-4), but the context doc only states auto-export runs "after _update_spec_metadata completes" without confirming _update_spec_metadata is called inside _run_phase; if _update_spec_metadata is called after _run_phase returns, auto-export would not be complete when the finally block runs, breaking the ordering guarantee. |

## Warnings (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | AC-3 | AC-3 states desktop body carries "error_type" but does not specify how `null` (None on success per AC-2/input contract) is serialized — as `"null"`, omitted, or empty string. |
| W2 | GAP | T-3 | T-3 covers desktop argv/no-shell/timeout for supported platforms and no-op for unsupported platforms, but does not cover the case where the platform command (notify-send, osascript, PowerShell) is not installed/available, which would raise FileNotFoundError from subprocess.run and affect the desktop_error result. |
| W3 | GAP | T-2 | T-2 covers 2xx/HTTPError/non-2xx handling but does not cover invalid URL format (e.g., "not-a-url") which would raise ValueError/URLError from urllib.request.Request or urlopen before any network attempt, affecting webhook_error result. |
| W4 | AMBIGUITY | AC-4 | AC-4 states "reordering none of them" which is ambiguous — it could mean notification does not reorder the existing certified hooks, or that the certified hooks are not reordered relative to each other; the output contract clarifies but the AC itself is ambiguous. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | HIDDEN_ASSUMPTION | Input contract §3.1 | The spec assumes `poseidon.utils.log_event` accepts keyword arguments `phase`, `channel`, `error_type` in addition to standard fields, but the context doc only describes `log_event` as emitting "structured JSONL events" without specifying its exact signature. |
| I2 | BIAS | AC-1 | AC-1 presumes there is exactly one terminal `finally` block in `PhaseRunner.run()` with a single call site, but the context doc describes a 620-line `run()` method with "branching logic" for 6 phase kinds; without seeing the actual code, the existence of exactly one terminal finally cannot be verified from the context alone. |
| I3 | INFO | AC-2 | The webhook payload in AC-2 includes only 9 fields (event, status, phase, phase_id, run_id, attempt, executor, model, error_type) while the run-context has 8 keys including spec_hash, policy_version, parent_span_id that are logged but not sent in the webhook; this appears intentional (minimal payload) but is not explicitly justified. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | `B1` | Navigator | 2026-12-09 | Verified in `src/poseidon/core.py`: `_run_phase` calls `_update_spec_metadata` at line 493 and `auto_export_if_enabled` at lines 509–523 before returning, so auto-export completes before `run()`'s terminal `finally`; the context doc simply omits this call location. | Ordering guarantee only; no production-code change is required for this finding. |

## Auditor's note

One blocking finding (auto-export call location) is resolved by Navigator override with direct source evidence. Warnings cover desktop body serialization for `None`, missing-platform-command and invalid-URL error paths, and AC-4 wording; those become test cases, not spec changes.

VERDICT: rejected
