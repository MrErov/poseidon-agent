---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-036
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-036-manifest-confinement-checks.audit.4.md
drift_report: specs/US-036-manifest-confinement-checks.drift.2.md
write_scope:
  - src/poseidon/evidence.py
  - src/poseidon/checks.py
  - tests/test_evidence_manifest.py
  - tests/test_checks.py
  - docs/context/shared_kernel.md
  - docs/context/cli.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_evidence_manifest.py tests/test_checks.py'
---

## 1. [M] User Story

**As a** Poseidon operator
**I want** evidence manifest verification and declarative checks to reject unsafe or root-escaping paths (including symlinks and `tdd_evidence_path`)
**so that** tampered manifests cannot probe or hash files outside the workspace root during verification, `historical_changes`, `lens replay`, or `poseidon checks`

**Bounded context:** `shared_kernel` and `cli` (references: `docs/context/shared_kernel.md`, `docs/context/cli.md`)

**Explicit out of scope:**
- Changing `evidence.hash_file` behavior (must continue following symlinks to regular files)
- Adding `spec_hash`/`config_hash`/`artifact_hash`/`tdd_evidence_hash` to `checks._ALLOWED_FIELDS`
- Changing the `never raises` contract of `verify_run_manifest`, `historical_changes`, or `verify_checks`
- Changing `lens.py` directly (protected automatically by `verify_run_manifest`) or adding dependencies

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a manifest passed to `verify_run_manifest` whose `spec_path`, `config_path`, `artifact_path`, or `tdd_evidence_path` is absolute, has a Windows drive prefix, contains `\`, contains NUL (`\x00`), contains an empty/`.`/`..` segment, or resolves via symlink outside `root.resolve()` | `verify_run_manifest(manifest, root=root, historical=False)` or `historical=True` runs | includes `"invalid manifest: unsafe path: <name>"` in the returned `list[str]` (where `<name>` is `spec`, `config`, `artifact`, or `tdd_evidence`) without calling `is_file()` or `hash_file()` on the unconfined target, never raises (including if `Path(root).resolve()` raises, returning `["invalid manifest: unexpected error: <exc>"]`), and enforces this even when `historical=True` |
| AC-2 | a manifest passed to `historical_changes` with an unsafe or symlink-escaping path in any of `spec_path`, `config_path`, `artifact_path`, `tdd_evidence_path` | `historical_changes(manifest, root=root)` runs | skips that field without calling `is_file()` or `hash_file()` on the unconfined target, still detects changes in valid confined fields in existing fixed order `["spec", "config", "artifact", "tdd_evidence"]` (preserving US-030 behavior), and never raises (returning `[]` on OS errors) |
| AC-3 | `evidence.hash_file` called on a symlink pointing to a regular file | `hash_file(symlink_path)` runs | returns the SHA-256 hex digest of the target regular file unchanged |
| AC-4 | `poseidon.checks` validating or running checks against a manifest | `_is_relative_posix`, `_unsafe_manifest_field`, `_verify`, and `_ALLOWED_FIELDS` are exercised | `_is_relative_posix` rejects empty, `.`, and `..` segments and any string containing `\x00`, `\`, leading `/`, or drive prefix (and all non-strings); `_unsafe_manifest_field` inspects `("spec_path", "config_path", "artifact_path", "tdd_evidence_path")` skipping `None`, missing keys, and non-string values and returning `"tdd_evidence_path"` (field name) for an unsafe string, while `_verify` produces `CheckResult("manifest", False, "unsafe manifest path: tdd_evidence_path")` without calling `verify_run_manifest`; `"tdd_evidence_path"` is allowed in `_ALLOWED_FIELDS` |
| AC-5 | implementation complete | targeted tests and `ruff check .` run | new tests in `tests/test_evidence_manifest.py` and `tests/test_checks.py` verify AC-1..AC-4; existing `test_lens_evidence_signal.py` and `test_tdd_evidence.py` stay green; `docs/context/shared_kernel.md` and `docs/context/cli.md` document manifest path confinement and `tdd_evidence_path` |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/evidence.py`:
  - `_safe_relative_posix(value: str) -> Path | None`: returns `Path(*segments)` iff `value` is non-empty, contains no `\x00` or `\`, does not start with `/`, does not match `_DRIVE_RE` (`^[A-Za-z]:`), and every segment in `value.split("/")` is not in `{"", ".", ".."}`; otherwise `None`.
  - `_resolve_confined(base_resolved: Path, value: str) -> Path | None`: calls `_safe_relative_posix(value)`; if `None`, returns `None`; computes `resolved = (base_resolved / rel).resolve()` and returns `resolved` iff `resolved.is_relative_to(base_resolved)` (returning `None` on `OSError`, `RuntimeError`, or `ValueError`).
  - `hash_file(path: str | Path | None) -> str | None`: unchanged.
- `src/poseidon/checks.py`:
  - `_is_relative_posix(value: Any) -> bool`: rejects non-strings, empty string, `\x00`, `\`, leading `/`, `_DRIVE_PATTERN`, and any segment in `{"", ".", ".."}`.
  - `_ALLOWED_FIELDS`: adds `"tdd_evidence_path"`.
  - `_unsafe_manifest_field(manifest: dict[str, Any]) -> str | None`: checks `("spec_path", "config_path", "artifact_path", "tdd_evidence_path")` in order; ignores `None`, missing keys, and non-string values (`isinstance(value, str) and not _is_relative_posix(value)`), returning the first offending field name or `None`.
  - `_verify(checks: dict[str, Any], *, root: Path, spec_path: Path, manifest: dict[str, Any] | None, events: Iterable[dict[str, Any]] | None, include_manifest_check: bool = True) -> list[CheckResult]`: existing signature and declared-check evaluation unchanged.

### 3.2 Output contract / side effects

- `verify_run_manifest` first runs `_structural_problem` (so non-string path values are rejected before confinement), then resolves `base_resolved = Path(root).resolve()` inside its existing `try/except Exception` (returning `["invalid manifest: unexpected error: <exc>"]` on error), and checks each non-`None` string path among `("spec", "config", "artifact", "tdd_evidence")` with `_resolve_confined(base_resolved, path)`. On `None`, appends `f"invalid manifest: unsafe path: {name}"` and `continue`s (never calls `is_file()` or `hash_file()` on the unconfined path). `historical=True` already omits the four content `hash mismatch` entries (`spec`, `config`, `artifact`, `tdd_evidence`); only the stale docstring ("three") is updated to match existing US-030 behavior. All other problems remain reported and the function never raises.
- `historical_changes` resolves `base_resolved = Path(root).resolve()` and skips any non-string or field where `_resolve_confined` returns `None`; never raises (returns `[]` on error).
- `_unsafe_manifest_field` returns the offending field name (e.g. `"tdd_evidence_path"`) or `None`; when `manifest is not None and include_manifest_check`, `checks._verify` reports `CheckResult("manifest", False, f"unsafe manifest path: {unsafe}")` and skips `verify_run_manifest` when `unsafe is not None` (declared checks still evaluate normally and `include_manifest_check=False` suppresses only the synthetic `manifest` result as before).
- `docs/context/shared_kernel.md` and `docs/context/cli.md` reflect US-036.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `verify_run_manifest` rejects absolute, drive-prefixed, backslash, NUL (`\x00`), empty-segment (`a//b`), dot-segment (`a/./b`), and `..` paths across all four fields (`spec`, `config`, `artifact`, `tdd_evidence`) with exact `"invalid manifest: unsafe path: <name>"`, including with `historical=True` |
| T-2 | AC-1 | unit | `verify_run_manifest` rejects symlink escaping `root` for `spec_path`/`tdd_evidence_path` (skipped gracefully if OS lacks symlink privilege) without hashing outside `root`, and never raises on invalid `root`/OS errors |
| T-3 | AC-2 | unit | `historical_changes` skips unsafe and symlink-escaping paths without calling `is_file()`/`hash_file()` on unconfined targets, reports changed confined files in fixed order, and returns `[]` on OS errors |
| T-4 | AC-3 | unit | `hash_file` continues returning target SHA-256 for a symlink to a regular file |
| T-5 | AC-4 | unit | `checks._is_relative_posix` rejects `a//b`, `a/./b`, `.`, `""`, `..`, `\`, `/abs`, `C:/x`, embedded `\x00`, and non-strings; `_unsafe_manifest_field` returns `"tdd_evidence_path"` and `_verify` emits `CheckResult("manifest", False, "unsafe manifest path: tdd_evidence_path")` without calling `verify_run_manifest`; `load_checks` accepts `tdd_evidence_path` |
| T-6 | AC-5 | unit | `docs/context/shared_kernel.md` and `docs/context/cli.md` mention `US-036` and `tdd_evidence_path`; `test_lens_evidence_signal.py`, `test_tdd_evidence.py`, and `ruff check .` pass |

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

- `us_id`: US-036
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
