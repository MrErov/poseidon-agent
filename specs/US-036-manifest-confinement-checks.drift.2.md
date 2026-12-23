---
drift: control
version: 0.1.0
spec_id: US-036
spec_version_audited: 0.1.0
goldfish_audit: specs/US-036-manifest-confinement-checks.audit.4.md
drift_round: 2
audited_at: 2026-12-22
audited_by: 05-drift-control
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# DRIFT CONTROL: US-036 — Manifest Path Confinement and Declarative Checks

## 1. Verdict & Gate Summary

**Effective verdict:** `no-drift` (`B = 0`, `O = 0`, `A = 0`).

| Gate | Check | Result |
|------|-------|--------|
| Spec status | `status: implemented` in `specs/US-036-manifest-confinement-checks.spec.md` | PASS |
| Goldfish audit | `effective_verdict: audited` in `specs/US-036-manifest-confinement-checks.audit.4.md` (round 4) | PASS |
| Phase 3 observation | Not applicable (`status: implemented`) | N/A |
| Code scope | Declared via `spec.write_scope` and verified against `git diff 8ce1220 -- <write_scope>` | PASS |

## 2. Declared Code Scope

Base commit: `8ce1220` (`HEAD`). Scoped working-tree diff restricted to `spec.write_scope` (6 files; concurrent uncommitted files for sibling specs US-034/035/037/038 are excluded from scope):

- `src/poseidon/evidence.py`
- `src/poseidon/checks.py`
- `tests/test_evidence_manifest.py`
- `tests/test_checks.py`
- `docs/context/shared_kernel.md`
- `docs/context/cli.md`

## 3. Forward Traceability (Spec → Code)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test(s) | Verdict |
|----|------------------------------|---------|---------|
| AC-1 | `src/poseidon/evidence.py:45,383-464` (`_DRIVE_RE`, `_safe_relative_posix`, `_resolve_confined`, `verify_run_manifest`) | `test_us036_verify_run_manifest_rejects_unsafe_paths`, `test_us036_verify_run_manifest_rejects_symlink_escape`, `test_us036_verify_run_manifest_handles_root_resolve_error` (`T-1`, `T-2`) | `match` |
| AC-2 | `src/poseidon/evidence.py:383-408,467-492` (`_resolve_confined`, `historical_changes`) | `test_us036_historical_changes_skips_unsafe_and_keeps_valid_order` (`T-3`) | `match` |
| AC-3 | `src/poseidon/evidence.py:48-65` (`hash_file`, unchanged) | `test_us036_hash_file_follows_symlink_to_regular_file` (`T-4`) | `match` |
| AC-4 | `src/poseidon/checks.py:20,22-36,67-72,256-284` (`_DRIVE_PATTERN`, `_ALLOWED_FIELDS`, `_is_relative_posix`, `_unsafe_manifest_field`, `_verify`) | `test_us036_is_relative_posix_rejects_unsafe_segments`, `test_us036_unsafe_tdd_evidence_path_skips_verifier_and_field_allowed` (`T-5`) | `match` |
| AC-5 | `docs/context/shared_kernel.md:10-11,28,76`, `docs/context/cli.md:18,89` | `test_us036_context_docs_reflect_manifest_confinement` (`T-6`) | `match` |

### 3.2 Interface Contracts (§3.1 & §3.2)

| Contract | Implementation (`file:line`) | Verdict |
|----------|------------------------------|---------|
| `evidence._safe_relative_posix(value: str) -> Path \| None` | `src/poseidon/evidence.py:383-395` | `match` |
| `evidence._resolve_confined(base_resolved: Path, value: str) -> Path \| None` | `src/poseidon/evidence.py:398-408` | `match` |
| `evidence.hash_file(path: str \| Path \| None) -> str \| None` (unchanged) | `src/poseidon/evidence.py:48-65` | `match` |
| `evidence.verify_run_manifest` confinement, docstring update, non-raising contract | `src/poseidon/evidence.py:411-464` | `match` |
| `evidence.historical_changes` confinement, fixed order, non-raising contract | `src/poseidon/evidence.py:467-492` | `match` |
| `checks._is_relative_posix(value: Any) -> bool` | `src/poseidon/checks.py:67-72` | `match` |
| `checks._ALLOWED_FIELDS` adds only `"tdd_evidence_path"` (no `*_hash` fields) | `src/poseidon/checks.py:22-36` | `match` |
| `checks._unsafe_manifest_field(manifest: dict[str, Any]) -> str \| None` | `src/poseidon/checks.py:256-261` | `match` |
| `checks._verify` signature, unsafe short-circuit, `include_manifest_check` | `src/poseidon/checks.py:264-284` | `match` |
| Context docs reflect US-036 confinement and `tdd_evidence_path` | `docs/context/shared_kernel.md:10-11,28,76`; `docs/context/cli.md:18,89` | `match` |

## 4. Backward Traceability (Code → Spec)

| File in Scope | Changed Symbols / Regions | Spec Anchor | Verdict |
|---------------|---------------------------|-------------|---------|
| `src/poseidon/evidence.py` | `_safe_relative_posix` (`:383-395`), `_resolve_confined` (`:398-408`), `verify_run_manifest` (`:420-442`), `historical_changes` (`:476-486`) | AC-1, AC-2, §3.1, §3.2 | `match` |
| `src/poseidon/checks.py` | `_ALLOWED_FIELDS` (`:35`), `_is_relative_posix` (`:68,72`), `_unsafe_manifest_field` (`:257`) | AC-4, §3.1, §3.2 | `match` |
| `docs/context/shared_kernel.md` | `evidence.py` (`:10`), `checks.py` (`:11`), Public interface (`:28`), Last updated (`:76`) | AC-5, §3.2 (note: `:9` and `US-038` token on `:76` are concurrent working-tree edits from sibling spec US-038) | `match` |
| `docs/context/cli.md` | `US-013`/`US-036` bullet (`:18`), Last updated (`:89`) | AC-5, §3.2 | `match` |

## 5. Test Traceability

All US-036 tests added in the declared code scope (pre-existing US-012/US-013 tests in these files are unchanged):

| Test (`file:line`) | Mapped AC | Assertion Summary | Verdict |
|--------------------|-----------|-------------------|---------|
| `tests/test_evidence_manifest.py:668-717` `test_us036_verify_run_manifest_rejects_unsafe_paths` | AC-1 | Parametrizes all 4 fields, 9 unsafe path forms, and `historical` ∈ `{False, True}`; asserts `"invalid manifest: unsafe path: <name>"` and blocks `is_file`/`hash_file`. | `match` |
| `tests/test_evidence_manifest.py:720-756` `test_us036_verify_run_manifest_rejects_symlink_escape` | AC-1 | Parametrizes all 4 fields and `historical` ∈ `{False, True}` for root-escaping symlinks (graceful OS privilege skip per T-2); asserts `"invalid manifest: unsafe path: <name>"` and blocks `is_file`/`hash_file`. | `match` |
| `tests/test_evidence_manifest.py:828-834` `test_us036_verify_run_manifest_handles_root_resolve_error` | AC-1 | Patches `Path.resolve` to raise `OSError`; asserts exact `["invalid manifest: unexpected error: bad root"]`. | `match` |
| `tests/test_evidence_manifest.py:759-814` `test_us036_historical_changes_skips_unsafe_and_keeps_valid_order` | AC-2 | Asserts valid confined order `["spec", "artifact"]` with `is_file` spy restricted to confined targets, `[]` on `Path.resolve` `OSError`, and symlink-escape skip blocking `is_file`/`hash_file`. | `match` |
| `tests/test_evidence_manifest.py:817-825` `test_us036_hash_file_follows_symlink_to_regular_file` | AC-3 | Asserts `hash_file(link)` returns the target regular file's SHA-256 hex digest unchanged (graceful OS privilege skip). | `match` |
| `tests/test_checks.py:614-635` `test_us036_is_relative_posix_rejects_unsafe_segments` | AC-4 | Asserts `_is_relative_posix` returns `False` for `""`, `.`, `..`, `../`, `/./`, `//`, `\`, `/abs`, `C:/`, `\x00`, `None`, and `123`. | `match` |
| `tests/test_checks.py:638-679` `test_us036_unsafe_tdd_evidence_path_skips_verifier_and_field_allowed` | AC-4 | Asserts `load_checks` accepts `tdd_evidence_path`, `_unsafe_manifest_field` returns `"tdd_evidence_path"`, declared check passes, synthetic `manifest` fails with `"unsafe manifest path: tdd_evidence_path"`, and `verify_run_manifest` is not called. | `match` |
| `tests/test_checks.py:682-690` `test_us036_context_docs_reflect_manifest_confinement` | AC-5 | Asserts `docs/context/shared_kernel.md` and `docs/context/cli.md` both contain `"US-036"` and `"tdd_evidence_path"`. | `match` |

## 6. Observation Traceability

Not applicable (`spec.status: implemented`; Phase 3 observation was not required).

## 7. Findings

### 7.1 Blocking Findings (0)

None.

### 7.2 Non-Blocking Notes (2)

| ID | Category | Location | Note |
|----|----------|----------|------|
| N1 | INFO | `docs/context/shared_kernel.md:9,76` | Working-tree diff in this shared context file also includes a `US-038` bullet on line 9 and `US-038` date tag on line 76 belonging to concurrent uncommitted sibling spec `US-038`, not US-036 scope creep. |
| N2 | INFO | `tests/test_checks.py:638-679` | `_unsafe_manifest_field` tests exercise `None` (`config_path`) and non-string (`test_t5_null_artifact_fails_and_array_is_structural`) skipping, while missing-key skipping shares the identical `manifest.get(field)` path without a dedicated missing-key test case. |

## 8. Navigator Overrides

None (`O = 0`).

## 9. Mechanical Verdict Computation

- `B = 0` blocking findings
- `O = 0` valid Navigator overrides
- `A = B - O = 0` unaddressed blocking findings
- `OBSERVATION_BLOCKED`: false
- Result: `no-drift` (Poseidon applies the spec transition to `certified`)
