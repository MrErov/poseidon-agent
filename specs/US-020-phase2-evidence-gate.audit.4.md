---
audit: goldfish
version: 0.1.0
spec_id: US-020
spec_version_audited: 0.5.0
verdict: rejected
effective_verdict: audited
findings_blocking: 3
findings_warning: 5
findings_info: 3
audited_at: 2026-12-16
audited_by: 02-egm-goldfish-audit
audit_round: 4
---

# GOLDFISH AUDIT: US-020 — Phase 2 evidence gate (F6)

## Verdict

**rejected** — 3 blocking, 5 warning, 3 info.

## Blocking findings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | AMBIGUITY | AC-1 Step 0 / T-1 | The validator's behavior for phase_kind "2" is described inconsistently: AC-1 step 0 says the validator returns None for "2" (pass-through), while T-1 says "runtime alias '2' resolves to tdd validation". The context doc confirms `_phase_kind` resolves aliases before calling the validator, so the validator should never receive "2" at runtime. The spec conflates the direct-call contract with the runtime contract. |
| B2 | UNTESTABLE | AC-2 | "no tdd artifact, directory or temp file is created or modified" uses "temp file" without definition. The save sequence in §3.2 creates directories only after validation, but "temp file" is not referenced elsewhere. This cannot be verified as written. |
| B3 | CONTRADICTION | Section 7 G6 | Exit gate G6 "Total file ≤ 120 lines" is marked complete, but the specification content exceeds 120 lines (approximately 200+ lines). This indicates the exit gate self-assessment is inaccurate. |

## Warnings (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | HIDDEN_ASSUMPTION | §3.2 | The spec assumes `PhaseRunner._strip_markdown_fences` exists in `src/poseidon/core.py` with the exact regex behavior specified. If this method is absent or differs, the spec is unimplementable. |
| W2 | HIDDEN_ASSUMPTION | §3.2 | The spec assumes `PhaseRunner._next_artifact_number` exists and implements the max+1 algorithm for artifact numbering. This is an unverified dependency on existing code. |
| W3 | HIDDEN_ASSUMPTION | §3.3 | The spec assumes `PromptBuilder.build_messages` accepts `preserve_spec_state=True` and `artifact_path=None` parameters. This interface is not defined in this spec. |
| W4 | AMBIGUITY | §3.1 Step 2 | The tool-call scan first parses the entire trimmed content as JSON, then falls back to line-by-line scanning. The behavior when the top-level JSON is a non-dict (e.g., array) is implicit (continues to line scan) rather than explicit. |
| W5 | SCOPE_CREEP | §3.2 / Out-of-scope | The out-of-scope list excludes "changes to artifacts.py, delegator.py, herdr_delegator.py or executor-owned artifact adoption" but then §3.2 describes "The only delegation-adjacent change is in PhaseRunner: for tdd it passes artifact_path=None". This change is both excluded and included. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | INFO | §3.1 Step 5 | Timestamp validation has two failure paths (regex mismatch and `strptime` rejection) that intentionally share the same error detail "invalid timestamp". |
| I2 | INFO | §3.2 | Fence stripping only removes outer fences with info strings "markdown", "md", or none (case-insensitive). Fences with other info strings (e.g., "yaml") are not stripped and will cause "missing frontmatter" failure. |
| I3 | INFO | §5 | The spec acknowledges that legacy Phase 2 tests assert plain Markdown success and must be migrated to valid evidence fixtures, which is a breaking change to existing test assertions. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | B1 | Navigator | 2026-12-16 | v0.6.0 AC-1, §3.1 step 0 and T-1 remove the direct `"2"` validator contract: runtime aliases are resolved to `tdd` by `PhaseRunner._phase_kind` before validation; the validator pass-through applies only to values passed directly, which are not Phase 2 runtime paths. | §2, §3.1, T-1 |
| O2 | B2 | Navigator | 2026-12-16 | v0.6.0 AC-2 and §3.2 remove the undefined "temp file" claim; the testable assertion is that validation precedes `mkdir` and any write, so no tdd artifact file exists and `specs/` is not created if absent. | AC-2, §3.2, T-2 |
| O3 | B3 | Navigator | 2026-12-16 | Not a defect: the audited v0.5.0 spec file is 100 lines (≤120) and v0.6.0 is also 100 lines; the 200+ line count included the separately appended bounded-context document in the prompt. G6 now states the verified 100-line count. | §7 G6 |

Warnings accepted/resolved: W1, W2 and W3 are verified in repository commit `47468e0` and cited in §3.2/§3.3; W4 is explicit in v0.6.0 §3.1 step 2 (non-dict top-level JSON continues to line scan); W5 is fixed by the reworded out-of-scope list and §3.2 delegation boundary. I1–I3 require no action.

## Auditor's note

The spec is detailed but contains three blocking issues: an ambiguity in the validator's "2" alias contract, an untestable "temp file" claim, and an incorrect exit-gate self-assessment. Five hidden-assumption/ambiguity warnings flag unverified dependencies on existing internal interfaces.