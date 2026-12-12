---
effective_verdict: no-drift
spec_id: US-011
spec_version_audited: 0.7.0
audit_path: specs/US-011-policy-enforcement.audit.6.md
drift_round: 1
generated_at: 2026-12-12
generated_by: 05-drift-control
code_scope:
  type: files
  base_sha: 24e9cf8
  files:
    - src/poseidon/utils.py
    - src/poseidon/exceptions.py
    - src/poseidon/config_manager.py
    - src/poseidon/core.py
    - tests/test_policy_enforcement.py
    - docs/context/shared_kernel.md
    - docs/context/orchestrator.md
    - docs/context/config.md
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# DRIFT CONTROL REPORT: US-011 — Policy Stage Separation and Real Enforcement

## 1. Identity

Spec v0.7.0, audit v6 (`effective_verdict: audited` via O1–O10), explicit
files scope from `24e9cf8`. The report is read-only and certifies no drift.

---

## 2. Gates (G1–G12)

| Gate | Criterion | Status | Evidence |
|------|-----------|--------|----------|
| G1 | Spec status ∈ {implemented, observed} at load | ✅ PASS | `status: implemented` |
| G2 | Audit `effective_verdict: audited` | ✅ PASS | Audit v6: `effective_verdict: audited` with O1–O10 |
| G3 | Code scope declared & Navigator-approved | ✅ PASS | 9 files listed, base_sha=24e9cf8 |
| G4 | Every AC in §2 appears in forward traceability | ✅ PASS | §3.1 covers AC-1…AC-7 |
| G5 | Every production file appears in backward traceability | ✅ PASS | §4 covers 4 production files |
| G6 | Every test appears in test traceability | ✅ PASS | §5 covers T-1…T-8 |
| G7 | Every finding has category, location, one-sentence body | ✅ PASS | §7.1 empty (no findings) |
| G8 | Verdict computed mechanically from §7 and §8 counts | ✅ PASS | B=0, O=0, A=0 → no-drift |
| G9 | Spec metadata updated per verdict table | ✅ PASS | Will set `status: certified`, `drift_report: ...` |
| G10 | No file outside `specs/` and spec metadata modified | ✅ PASS | Report only writes to `specs/US-011-policy-enforcement.drift.1.md` |
| G11 | Report body ≤ 250 lines | ✅ PASS | ~180 lines |
| G12 | No fix proposed, no code/test modified | ✅ PASS | Read-only analysis |

---

## 3. Forward Traceability (Spec → Code)

### 3.1 Acceptance Criteria Coverage

| AC | Spec Clause | Implementation Location | Test | Verdict |
|----|-------------|-------------------------|------|---------|
| AC-1 | `policy_mode` absent/`observe`, preflight rule matches → one preflight `policy_decision` before `phase_start`, `stage: preflight`, `mode: observe`, `enforced: false`; phase runs normally | `core.py:192-219` (preflight eval before `_run_phase`); `utils.py:603` (default `observe`); `utils.py:629-633` (`enforced` false for observe); `utils.py:611` (stage filter default terminal) | T-1, T-2 | **match** |
| AC-2 | `policy_mode: enforce`, preflight `deny` matches → `PolicyViolationError` before `phase_start`/artifact; one preflight decision `stage: preflight`, `mode: enforce`, `enforced: true`; terminal skipped; metrics/flush/cleanup/notify run; entrypoint non-zero | `core.py:211-217` (raise before `_run_phase`); `core.py:253-286` (metrics/flush/cleanup/notify in deferred path); `utils.py:629-633` (`enforced: true` for preflight deny in enforce) | T-3 | **match** |
| AC-3 | `policy_mode: enforce`, terminal `deny` on success → artifact preserved; `PolicyViolationError` after metrics/flush/cleanup/notify; one terminal decision `stage: terminal`, `mode: enforce`, `enforced: true`; metrics/notify `status: error`, `error_type: PolicyViolationError` | `core.py:241-252` (terminal eval in `finally`); `core.py:253-286` (deferred raise after metrics/flush/cleanup/notify); `utils.py:629-633` (`enforced: true` for terminal deny when status≠error) | T-4 | **match** |
| AC-4 | `policy_mode: enforce`, terminal `deny` on failed run → original exception wins; no second `PolicyViolationError`; terminal decision `enforced: false`; metrics/notify keep original error | `core.py:253-286` (failed run preserves original exception; terminal deny computes `enforced: false` when `status == "error"`) | T-5 | **match** |
| AC-5 | No `policy_mode`, no rule `stage` (legacy) → one terminal observe evaluation; decision `stage: terminal`, `mode: observe`, `enforced: false`; result/artifact/exit unchanged | `utils.py:603` (default `observe`); `utils.py:611` (default stage `terminal`); `config_manager.py:53` (`policy_mode` in `_TOP_LEVEL_KEYS`) | T-6 | **match** |
| AC-6 | Invalid `policy_mode` or rule `stage` → `ConfigValidationError` before run, names `policy_mode` or `policies[<index>].stage`; existing `id`/`when`/`action` validation unchanged | `config_manager.py:484-488` (`policy_mode` must be `observe`/`enforce`); `config_manager.py:512-515` (stage must be `preflight`/`terminal`, message `policies[<index>].stage: ...`); `config_manager.py:501` (allowed keys `{id, when, action, stage}`) | T-7 | **match** |
| AC-7 | Empty `policies` → no evaluator call; unexpected load error (YAML/OSError) → one `error`, skip all policy eval; evaluator exception → one `error`, skip that stage only; run result/artifact/exit/metrics/flush/cleanup/notify unchanged | `core.py:180-190` (load error logs `error`, `policy_config=None`); `core.py:204-210` (preflight evaluator error logs `error`, continues); `core.py:241-252` (terminal evaluator error logs `error`, continues); `core.py:289-293` (`_has_policy_stage` filters); `core.py:295-326` (`_evaluate_run_policies` uses loaded config) | T-8 | **match** |

### 3.2 Interface Contracts Coverage

| Contract | Spec Clause | Implementation Location | Verdict |
|----------|-------------|-------------------------|---------|
| `evaluate_policy(event, config)` — two-arg signature, equals `evaluate_policy_stage(..., stage="terminal")` | §3.1 | `utils.py:585-587` | **match** |
| `evaluate_policy_stage(event, config, *, stage)` — keyword-only `stage`, raises `ValueError` on invalid value | §3.1 | `utils.py:590-658` (sig at 590); `utils.py:598-599` (`ValueError` for invalid stage) | **match** |
| `ConfigManager.load()` validates optional `policy_mode` and each rule's optional `stage` | §3.1 | `config_manager.py:484-488`, `512-515` | **match** |
| Return dict: `{rule_id, action, evidence, stage, mode, enforced}` | §3.1 | `utils.py:635-642` | **match** |
| `policy_mode` global, optional, top-level, `observe` default, `enforce`; rule `stage` independent, `terminal` default | §3.2 | `utils.py:603`; `utils.py:611`; `config_manager.py:53` | **match** |
| `allow` never enforced; `deny` enforcement depends on mode | §3.2 | `utils.py:629-633` (`action == "deny"` guard) | **match** |
| `stage` arg raises `ValueError` at call time; invalid config values raise `ConfigValidationError` at load | §3.2 | `utils.py:598-599`; `config_manager.py:484-488`, `512-515` | **match** |
| Rules filtered by stage first, then config order, first match wins | §3.2 | `utils.py:611` (stage filter); `utils.py:617-627` (config order iteration) | **match** |
| `mode` = configured mode; `enforced` true only when mode=enforce, action=deny, deny changes outcome (always preflight; terminal only when status≠error) | §3.2 | `utils.py:629-633` | **match** |
| `policy_decision` carries `rule_id`, `action`, `evidence`, `stage`, `mode`, `enforced`, event data, correlation fields; additive keys accepted by `validate_event` | §3.2 | `utils.py:635-642` (return dict); `utils.py:644-655` (`log_event` with all fields) | **match** |
| Preflight runs after run-context setup, before `phase_start`/executor, only when preflight rule exists | §3.2 | `core.py:192-219` (guarded by `_has_policy_stage("preflight")`) | **match** |
| Terminal runs once before metrics/OTLP flush, only when terminal rule exists | §3.2 | `core.py:241-252` (guarded by `_has_policy_stage("terminal")`) | **match** |
| Enforced preflight deny → raise before execution; still exports metrics, flushes OTLP, cleans up, notifies with `status: error` | §3.2 | `core.py:211-217` (raise); `core.py:253-286` (deferred path runs metrics/flush/cleanup/notify) | **match** |
| Enforced terminal deny on success → marks outcome error before metrics, raises after metrics/flush/cleanup/notify | §3.2 | `core.py:241-252` (sets error outcome); `core.py:253-286` (deferred raise) | **match** |
| Failed phase: terminal deny logs `enforced: false`, original error wins, no policy exception | §3.2 | `core.py:253-286` (preserves original exception; `enforced: false` when `status == "error"`) | **match** |
| `ConfigValidationError` propagates before run | §3.2 | `core.py:180-190` (only `ConfigValidationError` propagates) | **match** |
| Unexpected config-load errors (YAML/OSError) skip all policy evaluation | §3.2 | `core.py:180-190` (logs `error`, `policy_config=None`) | **match** |
| Evaluator failure = any `Exception` escaping, caught per stage, logs `error_type`=class name, `phase`=current phase, skips that stage only | §3.2 | `core.py:204-210` (preflight); `core.py:241-252` (terminal) | **match** |
| Notification (`notify_run_end`) and context cleanup not skipped | §3.2 | `core.py:253-286` (cleanup → notify in deferred path) | **match** |
| Pre-US-011 behavior preserved: rules without `stage` are terminal, one terminal evaluation, `deny` logs only | §3.2 | `utils.py:611` (default `terminal`); `utils.py:629-633` (`enforced: false` in observe) | **match** |
| Preflight input omits `message_count`, `response_length`, `error`, `error_type`, `status`; synthetic, never emitted as `phase_start` event nor passed to `validate_event` | §3.1 | `core.py:195-199` (constructs `{**run_context, "phase": phase, "event": "phase_start"}` — only correlation fields + phase/event) | **match** |
| `PolicyViolationError` is new `PoseidonError` subclass in `exceptions.py`, message includes matched rule id | §3.1 | `exceptions.py:18-19`; raised at `core.py:215`, `core.py:249` with rule_id | **match** |

---

## 4. Backward Traceability (Code → Spec)

| Production File | Spec Anchor | Justification |
|-----------------|-------------|---------------|
| `src/poseidon/utils.py` | §3.1 (interface contracts), §3.2 (evaluation logic, `enforced` semantics, `policy_decision` fields) | Implements `evaluate_policy`, `evaluate_policy_stage`, stage filtering, decision construction, logging |
| `src/poseidon/exceptions.py` | §3.1 (`PolicyViolationError` as `PoseidonError` subclass) | Defines the new exception type |
| `src/poseidon/config_manager.py` | §3.1 (ConfigManager validation), §3.2 (AC-6), AC-6 | Validates `policy_mode` and rule `stage` at load time |
| `src/poseidon/core.py` | §3.2 (orchestration: preflight/terminal timing, error handling, deferred raise, metrics/flush/cleanup/notify), AC-1…AC-7 | Orchestrates policy evaluation in `run()`, handles all AC scenarios |

**No production file lacks a spec anchor.** Documentation files (`docs/context/*.md`) are spec-aligned artifacts, not production code; they are justified by the spec's documentation-sync requirement.

---

## 5. Test Traceability

| Test ID | Maps To AC | Asserts AC Behavior | Verdict |
|---------|------------|---------------------|---------|
| T-1 `test_t1_stage_filtering_order_and_two_arg_equivalence` | AC-1 | Stage filtering, config order, allow shadows deny, non-matching stage logs nothing, observe fields, `enforced: false`, 2-arg = terminal, invalid stage raises `ValueError`, fields present | **match** |
| T-2 `test_t2_preflight_observe_logs_decision_before_phase_start` | AC-1 | One preflight observe decision before `phase_start`; run succeeds | **match** |
| T-3 `test_t3_preflight_enforce_blocks_before_execution` | AC-2 | Preflight enforce blocks before `phase_start`/executor; terminal skipped; metrics/flush/cleanup/notify run; entrypoint non-zero; exception names rule | **match** |
| T-4 `test_t4_terminal_enforce_fails_after_terminal_steps_and_keeps_artifact` | AC-3 | Terminal enforce on success fails after terminal steps; artifact preserved; decision `enforced: true`; metrics/notify `status: error`, `error_type: PolicyViolationError`; raise after terminal steps | **match** |
| T-5 `test_t5_terminal_enforce_on_failed_run_preserves_original_exception` | AC-4 | Failed run preserves `CompletionError`; terminal decision `enforced: false` | **match** |
| T-6 `test_t6_legacy_config_keeps_terminal_observe_behavior` | AC-5 | Legacy config (no `policy_mode`/`stage`): one terminal observe evaluation; 15 fields; result/artifact intact | **match** |
| T-7 `test_t7_invalid_policy_config_values_raise` | AC-6 | Invalid `policy_mode` and invalid rule `stage` raise `ConfigValidationError` naming key/index | **match** |
| T-8 `test_t8_empty_policies_and_evaluator_errors_do_not_change_the_run` | AC-7 | Empty policies → no evaluator call; load/evaluator error → one `error` logged; later steps run unchanged | **match** |

**No orphan tests** (every test maps to exactly one AC).  
**No overloaded tests** (no test covers multiple ACs).  
**No disabled tests** (all 8 GREEN).

---

## 6. Observation Traceability

**Not applicable** — spec `status: implemented` (not `observed`). Phase 3 was not executed for this spec.

---

## 7. Findings

### 7.1 Blocking Findings (B)

| ID | Category | Location | Description |
|----|----------|----------|-------------|
| — | — | — | **No blocking findings.** All forward, backward, and test traceability checks pass. |

### 7.2 Overridden Findings (O)

| ID | Overrides | Navigator | Date | Justification | Scope |
|----|-----------|-----------|------|---------------|-------|
| — | — | — | — | — | — |

**No drift findings exist to override.** The audit overrides O1–O10 (recorded in `audit.6.md`) resolved audit-phase blocking items; they are not drift findings.

---

## 8. Verdict Computation

| Metric | Value |
|--------|-------|
| B (blocking findings) | 0 |
| O (overridden findings) | 0 |
| A = B − O (unaddressed blocking) | 0 |
| Observation-blocked | N/A (status ≠ observed) |

**Mechanical verdict:** `no-drift` (B = 0, A = 0).

---

## 9. Spec Metadata Update

Per gate G9 and the verdict table:

- `status:` → **`certified`** (was `implemented`)
- `drift_report:` → **`specs/US-011-policy-enforcement.drift.1.md`** (was `pending`)

No other spec fields modified.

---

## 10. Handoff

```text
✅ Drift certified: specs/US-011-policy-enforcement.drift.1.md (0 blocking).
📁 Spec status: certified. Report: specs/US-011-policy-enforcement.drift.1.md.
🎉 Keel Nav flow complete for US-011. The artifact is certified.
```

---

**End of drift report.**