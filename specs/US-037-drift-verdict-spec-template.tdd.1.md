---
phase: tdd
test_plan: "Execute US-037 T-1..T-6 tests-first - drift observation-blocked verdict and spec template alignment"
tests:
  - name: T-1 validate_artifact, validate_api_artifact, and validate_phase_artifact accept observation-blocked and reject unknown verdicts
    path: tests/test_drift_verdict_template.py
  - name: T-2 PromptBuilder drift contract includes observation-blocked
    path: tests/test_drift_verdict_template.py
  - name: T-3 Phase 4 observation-blocked saves report, leaves spec unchanged, and prints yellow notice
    path: tests/test_drift_verdict_template.py
  - name: T-4 templates/spec.template.md is <=120 lines, keeps max_lines/write_scope/test_command, has section 8, and removes rejected boilerplate
    path: tests/test_drift_verdict_template.py
  - name: T-5 filled templates/spec.template.md passes validate_spec_for_goldfish
    path: tests/test_drift_verdict_template.py
  - name: T-6 docs/context/artifacts.md and docs/context/prompt.md reflect US-037
    path: tests/test_drift_verdict_template.py
passed: true
timestamp: "2026-12-22T22:43:15Z"
---

# TDD: US-037

## RED Phase

All 7 tests in `tests/test_drift_verdict_template.py` failed before production edits (`observation-blocked` rejected, prompt missing verdict, no explicit notice, template 141 lines with missing Section 8 and rejected boilerplate).

## GREEN Phase

- `src/poseidon/artifact_contract.py`: added `"observation-blocked"` to `_VERDICTS[_DRIFT]`.
- `src/poseidon/prompt_builder.py`: updated `_FRONTMATTER_CONTRACTS["drift"]` to `"effective_verdict: <no-drift | drifted | drifted-accepted | observation-blocked>"`.
- `src/poseidon/core.py`: in `_update_spec_metadata` drift branch, handled `verdict == "observation-blocked"` by printing `"⚠️ Drift observation blocked; the spec was not changed."` (`style="yellow"`, `markup=False`) without transitioning the spec.
- `templates/spec.template.md`: trimmed to <= 120 lines, kept `max_lines: 120`, `write_scope: []`, and `test_command: ""`, added `## 8. [M] Traceability Metadata`, removed `> **How to use this template:**` and `> Limit:` lines, and preserved sections 1–8 headings matching `^## ([1-8])\. \[[MO]\] `.
- `tests/test_phase_state_validation.py`: updated literal drift contract expectation to include `observation-blocked`.
- `docs/context/artifacts.md`, `docs/context/prompt.md`: documented US-037.

## Verification

- Fixed reversed argument order in `tests/test_drift_verdict_template.py` (`validate_artifact("drift", report)`) and re-ran full suite:
- Full suite `.venv\Scripts\python.exe -X utf8 -m pytest -o addopts="" -q` -> **1786 passed, 14 skipped, 1 warning**
- `.venv\Scripts\python.exe -m ruff check .` -> **All checks passed!**
- `git diff --check` -> **clean exit 0**
