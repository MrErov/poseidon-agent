---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-020
spec_version: 0.6.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: certified
goldfish_audit: specs/US-020-phase2-evidence-gate.audit.4.md
drift_report: specs/US-020-phase2-evidence-gate.drift.1.md
---

# SPEC: US-020 — Phase 2 evidence gate (F6)

## 1. [M] User Story
As a Navigator running Phase 2 (TDD cycle) with Poseidon's API executor (the LiteLLM model API path) or a local/herdr executor whose response falls back to Poseidon's save path, I want Poseidon to reject any Phase 2 response that is not a valid, verifiable test-evidence artifact before writing it or advancing the spec to `implemented`, so that `status: implemented` always means a validated evidence artifact exists and Phase 4 cannot certify a spec that was never implemented or tested.

**Bounded context:** `orchestrator` (reference: `docs/context/orchestrator.md`).

**Explicit out of scope:** historical evidence hashes (F4); Lens checks/exit codes (F7/F8); Goldfish structural robustness (F5); running tests or production code from Poseidon (no test-runner subprocess, shell or network); changes to `artifacts.py`, `delegator.py`, `herdr_delegator.py` or executor-owned artifact adoption (`PhaseRunner` passing `artifact_path=None` for `tdd` is in scope per §3.2); validation of `odd`/`context`; changes to US-019 branches (`spec`/`goldfish`/`drift`) or Phase 1a revision support; workspace export/globs; gate statuses or transitions; retries, repair, LLM judges, new dependencies, CLI options, journal format, OTel, policies, snapshots.

## 2. [M] Acceptance Criteria
AC-1 Validator: `validate_api_artifact(phase_kind, content)` in `src/poseidon/artifact_contract.py` remains pure and has four validated phase kinds: `spec`, `goldfish` and `drift` use the existing branches (step 4), and `tdd` uses the new branch (step 5) per §3.1 steps 0–5. Existing `spec`/`goldfish`/`drift` branches remain behaviorally unchanged from the current implementation in `src/poseidon/artifact_contract.py`; existing tests in `tests/test_artifact_contract.py` are the regression oracle. At step 0 any string outside those four returns `None` without inspecting content (`odd`, `context`, `unknown`, etc.); `odd`/`context` pass-through is intentional. Phase 2 runtime never passes `"2"` to the validator: `PhaseRunner._phase_kind` resolves `"2"` (and other aliases) to `tdd` before calling it.
AC-2 Phase 2 invalid: with an `audited`, `approved` or `implemented` spec, any Phase 2 response failing §3.1 validation after `_strip_markdown_fences` raises `ArtifactValidationError("artifact invalid: <detail>")` from `PhaseRunner.run`; validation happens before any directory creation or write, so no tdd artifact file is created or modified, `specs/` is not created if it did not exist, the spec file bytes are unchanged, and no transition is attempted; `poseidon run` prints `Error: artifact invalid: <detail>` on stderr and exits 1 for every executor (API and local/herdr fallback); the US-012 manifest records §3.4 error fields. There is no HTTP server or API route.
AC-3 Phase 2 valid: a fence-stripped valid tdd artifact is written atomically at `specs/<name>.tdd.<N>.md` per §3.2; the manifest records §3.4 success fields; an `audited` or `approved` spec transitions to `status: implemented` by replacing only the status field value (all other bytes preserved; no `spec_version` bump), keeping `goldfish_audit`, `drift_report` and every other field unchanged.
AC-4 Re-entry: with an `implemented` spec, a valid Phase 2 response is validated and saved at the next numbered path per §3.2; `PhaseRunner` prints the exact substring `The spec was already in status: implemented; Poseidon did not rewrite it.` to its Rich console (stdout in the CLI); the spec is not written; the manifest records success path and hash.
AC-5 Prompt contract: for `phase_kind == "tdd"`, `PromptBuilder.build_messages` called with `preserve_spec_state=True` and `artifact_path=None` emits the exact block of §3.3; prompts for other phase kinds are unchanged for identical `build_messages` arguments.

## 3. [M] Interface Contracts
### 3.1 Validator algorithm (`validate_api_artifact(phase_kind: str, content: str) -> None`)
`src/poseidon/artifact_contract.py` remains pure (no file, network or subprocess access), raises `ArtifactValidationError(PoseidonError)` with the detail only, and imports only stdlib, PyYAML, `poseidon.types._split_frontmatter` and `poseidon.exceptions.ArtifactValidationError`. Steps in order:
0. If `phase_kind` is not one of `spec`, `goldfish`, `drift` or `tdd`, return `None` without inspecting `content`: deliberate unchanged pass-through for `odd`, `context`, `unknown` and any other string. Phase 2 runtime resolves aliases such as `"2"` to `tdd` in `PhaseRunner._phase_kind` before calling the validator, so runtime Phase 2 calls always receive `tdd`.
1. `trimmed = content.strip()`; if empty raise `empty response`.
2. Frontmatter detection on `trimmed` follows `_split_frontmatter`: first line has `.strip() == "---"`, first later line with `.strip() == "---"` closes it, and the YAML body is the text between them. If absent, run the tool-call scan: first try `json.loads(trimmed)`; if it parses and yields a dict with top-level `tool`, raise `tool-call envelope`; if it parses and yields a non-dict (for example an array) or a dict without top-level `tool`, scanning continues; if parsing fails, scanning also continues. Then iterate each non-empty line of `trimmed.splitlines()` in order, trying `json.loads(line.strip())`; any parsed dict with top-level `tool` raises `tool-call envelope`; non-dicts, dicts without top-level `tool`, and invalid JSON are skipped and scanning continues. If no candidate raises, raise `missing frontmatter`. If frontmatter exists this scan never runs. Top-level `tool` triggers intentionally, matching US-019; nested `tool` does not.
3. Parse the YAML body with `safe_load`; a YAML error or non-mapping result raises `invalid frontmatter`.
4. Existing branches for `spec`, `goldfish` and `drift` remain unchanged from the current implementation in `src/poseidon/artifact_contract.py` (commit `47468e0`) and its existing tests in `tests/test_artifact_contract.py`; they are not restated or modified here. The `spec` branch's requirement that `status` be exactly `draft` is existing Phase 1a behavior: Phase 1a is a new-spec creation flow in this repository, and revision support is out of scope.
5. For `tdd`, evaluate fields in this order and raise the first failure: `phase` missing or non-string -> `missing phase`, string other than exactly `tdd` -> `phase must be tdd`; `test_plan` missing or non-string -> `missing test_plan`, string blank after `.strip()` -> `empty test_plan`; `tests` missing or not a list -> `missing tests`, empty list -> `empty tests`, first element that is not a mapping or whose `name` or `path` is missing/non-string/blank after `.strip()` -> `invalid test entry`; `passed` is not the YAML-loaded boolean `True` (missing, `false`, string, number or null) -> `tests not passed`; `timestamp` missing or non-string -> `missing timestamp`, string not matching `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$` or rejected by `datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")` -> `invalid timestamp` (both failures intentionally share this detail). Extra frontmatter keys and body are ignored; `phase` is case-sensitive; `test_plan`, `name` and `path` accept any non-blank string; no cross-file checks.
### 3.2 Save path, fence stripping and state
Artifact path: `specs/<name>.tdd.<N>.md`, where `<name>` is the spec filename without `.spec.md` (or without `.md` if no `.spec.md` suffix) and `N` is 1 plus the largest integer N among existing sibling files matching `<name>.tdd.<N>.md` case-insensitively (the existing `PhaseRunner._next_artifact_number` in `src/poseidon/core.py` implements this max+1 rule at commit `47468e0`), or 1 if none exist. Phase 2 is any phase argument whose kind resolved by the existing `PhaseRunner._phase_kind(phase, phase_file)` is `tdd` (for example runtime aliases `2`, `tdd`, `03-tdd-cycle`, or a `03-*` cold-memory file). The only delegation-adjacent change is in `PhaseRunner`: for `tdd` it passes `artifact_path=None` to `PromptBuilder`/`ExecutionEngine` for every executor; `delegator.py`, `herdr_delegator.py` and their adoption logic are unchanged. Consequently no executor-owned path is used or adopted, and the response text is saved by Poseidon's `_save_artifact`.
Save sequence: compute path; call the existing static `PhaseRunner._strip_markdown_fences(content: str) -> str` in `src/poseidon/core.py` (verified present at commit `47468e0`; never raises, returns input unchanged without a match); validate; only then create directories and write atomically. That method strips at most one outer fence only when the trimmed content fully matches `^```(?:markdown|md)?\s*\n(.*?)\n```\s*$` (DOTALL, case-insensitive); nested inner fences remain content and are not interpreted; other fence info strings or shapes are not stripped, so missing frontmatter fails with `missing frontmatter`. On invalid content validation fails before `mkdir` or any write, so no artifact is created, `specs/` is not created if absent, the spec is not written, and no metadata transition is attempted. Empty-response layering is unchanged: an API completion whose extracted content is missing/empty/whitespace-only raises `CompletionError("Empty response or no text content.")` in `ExecutionEngine._extract_content` before `PhaseRunner._save_artifact`; invoking `PhaseRunner._save_artifact` directly (local/herdr fallback or tests) or `validate_api_artifact("tdd", ...)` with whitespace-only content raises `ArtifactValidationError("artifact invalid: empty response")` (detail `empty response`). On valid content the artifact is written and `_update_spec_metadata` sets `status: implemented` by replacing only that field value or, if already `implemented`, prints the AC-4 message and returns without writing the spec. The existing gate is unchanged: before execution, statuses not in `audited`/`approved`/`implemented` raise `GateError` (a `PoseidonError`, CLI exit 1) and no completion call occurs.
### 3.3 Phase 2 prompt contract
The existing `PromptBuilder.build_messages` signature in `src/poseidon/prompt_builder.py` already accepts `artifact_path`, `preserve_spec_state` and `phase_kind` (commit `47468e0`). For `phase_kind == "tdd"`, the user message contains the following exact block (these lines verbatim in this order, without code fences), placed after any CONTEXT block and before any CODE GRAPH or SPECIFICATION block:
```
--- POSEIDON SPEC OWNERSHIP ---
Your response must begin with YAML frontmatter containing these required fields (extra keys allowed):
phase: tdd
test_plan: <non-empty string>
tests:
  - name: <non-empty string>
    path: <non-empty string>
passed: true
timestamp: <YYYY-MM-DDTHH:MM:SSZ>
Use exactly these field names; Poseidon validates them:
- phase must be exactly tdd (case-sensitive)
- test_plan must be a non-empty string
- tests must be a non-empty list of mappings, each with non-empty string name and path
- passed must be the YAML boolean true
- timestamp must match YYYY-MM-DDTHH:MM:SSZ and be a valid UTC date-time
Do not change 'status', 'goldfish_audit', or 'drift_report' in the spec frontmatter.
Poseidon will apply the state transition itself.
```
Other phase kinds keep their existing blocks; `drift` keeps its `effective_verdict` contract when an artifact path is supplied.
### 3.4 Evidence manifest contract
The US-012 run manifest is written at `.poseidon/evidence/<run_id>.json`. On a Phase 2 validation failure it records `status: error`, `error_type: ArtifactValidationError`, `artifact_path: null` and `artifact_hash: null`; on a successful Phase 2 run it records `status: success`, `artifact_path` as relative posix `specs/<name>.tdd.<N>.md` and `artifact_hash` as the lowercase SHA-256 hex digest of the saved file. These fields are nullable by this contract; no manifest fields are added or renamed.

## 4. [M] Test Plan (TDD seed)
T-1 (AC-1): unit table for every tdd detail and check order; valid minimal evidence; extra keys/body ignored; case-sensitive `phase`; `passed` false/missing/non-bool; timestamp regex mismatch and invalid calendar date both yield `invalid timestamp`; top-level `tool` JSON rejected and nested `tool` ignored (including full-string parse followed by line scan and non-dict top-level parse continuing); pass-through for `odd`, `context`, `unknown` on arbitrary content; runtime alias `"2"` resolves to `tdd` validation; existing US-019 tests unchanged.
T-2 (AC-2): API and local-fallback integration with tool-call, missing/invalid frontmatter and each evidence failure: no tdd file, `specs/` not created if absent, spec bytes unchanged, exact `artifact invalid: <detail>`, CLI stderr/exit 1, manifest error fields per §3.4; empty API response keeps `CompletionError` (`Empty response or no text content.`), direct save-path empty raises `artifact invalid: empty response`.
T-3 (AC-3): API and local-fallback valid evidence (plain and fenced empty/`md`/`markdown`) saves at `specs/<name>.tdd.1.md`, exact content, spec `implemented` from `audited` and `approved` with only status changed, manifest success path/hash per §3.4; unrecognized fence info strings fail `missing frontmatter`; inner fences in content survive.
T-4 (AC-4): existing `tdd.1.md` and gap `tdd.3.md` siblings produce the next `max+1` path; re-entry on `implemented` saves the next artifact, leaves spec bytes unchanged, prints the AC-4 message on the console, writes a success manifest with path/hash; gate tests for draft aliases unchanged.
T-5 (AC-5): `PromptBuilder` unit: tdd call with `artifact_path=None` and `preserve_spec_state=True` contains every §3.3 line in order; drift contract still present with artifact path and absent for goldfish; other phase prompts identical for identical arguments.
T-6 (AC-1, AC-2, AC-3): legacy Phase 2 tests in `tests/test_core.py` and `tests/test_artifact_contract.py` currently assert plain Markdown success; this story intentionally changes that contract. Update them with valid evidence fixtures preserving original intent (gate aliases, prompt ownership lines, agent-applied implemented status, metadata preservation); full suite green.

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks
Depends on the existing US-019 validator/save/manifest contracts and the existing atomic metadata transition. Risk: legacy Phase 2 fixtures encode the old plain-Markdown behavior and are intentionally migrated; assertions are not weakened. No changes to `artifacts.py`, delegation modules, workspace or other phase contracts.

## 7. [M] Exit Gate
- [x] G1 Section 1 has As-a/I-want/So-that format
- [x] G2 Out-of-scope list is non-empty
- [x] G3 3–7 acceptance criteria, all testable
- [x] G4 Every AC has ≥1 test in Section 4
- [x] G5 Section 3 complete with all required literal strings
- [x] G6 Total file ≤ 120 lines (verified: 100 lines)
- [x] G7 No sections added or reordered
- [x] G8 Section 8 metadata fully filled

## 8. [M] Traceability Metadata
us_id: US-020
spec_version: 0.6.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: draft
goldfish_audit: specs/US-020-phase2-evidence-gate.audit.4.md
drift_report: pending
