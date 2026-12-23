---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-035
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-035-state-machine-hardening.audit.1.md
drift_report: specs/US-035-state-machine-hardening.drift.2.md
write_scope:
  - src/poseidon/spec_state_machine.py
  - tests/test_state_machine_hardening.py
  - docs/context/state_machine.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_state_machine_hardening.py'
---

## 1. [M] User Story

**As a** Poseidon maintainer
**I want** `SpecStateMachine` to use unique temp files for atomic writes, update only top-level quote-safe frontmatter keys, resolve `validate_gate` and `_display_path` roots via `get_working_dir()`, and reset stale `drift_report` metadata on re-audit
**so that** state updates are safe against temp-file collisions, nested YAML corruption, frozen-binary cwd divergence, and stale certification pointers

**Bounded context:** `state_machine` (reference: `docs/context/state_machine.md`)

**Explicit out of scope:**
- Changing `verify_audit_evidence(spec_path, *, root=None, today=None)` default resolution (`Path.cwd()` / `date.today()`), keyword-only params, exact `GateError` messages, or read-only behavior (US-031 contract)
- Changing `SpecStateMachine.validate_gate` signature or `_ALLOWED_GATE_STATUSES`
- Changing `core.py` phase gates (US-034), `evidence.py` (US-036), `artifact_contract.py` (US-037), or `metrics.py` (US-038)
- Modifying unrelated atomic writers (`workspace.py`, `utils.py`, `evidence.py`, `tdd_evidence.py`) or adding dependencies

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `SpecStateMachine._atomic_write(path, content)` | writes succeed or fail during write or `os.replace` | temp file is created in `path.parent` via `tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")` instead of fixed `<path>.tmp`; successful write replaces `path` with UTF-8 content leaving no temp files; write/`os.replace` failure leaves `path` unchanged, removes the temp file, and raises `ArtifactSaveError` |
| AC-2 | frontmatter containing indented nested keys with the same name as a target field (e.g. `nested:\n  status: inner`) or quoted values containing `#` (e.g. `title: "a # b" # trailing`) | `SpecStateMachine._set_frontmatter_field(content, field, value, only_if=...)` runs | only a top-level key starting at column 0 (`^[field][ \t]*:`) is matched; indented nested keys are never altered; `#` inside single- or double-quoted values is preserved as part of the value (respecting `\"` in double quotes and `''` in single quotes) while unquoted trailing ` # comment` is preserved; `only_if` compares against the unquoted trimmed value; absent top-level key appends `field: value\n` at the end of frontmatter |
| AC-3 | `SpecStateMachine.validate_gate` and `SpecStateMachine._display_path` | called when `get_working_dir()` returns a workspace root different from `Path.cwd()` | `validate_gate` passes `root=get_working_dir()` to `verify_audit_evidence`, and `_display_path` relativizes against `get_working_dir()`; direct calls to `verify_audit_evidence(spec)` keep `root=None -> Path.cwd()` and `today=None -> date.today()` with keyword-only args |
| AC-4 | a spec in status other than `draft` (e.g. `implemented`, `observed`, `certified`, `audited`, `approved`) with existing frontmatter `drift_report` not equal to `pending` (case-insensitive) | `SpecStateMachine.transition(spec_path, SpecStatus.AUDITED, report_path, report_field="goldfish_audit")` runs | `status` becomes `audited`, `goldfish_audit` is updated, and `drift_report` is reset to `pending` in the same atomic write; transitioning from `draft` or when `drift_report` is absent or already `pending`, or when `report_field == "drift_report"`, leaves `drift_report` untouched |
| AC-5 | implementation complete | targeted and regression tests plus docs checks run | `docs/context/state_machine.md` documents the hardened write, frontmatter update, `get_working_dir()`, and re-audit `drift_report` reset while keeping `US-031`, `verify_audit_evidence`, and `historical`; `tests/test_state_machine_hardening.py`, `tests/test_audit_evidence_gate.py`, and `ruff check .` pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `SpecStateMachine._atomic_write(self, path: Path, content: str) -> None` keeps its signature and raises `ArtifactSaveError(f"Could not write atomically to {path}: {exc}")` on `OSError`.
- `SpecStateMachine._set_frontmatter_field(cls, content: str, field: str, value: str, *, only_if: str | None = None) -> str` keeps its signature:
  - Matches top-level lines starting at column 0 (`^{re.escape(field)}[ \t]*:[ \t]*`, `re.IGNORECASE | re.MULTILINE`).
  - Splits inline comment only when ` #` (whitespace followed by `#`) occurs outside single/double quotes (handling `\\` escapes inside `"..."` and `''` inside `'...'`).
  - Replaces the first top-level match when `only_if` is `None` or matches the unquoted stripped value (case-insensitive); if no top-level match exists, appends `{field}: {value}\n`.
- `SpecStateMachine.validate_gate(self, spec_path: str | None, allowed_statuses: set[str]) -> SpecStatus` keeps its exact signature and messages, calling `verify_audit_evidence(Path(spec_path), root=get_working_dir(), today=date.today())`.
- `SpecStateMachine._display_path(path: Path) -> str` calls `path.relative_to(get_working_dir()).as_posix()`, falling back to `path.as_posix()` on `ValueError`.
- `verify_audit_evidence(spec_path: Path | str, *, root: Path | None = None, today: date | None = None) -> None` signature and defaults are unchanged.

### 3.2 Output contract / side effects

- `_atomic_write` creates a unique temp file via `tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")`, writes UTF-8 content, calls `os.replace(temp_path, path)`, and closes/unlinks the temp file on failure (including closing `fd` if `os.fdopen` fails) so no orphan `.tmp` remains.
- `transition(..., SpecStatus.AUDITED, ...)` resets existing non-`pending` top-level `drift_report` to `pending` when `current != SpecStatus.DRAFT` and `report_field != "drift_report"`, in the same single `_atomic_write` call; otherwise `drift_report` is not added or changed.
- `docs/context/state_machine.md` reflects US-035 while preserving US-031 required terms.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `_atomic_write` creates a unique hidden temp file via `mkstemp` (not `<path>.tmp`), replaces atomically with UTF-8 content, and leaves no temp file on success |
| T-2 | AC-1 | unit | `_atomic_write` cleans up temp file, preserves original content, and raises `ArtifactSaveError` when write or `os.replace` raises `OSError` (and pre-existing `<path>.tmp` is not overwritten) |
| T-3 | AC-2 | unit | `_set_frontmatter_field` ignores indented nested keys matching `field`, updates only column-0 key, respects `only_if`, and appends when only a nested key exists |
| T-4 | AC-2 | unit | `_set_frontmatter_field` preserves `#` inside single-quoted and double-quoted values (including `\"` and `''` escapes) while keeping unquoted trailing `# comment` intact |
| T-5 | AC-3 | unit | `validate_gate` and `_display_path` use `get_working_dir()` when monkeypatched separately from `Path.cwd()`; `verify_audit_evidence` defaults remain `Path.cwd()` / `date.today()` and keyword-only |
| T-6 | AC-4, AC-5 | unit | `transition` to `AUDITED` resets stale `drift_report` to `pending` when `current != DRAFT`, leaves `DRAFT`/absent/`pending` untouched, and `docs/context/state_machine.md` reflects US-035 |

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

- `us_id`: US-035
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
