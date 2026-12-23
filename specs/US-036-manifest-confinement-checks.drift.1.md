---
report: drift-control
version: 0.1.0
spec_id: US-036
spec_version: 0.1.0
spec_path: specs/US-036-manifest-confinement-checks.spec.md
audit_path: specs/US-036-manifest-confinement-checks.audit.2.md
drift_round: 1
audited_by: 05-drift-control
audited_at: 2026-12-22
findings_blocking: 5
findings_overridden: 0
findings_unaddressed: 5
verdict: drifted
effective_verdict: drifted
---

# DRIFT CONTROL REPORT: US-036 — Manifest confinement checks

## 1. Gate Verification

| Check | Result | Evidence |
|-------|--------|----------|
| `spec.status` ∈ {`implemented`, `observed`} | PASS | `status: implemented` in `specs/US-036-manifest-confinement-checks.spec.md` |
| Audit `effective_verdict: audited` | PASS | `effective_verdict: audited` in `specs/US-036-manifest-confinement-checks.audit.2.md` |
| `spec.goldfish_audit` points to existing file | PASS | `specs/US-036-manifest-confinement-checks.audit.2.md` exists |
| Phase 3 Section 6 (if `observed`) | N/A | Spec status is `implemented` (no Phase 3) |
| `code_scope` established | PASS | Spec frontmatter `write_scope` (6 files) against `git diff HEAD` (`8ce1220`) |

## 2. Code Scope

Declared from spec frontmatter `write_scope` and verified via `git diff HEAD` (`8ce1220`):
- `src/poseidon/evidence.py`
- `src/poseidon/checks.py`
- `tests/test_evidence_manifest.py`
- `tests/test_checks.py`
- `docs/context/shared_kernel.md`
- `docs/context/cli.md`

Note: The working tree also contains uncommitted sibling-story changes outside `write_scope` (including US-038 lines in `docs/context/shared_kernel.md:9,76`), which were excluded from US-036 attribution.

## 3. Forward Traceability (Spec → Code)

### 3.1 Acceptance Criteria

| AC | Implementation | Test(s) | Verdict | Notes |
|----|----------------|---------|---------|-------|
| AC-1 | `src/poseidon/evidence.py:383-466` | `tests/test_evidence_manifest.py:668-749,773-779` | CONTRACT_DRIFT | `_safe_relative_posix` and `_resolve_confined` deviate from §3.1 on `\x00` and `ValueError` (B1); AC-1 unsafe-path, symlink-escape, and root-resolve tests exist |
| AC-2 | `src/poseidon/evidence.py:469-492` | `tests/test_evidence_manifest.py:752-770` | TEST_DRIFT | Implementation matches, but test omits symlink escape, unconfined `is_file()`/`hash_file()` guard, multi-field order, and OS-error `[]` return (B3) |
| AC-3 | `src/poseidon/evidence.py:46-64` | *(none added)* | TEST_DRIFT | `hash_file` is unchanged, but no new US-036 test covers T-4/AC-3 (B4) |
| AC-4 | `src/poseidon/checks.py:35,67-72,256-284` | `tests/test_checks.py:615-660` | CONTRACT_DRIFT / TEST_DRIFT | `_is_relative_posix` adds undeclared `\x00` check (B2); test never exercises `_ALLOWED_FIELDS` via `load_checks`/`_validate_check` and omits `ok is False` assertion (B5) |
| AC-5 | `docs/context/shared_kernel.md:10-11,28,76`; `docs/context/cli.md:18,89` | `tests/test_evidence_manifest.py`; `tests/test_checks.py` | TEST_DRIFT | Context docs updated (also noting undeclared NUL rejection), but AC-5's requirement that new tests verify AC-1..AC-4 is unmet (B3, B4, B5) |

### 3.2 Interface Contracts (§3.1 & §3.2)

| Contract | Location | Verdict | Notes |
|----------|----------|---------|-------|
| `_safe_relative_posix(value: str) -> Path \| None` | `src/poseidon/evidence.py:383-395` | CONTRACT_DRIFT | Rejects `"\x00"` in addition to §3.1's `iff` condition (B1) |
| `_resolve_confined(base_resolved: Path, value: str) -> Path \| None` | `src/poseidon/evidence.py:398-408` | CONTRACT_DRIFT | Catches `ValueError` in addition to §3.1's `(OSError, RuntimeError)` (B1) |
| `hash_file(path: str \| Path \| None) -> str \| None` | `src/poseidon/evidence.py:46-64` | match | Unchanged; follows symlinks to regular files |
| `verify_run_manifest` confinement & docstring | `src/poseidon/evidence.py:411-466` | match | Runs `_structural_problem`, resolves `root`, confines 4 fields before `is_file()`/`hash_file()`, updates docstring to four |
| `historical_changes` confinement | `src/poseidon/evidence.py:469-492` | match | Resolves `root`, skips unconfined fields, preserves fixed order, returns `[]` on error |
| `checks._is_relative_posix(value: Any) -> bool` | `src/poseidon/checks.py:67-72` | CONTRACT_DRIFT | Rejects `"\x00"` beyond §3.1's declared predicate (B2) |
| `checks._ALLOWED_FIELDS` | `src/poseidon/checks.py:23-37` | match | Adds `"tdd_evidence_path"` without adding hash fields |
| `checks._unsafe_manifest_field` | `src/poseidon/checks.py:256-261` | match | Inspects `("spec_path", "config_path", "artifact_path", "tdd_evidence_path")` in order |
| `checks._verify` | `src/poseidon/checks.py:264-284` | match | Emits `CheckResult("manifest", False, f"unsafe manifest path: {unsafe}")` and skips `verify_run_manifest` |
| Context docs (`shared_kernel.md`, `cli.md`) | `docs/context/shared_kernel.md`, `docs/context/cli.md` | CONTRACT_DRIFT | Document US-036 confinement and `tdd_evidence_path`, plus undeclared NUL segment rejection (B2) |

## 4. Backward Traceability (Code → Spec)

| File | Changed Symbols / Sections | Spec Anchor | Verdict |
|------|----------------------------|-------------|---------|
| `src/poseidon/evidence.py` | `_safe_relative_posix`, `_resolve_confined`, `verify_run_manifest`, `historical_changes` | AC-1, AC-2, §3.1, §3.2 | CONTRACT_DRIFT (`\x00` check and `ValueError` catch lack spec anchor — B1) |
| `src/poseidon/checks.py` | `_ALLOWED_FIELDS`, `_is_relative_posix`, `_unsafe_manifest_field` | AC-4, §3.1, §3.2 | CONTRACT_DRIFT (`\x00` check lacks spec anchor — B2) |
| `docs/context/shared_kernel.md` | `evidence.py`, `checks.py`, Public interface, Last updated | AC-5, §3.2 | CONTRACT_DRIFT (documents undeclared NUL rejection — B2; lines 9, 76 also carry concurrent US-038 text) |
| `docs/context/cli.md` | US-013/US-036 bullet, Last updated | AC-5, §3.2 | CONTRACT_DRIFT (documents undeclared NUL rejection — B2) |

## 5. Test Traceability

Pre-existing US-012 (`test_t1`..`test_t10`) and US-013 (`test_t1`..`test_t8`) tests in both files are unchanged baseline tests outside the US-036 diff.

| Test | Location | Mapped AC / Plan ID | Verdict | Notes |
|------|----------|---------------------|---------|-------|
| `test_us036_verify_run_manifest_rejects_unsafe_paths` | `tests/test_evidence_manifest.py:668-714` | AC-1 (T-1) | match | Covers all 4 fields, `historical=False/True`, `hash_file` guard; also includes undeclared `\x00` case (B1) |
| `test_us036_verify_run_manifest_rejects_symlink_escape` | `tests/test_evidence_manifest.py:717-749` | AC-1 (T-2) | match | Covers `spec` and `tdd_evidence` symlink escape with `pytest.skip` fallback and `hash_file` guard |
| `test_us036_verify_run_manifest_handles_root_resolve_error` | `tests/test_evidence_manifest.py:773-779` | AC-1 (T-2) | match | Asserts `["invalid manifest: unexpected error: bad root"]` on `Path.resolve` `OSError` |
| `test_us036_historical_changes_skips_unsafe_and_keeps_valid_order` | `tests/test_evidence_manifest.py:752-770` | AC-2 (T-3) | TEST_DRIFT | Weak assertion: no symlink escape, no `is_file()`/`hash_file()` guard, single-element result `["spec"]`, no OS-error `[]` check (B3) |
| *(missing T-4 test)* | `tests/test_evidence_manifest.py` | AC-3 (T-4) | TEST_DRIFT | No new test added for `hash_file` symlink behavior (B4) |
| `test_us036_is_relative_posix_rejects_unsafe_segments` | `tests/test_checks.py:615-633` | AC-4 (T-5) | match | Covers all declared unsafe string forms; includes undeclared `\x00` case (B2) |
| `test_us036_unsafe_tdd_evidence_path_skips_verifier_and_field_allowed` | `tests/test_checks.py:636-660` | AC-4 (T-5) | TEST_DRIFT | Bypasses `load_checks`/`_ALLOWED_FIELDS` via `_run_checks` and omits `by_id["manifest"].ok is False` (B5) |

## 6. Observation Traceability

Not applicable: `spec.status` is `implemented` (Phase 3 not used for US-036).

## 7. Findings

### 7.1 Blocking Findings (5)

| ID | Category | Location | Finding |
|----|----------|----------|---------|
| B1 | CONTRACT_DRIFT | `src/poseidon/evidence.py:386,406` | `_safe_relative_posix` rejects `"\x00"` contrary to §3.1's `iff` definition and `_resolve_confined` catches `ValueError` in addition to §3.1's declared `(OSError, RuntimeError)`. |
| B2 | CONTRACT_DRIFT | `src/poseidon/checks.py:68` | `_is_relative_posix` rejects `"\x00"` (also documented in `docs/context/shared_kernel.md:11` and `docs/context/cli.md:18`), which is not declared in AC-4 or §3.1. |
| B3 | TEST_DRIFT | `tests/test_evidence_manifest.py:752-770` | `test_us036_historical_changes_skips_unsafe_and_keeps_valid_order` omits symlink-escape testing, does not verify `is_file()`/`hash_file()` non-invocation on unconfined targets, returns only `["spec"]` instead of verifying fixed order, and omits OS-error `[]` fallback required by AC-2/T-3. |
| B4 | TEST_DRIFT | `tests/test_evidence_manifest.py` | No new test verifies AC-3/T-4 (`hash_file` following symlinks to regular files) as required by AC-5, leaving only pre-existing US-012 `test_t2_hash_file_regular_and_edge_cases` which silently skips symlinks via `if link is not None:`. |
| B5 | TEST_DRIFT | `tests/test_checks.py:636-660` | `test_us036_unsafe_tdd_evidence_path_skips_verifier_and_field_allowed` invokes `_run_checks` (`verify_checks`) rather than `load_checks`/`_validate_check`, leaving `"tdd_evidence_path"` in `_ALLOWED_FIELDS` unexercised, and does not assert `by_id["manifest"].ok is False`. |

### 7.2 Non-Blocking Notes (3)

| ID | Category | Location | Note |
|----|----------|----------|------|
| I1 | TEST_DRIFT | `tests/test_evidence_manifest.py:668-749` | AC-1 tests patch `hash_file` but not `Path.is_file`, and the symlink-escape test only runs with default `historical=False`. |
| I2 | SPEC_DRIFT | `docs/context/shared_kernel.md:9,76` | Lines contain concurrent uncommitted US-038 documentation edits present in the shared dirty working tree outside US-036 scope. |
| I3 | TEST_DRIFT | `tests/test_checks.py:615-633` | `test_us036_is_relative_posix_rejects_unsafe_segments` exercises string inputs only and does not assert non-string rejection (`value: Any` in §3.1). |

## 8. Navigator Overrides

None.

## 9. Verdict Computation

- Blocking findings (`B`): `5` (`B1`, `B2`, `B3`, `B4`, `B5`)
- Valid Navigator overrides (`O`): `0`
- Unaddressed blocking findings (`A = B - O`): `5`
- Effective verdict: **`drifted`**
