---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-023
spec_version: 0.3.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: certified
goldfish_audit: specs/US-023-goldfish-robustness.audit.3.md
drift_report: specs/US-023-goldfish-robustness.drift.1.md
---

# SPEC: `US-023` — Goldfish audit robustness (F5)

## 1. [M] User Story

**As a** Navigator running Phase 1b (Goldfish audit) with Poseidon's API executor,
**I want** Poseidon to check the deterministic Section 7 gates of the spec before calling Goldfish and to validate the Goldfish report's frontmatter, gate coherence, findings tables, override table, date, and spec/round references before writing it or transitioning the spec,
**so that** an audit that ignores line limits, leftover template boilerplate, stale dates, missing `docs/context` paths, or its own structural gates can no longer be saved as `audited` or advance the spec.

**Bounded context:** `orchestrator` and `shared_kernel` (references: `docs/context/orchestrator.md`, `docs/context/shared_kernel.md`; both exist in the repository with `docs/context/00-overview.md`).

**Explicit out of scope:**
- Changing US-019 `validate_api_artifact` behavior for direct callers or `spec`/`drift`/`tdd`; local executor adoption in `artifacts.py`, `delegator.py`, `herdr_delegator.py`.
- Prompt builder changes, `.meta-skills/` or template edits, historical spec/audit fixes, re-auditing old specs.
- Audit round limits, `--force`/override provenance, state transitions/status names, auto-repair/retries/LLM judges, new dependencies/CLI flags, journal/manifest schema changes beyond existing error fields.
- READMEs and `docs/context/*` updates (Navigator updates docs at certification).

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Any spec text and `today` | `validate_spec_for_goldfish` runs | Passes a compliant spec; raises `InputValidationError("spec gate failed: <detail>")` with the exact details and order of interface contract 3.1 for frontmatter, metadata, `created_at`, `max_lines`/G6 length (`== max` passes, `max+1` fails; default 120), G7 boilerplate/sections, G1–G5, and context paths |
| AC-2 | Phase 1b with a spec failing AC-1 | Preflight runs | Fails after the spec is read and before `build_messages`/`llm_call`/completion; no model call, no artifact or `specs/` created, spec bytes/status unchanged; raises `InputValidationError("spec gate failed: <detail>")`; CLI prints `Error: spec gate failed: <detail>` (exit 1); manifest `status: error`, `error_type: InputValidationError`, `artifact_path: null`, `artifact_hash: null` |
| AC-3 | A Goldfish report string, `spec_id`, `spec_version`, expected `audit_round`, `today` | `validate_goldfish_report` runs after US-019 base validation | Passes a compliant report; raises `ArtifactValidationError` with detail only (no prefix) per interface contract 3.2: fields/types/equality, stale `audited_at`, round mismatch, G3 verdict/findings coherence, body ≤200 lines, required sections/counts/tables/ids/columns, zero-count `None.`; direct `validate_api_artifact` behavior is unchanged |
| AC-4 | Report with `verdict: rejected` and `effective_verdict: audited` | Effective-verdict rules run | Complete `## 8. Navigator overrides` table in the report covering every blocking id (`B1..B<n>`) with non-empty Navigator, valid date, Justification, Scope passes; absent table -> `missing overrides`; malformed, duplicate, missing or extra coverage, or invalid field -> `incomplete overrides`; other effective/verdict mismatches -> `incoherent effective_verdict` |
| AC-5 | Phase 1b with a report failing AC-3/AC-4 | `_save_artifact` runs | Existing `validate_api_artifact` runs first; failure raises `ArtifactValidationError("artifact invalid: <detail>")`, creates/modifies no file or directory, leaves spec bytes unchanged and performs no transition; CLI prints `Error: artifact invalid: <detail>` (exit 1); manifest error fields of AC-2 with `error_type: ArtifactValidationError`. A valid `audited` report transitions to `status: audited` and records the audit path; valid `rejected` keeps current status and records the path; valid rejected+overrides transitions to audited |
| AC-6 | The full test suite and new unit tests | `pytest` and `ruff` run | New tests cover AC-1–AC-5; validators perform no writes except context-file existence reads; legacy 1b fixtures in existing tests are migrated to valid spec/report contracts preserving their original behavioral intent, US-019 direct validator tests remain, and `uv run python -m pytest` plus `uv run ruff check .` pass |

## 3. [M] Interface Contracts

### 3.1 `validate_spec_for_goldfish(spec_content: str, *, root: Path, today: date) -> None`
In new module `src/poseidon/goldfish_contract.py` (exported in `__all__`); pure except `(root / path).is_file()` checks, no writes/network/subprocess. Raises `InputValidationError(f"spec gate failed: {detail}")` at the first failure, in this order:
1. Frontmatter exists via `_split_frontmatter` and safe-loads to a mapping; else `spec frontmatter`.
2. `template == "spec"`, `version` non-empty string, `phase` int (not `bool`) == 1, `consumed_by` non-empty list of non-empty strings, `estimated_tokens_to_fill`, `us_id`, `spec_version`, `created_by`, `status`, `goldfish_audit`, `drift_report` non-empty strings after `.strip()`; else `spec metadata`.
3. `created_at` matches `^\d{4}-\d{2}-\d{2}$` and is a valid calendar date; else `invalid created_at`; if later than `today`: `future created_at`.
4. `max_lines` absent -> `120`; present must be `int` (not `bool`) > 0 else `invalid max_lines`. If `len(spec_content.splitlines()) > max_lines`: `too long: <lines> > <max>`.
5. Any stripped line starting `> **How to use this template:**` or `> Limit:`: `template boilerplate`.
6. Every `## ` heading line must match `^## ([1-8])\. \[[MO]\] `; section numbers unique; mandatory numbers `{1,2,3,4,7,8}` present; else `invalid sections`. Section content spans from its heading to the next `## ` heading or EOF.
7. Section 1 lowercase contains `as a`, `i want`, `so that`; else `gate G1`. Section 1 contains `out of scope` with non-empty text after it once whitespace, `:`, `*`, `_`, backticks, `>`, `-` and newlines are stripped; else `gate G2`.
8. Section 2 has 3–7 distinct ids matching `\bAC-\d+\b`; else `gate G3`; every id appears in Section 4; else `gate G4`; Section 3 has non-empty content ignoring blank and `---`-only lines; else `gate G5`.
9. For each unique regex match `docs/context/[A-Za-z0-9][A-Za-z0-9_.-]*\.md` in spec content, in first-occurrence order, `(root / match).is_file()` must be true; else `missing context doc: <match>`.

### 3.2 `validate_goldfish_report(content: str, *, spec_id: str, spec_version: str, audit_round: int, today: date) -> None`
Same module and `__all__`; pure. Runs only after `validate_api_artifact("goldfish", content)` succeeds; raises `ArtifactValidationError(detail)` (no prefix). Checks in order:
1. `_split_frontmatter` + safe-load mapping; else `invalid frontmatter`.
2. Frontmatter: `audit == "goldfish"` else `audit marker`; `version` non-empty string else `version`; `spec_id` string == `spec_id` arg else `spec_id mismatch`; `spec_version_audited` string == `spec_version` arg else `spec_version mismatch`; `verdict` string exactly `audited`/`rejected` else `missing verdict` (missing) or `invalid verdict: <value>`; `effective_verdict` string exactly `audited`/`rejected` else `missing effective_verdict` (missing) or `invalid effective_verdict: <value>`; `findings_blocking`, `findings_warning`, `findings_info` each `int` (not `bool`) >= 0 else `invalid findings_blocking|findings_warning|findings_info`; `audited_at` matches `^\d{4}-\d{2}-\d{2}$` and is a valid date else `invalid audited_at`, then == `today` else `stale audited_at`; `audited_by == "02-egm-goldfish-audit"` else `invalid audited_by`; `audit_round` `int` (not `bool`) >= 1 else `invalid audit_round`, then == expected `audit_round` arg else `incoherent audit_round`.
3. G3 coherence: `verdict: audited` requires `findings_blocking == 0`; `verdict: rejected` requires `findings_blocking >= 1`; else `incoherent verdict/findings`.
4. Body is the report text after the closing `---` delimiter line (delimiter excluded). If `len(body.splitlines()) > 200`: `report too long: <lines> > 200`.
5. First non-empty line of body must start `# GOLDFISH AUDIT:` else `missing section: title`; exact stripped headings `## Verdict`, `## 8. Navigator overrides`, `## Auditor's note` must exist else `missing section: verdict|overrides|note`; headings starting `## Blocking findings (`, `## Warnings (`, `## Info (` must exist with integer count equal to matching findings field else `missing section: blocking|warning|info` or `count mismatch: blocking|warning|info`. A section body runs until the next `## ` heading or EOF.
6. Findings tables: data row = trimmed line starting and ending `|`, excluding header row and separator row `|---|...|`. For count 0, section body must contain stripped line `None.` and zero data rows. For count N > 0, exactly N data rows with sequential ids `B1..B<n>`/`W1..W<m>`/`I1..I<k>`, each split into exactly 4 pipe-separated cells, category `^[A-Z][A-Z_]*$`, non-empty location and finding. Violation -> `invalid findings table`. Categories are not a fixed enum.
7. Effective verdict: equal to `verdict` -> valid; `verdict: rejected` + `effective_verdict: audited` -> report section `## 8. Navigator overrides` required: zero data rows -> `missing overrides`; else trim each cell and strip one pair of wrapping backticks, then each row has exactly 6 cells (`O<n>`, `B<n>`, non-empty Navigator, valid `YYYY-MM-DD` Date, non-empty Justification, non-empty Scope) and rows are exactly `findings_blocking` rows covering `B1..B<n>` once, else `incomplete overrides`; any other effective/verdict mismatch -> `incoherent effective_verdict`.

### 3.3 Phase 1b integration (`src/poseidon/core.py`)
- Preflight: in `_run_phase`, when `phase_kind == "goldfish"` and the spec is read, call `validate_spec_for_goldfish(specification, root=get_working_dir(), today=date.today())` after the context file read and before graph-context fetch, message building, `llm_call`, session save or `execute`. `InputValidationError` propagates; no completion call occurs.
- Save: in `_save_artifact`, keep `validate_api_artifact(phase_kind, clean_content)` first inside the existing try/except. For `phase_kind == "goldfish"`, before `mkdir`/write call `validate_goldfish_report(clean_content, spec_id=<spec us_id>, spec_version=<spec spec_version>, audit_round=round_for_path(artifact_path), today=date.today())`, where spec fields come from spec frontmatter; catch `ArtifactValidationError` and re-raise `ArtifactValidationError(f"artifact invalid: {exc}")`. No artifact, directory, spec or transition is written on failure.
- Valid-save and transition semantics are unchanged from US-019: `audited` -> `status: audited` plus audit path; `rejected` -> current status unchanged plus audit path; `rejected` + `effective_verdict: audited` with overrides -> audited.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Valid spec passes; table of 3.1 failures with exact `spec gate failed: <detail>`; all metadata field checks; length boundary 120/121; default/custom/invalid `max_lines`; boilerplate; section/heading rules; G1–G5; `created_at` invalid/future; context doc present vs missing; no writes |
| T-2 | AC-3, AC-4 | unit | Valid audited/rejected/override reports pass; body 200/201 lines (frontmatter excluded); every frontmatter field/type/equality/stale-date/round failure; verdict-findings coherence; sections/counts/tables/ids/cells/category/location/finding/`None.`; override required/missing/incomplete/complete/duplicate/extra and backticked cells; other effective mismatches; no writes |
| T-3 | AC-1, AC-2 | integration | Phase 1b invalid specs (long, boilerplate, missing context doc, future date, G1–G5) fail before mocked `completion` (assert not called); spec bytes unchanged; no artifact/specs dir created; `InputValidationError` exact message; CLI stderr `Error: spec gate failed: ...` exit 1; manifest error fields |
| T-4 | AC-3, AC-4, AC-5 | integration | Phase 1b invalid reports (stale date, round/spec mismatch, bad tables/length, missing/incomplete overrides, incoherent effective) fail with exact `artifact invalid: <detail>`, no write/dir/spec/transition; CLI stderr exit 1; manifest `error_type: ArtifactValidationError`; valid audited/rejected/override transitions and pointer updates succeed |
| T-5 | AC-5, AC-6 | regression | Migrate legacy 1b fixtures in `tests/test_core.py`, `tests/test_artifact_contract.py` and other 1b callers to compliant spec/report fixtures preserving intent; US-019 direct validator tests unchanged; new validators no writes; full suite and ruff green |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** US-019 `artifact_contract.py` and save path, US-012 manifest error fields, spec template Section 7, Goldfish report template/quality gates.
- **Main risk:** strict 1b validation breaks legacy fixtures and re-auditing old specs; **mitigation:** migrate only test fixtures preserving intent, validate specs only on new runs, inject `today`.
- **Docs:** `docs/context/orchestrator.md` and `docs/context/shared_kernel.md` are updated by the Navigator at certification.

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

us_id: US-023
spec_version: 0.3.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: draft
goldfish_audit: pending
drift_report: pending
