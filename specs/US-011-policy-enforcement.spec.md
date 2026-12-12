---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-011
spec_version: 0.7.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-12
status: certified
goldfish_audit: specs/US-011-policy-enforcement.audit.6.md
drift_report: specs/US-011-policy-enforcement.drift.1.md
---

# SPEC: `US-011` — Policy Stage Separation and Real Enforcement

## 1. [M] User Story

**As a** Poseidon maintainer responsible for auditable governance,
**I want** policy rules to declare whether they run before execution (preflight)
or at run end (terminal), and `deny` to actually block or fail a run only when
`policy_mode` is `enforce`,
**so that** `observe` stays safe and `enforce` is honest instead of decorative.

**Bounded context:** `shared_kernel`; touchpoints: orchestrator
(`core.py`), config (`config_manager.py`), entrypoint (`main.py`), exceptions.

**Explicit out of scope:**
- Rollback, artifact deletion, workspace snapshots or restoring previous files
- Per-rule `mode`, CLI flags to override `policy_mode`, new commands
- Changes to the `when` grammar, precedence, allow/deny semantics, event types, JSONL or OTLP
- Human approval flows, signatures, hash chains or run manifests
- Live Grafana provisioning, alerting, or process-safe/distributed evaluation

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `policy_mode` absent or `observe`, with a preflight rule matching the run | a run starts | Exactly one preflight `policy_decision` is logged before `phase_start` for the first matching rule in config order, with `stage: preflight`, `mode: observe`, `enforced: false`; the phase runs and returns normally; no `PolicyViolationError` is raised. |
| AC-2 | `policy_mode: enforce` and a preflight `deny` rule matching the run | a run starts | `PolicyViolationError` is raised before `phase_start`, any LLM/delegator call or artifact write; exactly one preflight `policy_decision` has `stage: preflight`, `mode: enforce`, `enforced: true`; terminal rules are not evaluated; the run still exports metrics, flushes OTLP, cleans up and notifies with `status: error` before the entrypoint exits non-zero. |
| AC-3 | `policy_mode: enforce` and a `deny` rule with `stage` absent or `terminal` matching a successful run | the phase completes successfully | The artifact remains; `run()` raises `PolicyViolationError` only after metrics, OTLP flush, context cleanup and notification complete; exactly one terminal `policy_decision` has `stage: terminal`, `mode: enforce`, `enforced: true`; metrics/notification record `status: error` and `error_type: PolicyViolationError`. |
| AC-4 | `policy_mode: enforce` and a terminal `deny` rule matching a failed run | the phase fails with its original exception | The original exception and error type win; no second `PolicyViolationError` is raised; the terminal `policy_decision` has `enforced: false`; metrics/notification keep the original error. |
| AC-5 | No `policy_mode` and no rule `stage` (legacy config) | a run reaches a terminal state | Exactly one terminal evaluation occurs in observe mode; the decision has `stage: terminal`, `mode: observe`, `enforced: false`; result, artifact and exit status are unchanged. |
| AC-6 | `policy_mode` or a rule `stage` has an invalid value | `ConfigManager` loads the config | `ConfigValidationError` propagates before the run starts and names `policy_mode` or `policies[<index>].stage`; existing `id`/`when`/`action` validation is unchanged. |
| AC-7 | `policies` is absent/empty, a config load fails unexpectedly (YAML/OSError), or an evaluator raises | the run evaluates policies | Absent/empty `policies` makes no evaluator call. An unexpected load error logs one `error` and skips all policy evaluation; an exception escaping an evaluator logs one `error` and skips that stage only. In both cases the run result, artifact, exit status, metrics, OTLP flush, cleanup and notification are unchanged. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

```
evaluate_policy(event: dict, config: dict) -> dict | None
evaluate_policy_stage(event: dict, config: dict, *, stage: str) -> dict | None
ConfigManager.load() validates optional policy_mode and each rule's optional stage
```
```
event: dict — preflight: {event: "phase_start", phase, executor, model} plus the six correlation fields already in the run context (run_id, phase_id, attempt, spec_hash, policy_version, parent_span_id); terminal: the existing 15-field final event
config: dict — full config with optional top-level policy_mode and top-level policies list; rules keep {id, when, action} plus optional stage
stage: str — "preflight" or "terminal"; rules are considered in config.yaml list order, only matching-stage rules are evaluated, first match wins
```

`evaluate_policy(event, config)` keeps its exact two-argument signature and equals `evaluate_policy_stage(..., stage="terminal")`; the returned dict only gains keys, so callers reading `rule_id`/`action`/`evidence` are unaffected.

Responses:

```
dict | None — {rule_id, action, evidence, stage, mode, enforced}
```

Evidence is the existing US-001 evidence dict for the matched `when`, passed through unchanged; this story does not modify or re-specify the `when` grammar. The preflight input omits `message_count`, `response_length`, `error`, `error_type`, `status`; a `when` path absent from the input resolves to null, so such rules simply do not match and never raise. The preflight dict is synthetic evaluator input only: it is never emitted as a `phase_start` event nor passed to `validate_event`. `PolicyViolationError` is a new `PoseidonError` subclass in `src/poseidon/exceptions.py`; its message includes the matched rule id.

### 3.2 Output contract / side effects

- `policy_mode` is global, optional, top-level (`observe` default, `enforce`); both values and rule `stage` values are exact lowercase strings. Each rule's `stage` is independent (`terminal` default, `preflight`). `allow` matches log a decision but are never enforced; `deny` enforcement depends on mode. The `stage` argument of `evaluate_policy_stage` raises `ValueError` on any other value at call time, while invalid values in config.yaml raise `ConfigValidationError` at load (AC-6). Rules are filtered by stage first and then evaluated in config order; because first match wins, an earlier `allow` shadows a later `deny` in the same stage. Existing `id`/`when`/`action` validation is unchanged.
- `mode` is the configured mode. `enforced` is true only when mode is enforce, action is deny, and the deny changes the outcome: always for preflight, and for terminal only when the terminal event status is not `error`.
- `policy_decision` carries `rule_id`, `action`, `evidence`, `stage`, `mode`, `enforced`, the event data and correlation fields. These keys are additive and `validate_event` (US-010) accepts unknown fields, so the event schema is unchanged.
- Preflight runs in both modes after run-context setup and before `phase_start` or any executor call, only when a preflight rule exists. Executor and model are resolved before run-context setup (model routing precedes `set_run_context`), and `policy_version` is already part of that context, so all preflight inputs exist. Normal sequence: preflight decision → execution → terminal decision → metrics → OTLP flush → cleanup → notification → propagate; on enforced preflight deny it is preflight decision → metrics → OTLP flush → cleanup → notification → propagate, skipping execution and terminal evaluation. Terminal runs once before metrics and the OTLP flush, only when a terminal rule exists. A stage runs when at least one rule of that stage exists, whether or not it matches; no match logs nothing.
- Enforced preflight deny raises before execution; the run still exports metrics, flushes OTLP, cleans up the context and notifies with `status: error` before the error reaches the entrypoint. Enforced terminal deny on success marks the outcome error before metrics and raises only after metrics, OTLP flush, cleanup and notification complete. If the phase already failed, a terminal deny logs `enforced: false` and the original error wins with no policy exception. Preflight blocks before any artifact exists.
- `ConfigValidationError` from `ConfigManager` propagates before the run starts. Unexpected config-load errors (YAML/OSError) skip all policy evaluation; an evaluator failure is any `Exception` (not `BaseException`) escaping `evaluate_policy` or `evaluate_policy_stage`, caught per stage, which logs its type and skips that stage only. Both log one `error` with `error_type` set to the exception class name and `phase` set to the current phase, and let the run continue unchanged, never replacing the phase result or original exception. Notification (`notify_run_end`) and context cleanup remain the existing US-009/run-context steps; this story only guarantees they are not skipped.
- Pre-US-011 behavior, preserved by defaults: rules without `stage` are terminal, one terminal evaluation per run, `deny` logs only and never blocks. Explicit preflight rules are new and evaluate in observe or enforce. `policies` absent or `[]` makes no evaluator call; `null` remains invalid per existing validation.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Two preflight rules (allow then deny): config order, first match wins, allow shadows deny; a stage with only non-matching rules still evaluates and logs nothing; observe fields; `enforced: false`; 2-arg call equals terminal |
| T-2 | AC-1 | integration | Preflight observe logs one decision before `phase_start`; run succeeds unchanged |
| T-3 | AC-2 | integration | Preflight enforce blocks before `phase_start`/executor; terminal skipped; metrics/flush/cleanup/notify run; entrypoint exits non-zero |
| T-4 | AC-3 | integration | Two terminal rules in config order, first match wins; terminal enforce on success fails after terminal steps; `allow` in enforce logs `enforced: false` and never blocks; artifact preserved; metrics/notify error |
| T-5 | AC-4 | integration | Terminal enforce on a failed run preserves the original exception and error type |
| T-6 | AC-5 | integration | Legacy config: one terminal observe evaluation; result, artifact and exit unchanged |
| T-7 | AC-6 | unit | Invalid `policy_mode` and invalid rule `stage` propagate naming the key/index |
| T-8 | AC-7 | integration | Empty policies make no call; unexpected load/evaluation error logs one `error`; later steps run |

**Expected initial state:** all **RED** (`FAIL`).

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
