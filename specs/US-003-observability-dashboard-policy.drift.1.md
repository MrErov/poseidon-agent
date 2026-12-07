---
effective_verdict: drifted
spec_id: US-003
spec_version_audited: 0.1.0
audit_path: specs/US-003-observability-dashboard-policy.audit.3.md
drift_round: 1
generated_at: 2026-12-07
generated_by: 05-drift-control
code_scope:
  type: git-diff
  base_sha: 04369f8
  head_sha: HEAD
  files:
    - src/poseidon/config_manager.py
    - src/poseidon/utils.py
    - src/poseidon/core.py
    - tests/test_observability_dashboard_policy.py
    - specs/US-003-observability-dashboard-policy.spec.md (metadata only)
---

# DRIFT CONTROL REPORT: US-003 — Dashboard Hook and Policy Evaluation

## 1. Gate Status

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Spec status ∈ {implemented, observed} | ✅ implemented |
| G2 | Audit effective_verdict: audited | ✅ audited (audit.3.md) |
| G3 | Code scope declared and Navigator-approved | ✅ git diff 04369f8..HEAD; three production files, one test file, plus spec metadata |
| G4 | Every AC in §2 appears in forward traceability | ✅ 3/3 ACs traced |
| G5 | Every production file appears in backward traceability | ✅ 3/3 files traced |
| G6 | Every test appears in test traceability | ✅ 29/29 tests traced |
| G7 | Every finding has category, location, one-sentence body | ✅ 5 findings |
| G8 | Verdict computed mechanically from §7 and §8 counts | ✅ B=5, O=0, A=5 |
| G9 | Spec metadata updated per verdict table | ✅ will retain status=implemented and set drift_report=this report |
| G10 | No file outside specs/ and spec metadata modified | ✅ |
| G11 | Report body ≤ 250 lines | ✅ |
| G12 | No fix proposed, no code modified, no test modified | ✅ |

## 2. Forward Check: Spec → Code (§3)

### 2.1 Acceptance Criteria Traceability

| AC | Implementation (file:line) | Test ID | Test Assertion Matches AC | Verdict |
|----|----------------------------|---------|---------------------------|---------|
| AC-1 | `core.py:363-367,443-487`; `utils.py:614-700` | T-1 (6 tests) | Creation, eight panels, representative exclusions, fatal error and unchanged return are asserted; exact-once/ordering, alias, artifact/stdout preservation and no-partial-target assertions are absent (B1) | TEST_DRIFT |
| AC-2 | `config_manager.py:44-53,346-520` | T-2 (13 tests) | Structural validation exists and main valid/error cases are exercised; mapping-error indices, several required-field cases and malformed-`when` acceptance are not fully asserted (B2) | TEST_DRIFT |
| AC-3 | `core.py:135-236`; `utils.py:122-150,530-580` | T-3 (8 tests), T-4 (2 tests) | Evaluation/flush order and emitted decisions are exercised, but the evaluator receives nine explicit fields rather than the declared 15 (B3), and final-event/output assertions are incomplete (B4) | CONTRACT_DRIFT; TEST_DRIFT |

### 2.2 Interface Contract Traceability

| Contract Element | Implementation | Test Coverage | Verdict |
|------------------|----------------|---------------|---------|
| Optional scalar `version` and structural `policies` input | `config_manager.py:44-53,483-520`; `core.py:283-291`; `utils.py:543-549` | T-2, T-3 | match for declared integration; inherited scalar/evaluator helpers are unchanged |
| `create_dashboard(output_path=None) -> Path`, atomic write and eight panels | `core.py:477-487`; `utils.py:614-700` | T-1; atomic/no-partial and exact call-order assertions absent (B1) | TEST_DRIFT |
| `evaluate_policy(event, config) -> dict \| None`, first match | `core.py:228-236`; `utils.py:530-580` | T-3 first-match and call-order tests | match |
| Exact 15-field final event and best-effort evaluation | `core.py:186-236`; `utils.py:129-150,546-576` | T-3, T-4; evaluator input is nine explicit fields and exact schema is unasserted (B3, B4) | CONTRACT_DRIFT; TEST_DRIFT |
| Dashboard/policy independence in either failure direction | `core.py:186-236,477-487` | Only dashboard-failure → policy-evaluation direction at `tests/test_observability_dashboard_policy.py:155-166` (B5) | TEST_DRIFT |
| Dashboard created/overwritten only after successful 1a artifact save | `core.py:443-487` | T-1 creation/exclusion tests; ordered overwrite behavior not asserted (B1) | TEST_DRIFT |
| `policy_decision` JSONL/OTLP with rule, evidence and identical correlation | `utils.py:122-150,566-576` | T-3 checks JSONL fields and correlation-key presence, not value equality or OTLP output (B4) | TEST_DRIFT |
| `fatal_error`/`error` side effects without phase or artifact changes | `core.py:182-236,477-513` | T-1/T-3 cover returns and emitted errors; artifact/stdout/no-partial assertions absent (B1) | TEST_DRIFT |

**Summary:** All ACs and contracts have implementation anchors, but B3 is a final-event contract mismatch and B1/B2/B4/B5 are assertion-level TEST_DRIFT.

## 3. Backward Check: Code → Spec (§4)

| Production File | Spec Anchor | Justification |
|-----------------|-------------|---------------|
| src/poseidon/config_manager.py | §2 AC-2; §3.1 policy input | Adds `policies` as an accepted top-level key and performs the declared structural validation |
| src/poseidon/core.py | §2 AC-1, AC-3; §3.1/§3.2 hooks and final event | Adds outcome capture, terminal policy evaluation, dashboard invocation and associated error events; B3 records the contract mismatch |
| src/poseidon/utils.py | §2 AC-3; §3.2 `policy_decision` output | Makes the explicit event type win over the synthetic final event's `event` value so decisions remain `policy_decision` |

**Summary:** Every changed production unit has a spec anchor. No UNJUSTIFIED code or scope-creep SPEC_DRIFT.

## 4. Test Traceability (§5)

| Test ID | File | Mapped AC | Classification | Notes |
|---------|------|-----------|----------------|-------|
| T-1 `test_dashboard_created_on_spec_success` | test_observability_dashboard_policy.py:93 | AC-1 | TEST_DRIFT (B1) | File/JSON/eight panels asserted; exact once and save ordering are not |
| T-1 `test_dashboard_not_called_on_other_phase` | test_observability_dashboard_policy.py:106 | AC-1 | match | Representative non-1a exclusion |
| T-1 `test_dashboard_not_called_on_failed_spec` | test_observability_dashboard_policy.py:117 | AC-1 | match | Failed 1a creates no dashboard |
| T-1 `test_dashboard_not_called_when_no_artifact` | test_observability_dashboard_policy.py:129 | AC-1 | match | No-artifact path creates no dashboard |
| T-1 `test_dashboard_failure_does_not_fail_phase` | test_observability_dashboard_policy.py:140 | AC-1 | TEST_DRIFT (B1) | Return/fatal asserted; artifact, stdout and partial target are not |
| T-1 `test_dashboard_failure_does_not_prevent_policy_evaluation` | test_observability_dashboard_policy.py:155 | AC-1 | match | One independence direction asserted; reverse-direction suite gap is B5 |
| T-2 `test_valid_policies_load` | test_observability_dashboard_policy.py:172 | AC-2 | match | Valid rule round-trip |
| T-2 `test_absent_policies_load` | test_observability_dashboard_policy.py:177 | AC-2 | match | Absent policies accepted |
| T-2 `test_empty_policies_list_load` | test_observability_dashboard_policy.py:182 | AC-2 | match | Empty list accepted |
| T-2 `test_null_policies_raises` | test_observability_dashboard_policy.py:187 | AC-2 | match | Null names `policies` |
| T-2 `test_non_list_policies_raises` | test_observability_dashboard_policy.py:192 | AC-2 | match | Non-list names `policies` |
| T-2 `test_non_mapping_rule_raises` | test_observability_dashboard_policy.py:197 | AC-2 | match | Offending index asserted |
| T-2 `test_missing_id_raises` | test_observability_dashboard_policy.py:202 | AC-2 | TEST_DRIFT (B2) | Key asserted without offending index |
| T-2 `test_blank_id_raises` | test_observability_dashboard_policy.py:207 | AC-2 | TEST_DRIFT (B2) | Key asserted without offending index |
| T-2 `test_non_string_id_raises` | test_observability_dashboard_policy.py:214 | AC-2 | match | Non-string id rejected with key |
| T-2 `test_non_string_when_raises` | test_observability_dashboard_policy.py:221 | AC-2 | match | Non-string expression rejected with key |
| T-2 `test_unknown_rule_key_raises` | test_observability_dashboard_policy.py:228 | AC-2 | TEST_DRIFT (B2) | Unknown key asserted without offending index |
| T-2 `test_duplicate_id_raises` | test_observability_dashboard_policy.py:236 | AC-2 | TEST_DRIFT (B2) | Duplicate value asserted without offending index |
| T-2 `test_invalid_action_raises` | test_observability_dashboard_policy.py:249 | AC-2 | TEST_DRIFT (B2) | Action key asserted without offending index |
| T-3 `test_policy_decision_emitted_on_success` | test_observability_dashboard_policy.py:260 | AC-3 | TEST_DRIFT (B4) | Decision fields asserted; correlation values only checked for presence |
| T-3 `test_policy_decision_emitted_on_error` | test_observability_dashboard_policy.py:290 | AC-3 | TEST_DRIFT (B4) | Only decision count/type asserted on error path |
| T-3 `test_no_match_emits_nothing` | test_observability_dashboard_policy.py:306 | AC-3 | match | No-match silence |
| T-3 `test_empty_policies_no_evaluation` | test_observability_dashboard_policy.py:323 | AC-3 | match | Empty-policy silence and no evaluator call |
| T-3 `test_first_match_wins` | test_observability_dashboard_policy.py:339 | AC-3 | match | Exactly one first-rule decision |
| T-3 `test_evaluate_called_once_before_flush` | test_observability_dashboard_policy.py:361 | AC-3 | match | Exact evaluate/flush order |
| T-3 `test_evaluation_error_does_not_change_result` | test_observability_dashboard_policy.py:386 | AC-3 | match | Error event and unchanged return |
| T-3 `test_config_load_error_does_not_change_result` | test_observability_dashboard_policy.py:408 | AC-3 | match | Error event and unchanged return |
| T-4 `test_final_event_success_fields` | test_observability_dashboard_policy.py:431 | AC-3 | TEST_DRIFT (B4) | Reads emitted decision; exact input schema and `event=phase_end` unasserted |
| T-4 `test_final_event_error_fields` | test_observability_dashboard_policy.py:449 | AC-3 | TEST_DRIFT (B4) | Reads emitted decision; exact input schema, `event=error` and unavailable message count unasserted |

**Summary:** All 29 tests map to exactly one primary AC; no ORPHAN, OVERLOADED or DISABLED tests exist, while the assertion gaps above remain blocking TEST_DRIFT.

## 5. Observation Traceability (§6)

Not applicable — spec status is `implemented`, not `observed`. Phase 3 observation is not a certification input for this story.

## 6. Findings Summary (§7)

### 6.1 Blocking Findings

| ID | Category | Location | Finding |
|----|----------|----------|---------|
| B1 | TEST_DRIFT | AC-1; T-1; `tests/test_observability_dashboard_policy.py:93-166` | T-1 never asserts the single ordered `create_dashboard()` call (including alias `spec`) or, on failure, unchanged artifact/stdout and absence of a partial target, leaving AC-1 and its output contract only partially tested. |
| B2 | TEST_DRIFT | AC-2; T-2; `tests/test_observability_dashboard_policy.py:202-254` | Mapping-rule failures do not assert the required offending index, and no test covers missing/blank `when` or `action` or acceptance of malformed `when` expressions. |
| B3 | CONTRACT_DRIFT | AC-3; §3.1; `src/poseidon/core.py:217-229`; `src/poseidon/utils.py:546-576` | `evaluate_policy` receives only the nine locally constructed fields because the six other correlation values are injected later by `log_event`, so its input is not the exact 15-field final event declared by the contract. |
| B4 | TEST_DRIFT | AC-3; T-3/T-4; `tests/test_observability_dashboard_policy.py:260-466` | The tests inspect emitted JSONL decisions rather than the evaluator argument and omit exact-schema, final `event`, zero-default, correlation-equality and OTLP-decision assertions. |
| B5 | TEST_DRIFT | §3.1 independence; `tests/test_observability_dashboard_policy.py:155-166,386-425` | Independence is exercised only for dashboard failure followed by policy evaluation, with no test establishing that policy/config failure leaves successful phase-1a dashboard generation unaffected. |

### 6.2 Counts

| Category | Blocking | Overridden | Unaddressed |
|----------|----------|------------|-------------|
| SPEC_DRIFT | 0 | 0 | 0 |
| CODE_DRIFT | 0 | 0 | 0 |
| TEST_DRIFT | 4 | 0 | 4 |
| CONTRACT_DRIFT | 1 | 0 | 1 |
| OBSERVATION_DRIFT | 0 | 0 | 0 |
| **Total** | **5** | **0** | **5** |

## 7. Navigator Overrides (§8)

None.

## 8. Verdict (§9)

**B = 5** blocking findings, **O = 0** overridden, **A = 5** unaddressed.

| Condition | Verdict | New Spec Status |
|-----------|---------|-----------------|
| B > 0, A > 0 | **drifted** | **implemented (unchanged)** |

The implementation and tests do not fully match the audited final-event contract and required observable assertions. Drift certification is rejected.

---

## Drift Result

```yaml
us_id: US-003
drift_report: 'specs/US-003-observability-dashboard-policy.drift.1.md'
verdict: drifted
generated_by: 05-drift-control
generated_at: 2026-12-07
spec_version: 0.1.0
spec_status: implemented
blocking_findings: 5
unaddressed_findings: 5
```
