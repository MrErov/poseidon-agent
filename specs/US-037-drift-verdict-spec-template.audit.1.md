---
audit: goldfish
version: 0.1.0
spec_id: US-037
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 7
findings_info: 2
audited_at: 2026-12-22
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-037 — Drift observation-blocked verdict and spec template alignment

## Verdict

**audited** — 0 blocking, 7 warning, 2 info.

## Blocking findings (0)

None.

## Warnings (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | GAP | AC-1 vs §4 T-1 | AC-1 requires acceptance through `validate_api_artifact` and `validate_phase_artifact`, but T-1 only exercises `validate_artifact`, so the API validation path has no test. |
| W2 | AMBIGUITY | AC-1 and §3.2 | AC-1 accepts `observation-blocked` in either `verdict` or `effective_verdict`, but neither AC-1 nor §3.2 (which branches on an unqualified `verdict`) says which field wins when both are present with different values. |
| W3 | HIDDEN_ASSUMPTION | AC-4 / T-5 vs §1 Explicit out of scope | AC-4 assumes `validate_spec_for_goldfish` accepts `write_scope: []`, `test_command: ""` and the template's unfilled placeholder content, while §1 forbids changing both the validator and those fields, so nothing is left to change if that assumption turns out to be false. |
| W4 | HIDDEN_ASSUMPTION | frontmatter `write_scope` / AC-2 | Changing the drift contract string assumes no test outside `write_scope` asserts the old string, even though `docs/context/prompt.md` (Commands) lists `tests/test_prompt_builder.py` as the prompt module's test suite, and that suite appears in neither `write_scope` nor AC-5. |
| W5 | GAP | frontmatter `test_command` vs AC-5 | `test_command` runs only two test files, while AC-5 also needs `tests/test_scope_gate.py`, `tests/test_tdd_evidence.py` and `ruff check .` to pass. |
| W6 | UNTESTABLE | AC-5 / §4 T-6 | "document `observation-blocked` and the aligned spec template" and "reflect US-037" name no strings or assertions that a test could check in `docs/context/artifacts.md` or `docs/context/prompt.md`. |
| W7 | AMBIGUITY | AC-4 (headings clause) | "keeps headings matching `^## ([1-8])\. \[[MO]\] `" can mean either that every `## ` heading must match, or that sections 1–8 must each appear once and in order. |

## Info (2)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | §1 "so that" clause | The claim that valid drift reports "are never rejected" goes beyond what the ACs check, which is a single added verdict value (`observation-blocked`). |
| I2 | AMBIGUITY | §4 T-3 | T-3 asks for a "valid audit report" as the Phase 4 input but does not say whether that means the drift report under test or the Goldfish audit its `audit_path` points to. |

## 8. Navigator overrides

None.

## Auditor's note

The story bundles two independent changes (the drift verdict and the template alignment) under one spec; each is internally coherent.
