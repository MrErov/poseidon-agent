---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-003
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2025-12-04
status: implemented
goldfish_audit: specs/US-003-observability-dashboard-policy.audit.3.md
drift_report: specs/US-003-observability-dashboard-policy.drift.2.md
---

# SPEC: US-003 — Dashboard Hook and Policy Evaluation

## 1. [M] User Story

**As a** platform engineer using Poseidón,
**I want** the dashboard artifact generated after phase 1a and YAML policies evaluated at the end of every run,
**so that** dashboard import and allow/deny decisions are automatic, auditable and correlated with each run.

**Bounded context:** shared_kernel (reference: `docs/context/shared_kernel.md`); touchpoints: orchestrator (`docs/context/orchestrator.md`), config (`docs/context/config.md`).

**Scope note:** US-001 certifies `create_dashboard`, `evaluate_policy` and the `when` grammar; US-002 supplies run correlation. US-003 wires both helpers into `PhaseRunner` and extends `ConfigManager` validation. It does not reimplement or re-audit US-001.

**Explicit out of scope:**
- Policy enforcement: `deny` records a decision but never blocks or changes a phase.
- `when` grammar, precedence or coercion (US-001 `evaluate_policy`).
- Live Grafana provisioning; only the static JSON artifact is produced.
- OTLP transport (US-002), alerting/SLOs, hallucination scores.

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | A phase 1a run (alias `spec`) saves its artifact successfully | the run completes | `PhaseRunner` calls `create_dashboard()` exactly once, after the artifact save, writing `docs/observability/grafana-dashboard.json` (valid JSON, 8 panels per US-001). It does not run for other phases or when 1a fails or saves no artifact. A dashboard write failure emits `fatal_error` with `error="dashboard generation failed"` and leaves the phase result, artifact and stdout unchanged; no partial file remains at the target path. |
| AC-2 | `config.yaml` contains optional `version` and `policies` | `ConfigManager` loads it | `policies` is accepted as a list of rules with exactly `id`, `when`, `action`: `id` and `when` are non-empty strings, `action` is `allow` or `deny`, and ids are unique. Absent or `[]` is valid. A top-level `null` or non-list `policies` value raises `ConfigValidationError` naming the key `policies`. A non-mapping rule raises `ConfigValidationError` naming the offending index. A mapping rule with a missing/blank key, an unknown rule key, a duplicate id or an invalid action raises `ConfigValidationError` naming the offending index and key. The `when` grammar is not re-validated here; US-001's evaluator treats malformed expressions as non-matching. |
| AC-3 | A run reaches a terminal state (success or exception) and config has non-empty `policies` | the run ends | `run()` builds the 15-field final event (`phase`, `executor`, `model`, `message_count`, `response_length`, `error`, `error_type`, `status` = `success`/`error`, `event` = `phase_end`/`error`, plus `run_id`, `phase_id`, `attempt`, `spec_hash`, `policy_version`, `parent_span_id`) and calls `evaluate_policy()` once before the OTLP flush. `message_count`/`response_length` are `0` when unavailable; `error`/`error_type` are `null` on success. The first matching rule emits exactly one `policy_decision` event with `rule_id`, `action`, `evidence` and the same correlation fields. No match or empty policies emits nothing. A config-load or evaluation error emits `error` and never changes the phase result. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

- `config.yaml.version`: optional scalar; stringified by US-002 for `policy_version` and by `evaluate_policy` for `config.yaml.version` references. No semver validation is added, preserving existing numeric values.
- `config.yaml.policies`: optional list of `{id, when, action}`; validated structurally by `ConfigManager` (AC-2).
- Phase 1a success with a saved artifact (AC-1).
- Active US-002 run context for the correlation fields of the final event.

Internal contract:
- `create_dashboard(output_path=None) -> Path` keeps its US-001 signature, atomic write and 8-panel content.
- `evaluate_policy(event, config) -> dict | None` keeps its US-001 signature and first-match semantics.
- The final event has exactly the 15 schema fields; policy evaluation is best-effort and never raises into the phase.
- Dashboard generation and policy evaluation are independent: one failing does not skip or fail the other.

### 3.2 Output contract / side effects

- `docs/observability/grafana-dashboard.json` created/overwritten only on phase 1a success.
- `policy_decision` JSONL/OTLP events carrying `rule_id`, `action`, `evidence` and correlation fields.
- `fatal_error` on dashboard failure; `error` on policy/config failure; the phase is unaffected.
- No other files, no changes to artifacts or phase output.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | Successful 1a calls the dashboard hook once with 8 panels; other phases, failed 1a and a 1a that saves no artifact do not call it; a write failure logs `fatal_error`, leaves the phase successful and no partial target. |
| T-2 | AC-2 | unit | Valid, absent and empty policies load; `null`/non-list raises with the `policies` key; non-mapping rules raise with index only; mapping violations (missing/blank/unknown keys, duplicate ids, invalid actions) raise with index and key in the message. |
| T-3 | AC-3 | integration | Success and error runs emit one `policy_decision` with `rule_id`, `action`, `evidence` and correlation; first match wins; no match and empty policies emit nothing; evaluation failure and config-load error log `error` without changing the result; `evaluate_policy` is called exactly once before the OTLP flush. |
| T-4 | AC-3 | unit | Final event values: `message_count`, `response_length`, `error`, `error_type`, `status` and `event` are correct for success and exception paths. |

---

## 5. [O] Dependencies and Risks

- **Depends on:** US-001 helpers and policy grammar; US-002 correlation context and flush order; `config.yaml`; `PhaseRunner.run()` terminal paths.
- **US-001 reconciliation:** US-001 AC-5/AC-7 describe run-level behavior; US-003 supplies that integration without modifying the certified helpers or schema.
- **Main risk:** a dashboard failure blocking a successful phase, policy noise or recursion, and invalid config breaking runs.
- **Mitigation:** best-effort hooks; one evaluation per run against a synthetic final event (never re-evaluating `policy_decision`); structural validation at load; config/evaluation errors logged and swallowed.

---

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3-7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
Return to the Navigator with the failing gate and the reason.

---

## 8. [M] Traceability Metadata

- us_id: US-003 · spec_version: 0.1.0 · created_by: 01-sdd-spec-writer · created_at: 2025-12-04 · status: implemented · goldfish_audit: specs/US-003-observability-dashboard-policy.audit.3.md · drift_report: specs/US-003-observability-dashboard-policy.drift.2.md
