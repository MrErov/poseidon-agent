---
audit: goldfish
version: 0.1.0
spec_id: US-011
spec_version_audited: 0.6.0
verdict: rejected
effective_verdict: audited
findings_blocking: 10
findings_warning: 12
findings_info: 10
audited_at: 2026-12-12
audited_by: 02-egm-goldfish-audit
audit_round: 6
---

# GOLDFISH AUDIT: US-011 — Policy Stage Separation and Real Enforcement

## Verdict

**rejected** — 10 blocking, 12 warning, 10 info.

## Blocking findings (10)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | §3.1 (preflight event), §3.2 (run-context setup) | Spec states "8 correlation fields" in two places; context doc defines exactly 6 correlation fields (`run_id`, `phase_id`, `attempt`, `spec_hash`, `policy_version`, `parent_span_id`). |
| B2 | CONTRADICTION | §3.2 (observable sequence), AC-2, AC-3 | Terminal evaluation described as running "before metrics and the OTLP flush" in §3.2, but AC-2 and AC-3 require metrics/OTLP flush/cleanup/notification to complete **before** the `PolicyViolationError` is raised on terminal enforce. |
| B3 | GAP | §3.1 (Input contract), §3.2 (output contract) | `evaluate_policy` is declared "unchanged two-argument API" but the response now includes new fields `stage`, `mode`, `enforced` not present in the US-001 certified version — breaking any caller that inspects keys or unpacks the dict. |
| B4 | GAP | §3.1 (preflight event description) | Preflight event omits 5 base fields from the 15-field schema (`message_count`, `response_length`, `error`, `error_type`, `status`); `when` clauses may reference these fields, causing evaluation errors or silent mismatches. |
| B5 | HIDDEN_ASSUMPTION | §3.1 (preflight event), §3.2 (preflight runs before executor call) | Assumes `executor` and `model` are known at preflight time (before `phase_start`); context shows `ModelRouter` resolves models per phase, so these values may not be available until the phase actually starts. |
| B6 | GAP | §3.1 (config has policy_version), §3.2 (correlation field), context `set_run_context` | `policy_version` appears in config and as a correlation field, but no mechanism specifies how the config value (if any) is extracted and passed to `set_run_context` before preflight evaluation. |
| B7 | CONTRADICTION | AC-6, §3.2 (stage validation) | AC-6 requires `ConfigValidationError` for invalid rule `stage`; §3.2 states "any other value raises `ValueError`" for the `stage` parameter — two different exception types for the same semantic error at different layers. |
| B8 | GAP | §3.2 (policy_decision carries...), context event types | `policy_decision` is an existing event type (US-001); spec adds `stage`, `mode`, `enforced` fields but does not document the complete payload schema or how `validate_event` treats the new fields. |
| B9 | AMBIGUITY | §3.1 (preflight event: `event: "phase_start"`) | Preflight evaluation uses a synthetic event with `event: "phase_start"`, which is also a real event type logged by the orchestrator; this conflates evaluation input with logged output. |
| B10 | GAP | §3.2 (observable sequence), AC-2 | Sequence diagram shows `preflight decision → execution → terminal decision → metrics → OTLP flush → cleanup → notification → propagate` but does not describe the preflight-enforce path where execution and terminal decision are skipped yet metrics/flush/cleanup/notify still run. |

## Warnings (12)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | UNTESTABLE | §3.2 (first match wins), Test Plan T-1, T-4 | `allow` shadowing `deny` in the same stage is a critical precedence rule but no test explicitly covers an `allow` rule preceding a `deny` rule in config order. |
| W2 | UNTESTABLE | §3.2 (stage runs whether or not it matches), Test Plan | No test verifies that a stage with rules that **don't match** still invokes the evaluator (and logs nothing) — only matching cases are tested. |
| W3 | UNTESTABLE | §3.2 (allow matches log a decision but are never enforced), Test Plan | No test covers `allow` rules in `enforce` mode (preflight or terminal) to confirm they log with `enforced: false` and do not block. |
| W4 | AMBIGUITY | AC-6, §3.2 (policy_mode, stage validation) | Valid values for `policy_mode` (`observe`/`enforce` only?) and `stage` (`preflight`/`terminal` only?) are not enumerated; case-sensitivity is unspecified. |
| W5 | HIDDEN_ASSUMPTION | §3.1 (ConfigManager.load()), AC-6 | Spec mandates `ConfigManager` validation behavior but does not show the config structure (e.g., where `policy_mode` lives, whether `policies` is a top-level list). |
| W6 | GAP | AC-2, AC-3, §3.2 (run() raises, entrypoint exits non-zero) | Integration points `run()` and `main.py` entrypoint are referenced but their signatures/error-handling contracts are not specified in this spec. |
| W7 | GAP | §3.2 (notification), AC-2, AC-3 | `notify_run_end` (US-009) is said to receive `status: error` and `error_type: PolicyViolationError` but the function's parameter contract is not documented here. |
| W8 | GAP | AC-7, context `log_event` | Policy evaluation errors (load failure, evaluator exception) must log an `error` event, but `error_type` and `phase` values for these synthetic errors are not specified. |
| W9 | GAP | §3.1 (rules keep {id, when, action}), AC-6 | Rule `id` uniqueness is not validated; AC-6 says "existing `id`/`when`/`action` validation is unchanged" but the baseline is not referenced. |
| W10 | GAP | §3.1 (when grammar unchanged), §3.1 (preflight event missing fields) | `when` clauses may reference fields absent in the preflight event (e.g., `response_length`, `error`); no fallback or constraint is defined. |
| W11 | AMBIGUITY | §3.1 (preflight event has phase) | `phase` value in preflight event is not explicitly constrained to the six canonical phase ids (`0`, `1a`, `1b`, `2`, `3`, `4`) from the context. |
| W12 | GAP | §3.1 (response dict), §3.2 (unchanged two-argument API) | Backward compatibility for `evaluate_policy` callers is claimed but only holds if callers access `evidence` by key; any iteration or schema check will see new fields. |

## Info (10)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | INFO | §3.1 (evaluate_policy_stage signature) | Keyword-only `stage` parameter (`*, stage: str`) is a Python 3 feature; compatible with the codebase but worth noting for any static analysis. |
| I2 | INFO | §3.2 (Pre-US-011 behavior) | `null` for `policies` is called "invalid per existing validation" but that baseline validation is not cited in this spec. |
| I3 | INFO | §3.2 (policy_mode is global optional) | Case-sensitivity of `policy_mode` values (`observe`/`enforce`) is not specified. |
| I4 | INFO | §3.2 (stage accepts only preflight or terminal) | Case-sensitivity of `stage` values is not specified. |
| I5 | INFO | §3.2 (config.yaml list order) | Assumes a single `policies` list in one config file; multi-file or merged config scenarios are not addressed. |
| I6 | INFO | §3.1 (PolicyViolationError) | Message "includes the matched rule id" but exact format (e.g., `"Policy violated by rule: <id>"`) is not specified. |
| I7 | INFO | AC-2, AC-3 (metrics/notify status: error, error_type: PolicyViolationError) | How the orchestrator sets these fields on `RunMetrics` and `notify_run_end` is an integration detail not fully specified. |
| I8 | INFO | AC-1 (observe mode) | Preflight `allow` in observe mode is implicitly covered (logs decision, `enforced: false`, run continues) but not called out separately. |
| I9 | INFO | AC-5 (legacy config) | Terminal `allow` in observe mode on success/failure is covered by the legacy-config test but not explicitly described in ACs. |
| I10 | INFO | Test Plan T-1 | "2-arg call equals terminal" is a good backward-compatibility guard for `evaluate_policy` delegation. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | B1 | Navigator | 2026-12-12 | Terminology ambiguity, not a data error: `set_run_context` has eight kwargs including `executor`/`model`, while the event schema has six correlation fields; v0.7.0 §3.1 now names the six explicitly. | Editorial fix accepted in spec v0.7.0 §3.1. |
| O2 | B2 | Navigator | 2026-12-12 | False premise: v0.6.0 §3.2 already separates evaluation time (terminal before metrics) from raise time (after notification); v0.7.0 §3.2 restates both sequences explicitly. | No behavioral change; sequencing confirmed. |
| O3 | B3 | Navigator | 2026-12-12 | Additive return keys do not break the two-argument signature; v0.7.0 §3.1 states the signature is unchanged and callers reading `rule_id`/`action`/`evidence` are unaffected. | Compatibility guaranteed for key access; iteration over keys is not a certified contract. |
| O4 | B4 | Navigator | 2026-12-12 | Resolved in v0.7.0 §3.1: a `when` path absent from the preflight input resolves to null, so the rule does not match and never raises. | Preflight input stays intentionally minimal; no schema change. |
| O5 | B5 | Navigator | 2026-12-12 | False premise verified in code: `core.py` resolves `model_name` (lines 154-155) before `set_run_context` (line 168) and `_run_phase` (line 174), so executor and model exist at preflight; v0.7.0 §3.2 states this. | No extra wiring required. |
| O6 | B6 | Navigator | 2026-12-12 | False premise verified in code: `_build_run_context` already populates `policy_version` via `_policy_version()` (core.py lines 286, 316-323) before preflight; v0.7.0 §3.1/§3.2 reference it. | No new mechanism introduced. |
| O7 | B7 | Navigator | 2026-12-12 | Different layers, not a contradiction: v0.7.0 §3.2 distinguishes `ConfigValidationError` for config values at load from `ValueError` for the programmatic `stage` argument at call time. | Both behaviors specified and testable (T-7). |
| O8 | B8 | Navigator | 2026-12-12 | Resolved in v0.7.0 §3.2: `stage`/`mode`/`enforced` are additive keys and `validate_event` (US-010) accepts unknown fields, so the event schema is unchanged. | No JSONL/OTLP schema change, consistent with out-of-scope. |
| O9 | B9 | Navigator | 2026-12-12 | Resolved in v0.7.0 §3.1: the preflight dict is synthetic evaluator input only, never emitted as a `phase_start` event nor passed to `validate_event`. | Only `policy_decision` is logged, as before. |
| O10 | B10 | Navigator | 2026-12-12 | Resolved in v0.7.0 §3.2: the enforced-preflight sequence is stated explicitly (decision → metrics → flush → cleanup → notification → propagate, skipping execution and terminal evaluation). | Covered by T-3. |

## Auditor's note

The spec is detailed and well-structured, but the 10 blocking findings — especially the correlation-field count mismatch (B1), the terminal-evaluation timing contradiction (B2), and the `evaluate_policy` backward-compatibility break (B3) — must be resolved before any test implementation. The preflight event structure (B4, B5, B9) and `policy_version` wiring (B6) are architectural gaps that will surface immediately in TDD.