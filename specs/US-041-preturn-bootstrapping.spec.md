---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-041
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-24
status: certified
goldfish_audit: specs/US-041-preturn-bootstrapping.audit.2.md
drift_report: specs/US-041-preturn-bootstrapping.drift.2.md
write_scope:
  - src/poseidon/goldfish_contract.py
  - src/poseidon/core.py
  - src/poseidon/prompt_builder.py
  - tests/test_preturn_bootstrapping.py
  - docs/context/orchestrator.md
  - docs/context/prompt.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_preturn_bootstrapping.py tests/test_prompt_builder.py tests/test_goldfish_contract.py'
---

## 1. [M] User Story

**As a** Poseidon operator running Phase 1b (Goldfish audit) and Phase 4 (Drift Control)
**I want** `PhaseRunner` to deterministically bootstrap pre-turn context when `--context` is not supplied—pre-loading referenced `docs/context/*.md` and `audit_round` for Phase 1b, and the `goldfish_audit` report, `drift_round`, and a bounded `write_scope` file inventory for Phase 4
**so that** audit and drift agents avoid blind exploratory turns before inspecting the actual inputs, while strictly preserving `--context` precedence, Goldfish isolation, and workspace confinement

**Bounded context:** `orchestrator` and `prompt` (references: `docs/context/orchestrator.md`, `docs/context/prompt.md`)

**Explicit out of scope:**
- Dumping source-code or test file contents into bootstrapped Phase 4 context (only paths and line counts up to the hard cap)
- Bootstrapping context for Phases 0, 1a, 2, or 3 (`context`, `spec`, `tdd`, `odd`)
- Replacing or mutating the contents of an explicit `--context` file passed by the caller
- Slimming `docs/context/*.md` files (covered by US-042), changing `PromptBuilder.build_messages` or `PhaseRunner.run` signatures, or adding new dependencies

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a Phase 1b (`goldfish`) or Phase 4 (`drift`) run with explicit `context_path` (`--context`), or any run of Phases 0/1a/2/3 without `context_path` | `PhaseRunner._run_phase` builds prompt messages | explicit `context_path` content is passed verbatim to `PromptBuilder.build_messages` without bootstrapping or modification; Phases 0/1a/2/3 without `context_path` still pass `context=None` |
| AC-2 | a Phase 1b (`goldfish`) run with `context_path=None` and a valid spec (with zero or more `docs/context/*.md` references) | `PhaseRunner._run_phase` builds prompt messages | `goldfish_contract.CONTEXT_DOC_PATTERN` extracts unique referenced `docs/context/*.md` paths in first-seen order; each path is confined to `get_working_dir().resolve()` (rejecting symlinks and escaping paths); `audit_round` is derived from `round_for_path(self._artifact_path("goldfish", spec_file, context_file))`; the generated `context` always includes `# Bootstrapped Phase 1b Inputs` and `audit_round: <N>`, embeds verbatim only confined referenced context docs, and never includes prior `.audit.*.md` reports or source files |
| AC-3 | a Phase 4 (`drift`) run with `context_path=None` and an implemented/observed spec with valid `goldfish_audit` and optional `write_scope` patterns | `PhaseRunner._run_phase` builds prompt messages | `drift_round` is derived from `round_for_path(self._artifact_path("drift", spec_file, context_file))`; the confined `goldfish_audit` report is pre-loaded; `scope_gate.parse_write_scope(spec_file)` is called read-only strictly for this inventory (without snapshotting, writing scope-gate reports, or enforcing scope_gate when `scope_gate=off`, and omitting the inventory on `InputValidationError`); patterns are matched via `fnmatchcase` over regular non-symlink workspace files skipping `poseidon.snapshots.EXCLUDED_DIRS` and `.env*`, reporting `<pattern> -> matched_files=<M>` in declared order and listing at most `MAX_BOOTSTRAPPED_SCOPE_FILES` (25) sorted POSIX paths with line counts (`- <path> (<lines> lines)`), appending `... (+<rest> more matched files omitted)` when truncated, and never dumping code/test contents |
| AC-4 | `PromptBuilder.build_messages` called with `artifact_path is not None`, `phase_kind in {"goldfish", "drift"}`, and non-blank `context` | user prompt blocks are assembled | `--- POSEIDON ARTIFACT OWNERSHIP ---` includes the exact line `Use the pre-loaded inputs in CONTEXT first and avoid scanning files outside the declared scope.`; when `context` is `None` or blank, or `phase_kind` is outside `{"goldfish", "drift"}`, that line is omitted |
| AC-5 | implementation complete | targeted tests and docs checks run | `tests/test_preturn_bootstrapping.py` covers AC-1..AC-4; `tests/test_prompt_builder.py` and `tests/test_goldfish_contract.py` pass unchanged; `docs/context/orchestrator.md` documents `US-041`, `CONTEXT_DOC_PATTERN`, `MAX_BOOTSTRAPPED_SCOPE_FILES`, Phase 1b/4 bootstrapping, `--context` precedence, and the read-only `write_scope` inventory clarification for `US-029`; `docs/context/prompt.md` documents `US-041` and the pre-loaded context instruction |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/goldfish_contract.py`:
  - Exports `CONTEXT_DOC_PATTERN` in `__all__` (same compiled regex as `_CONTEXT_DOC_PATTERN`, keeping `_CONTEXT_DOC_PATTERN = CONTEXT_DOC_PATTERN` for compatibility).
- `src/poseidon/core.py`:
  - Defines module constant `MAX_BOOTSTRAPPED_SCOPE_FILES = 25`.
  - Adds internal helpers on `PhaseRunner`:
    - `_bootstrap_goldfish_context(self, spec_file: Path, specification: str, context_file: Path | None) -> str`
    - `_bootstrap_drift_context(self, spec_file: Path, context_file: Path | None) -> str`
  - Both helpers read only regular files strictly confined inside `get_working_dir().resolve()` with no symlink traversal along relative path components; unreadable or unconfined entries are skipped safely without raising.
  - Phase 4 inventory skips directory names in `poseidon.snapshots.EXCLUDED_DIRS` and `.env*` files. Calling `scope_gate.parse_write_scope(spec_file)` for this read-only inventory does not enable `scope_gate` snapshots, reports, or enforcement when `scope_gate=off`; if `parse_write_scope(spec_file)` raises `InputValidationError`, the scope inventory is omitted without failing the run.
- `src/poseidon/prompt_builder.py`:
  - `PromptBuilder.build_messages` signature is unchanged.

### 3.2 Output contract / side effects

- Read-only bootstrapping: writes no files and mutates no spec/artifact state.
- Phase 1b bootstrapped `context` contains `# Bootstrapped Phase 1b Inputs`, `audit_round: <N>`, and one `## Context Doc: <rel_posix>` section per confined referenced context doc (in first-seen unique order).
- Phase 4 bootstrapped `context` contains `# Bootstrapped Phase 4 Inputs`, `drift_round: <N>`, `## Goldfish Audit Report: <rel_posix>` (when confined and readable), and `## Declared Write Scope Inventory` (when `write_scope` is non-empty) with per-pattern counts and at most `MAX_BOOTSTRAPPED_SCOPE_FILES` sorted path/line-count rows plus overflow footer.
- `PromptBuilder.build_messages` appends `Use the pre-loaded inputs in CONTEXT first and avoid scanning files outside the declared scope.` inside `--- POSEIDON ARTIFACT OWNERSHIP ---` only when `artifact_path is not None`, `phase_kind in {"goldfish", "drift"}`, and `context` is a non-blank string.
- `docs/context/orchestrator.md` documents `US-041`, `CONTEXT_DOC_PATTERN`, `MAX_BOOTSTRAPPED_SCOPE_FILES`, and the `US-029` read-only inventory clarification; `docs/context/prompt.md` documents `US-041` and the pre-loaded context instruction.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | Explicit `--context` is preserved verbatim in Phase 1b and Phase 4; Phases 0/1a/2/3 without `--context` pass `context=None` |
| T-2 | AC-2 | integration | Phase 1b without `--context` pre-loads `audit_round` from `round_for_path` and only confined referenced `docs/context/*.md` in first-seen unique order (rejecting symlinks/escaping paths and excluding prior `.audit.*.md` and source files); `CONTEXT_DOC_PATTERN` is exported from `goldfish_contract` |
| T-3 | AC-3 | integration | Phase 4 without `--context` pre-loads `drift_round`, confined `goldfish_audit` report, and bounded `write_scope` inventory skipping `poseidon.snapshots.EXCLUDED_DIRS`/`.env*`/symlinks, capping at `MAX_BOOTSTRAPPED_SCOPE_FILES` (25) with overflow footer, omitting inventory on `InputValidationError`, and never dumping file contents |
| T-4 | AC-4 | unit | `PromptBuilder.build_messages` includes the pre-loaded context instruction in `POSEIDON ARTIFACT OWNERSHIP` only when `artifact_path is not None`, `phase_kind in {"goldfish", "drift"}`, and `context` is non-blank |
| T-5 | AC-5 | unit | `docs/context/orchestrator.md` documents `US-041`, `CONTEXT_DOC_PATTERN`, and `MAX_BOOTSTRAPPED_SCOPE_FILES`; `docs/context/prompt.md` documents `US-041` and the pre-loaded context instruction |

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

- `us_id`: US-041
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-24
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
