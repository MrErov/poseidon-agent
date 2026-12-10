---
audit: goldfish
version: 0.1.0
spec_id: US-009
spec_version_audited: 0.2.0
verdict: rejected
effective_verdict: rejected
findings_blocking: 3
findings_warning: 7
findings_info: 3
audited_at: 2026-12-09
audited_by: 02-egm-goldfish-audit
audit_round: 2
---

# GOLDFISH AUDIT: US-009 — Notification Hooks on Terminal Phase Runs

## Verdict

**rejected** — 3 blocking, 7 warning, 3 info.

## Blocking findings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | AC-6, Output contract line 80 | AC-6 states failure logs carry only `phase`, `channel`, `error_type`, but US-002 (certified, per context doc) mandates `log_event` merges thread-local run context (run_id, phase_id, attempt, executor, model) into every event, so logs will contain more fields. |
| B2 | CONTRADICTION | Input contract line 67 | The `opener` contract says a 2xx response `.status` means success, but the default `urllib.request.urlopen` raises `HTTPError` for non-2xx responses, so the response object is never returned to check `.status`. |
| B3 | GAP | Input contract line 59, Output contract lines 72–74 | `NotificationResult` return type is referenced but not defined anywhere in the spec (no structure, no field types, no import). |

## Warnings (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | HIDDEN_ASSUMPTION | AC-2, AC-3, Input contract line 64 | AC-2 and AC-3 assume `run_context` dict always contains `run_id`, `phase_id`, `attempt`, `executor`, `model` keys; context doc mentions US-002 computes "six correlation fields plus resolved executor/model" but does not guarantee they are passed as a dict to `notify_run_end`. |
| W2 | AMBIGUITY | AC-3 vs AC-2 | Desktop notification body (AC-3) carries "only executor/model/run_id/error_type" while webhook payload (AC-2) includes `phase_id` and `attempt`; the spec does not explain this discrepancy or whether it is intentional. |
| W3 | AMBIGUITY | AC-2, Output contract line 79 | "No URL or credentials" in webhook payload is ambiguous: the URL is in the request line, credentials might be in headers; the contract does not specify headers or whether credentials are permitted in headers. |
| W4 | CONTRADICTION | AC-4, T-5, Context doc lines 15, 18, 49 | AC-4 and T-5 define terminal pipeline order as "policy → metrics → trace flush → cleanup" but context doc shows US-004 auto-export runs after `_update_spec_metadata` with undefined position relative to this pipeline; out-of-scope forbids changing certified hook order, so notification's position relative to auto-export is undefined. |
| W5 | UNTESTABLE | AC-5, T-7 | AC-5 "no third-party dependency" cannot be fully verified by T-7 static import check, which cannot detect transitive dependencies or runtime `importlib` imports. |
| W6 | HIDDEN_ASSUMPTION | Input contract line 63 | `error_type: str | None` assumes all failures are exceptions with class names; non-exception failures (cancelled, timeout, signal) may not have an exception class. |
| W7 | AMBIGUITY | AC-1, Out of scope line 30, T-6 | "Started run with a run context" (AC-1) vs "validation rejects before a run context exists" (out of scope) vs T-6 "pre-start rejection sends no notification": US-002 sets run context before `phase_start`, so a validation failure after context creation but before phase execution is ambiguously a "started run" or not. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | All ACs, Input contract | Acceptance criteria are highly implementation-specific (function name `notify_run_end`, exact parameter names, `NotificationResult` type), suggesting the spec was written to match a preconceived implementation rather than specifying behavior independently. |
| I2 | AMBIGUITY | AC-3, Input contract line 66 | "Unsupported platform → no-op" does not enumerate supported platforms (win32, darwin, linux assumed); other `sys.platform` values (e.g., freebsd, cygwin) are implicitly no-op without explicit declaration. |
| I3 | INFO | T-7 | T-7 static check "no URL, credentials, raw exception, spec path, .md filename or spec contents in payload/logs" cannot verify runtime payload/log content, only string literals in source code. |

## 8. Navigator overrides

None.

## Auditor's note

Three blocking findings (log field contradiction, opener contract vs stdlib behavior, undefined return type) must be resolved before the spec can enter Phase 2. The warnings highlight hidden assumptions about run_context structure, pipeline ordering relative to US-004, and the definition of "started run" that will affect testability and integration correctness.

VERDICT: rejected
