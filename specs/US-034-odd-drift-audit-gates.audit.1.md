---
audit: goldfish
version: 0.1.0
spec_id: US-034
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 7
findings_info: 3
audited_at: 2026-12-22
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-034 — Phase 3/4 (odd/drift) Goldfish audit evidence gates

## Verdict

**audited** — 0 blocking, 7 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | HIDDEN_ASSUMPTION | §3.1 last bullet vs §3.2 bullet 1 | The spec requires the gate "immediately after resolving `phase_kind`" and also "before `_ensure_file`", which assumes `_phase_kind()` resolution precedes `_ensure_file`; neither context doc defines `_ensure_file` or this ordering, and the same wording silently fixes the Phase 2 gate position that AC-4 says stays unchanged. |
| W2 | CONTRADICTION | §3.2 bullet 2 | "Gate failure raises `GateError` ... with no files written" conflicts with the same bullet's "manifest records error status", and with orchestrator context US-012/JSONL logging that writes `.poseidon/evidence/<run_id>.json` and log events on error runs. |
| W3 | HIDDEN_ASSUMPTION | AC-4 | AC-4 requires `odd` at `approved` to transition to `observed` and `drift` at `implemented` to transition to `certified`, but the state_machine context only documents `DRAFT -> AUDITED` and `AUDITED -> {APPROVED, IMPLEMENTED, OBSERVED}`, and `VALID_TRANSITIONS` (in `types.py`) is outside `write_scope`. |
| W4 | GAP | AC-2, AC-3 | No AC covers `odd`/`drift` invoked with `spec_path=None`, even though `validate_gate` accepts `None` and its legacy missing-spec error would now block these phases where it previously did not. |
| W5 | HIDDEN_ASSUMPTION | AC-5, T-5 | AC-5 relies on `tests.goldfish_fixtures.write_audit_report` already existing, but `tests/goldfish_fixtures.py` is not in `write_scope` and neither context doc mentions it. |
| W6 | HIDDEN_ASSUMPTION | AC-4 ("`test_demo.py` remain unchanged") / §1 out of scope (`demo.py`) | The spec assumes the demo flow never runs `odd`/`drift` on a spec without a valid Goldfish report, which is not stated and cannot be fixed under the declared scope if false. |
| W7 | UNTESTABLE | AC-5 ("without weakening original assertions") | "Without weakening original assertions" has no observable, mechanically checkable criterion. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | GAP | T-6 | T-6 requires `ruff check .` to pass, but no AC in §2 states a lint requirement. |
| I2 | GAP | frontmatter `test_command` vs AC-5 | `test_command` runs only `tests/test_odd_drift_audit_gates.py`, so the legacy files changed under AC-5 (`test_core.py`, `test_phase_state_validation.py`, `test_artifact_contract.py`) are not run by the declared command. |
| I3 | AMBIGUITY | AC-1 Given / §3.1 bullet 1 | AC-1 refers to `_EVIDENCE_REQUIRED_STATUSES` as if it already exists, but neither context doc names it, so the reader can't tell if it is a new constant or a change to an existing one. |

## 8. Navigator overrides

None.

## Auditor's note

There are no blocking findings. W1 and W3 depend on code facts the inputs don't show (`_ensure_file` ordering, `VALID_TRANSITIONS`), so the Navigator should check them before Phase 2.
