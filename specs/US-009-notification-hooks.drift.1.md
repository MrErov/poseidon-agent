---
effective_verdict: no-drift
spec_id: US-009
spec_version_audited: 0.4.0
audit_path: specs/US-009-notification-hooks.audit.4.md
drift_round: 1
generated_at: 2026-12-09
generated_by: 05-drift-control
code_scope:
  type: files
  base_sha: 06ff01f
  files:
    - src/poseidon/notifications.py
    - src/poseidon/core.py
    - tests/test_notifications.py
    - README.md
    - CHANGELOG.md
    - docs/context/orchestrator.md
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# DRIFT CONTROL REPORT: US-009 — Notification Hooks on Terminal Phase Runs

## 1. Gates and verdict

**no-drift** — B=0, O=0, A=0. The audited spec v0.4.0 was traced forward to the implementation and tests, and the production diff was traced backward to the acceptance criteria. No unanchored change, missing behavior or orphan test was found. The four Goldfish warnings are covered in code and tests; the only observations are naming/plan-allocation notes with no contract impact.

| Gate | Evidence | Result |
|------|----------|--------|
| G1-G3 | Spec was `implemented`; audit.4 `effective_verdict: audited`; explicit six-file scope declared from `06ff01f` | pass |
| G4 | 6/6 ACs traced forward | pass |
| G5 | 2/2 production files traced backward | pass |
| G6 | T-1..T-7 traced; no orphan, overloaded or disabled case | pass |
| G7-G8 | No blocking findings; mechanical verdict | pass |
| G9-G12 | Metadata matches no-drift; report ≤250 lines; no code/test fixes by drift control | pass |

Validation evidence: the focused US-009 suite is **31/31 green**; the full suite is **641 collected, 632 passed, 9 skipped**; `ruff check .` is clean; `git diff --check` reports only the pre-existing CRLF notices. The local `config.yaml` modification is unrelated and remains excluded from the certification scope.

## 2. Forward traceability

| AC | Implementation and asserting tests | Verdict |
|----|------------------------------------|---------|
| AC-1 | `PhaseRunner.run()` makes exactly one `notify_run_end` call at `core.py:218-227`, inside the terminal `finally`; `outcome` defaults to `error` and is set to `success` on return (`core.py:172,185`), so success yields `status="success"` and any raised phase yields `status="error"`. Enablement is checked only in `notify_run_end` (`notifications.py:69,83`), so both channels disabled makes zero subprocess/network calls. `TestNotificationGating` (8 tests) covers gating; `TestPhaseRunnerIntegration` covers the single success/failure call; `test_single_notify_call_site_in_core` proves one static call site. | match |
| AC-2 | `_send_webhook` (`notifications.py:142-178`) builds exactly the nine-field payload (`151-161`), one `urllib.request.Request` POST with `Content-Type: application/json` (`162-167`), `timeout=5.0` (`168`) and no retry. A 2xx response succeeds; `HTTPError` and non-2xx fail (`170-174`). `TestWebhookContract` (5 tests) asserts the exact payload, header, timeout, 2xx/`HTTPError`/non-2xx paths and URL/credential absence; `test_invalid_url_is_failure` covers the audit's W3. | match |
| AC-3 | `_send_desktop` (`notifications.py:101-139`) uses PowerShell on `win32`, `osascript` on `darwin` and `notify-send` on `linux`; every command is an argv list with `shell=False`, `timeout=5.0` and no shell interpolation (`112-117`). The title names phase and status (`110`) and the body carries only `phase_id`, `attempt`, `executor`, `model`, `run_id` and optional `error_type` (`181-193`); unsupported platforms fall through with no subprocess. `TestDesktopContract` (7 tests) covers all three platforms, three unsupported platforms, the audit's W1 omission and W2 missing-binary path. | match |
| AC-4 | Desktop and webhook run in independent `try/except` blocks (`notifications.py:69-98`), so one failure cannot block the other; `TestChannelIsolation` (3 tests) proves both directions and the two-error result. The call site is after `_run_phase` returns or raises and after policy → metrics → trace flush → cleanup (`core.py:191-227`); the nested `finally` preserves the certified order even when flush or cleanup raises. `TestPhaseRunnerIntegration::test_success_order_and_single_call` and `::test_failure_order_and_error_status` assert the exact six-step order and unchanged result/exception. | match |
| AC-5 | `notifications.py:5-14` imports only stdlib (`json`, `os`, `subprocess`, `sys`, `urllib.request`, `collections.abc`, `dataclasses`, `typing`) plus `poseidon.utils.log_event`; no `poseidon.core`, `litellm`, `PhaseRunner`, `importlib` or `__import__`. `TestStaticScope` (4 tests) asserts the AST import allowlist, dynamic-import absence, one `notify_run_end` call site and no config key or CLI argument. | match |
| AC-6 | The payload is restricted to canonical run-context fields (`notifications.py:151-161`), the toast body to six allowlisted fields (`181-193`), and failure logs pass only `phase`, `channel` and `error_type` to `log_event` (`196-205`). Exception text is never stored or logged; only `type(exc).__name__` is retained. Tests assert no `specs/`, `.md`, secret value or webhook host in payload/body/log kwargs; `test_non_2xx_is_failure` additionally pins the exact three log kwargs. | match |

## 3. Interface and backward traceability

- `notify_run_end` preserves the §3.1 signature exactly: keyword-only `phase`, `status`, `error_type`, `run_context`, optional `environ`, `platform`, `runner` and `opener`; `NotificationResult` is the frozen two-field dataclass (`notifications.py:44-49,52-62`). The opener receives a `urllib.request.Request` and `timeout=5.0` (`168`); the phase parameter and canonical `phase_id` remain distinct in the payload.
- `notifications.py` contains exactly the helpers needed by AC-2, AC-3, AC-4 and AC-6: enablement (`notify_run_end`), platform dispatch (`_send_desktop`), webhook dispatch (`_send_webhook`), body rendering (`_desktop_body`) and sanitized logging (`_log_failure`). No config reader, CLI parser, retry loop or phase-runner import exists.
- The `core.py` diff is exactly two hunks: the module import (`34`) and the single call site inside the existing terminal `finally` (`213-227`). Policy evaluation, metrics export, trace flush and cleanup keep their certified relative order; the new outer `finally` only guarantees notification runs after them.
- `tests/test_notifications.py` is new and test-only. Documentation changes (`README.md`, `CHANGELOG.md`, `docs/context/orchestrator.md`) describe the opt-in environment variables, channels, sanitization and ordering; they add no configuration key, default or runtime behavior.
- `config.yaml` is outside the scope and unchanged by this work; the working-copy modification predates US-009.

## 4. Test traceability

| Plan | Cases | Coverage |
|------|------:|----------|
| T-1 | 8 tests | Desktop exactly `"1"`, absent/`true`/`0`/blank disable, blank webhook disables, each channel once, both disabled makes zero subprocess/network calls |
| T-2 | 5 tests | Exact nine-field payload, one POST, `Content-Type`, 5.0 s timeout, no retry, 2xx success, `HTTPError`/non-2xx failure, invalid URL sanitized, no spec path/secret/URL |
| T-3 | 7 tests | PowerShell/osascript/notify-send argv, no shell, 5.0 s timeout, title/body contents, `error_type` omitted when `None`, unsupported platforms no-op, missing binary yields `FileNotFoundError` |
| T-4 | 3 tests | Desktop failure does not block webhook, webhook failure does not block desktop, both failures reported and logged separately |
| T-5 | 2 tests | Success order `auto_export → policy → metrics → flush → cleanup → notify`; failure order and `status="error"`/`error_type`; one call each; result/exception unchanged |
| T-6 | 2 tests | Pre-start model and executor validation raise before run start and send no notification; the plan's disabled-env no-op is asserted by T-1's `test_disabled_channels_do_nothing` |
| T-7 | 4 tests | Stdlib-plus-`poseidon.utils` AST allowlist, no dynamic import, exactly one `notify_run_end` call site in `core.py`, no config key or CLI argument |
| **Total** | **31 new tests** | **All match; no orphan or disabled cases** |

## 5. Non-blocking observations and certification

I1: §3.2 names the side effects `send_desktop`/`send_webhook` while the implementation exposes them as private `_send_desktop`/`_send_webhook`. The names are descriptive, not part of the §3.1 API or any AC, so there is no contract impact.

I2: T-6's "disabled env is a no-op" clause is asserted by the T-1 gating case rather than by an additional integration test; pre-start validation is asserted in T-6. Coverage of AC-1/AC-5 is complete and no test is orphaned.

The four Goldfish warnings are addressed: W1 by omitting `error_type` when `None`, W2 by reporting `FileNotFoundError` per channel, W3 by reducing exceptions to class names, and W4 by the nested `finally` that preserves the certified terminal order. No observation gate applies because the spec is `implemented`, not `observed`.

**B=0, O=0, A=B−O=0 → no-drift → certified.**

```yaml
us_id: US-009
drift_report: specs/US-009-notification-hooks.drift.1.md
verdict: no-drift
certified_by: 05-drift-control
certified_at: 2026-12-09
spec_version: 0.4.0
```
