---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-037
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-037-drift-verdict-spec-template.audit.1.md
drift_report: specs/US-037-drift-verdict-spec-template.drift.1.md
write_scope:
  - src/poseidon/artifact_contract.py
  - src/poseidon/prompt_builder.py
  - src/poseidon/core.py
  - templates/spec.template.md
  - tests/test_drift_verdict_template.py
  - tests/test_phase_state_validation.py
  - docs/context/artifacts.md
  - docs/context/prompt.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_drift_verdict_template.py tests/test_phase_state_validation.py'
---

## 1. [M] User Story

**As a** Poseidon author and auditor
**I want** drift artifact contracts and prompts to accept `observation-blocked` without certifying the spec, and `templates/spec.template.md` to match the Goldfish spec validator
**so that** valid drift reports produced under `.meta-skills/05-drift-control.md` are never rejected and new specs created from the template pass `validate_spec_for_goldfish` out of the box

**Bounded context:** `artifacts` and `prompt` (references: `docs/context/artifacts.md`, `docs/context/prompt.md`)

**Explicit out of scope:**
- Changing Goldfish validator rules in `src/poseidon/goldfish_contract.py`
- Removing `write_scope: []` or `test_command: ""` from `templates/spec.template.md`
- Changing `drifted`, `no-drift`, or `drifted-accepted` transition semantics or deprecated regex constants in `src/poseidon/types.py`
- Editing `.meta-skills/05-drift-control.md`, `templates/drift-report.template.md`, or adding dependencies

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `_VERDICTS[_DRIFT]` in `src/poseidon/artifact_contract.py` | `validate_artifact` / `validate_api_artifact` / `validate_phase_artifact` validates a drift report with `effective_verdict: observation-blocked` (or `verdict: observation-blocked`) | validation succeeds without raising `ArtifactValidationError`, while unknown verdicts (e.g. `maybe`) still raise `ArtifactValidationError("invalid verdict: maybe")` |
| AC-2 | `_FRONTMATTER_CONTRACTS["drift"]` in `src/poseidon/prompt_builder.py` | prompt builder generates the artifact ownership block for `phase_kind="drift"` | prompt contains `effective_verdict: <no-drift | drifted | drifted-accepted | observation-blocked>`, and `tests/test_phase_state_validation.py::test_artifact_ownership_prompt_includes_contract` passes against that exact string |
| AC-3 | `PhaseRunner._update_spec_metadata` receives a valid drift report with `observation-blocked` | Phase 4 finishes | drift report is saved, spec frontmatter and status remain unchanged, and console prints `⚠️ Drift observation blocked; the spec was not changed.` (`yellow`, `markup=False`); `drifted`, `no-drift`, `drifted-accepted`, and fallback messages remain unchanged |
| AC-4 | `templates/spec.template.md` | inspected directly and validated after substituting placeholder `<US-ID>` -> `US-999` and `<YYYY-MM-DD>` -> today's ISO date | file has `<= 120` lines, keeps `max_lines: 120`, `write_scope: []`, and `test_command: ""`, contains `## 8. [M] Traceability Metadata`, omits lines starting with `> **How to use this template:**` or `> Limit:`, keeps headings matching `^## ([1-8])\. \[[MO]\] `, and passes `validate_spec_for_goldfish` |
| AC-5 | implementation complete | targeted tests and `ruff check .` run | `tests/test_drift_verdict_template.py`, `tests/test_phase_state_validation.py`, `tests/test_scope_gate.py`, and `tests/test_tdd_evidence.py` pass; `docs/context/artifacts.md` and `docs/context/prompt.md` document `observation-blocked` and the aligned spec template |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/artifact_contract.py`:
  - `_VERDICTS[_DRIFT] = frozenset({"no-drift", "drifted", "drifted-accepted", "observation-blocked"})`.
  - Existing validation function signatures are unchanged.
- `src/poseidon/prompt_builder.py`:
  - `_FRONTMATTER_CONTRACTS["drift"] = "effective_verdict: <no-drift | drifted | drifted-accepted | observation-blocked>"`.
- `templates/spec.template.md`:
  - Keeps YAML frontmatter keys `template: spec`, `version: 0.1.0`, `phase: 1`, `consumed_by`, `estimated_tokens_to_fill`, `max_lines: 120`, `us_id: <US-ID>`, `spec_version: 0.1.0`, `created_by: 01-sdd-spec-writer`, `created_at: <YYYY-MM-DD>`, `status: draft`, `goldfish_audit: pending`, `drift_report: pending`, `write_scope: []`, `test_command: ""`.
  - Keeps sections 1–7 (`[M]`/`[O]`) and adds `## 8. [M] Traceability Metadata`; total line count `<= 120`; no lines starting with `> **How to use this template:**` or `> Limit:`.

### 3.2 Output contract / side effects

- `PhaseRunner._update_spec_metadata` in `src/poseidon/core.py`: for `phase_kind == "drift"` and `verdict == "observation-blocked"`, prints `"⚠️ Drift observation blocked; the spec was not changed."` (`style="yellow"`, `markup=False`) and returns without calling `self.state_machine.transition`.
- Existing behavior for `drifted`, `no-drift`, `drifted-accepted`, and unexpected verdicts is unchanged.
- `docs/context/artifacts.md` and `docs/context/prompt.md` reflect US-037.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `validate_artifact` accepts `effective_verdict: observation-blocked` and `verdict: observation-blocked` for drift, while still rejecting unknown verdicts like `maybe` |
| T-2 | AC-2 | unit | `PromptBuilder` drift ownership block includes `effective_verdict: <no-drift | drifted | drifted-accepted | observation-blocked>` and `test_phase_state_validation.py` matches |
| T-3 | AC-3 | integration | `PhaseRunner.run("4", ...)` with valid audit report and `effective_verdict: observation-blocked` saves drift report, leaves spec unchanged, and prints the yellow observation-blocked notice |
| T-4 | AC-4 | unit | `templates/spec.template.md` is `<= 120` lines, declares `max_lines: 120`, `write_scope: []`, `test_command: ""`, contains Section 8, and has no boilerplate rejected by `goldfish_contract` |
| T-5 | AC-4 | unit | replacing `<US-ID>` and `<YYYY-MM-DD>` in `templates/spec.template.md` passes `validate_spec_for_goldfish(..., root=REPO_ROOT, today=date.today())` |
| T-6 | AC-5 | unit | `docs/context/artifacts.md` and `docs/context/prompt.md` reflect US-037; `test_scope_gate.py`, `test_tdd_evidence.py`, and `ruff check .` pass |

**Expected initial state:** all **RED** (`FAIL`).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Section 1 has As-a/I-want/So-that format | [x] |
| G2 | Out-of-scope list is non-empty | [x] |
| G3 | 3-7 acceptance criteria, all testable | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Section 3 is complete with all required signatures | [x] |
| G6 | Total file <= max_lines (200) | [x] |
| G7 | No sections added or reordered | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-037
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
