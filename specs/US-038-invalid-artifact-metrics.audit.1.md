---
audit: goldfish
version: 0.1.0
spec_id: US-038
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 6
findings_info: 4
audited_at: 2026-12-22
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-038 — ArtifactValidationError counted in INVALID_ARTIFACTS

## Verdict

**audited** — 0 blocking, 6 warning, 4 info.

## Blocking findings (0)

None.

## Warnings (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | CONTRADICTION | §4 "Expected initial state" vs T-2 | T-2 asserts the existing `ArtifactSaveError`/`IllegalTransitionError`/`CompletionError`/`DelegationError` mappings, which already hold before implementation, so T-2 cannot start RED as "all RED" claims. |
| W2 | GAP | AC-1 vs T-1 / T-3 | AC-1's clause "`FIRST_ATTEMPT_SUCCESSES` is absent on attempt 1" is asserted only by T-3, which is mapped to AC-3, while T-1 (mapped to AC-1) asserts only `INVALID_ARTIFACTS == 1`. |
| W3 | AMBIGUITY | AC-1, Given column | The Given does not fix the `run_context` attempt value, yet the Then conditions its `FIRST_ATTEMPT_SUCCESSES` assertion on "attempt 1". |
| W4 | UNTESTABLE | AC-4 / T-4 vs frontmatter `test_command` | The declared `test_command` runs only `tests/test_metrics.py`, so AC-4's `tests/test_observability_metrics.py` and `ruff check .` pass conditions are not verified by it, although T-4 labels them as a "unit" test. |
| W5 | HIDDEN_ASSUMPTION | AC-4, `ruff check .` | `ruff check .` lints the whole repository, so AC-4 passing depends on files outside `write_scope` already being lint-clean, which is unstated. |
| W6 | HIDDEN_ASSUMPTION | §1 "so that" + out-of-scope item 2 (`core.py`) | The story's goal relies on `core.py` already passing `error_type: "ArtifactValidationError"` into `build_run_metrics` for rejected artifacts, which is unstated and not verified by any AC. |

## Info (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | HIDDEN_ASSUMPTION | §1 out-of-scope item 3; context doc `exceptions.py` entry | `ArtifactValidationError`, `ScopeViolationError` and `TestEvidenceError` are used by the spec but absent from the context doc's listed exception hierarchy. |
| I2 | GAP | §1 out-of-scope item 3 | No AC or test asserts that `GateError`, `InputValidationError`, `ScopeViolationError` and `TestEvidenceError` continue to leave `INVALID_ARTIFACTS` unset. |
| I3 | HIDDEN_ASSUMPTION | §3.2 bullet 3 / AC-2 | The spec relies on an existing `_PROVIDER_ERRORS` set containing `CompletionError` and `DelegationError` and on constants (`INVALID_ARTIFACTS`, `ILLEGAL_TRANSITIONS`, `PROVIDER_FATAL_ERRORS`, `FIRST_ATTEMPT_SUCCESSES`) not named in the context doc. |
| I4 | AMBIGUITY | AC-4 vs §3.2 bullet 4 | AC-4 requires the context doc to document both `ArtifactSaveError` and `ArtifactValidationError` under `INVALID_ARTIFACTS`, while §3.2 requires only `ArtifactValidationError`. |

## 8. Navigator overrides

None.

## Auditor's note

The core change (§3.1/§3.2) is narrow and fully specified; warnings concern test-plan traceability and verification scope, not the contract.
