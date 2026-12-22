---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-031
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-031-audit-evidence-gate.audit.3.md
drift_report: specs/US-031-audit-evidence-gate.drift.1.md
write_scope:
  - src/poseidon/goldfish_contract.py
  - src/poseidon/spec_state_machine.py
  - tests/test_audit_evidence_gate.py
  - tests/test_goldfish_contract.py
  - tests/goldfish_fixtures.py
  - tests/test_core.py
  - tests/test_phase2_evidence_gate.py
  - tests/test_scope_gate.py
  - tests/test_tdd_evidence.py
  - docs/context/orchestrator.md
  - docs/context/state_machine.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_audit_evidence_gate.py'
---

## 1. [M] User Story

**As a** Poseidon orchestrator
**I want** the Phase 2 gate to verify a valid Goldfish audit report exists at the spec's `goldfish_audit` path before allowing `audited`/`approved`/`implemented` statuses
**so that** hand-edited status fields cannot bypass the audit gate

**Explicit out of scope:**
- New config keys, CLI flags, hash fields, approval ledgers, or `poseidon status` changes
- Modifications to core.py, status.py, checks.py, evidence.py, main.py
- State transition changes or demo (draft/rejected) behavior changes
- README, CHANGELOG, asset, manifest, dependency changes, or docs outside docs/context/state_machine.md and docs/context/orchestrator.md

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `validate_goldfish_report(content, *, spec_id, spec_version, audit_round, today, historical=False)` in `poseidon.goldfish_contract` | called with `historical=False` or `historical=True` on reports with stale, malformed, absent, or valid `audited_at` | default `False` raises `ArtifactValidationError("stale audited_at")` for stale `audited_at` and enforces every check in section 3.1; `True` skips ONLY the `audited_at != today` equality while still rejecting malformed/absent `audited_at` with `invalid audited_at` and enforcing every other section 3.1 check; `today` remains a required keyword-only argument |
| AC-2 | `verify_audit_evidence(spec_path, *, root=None, today=None)` exported from `poseidon.spec_state_machine` | called with valid or invalid spec and report inputs | returns `None` iff spec frontmatter has non-blank strings `us_id`, `spec_version`, `goldfish_audit`; `goldfish_audit` is a safe workspace-relative POSIX path resolving to an existing regular file inside `root.resolve()`; basename matches `<name>.audit.<N>.md` with `round_for_path` returning N>0; `validate_goldfish_report(..., historical=True)` passes; report frontmatter has `effective_verdict == "audited"`; the function is read-only and writes no files; any failure raises `GateError` with the exact prefix and detail of sections 3.1 and 3.2 |
| AC-3 | `SpecStateMachine.validate_gate(self, spec_path, allowed_statuses)` with status `audited`, `approved`, or `implemented` and allowed | gate runs | calls `verify_audit_evidence(Path(spec_path), root=Path.cwd(), today=date.today())` and returns the current `SpecStatus` from the existing unchanged `read_status` method; invalid evidence raises `GateError` with no completion model call made, no files written, and spec bytes unchanged; `spec_path=None` or a non-existent path raises `GateError("Spec not found for gate validation")`, disallowed status keeps the exact legacy message in section 3.2; `_ALLOWED_GATE_STATUSES`, demo draft/rejected behavior, and CLI exit 1 on `GateError` are unchanged |
| AC-4 | legacy Phase 2 tests in tests/test_core.py, tests/test_phase2_evidence_gate.py, tests/test_scope_gate.py, and tests/test_tdd_evidence.py using temp specs with status `audited`/`approved`/`implemented` | tests run | fixtures are updated only by writing a valid historical Goldfish report at the referenced `goldfish_audit` path, original assertions stay intact, and tests intentionally omitting/invalidating evidence still expect `GateError`; `docs/context/state_machine.md` and `docs/context/orchestrator.md` document `verify_audit_evidence`, `historical=True`, and the fail-closed gate (US-031) |
| AC-5 | implementation complete | verification runs | new tests cover AC-1..AC-4; full `pytest -q` passes including docs guards `tests/test_docs_links.py` and `tests/test_hygiene.py`; `ruff check .` passes; no new dependencies are introduced |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `validate_goldfish_report(content: str, *, spec_id: str, spec_version: str, audit_round: int, today: date, historical: bool = False) -> None` in `poseidon.goldfish_contract` validates report frontmatter and body and raises `ArtifactValidationError` (`poseidon.exceptions`, subclass of `PoseidonError`) whose message is exactly one of: `invalid frontmatter`, `audit marker`, `version`, `spec_id mismatch`, `spec_version mismatch`, `missing verdict`, `invalid verdict: <v>`, `missing effective_verdict`, `invalid effective_verdict: <v>`, `invalid findings_blocking`, `invalid findings_warning`, `invalid findings_info`, `invalid audited_at`, `stale audited_at`, `invalid audited_by`, `invalid audit_round`, `incoherent audit_round`, `incoherent verdict/findings`, `report too long: <n> > 200`, `missing section: <name>`, `count mismatch: <name>`, `invalid findings table`, `missing overrides`, `incomplete overrides`, `incoherent effective_verdict`. Checks: YAML frontmatter delimited by `---`; `audit == "goldfish"`; non-blank string `version`; `spec_id` equals expected; `spec_version_audited` equals expected; `verdict` and `effective_verdict` each in `{"audited","rejected"}`; `findings_blocking`, `findings_warning`, `findings_info` non-negative ints (not bool) matching headings `## Blocking findings (N)`, `## Warnings (N)`, `## Info (N)` and B#/W#/I# table rows; `audited_at` parseable ISO `YYYY-MM-DD` date; `audited_at == today` unless `historical=True`; `audited_by == "02-egm-goldfish-audit"`; integer `audit_round >= 1` equal to expected (detail `invalid audit_round` when missing, non-int, bool, or < 1; detail `incoherent audit_round` when an int >= 1 does not equal expected); verdict/findings coherence (audited implies blocking 0; rejected implies blocking >= 1); body <= 200 lines starting with `# GOLDFISH AUDIT:`, containing `## Verdict`, `## 8. Navigator overrides`, `## Auditor's note`; if `effective_verdict != verdict` only rejected-to-audited is allowed and requires one override row per blocking finding. Default `historical=False` keeps every check including `audited_at == today`; `historical=True` skips ONLY the `audited_at != today` equality check while malformed/absent `audited_at` still raises `invalid audited_at` and every other check above remains enforced; `today` remains required keyword-only.
- `round_for_path(path: Path) -> int` is an existing function in `poseidon.artifacts` (module unchanged by this story): it matches `path.name` against regex `\.(?:audit|drift)\.(\d+)\.md$` and returns N as int, or -1 when no match. `verify_audit_evidence` requires the `goldfish_audit` basename to match `<non-empty-name>.audit.<N>.md` (a `.drift.` name fails) and `round_for_path` to return N > 0; otherwise failure detail is `invalid audit_round`.
- `verify_audit_evidence(spec_path: Path | str, *, root: Path | None = None, today: date | None = None) -> None` exported from `poseidon.spec_state_machine` is read-only and writes no files, resolves `root=None` to `Path.cwd()` and `today=None` to `date.today()` at call time, loads spec YAML frontmatter, and requires non-blank string fields `us_id`, `spec_version`, `goldfish_audit`; unreadable spec, missing/invalid frontmatter, or missing/blank field fails with detail `invalid spec metadata`. `goldfish_audit` must be a safe workspace-relative POSIX path: non-blank string, no backslash, no leading `/`, no Windows drive prefix (e.g. `C:`), no empty/`.`/`..` segment; resolved `root / value` must be an existing regular file inside `root.resolve()` (symlink escape fails); unsafe path fails with detail `invalid goldfish_audit path`; missing, non-regular, or unreadable file fails with detail `goldfish audit report not found`. Apply the round rule, call `validate_goldfish_report(report_text, spec_id=..., spec_version=..., audit_round=N, today=today, historical=True)`, then parse report frontmatter and require `effective_verdict == "audited"` (rejected overridden to effective audited passes; effective rejected fails with detail `effective_verdict is not audited`). Every failure raises `GateError` (`poseidon.exceptions`, existing class, subclass of `PoseidonError`) with message `GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: <detail>` where `<detail>` is exactly one of `invalid spec metadata`, `invalid goldfish_audit path`, `goldfish audit report not found`, `invalid audit_round`, `effective_verdict is not audited`, or the exact `ArtifactValidationError` message from `validate_goldfish_report`. Existing read-only dependencies not modified: `poseidon.exceptions`, `poseidon.artifacts`, and `poseidon.types` (`SpecStatus`, `_ALLOWED_GATE_STATUSES`).

### 3.2 Output contract / side effects

- `SpecStateMachine.validate_gate(self, spec_path: str | None, allowed_statuses: set[str]) -> SpecStatus` in `poseidon.spec_state_machine` keeps its signature and return value: `spec_path=None` or a path that is not an existing file raises `GateError("Spec not found for gate validation")`; disallowed status raises `GateError` with exact message `GATEKEEPER BLOCKED THE PHASE: the spec has not passed the Goldfish audit (current status: <status>). Run Phase 1b first.`; when status is `audited`, `approved`, or `implemented` and allowed it calls `verify_audit_evidence(Path(spec_path), root=Path.cwd(), today=date.today())` and returns the current `SpecStatus` obtained from the existing unchanged `SpecStateMachine.read_status(spec_path: Path) -> SpecStatus` method (reads the spec `status` frontmatter; defaults to `SpecStatus.DRAFT` when status is absent or not a valid enum value) only if evidence passes. Evidence failure raises `GateError` with no completion model call made, no files written, and spec bytes unchanged. `_ALLOWED_GATE_STATUSES` in `poseidon.types` remains `{"audited","approved","implemented"}`; demo draft/rejected behavior and CLI exit 1 on `GateError` are unchanged.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `validate_goldfish_report` historical=False rejects stale `audited_at`; historical=True skips only stale equality, rejects malformed/absent `audited_at`, and enforces all other section 3.1 checks; `today` is keyword-only required |
| T-2 | AC-2 | unit | `verify_audit_evidence` valid case returns None; each of the six `GateError` detail categories and the exact prefix is triggered (invalid spec metadata, invalid goldfish_audit path, goldfish audit report not found, invalid audit_round, effective_verdict is not audited, validator ArtifactValidationError message passed through verbatim) |
| T-3 | AC-2 | unit | `verify_audit_evidence` unsafe paths (backslash, leading `/`, `C:` drive prefix, empty/`.`/`..` segment, symlink escape) raise `invalid goldfish_audit path`; `.drift.` filename raises `invalid audit_round`; defaults root/today and read-only behavior (no files written) |
| T-4 | AC-3 | integration | `validate_gate` with valid evidence at `audited`/`approved`/`implemented` returns `SpecStatus`; invalid evidence raises `GateError` with no completion call, no file writes, spec bytes unchanged |
| T-5 | AC-3 | unit | `validate_gate` missing spec (`None` or non-existent file) and disallowed-status messages are exact; `_ALLOWED_GATE_STATUSES`, signature, and demo draft/rejected behavior unchanged |
| T-6 | AC-4, AC-5 | integration | shared helper in `tests/goldfish_fixtures.py` writes valid historical reports for legacy temp-spec tests; docs/context/state_machine.md and docs/context/orchestrator.md updated; full `pytest -q` (including docs guards) and `ruff check .` pass |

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

- `us_id`: US-031
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending