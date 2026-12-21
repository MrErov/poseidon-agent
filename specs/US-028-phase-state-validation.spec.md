---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-028
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-20
status: certified
goldfish_audit: specs/US-028-phase-state-validation.audit.1.md
drift_report: specs/US-028-phase-state-validation.drift.1.md
---

# SPEC: `US-028` — Single state owner and unified phase artifact validation

## 1. [M] User Story

**As a** Navigator running Poseidon with API, local CLI or Herdr executors,
**I want** Poseidon to be the sole writer of spec lifecycle metadata and to validate every phase artifact through one strict validator,
**so that** no phase skill or executor-owned file can bypass state gates with divergent validation.

**Bounded context:** `orchestrator` (reference: `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Declarative `write_scope`/snapshot gate (US-029) and verifiable TDD test execution/evidence (US-030)
- Strict contracts for `odd`/`context`; state transitions/statuses; new state fields (`observed_at` is removed from skill 04, not added to Poseidón)
- New CLI flags/config keys, `--resume` changes, new dependencies, README/asset changes

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Skills `.meta-skills/02..05`, which today instruct updating `status`, `goldfish_audit`, `drift_report`, `spec_version` or `observed_at` | The four skills are revised | None of them instructs writing spec metadata: each produces only its report/verdict (or TDD response frontmatter) and states Poseidón applies the transition after validating the report; G6/G9/G10 and handoffs reference report/verdict instead of metadata; `observed_at` is removed from skill 04; skip/deferred notes go in the observation report. Prompt ownership: API prompts (`artifact_path=None`) for `goldfish`, `odd` and `drift` append the existing `_SPEC_OWNERSHIP_BLOCK`; existing artifact-path and TDD ownership blocks and the `spec` prompt are unchanged |
| AC-2 | `artifact_contract.py` exports the pure strict validator under a generic name | `validate_artifact(phase_kind, content)` is called | It behaves exactly like today's `validate_api_artifact` for `spec`, `goldfish`, `drift`, `tdd` and is a pass-through for other kinds; `validate_api_artifact = validate_artifact` remains importable and identical; `validate_phase_artifact(phase_kind, content, *, spec_id="", spec_version="", audit_round=-1, today=None)` calls `validate_artifact` then, only for `goldfish`, `validate_goldfish_report(content, spec_id=spec_id, spec_version=spec_version, audit_round=audit_round, today=today or date.today())`; all errors are `ArtifactValidationError` details only |
| AC-3 | `artifacts.validate_artifact_content(path, content, phase_kind)` currently only checks frontmatter and verdict presence | It is called on an owned artifact or a local/Herdr CLI writes one | For `spec`/`goldfish`/`drift`/`tdd` it delegates to `validate_artifact`, converting `ArtifactValidationError` to `DelegationError` with path-specific detail (delegators keep their existing "not a valid artifact"/"did not write the expected report" errors); odd keeps requiring frontmatter, goldfish keeps `audit_round == round_for_path(path)` coherence and findings info; `read_owned_artifact` keeps candidate order, freshness tolerance and skipping invalid candidates |
| AC-4 | Any executor completes a phase (`api`, stdout fallback, local CLI, Herdr) | Its artifact is adopted, saved or rejected | Every artifact passes `validate_phase_artifact` with spec `us_id`/`spec_version` (when the spec exists), `audit_round=round_for_path(path)` and `today=date.today()` before any write, "Saved to" message or `_update_spec_metadata`: `_save_artifact` validates before writing; owned local/Herdr artifacts are validated by `PhaseRunner` after adoption and before printing/transition, including full `validate_goldfish_report` for goldfish; failures raise `ArtifactValidationError("artifact invalid: <detail>")`, leave the agent-written file untouched, write no artifact for save-path failures and never change the spec |
| AC-5 | `prompt_builder.py` emits artifact/frontmatter blocks; existing suite and docs | Prompts are built for every validated phase kind and verification runs | `_FRONTMATTER_CONTRACTS` adds exact `spec` and `goldfish` contracts alongside unchanged `drift`; with `artifact_path` the existing ARTIFACT OWNERSHIP block includes the contract; with `artifact_path=None` (API) and kind `spec`/`goldfish`/`drift`, a block `--- POSEIDON FRONTMATTER CONTRACT ---` / `Your response must begin with YAML frontmatter containing at least:` / contract lines / `Use exactly these field names; Poseidon validates them.` is emitted before graph/spec blocks, and `goldfish`/`drift` also include the two `Do not change 'status'...` / `Poseidon will apply...` lines; TDD block unchanged; alias/no-CLI/no-config/no-state-machine/no-goldfish-contract-rule changes; legacy tests updated only for intentional contract changes; full pytest and `ruff check .` pass; `docs/context/{orchestrator,artifacts,prompt}.md` updated; no new dependencies and README/assets untouched |

## 3. [M] Interface Contracts
### 3.1 Input contract
```
validate_artifact(phase_kind: str, content: str) -> None
validate_phase_artifact(phase_kind: str, content: str, *, spec_id: str = "", spec_version: str = "", audit_round: int = -1, today: date | None = None) -> None
validate_artifact_content(path: Path, content: str, phase_kind: str | None) -> dict[str, Any]
```
- Valid kind sets and detail strings are inherited verbatim from today's `validate_api_artifact` (US-019/US-020) and `validate_goldfish_report` (US-023, unchanged); `validate_phase_artifact` runs the base validator first, so a goldfish report failing the base contract reports the base detail; pass-through kinds (`odd`, `context`, `unknown`) skip both validators (odd owned artifacts still need frontmatter in `validate_artifact_content`).
- Spec prompt contract lines: `status: draft`, `goldfish_audit: pending`, `drift_report: pending`. Goldfish prompt contract lines: `audit: goldfish`, `version: <non-empty string>`, `spec_id: <spec us_id>`, `spec_version_audited: <spec spec_version>`, `verdict: audited | rejected`, `effective_verdict: audited | rejected`, `findings_blocking: <non-negative int>`, `findings_warning: <non-negative int>`, `findings_info: <non-negative int>`, `audited_at: <YYYY-MM-DD>`, `audited_by: 02-egm-goldfish-audit`, `audit_round: <N>`, plus a line to follow the report structure in `.meta-skills/02-egm-goldfish-audit.md`.
### 3.2 Output contract / side effects
- `PhaseRunner` reads spec frontmatter fields via `SpecStateMachine.read_frontmatter_fields` when the spec path exists; missing fields default to `""`. `_save_artifact` strips one outer fence before validation as today; owned artifacts are validated as written (no fence stripping). Failed owned validation never calls `_update_spec_metadata`, `_retain_audit_history`, dashboard, workspace export or manifest success with an artifact path; the CLI exits 1 with `Error: artifact invalid: <detail>`.
- Skill edits are Markdown-only under `.meta-skills/`; no runtime behavior depends on prose. `validate_api_artifact` alias is a module-level name pointing to the same function object. No validation, transition, config, CLI or goldfish-contract rules change beyond the paths above.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Scan `.meta-skills/02..05` for forbidden write-metadata instruction phrases (`update exactly two spec`, `update exactly three metadata fields`, `Update the spec's Section 8 metadata`, `spec metadata updated`, `Metadata updated correctly`, `Update exactly two fields`, `side-effect: two metadata fields`, `Mark status: observed yourself` as instruction) and required Poseidón-ownership wording; prompt ownership block presence for API goldfish/odd/drift vs unchanged spec |
| T-2 | AC-2 | unit | `validate_artifact` matches `validate_api_artifact` alias identity and behavior table; `validate_phase_artifact` for spec/drift/tdd and pass-through kinds; goldfish base failures first, then full-report failures (spec_id/spec_version/audited_at/audited_by/audit_round/sections/counts/overrides) and valid report success |
| T-3 | AC-3 | unit | `validate_artifact_content` strict rejection for spec status not draft, goldfish invalid verdict, drift invalid verdict (DelegationError with path), odd frontmatter requirement, goldfish round coherence, findings info; `LocalCLIDelegator`/`HerdrDelegator` owned-artifact adoption, invalid base contract errors, sibling-round fallback and stale mtime behavior preserved |
| T-4 | AC-4 | integration | `PhaseRunner` with owned local/Herdr artifacts: valid goldfish transitions; base-valid goldfish failing full report raises `artifact invalid: ...` before `_update_spec_metadata` with file untouched and spec bytes unchanged; invalid spec/goldfish drift owned files fail without transition; `_save_artifact` uses `validate_phase_artifact` for API/stdout fallback and invalid content writes nothing; odd observation remains accepted |
| T-5 | AC-5 | unit | `PromptBuilder` for spec/goldfish/drift with and without `artifact_path`: exact contract block/order, ownership lines only for goldfish/drift API, drift contract unchanged, goldfish prompt no longer omits `effective_verdict` (legacy test intentionally updated), TDD block unchanged; alias import and `python -m poseidon` smoke |
| T-6 | AC-1..AC-5 | e2e | Full pytest suite (baseline before US-028) and `ruff check .` clean; no changes to config/CLI; docs context links still pass |

**Expected initial state:** all **RED** (`FAIL`).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

- `us_id: US-028`
- `spec_version: 0.1.0`
- `created_by: 01-sdd-spec-writer`
- `created_at: 2026-12-20`
- `status: draft`
- `goldfish_audit: pending`
- `drift_report: pending`
