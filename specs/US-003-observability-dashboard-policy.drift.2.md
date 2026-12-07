---
drift: drift-control
version: 0.1.0
spec_id: US-003
spec_version_checked: 0.1.0
verdict: drifted
effective_verdict: drifted
findings_blocking: 2
findings_warning: 0
findings_info: 0
overrides: 0
unaddressed: 2
audited_at: 2026-12-07
audited_by: 05-drift-control
drift_round: 2
code_scope_base: 04369f8
code_scope_head: HEAD
---

# DRIFT CONTROL: US-003 — Dashboard Hook and Policy Evaluation

## 1. Inputs and load gates

| Gate | Evidence | Result |
|---|---|---|
| Spec status | `status: implemented` | pass |
| Goldfish audit | `specs/US-003-observability-dashboard-policy.audit.3.md`; `effective_verdict: audited` | pass |
| Audit link | Spec frontmatter points to that existing audit | pass |
| Observation gate | Status is not `observed`; Section 6 is absent | not applicable |
| Test plan | Spec Section 4, T-1 through T-4 | loaded |

The suite was not run. Current code, current test bodies, and assertions were inspected; no prior drift report was read or reused.

## 2. Navigator-approved code scope

Diff range: `04369f8..HEAD`, restricted to:

- `src/poseidon/config_manager.py`
- `src/poseidon/utils.py`
- `src/poseidon/core.py`
- `tests/test_observability_dashboard_policy.py`
- US-003 spec metadata only

The round-1 implementation commit is `bf610bd`; the subsequent in-scope change is `712d993`. The latter was used only to identify assertions added or strengthened since round 1.

## 3. Forward traceability

### 3.1 Acceptance criteria → implementation and tests

| AC | Implementation evidence | Test evidence and assertion check | Verdict |
|---|---|---|---|
| AC-1 | `src/poseidon/core.py:362-370,442-486` saves/accepts the artifact before the phase-1a-only `create_dashboard()` call and catches its failure; `src/poseidon/utils.py:614-700` supplies the default path and 8-panel JSON helper. | T-1 success and alias tests assert call count/order, JSON and panels; failure test asserts result, one `fatal_error`, artifact/stdout preservation and path absence. The other-phase, failed-1a and no-artifact tests assert only file absence, not the required non-call (B1). | **TEST_DRIFT (B1)** |
| AC-2 | `src/poseidon/config_manager.py:44-53,483,487-520` admits `policies` and validates list/rule shape, exact keys, non-empty string `id`/`when`, action, and unique ids with indexed messages. | T-2 asserts valid/absent/empty loads; null/non-list; non-mapping index; missing, blank and non-string values; unknown keys; duplicate id; invalid/missing/blank action; and malformed-`when` acceptance. Exception regexes were read and include the required key/index. | match |
| AC-3 | `src/poseidon/core.py:162-235` initializes terminal outcome values, constructs the 15-field event from `run_context`, evaluates non-empty policies once, catches config/evaluation errors, and `src/poseidon/core.py:187-194` evaluates before flush. `src/poseidon/utils.py:122-150,530-580` emits the decision with the active correlation context and `policy_decision` event type. | T-3/T-4 assert success/error evaluation count, exact key set, final values, zero defaults, first match, no match/empty behavior, decision payload and correlation equality, JSONL/OTLP emission, evaluation/config failures, and evaluate-before-flush order. Independence tests are overloaded under §5 (B2). | match for AC-3 behavior; related contract tests **TEST_DRIFT (B2)** |

### 3.2 Interface contracts → implementation and tests

| Contract | Evidence | Verdict |
|---|---|---|
| Optional `version` and active US-002 correlation | `src/poseidon/core.py:237-298` builds the eight context values and stringifies `policy_version`; T-3/T-4 assert their presence and decision equality. US-001/US-002 helper internals remain excluded by the spec scope note. | match within US-003 integration scope |
| `create_dashboard(output_path=None) -> Path`; atomic 8-panel artifact | Signature/path/panels at `src/poseidon/utils.py:614-700`; T-1 checks integration order, target JSON and eight panels. Atomic helper internals are US-001-owned. | match |
| `evaluate_policy(event, config) -> dict \| None`; first match | `src/poseidon/utils.py:530-580`; T-3 asserts one decision and first rule wins. Grammar internals are US-001-owned. | match |
| Exactly 15 final fields; best-effort evaluation | `src/poseidon/core.py:217-235`; exact-set assertions at test lines 386, 422, 647, 680 and 711; error/result assertions at lines 550-556 and 614-620. | match |
| Dashboard/policy independence | Separate dashboard hook and terminal evaluation at `src/poseidon/core.py:476-486,187-235`; three cross-hook tests exist but each combines AC-1 and AC-3. | implementation match; **TEST_DRIFT (B2)** |
| Declared outputs and no phase-output/artifact change | Dashboard path and event sinks are implemented at `src/poseidon/utils.py:575-576,623-625`; T-1/T-3 assert output preservation, decision JSONL/OTLP and correlation. Negative non-call assertions remain weaker than AC-1 (B1). | **TEST_DRIFT (B1)** |

Goldfish W1's non-string cases are asserted at test lines 287-299. W2 now has cross-hook tests, but their traceability is blocking under B2; this is not a re-audit of the spec.

## 4. Backward traceability (production diff → spec)

| Production file | In-scope change | Spec anchor | Verdict |
|---|---|---|---|
| `src/poseidon/config_manager.py` | Top-level `policies`, validator invocation and structural rule validation | AC-2; §3.1 policies input | justified |
| `src/poseidon/core.py` | Helper imports, terminal counters/outcome, run-context reuse, final-event evaluation, dashboard hook | AC-1, AC-3; §3.1/§3.2 | justified |
| `src/poseidon/utils.py` | `event` is applied after event payload data so a final-event `event` value cannot replace `policy_decision` | AC-3 decision event; §3.2 | justified by direct derivation |

No unanchored production file or in-scope production addition was found.

## 5. Test traceability

All 39 test methods are listed below. Helpers/fixtures are not test cases. No skipped or commented test was found.

| Test method(s) | AC | Verdict |
|---|---|---|
| `test_dashboard_created_on_spec_success`; `test_dashboard_created_on_spec_alias`; `test_dashboard_failure_does_not_fail_phase` | AC-1 | match |
| `test_dashboard_not_called_on_other_phase`; `test_dashboard_not_called_on_failed_spec`; `test_dashboard_not_called_when_no_artifact` | AC-1 | weak assertion — **B1** |
| `test_dashboard_failure_does_not_prevent_policy_evaluation` | AC-1 + AC-3 | OVERLOADED — **B2** |
| `test_valid_policies_load`; `test_absent_policies_load`; `test_empty_policies_list_load`; `test_null_policies_raises`; `test_non_list_policies_raises`; `test_non_mapping_rule_raises` | AC-2 | match |
| `test_missing_id_raises`; `test_blank_id_raises`; `test_non_string_id_raises`; `test_non_string_when_raises`; `test_unknown_rule_key_raises`; `test_duplicate_id_raises` | AC-2 | match |
| `test_invalid_action_raises`; `test_missing_when_raises`; `test_blank_when_raises`; `test_missing_action_raises`; `test_blank_action_raises`; `test_malformed_when_accepted` | AC-2 | match |
| `test_policy_decision_emitted_on_success`; `test_policy_decision_emitted_on_error`; `test_policy_decision_exported_to_otlp` | AC-3 | match |
| `test_no_match_emits_nothing`; `test_empty_policies_no_evaluation`; `test_first_match_wins`; `test_evaluate_called_once_before_flush` | AC-3 | match |
| `test_evaluation_error_does_not_change_result`; `test_config_load_error_does_not_change_result` | AC-3 | match |
| `test_policy_failure_does_not_prevent_dashboard`; `test_config_failure_does_not_prevent_dashboard` | AC-1 + AC-3 | OVERLOADED — **B2** |
| `test_final_event_success_fields`; `test_final_event_error_fields`; `test_final_event_zero_defaults_before_llm` | AC-3 | match |

Totals: 33 match, 3 weak (B1), 3 overloaded (B2), 0 orphan, 0 disabled.

### 5.1 Assertions added or strengthened since round 1

| Delta in `712d993` | Assertion-level result |
|---|---|
| Dashboard save/create `call_order`; alias `assert_called_once()` | Directly assert AC-1 order and alias invocation — match |
| Dashboard-failure artifact content, stdout equality, target and `.tmp` absence | Assert the declared integration result and preserved outputs; helper atomicity remains US-001-owned — match |
| Strengthened AC-2 exception regexes; new missing/blank `when`, missing/blank `action`, malformed-`when` tests | Assert offending index/key and non-validation of grammar — match |
| Exact final-event sets, success/error `event`, and final-event-to-decision correlation equality | Directly assert AC-3 schema and same-field values — match |
| New OTLP export test: one flush, one exported decision, rule/action/evidence and JSONL correlation equality | Directly assert §3.2 OTLP decision output — match |
| New policy-failure/config-failure dashboard-independence assertions | Implementation behavior is asserted, but both tests map to AC-1 and AC-3 — **B2** |
| T-4 captured final values on success/error and decision equality; new pre-LLM zero-default test | Directly assert AC-3 values, including both unavailable counters — match |

## 6. Observation traceability

Not applicable: the spec status at load was `implemented`, not `observed`; there are no Section 6 observations to certify.

## 7. Findings and verdict

### 7.1 Blocking findings

| ID | Category | Location | Finding |
|---|---|---|---|
| B1 | TEST_DRIFT | `tests/test_observability_dashboard_policy.py:163-195` | The other-phase, failed-1a and no-artifact tests assert only dashboard-file absence, which is weaker than AC-1/T-1's requirement that `create_dashboard` is not called. |
| B2 | TEST_DRIFT | `tests/test_observability_dashboard_policy.py:228-239,558-601` | The three dashboard/policy independence tests combine the AC-1 dashboard path and AC-3 policy/config path, making each test OVERLOADED instead of mapped to exactly one AC. |

### 7.2 Non-blocking findings

None.

## 8. Overrides and mechanical result

Navigator overrides: none (`O = 0`).

`B = 2`; `A = B - O = 2`. Therefore the verdict is **drifted**. The spec remains `status: implemented`; only its duplicated `drift_report` metadata values are advanced to this report.

Quality gates: G1-G7 pass; G8 selects `drifted` from the counts above; G9 preserves `implemented` and updates only `drift_report`; G10-G12 are satisfied by writing only this report and US-003 metadata, with no fixes proposed and no code/tests modified or executed.
