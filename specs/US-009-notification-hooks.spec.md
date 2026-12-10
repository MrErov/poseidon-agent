---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-009
spec_version: 0.4.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-09
status: certified
goldfish_audit: specs/US-009-notification-hooks.audit.4.md
drift_report: specs/US-009-notification-hooks.drift.1.md
---

# SPEC: US-009 — Notification Hooks on Terminal Phase Runs

## 1. [M] User Story

**As a** Poseidon user running phases,
**I want** a notification sent through enabled channels when a phase run reaches a terminal outcome,
**so that** I am alerted on success or failure without polling.

**Bounded context:** orchestrator (`docs/context/orchestrator.md`); new module `src/poseidon/notifications.py`.

**Explicit out of scope:**
- `config.yaml` schema change, new CLI argument, config-file source or per-platform enable flags; environment variables only.
- Per-step notifications, more than one notification per started run, or retries.
- Notifying validation failures before a run starts (asserted only as a no-op).
- Raw exception text, spec contents/path or `.md` filenames, environment values, webhook URL or credentials in payloads, toasts or logs.
- Importing `poseidon.core`, `litellm` or `PhaseRunner`; new third-party imports.
- Changing certified hooks (US-002 flush, US-003 dashboard + policy evaluation, US-004 auto-export) or their order.

> Limit: 10 lines.

---
## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | A started run reaches a terminal outcome | `PhaseRunner.run()` reaches its terminal `finally` | Exactly one `notify_run_end` call from the single call site at the end of that `finally`; success→`status="success"`, failure→`status="error"`; only env-enabled channels are attempted, and with both disabled there are zero subprocess/network attempts |
| AC-2 | `POSEIDON_NOTIFY_WEBHOOK_URL` is nonempty after strip | `notify_run_end` runs | One POST with JSON `{event:"run_end",status,phase,phase_id,run_id,attempt,executor,model,error_type}`, application headers limited to `Content-Type: application/json`, 5.0 s timeout, no retries; 2xx succeeds, `HTTPError` or non-2xx fails; payload carries no URL or credentials; `error_type` is null on success |
| AC-3 | `POSEIDON_NOTIFY_DESKTOP=1` | `notify_run_end` runs | `win32`, `darwin` and `linux` use PowerShell, `osascript` or `notify-send`; argv only, no shell, 5.0 s timeout; other platforms no-op with no subprocess; title names phase/status and body carries only `phase_id`, `attempt`, `executor`, `model`, `run_id`, `error_type` |
| AC-4 | One channel is misbehaving | Both channels are enabled | The other channel still delivers; notification is called after `_run_phase` returns or raises (so US-004 auto-export completed or was skipped) and after policy → metrics → trace flush → cleanup, reordering none of them, and never changes phase result, artifact or exit code |
| AC-5 | Any phase run | Module is loaded or invoked | Imports only standard-library modules plus `poseidon.utils.log_event`; no dynamic `importlib`, third-party import, `config.yaml` key or CLI argument; no import of `poseidon.core`, `litellm` or `PhaseRunner` |
| AC-6 | Success or failure path | `notify_run_end` runs | Payload, toast and logs contain no spec path or `.md` filename, raw exception text, spec contents, environment values, webhook URL or credentials; failure logs add only `phase`, `channel` and `error_type` beyond `timestamp`, `event` and the eight run-context keys |

> Limit: 3–7 criteria. Every criterion must be verifiable by a test.

---

## 3. [M] Interface Contracts

### 3.1 Input contract

```
notify_run_end(*, phase, status, error_type, run_context, environ=None, platform=None, runner=subprocess.run, opener=urllib.request.urlopen) -> NotificationResult
```

- `phase: str` — the caller's phase name; `phase_id` in the payload is the canonical id from `run_context`.
- `status: "success" | "error"`; `error_type: str | None` — sanitized failure label: exception class name when available, `None` on success or when no class name is available.
- `run_context: Mapping` — the dict built by `PhaseRunner._build_run_context`; `run_id`, `phase_id`, `attempt`, `executor` and `model` are required, other keys are ignored.
- `NotificationResult` — frozen dataclass with exactly `desktop_error: str | None` and `webhook_error: str | None`; `None` means success or channel not attempted, otherwise the sanitized exception class name.
- `environ: Mapping | None` — `None` reads `os.environ`; `POSEIDON_NOTIFY_DESKTOP` enables desktop only when exactly `"1"`; a nonempty `POSEIDON_NOTIFY_WEBHOOK_URL` after strip enables webhook.
- `platform: str | None` — `None` reads `sys.platform`; supported values are `win32`, `darwin` and `linux`; anything else is a desktop no-op.
- `runner`, `opener` — injectable seams (`subprocess.run`, `urllib.request.urlopen`); `opener` receives a `urllib.request.Request` and `timeout=5.0`; a 2xx return is success, while `HTTPError` or a non-2xx return from an injected opener is failure.
- A run starts after `_build_run_context` returns and `set_run_context` is called; earlier validation failures send nothing. `notify_run_end` has exactly one call site: the end of `run()`'s terminal `finally`; there is no loop, retry or duplicate call.
- The webhook payload is exactly the AC-2 object; `event` is the literal `run_end`, `phase` comes from the parameter and `phase_id` from `run_context`.

Responses:

```
OK: NotificationResult with both channel errors `None`
failure: NotificationResult with the sanitized exception class name per failed channel
```

### 3.2 Output contract / side effects

- `send_desktop`: best-effort native argv per supported platform, no shell, 5.0 s timeout; title names phase/status; body carries only `phase_id`, `attempt`, `executor`, `model`, `run_id`, `error_type`; unsupported platform is a no-op with no subprocess.
- `send_webhook`: one `urllib.request.Request` POST with the AC-2 JSON body and application headers limited to `Content-Type: application/json`; 5.0 s timeout, no retries; `HTTPError` or non-2xx is failure.
- Channels are isolated from each other and from the phase result; failures are logged via `log_event("error", phase=..., channel=..., error_type=...)` only. Beyond `timestamp`, `event` and the eight run-context keys (`run_id`, `phase_id`, `attempt`, `spec_hash`, `executor`, `model`, `policy_version`, `parent_span_id`), no other log fields are added.
- The single call site is the end of `run()`'s terminal `finally`; that `finally` runs only after `_run_phase` returns or raises, so US-004 auto-export (which lives inside `_run_phase`) has already completed or been skipped. Within the `finally`, notification follows policy → metrics → trace flush → cleanup and mutates none of them.

---
## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Env gating: desktop `"1"` and nonempty webhook URL enable; absent/empty/other values disable; one-channel and both-disabled cases attempt only what is enabled |
| T-2 | AC-2, AC-6 | unit | Webhook contract: one POST, exact JSON fields, Content-Type plus standard transport headers, 5.0 s timeout, no retries, 2xx/`HTTPError`/non-2xx handling; payload/logs omit URL and credentials |
| T-3 | AC-3 | unit | Desktop contract: win32/darwin/linux argv, no shell, 5.0 s timeout; other platforms no-op without subprocess |
| T-4 | AC-4 | unit | Channel isolation: desktop failure does not block webhook and vice versa |
| T-5 | AC-1, AC-4, AC-6 | integration | `PhaseRunner.run()` success/failure: one call from the terminal `finally`; auto-export before notify, then policy → metrics → trace flush → cleanup → notify; result/artifact unchanged; payload/logs omit spec path and `.md` |
| T-6 | AC-1, AC-5 | integration | Validation failure before run start sends no notification; disabled env is a no-op with no subprocess/network |
| T-7 | AC-5 | static | `notifications.py` AST imports only stdlib plus `poseidon.utils`; no `importlib`, `poseidon.core`, `litellm` or `PhaseRunner`; one static `notify_run_end` call site in `core.py`; no config key or CLI argument |

**Expected initial state:** all RED (`FAIL`).

---
## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
Return to the Navigator with the failing gate and the reason.

---
## 8. [M] Traceability Metadata

- us_id: US-009 · spec_version: 0.4.0 · created_by: 01-sdd-spec-writer · created_at: 2026-12-09 · status: certified · goldfish_audit: specs/US-009-notification-hooks.audit.4.md · drift_report: specs/US-009-notification-hooks.drift.1.md
