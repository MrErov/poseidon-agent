---
drift: control
version: 0.1.0
spec_id: US-035
spec_version: 0.1.0
audit_report: specs/US-035-state-machine-hardening.audit.1.md
drift_round: 1
verdict: drifted
effective_verdict: drifted
findings_blocking: 2
findings_overridden: 0
findings_unaddressed: 2
audited_at: 2026-12-22
audited_by: 05-drift-control
---

# DRIFT CONTROL REPORT: US-035 — SpecStateMachine hardening

## 1. Verdict & Gate Check

**Verdict:** `drifted` — `B = 2` blocking findings, `O = 0` overridden, `A = 2` unaddressed.

| Gate | Requirement | Status |
|------|-------------|--------|
| Spec status | `implemented` or `observed` | PASS (`implemented`) |
| Audit verdict | `effective_verdict: audited` | PASS (`specs/US-035-state-machine-hardening.audit.1.md`) |
| Section 6 (if observed) | Non-empty | N/A (`status: implemented`) |
| Code scope | Declared and bounded | PASS (3 files from spec `write_scope`, verified via `git diff` vs `8ce1220`) |

## 2. Code Scope

Base commit: `8ce1220` (`HEAD`; working tree contains uncommitted changes for US-035 alongside sibling uncommitted specs). Scope bounded strictly to spec `write_scope`:

- `src/poseidon/spec_state_machine.py` (modified)
- `tests/test_state_machine_hardening.py` (added)
- `docs/context/state_machine.md` (modified)

## 3. Forward Traceability (Spec -> Code)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test ID & function | Verdict |
|----|------------------------------|--------------------|---------|
| AC-1 | `src/poseidon/spec_state_machine.py:237-262` (`_atomic_write`) | T-1 (`test_t1_atomic_write_uses_mkstemp_and_leaves_no_temp`), T-2 (`test_t2_atomic_write_cleans_up_on_replace_error`, `test_t2_atomic_write_closes_fd_if_fdopen_fails`) | `match` |
| AC-2 | `src/poseidon/spec_state_machine.py:284-327,346-380` (`_split_value_and_comment`, `_unquote_scalar`, `_set_frontmatter_field`) | T-3 (`test_t3_set_frontmatter_field_ignores_nested_indented_keys`), T-4 (`test_t4_set_frontmatter_field_preserves_hash_in_quotes_and_comments`) | `match` |
| AC-3 | `src/poseidon/spec_state_machine.py:76-138,172-187,383-388` (`verify_audit_evidence`, `validate_gate`, `_display_path`) | T-5 (`test_t5_validate_gate_and_display_path_use_get_working_dir`) | `TEST_DRIFT` (B1) |
| AC-4 | `src/poseidon/spec_state_machine.py:215-235,330-343` (`transition`, `_get_top_level_field`) | T-6 (`test_t6_reaudit_resets_stale_drift_report_and_preserves_other_cases`) | `match` (see B2, N2) |
| AC-5 | `docs/context/state_machine.md:9-12,27-28,45,48` | T-6 (`test_t6_reaudit_resets_stale_drift_report_and_preserves_other_cases`) | `match` (see B2, N2) |

### 3.2 Interface Contracts

| Contract (§3.1 / §3.2) | Implementation (`file:line`) | Verdict |
|------------------------|------------------------------|---------|
| `_atomic_write(self, path: Path, content: str) -> None`: `mkstemp` in `path.parent`, UTF-8 write, `os.replace`, close `fd` on `fdopen` failure, unlink on error, wrap `OSError` as `ArtifactSaveError` | `src/poseidon/spec_state_machine.py:237-262` | `match` |
| `_set_frontmatter_field(cls, content, field, value, *, only_if=None) -> str`: column-0 `^` match, quote-aware ` #` comment split (`\\` / `''`), case-insensitive unquoted `only_if`, append when absent | `src/poseidon/spec_state_machine.py:284-327,346-380` | `match` |
| `validate_gate(self, spec_path, allowed_statuses) -> SpecStatus`: unchanged signature/messages, calls `verify_audit_evidence(Path(spec_path), root=get_working_dir(), today=date.today())` | `src/poseidon/spec_state_machine.py:172-187` | `match` |
| `_display_path(path: Path) -> str`: `path.relative_to(get_working_dir()).as_posix()` with `ValueError` fallback | `src/poseidon/spec_state_machine.py:383-388` | `match` |
| `verify_audit_evidence(spec_path, *, root=None, today=None) -> None`: signature, defaults (`Path.cwd()` / `date.today()`), and behavior unchanged | `src/poseidon/spec_state_machine.py:76-138` | `match` |
| `transition(..., SpecStatus.AUDITED, ...)`: resets non-`pending` top-level `drift_report` when `current != DRAFT` and `report_field != "drift_report"` in one `_atomic_write` | `src/poseidon/spec_state_machine.py:215-235,330-343` | `match` |
| `docs/context/state_machine.md` documents US-035 while keeping `US-031`, `verify_audit_evidence`, `historical` | `docs/context/state_machine.md:9-12,27-28,45,48` | `match` |

## 4. Backward Traceability (Code -> Spec)

| Production / Doc File | Changed Symbols / Regions | Spec Anchor | Verdict |
|-----------------------|---------------------------|-------------|---------|
| `src/poseidon/spec_state_machine.py` | `tempfile` import (`:7`), `_atomic_write` (`:237-262`) | AC-1, §3.1, §3.2 | `justified` |
| `src/poseidon/spec_state_machine.py` | `_split_value_and_comment` (`:284-320`), `_unquote_scalar` (`:323-327`), `_set_frontmatter_field` (`:346-380`) | AC-2, §3.1 (helpers derived from quote-safe comment & scalar contract) | `justified` |
| `src/poseidon/spec_state_machine.py` | `get_working_dir` import (`:31`), `validate_gate` (`:184-186`), `_display_path` (`:383-388`) | AC-3, §3.1 | `justified` |
| `src/poseidon/spec_state_machine.py` | `transition` reset block (`:219-224`), `_get_top_level_field` (`:330-343`) | AC-4, §3.2 (helper derived from column-0 top-level lookup) | `justified` |
| `src/poseidon/spec_state_machine.py` | `_EVIDENCE_REQUIRED_STATUSES` adding `"observed"` (`:33-35`) | Pre-existing uncommitted US-034 change in shared working tree (see N1) | `out-of-scope (US-034)` |
| `docs/context/state_machine.md` | US-035 bullet (`:11`), Dependencies (`:27-28`), Last updated (`:48`) | AC-5, §3.2 (`:10` and `US-034` tag on `:48` are pre-existing US-034) | `justified` |

## 5. Test Traceability (Tests -> Spec)

| Test Function (`tests/test_state_machine_hardening.py`) | Lines | Mapped AC | Verdict |
|---------------------------------------------------------|-------|-----------|---------|
| `test_t1_atomic_write_uses_mkstemp_and_leaves_no_temp` | 21-44 | AC-1 | `match` |
| `test_t2_atomic_write_cleans_up_on_replace_error` | 48-63 | AC-1 | `match` |
| `test_t2_atomic_write_closes_fd_if_fdopen_fails` | 66-85 | AC-1 | `match` |
| `test_t3_set_frontmatter_field_ignores_nested_indented_keys` | 89-108 | AC-2 | `match` |
| `test_t4_set_frontmatter_field_preserves_hash_in_quotes_and_comments` | 112-135 | AC-2 | `match` |
| `test_t5_validate_gate_and_display_path_use_get_working_dir` | 139-174 | AC-3 | `TEST_DRIFT` (B1: weaker assertion) |
| `test_t6_reaudit_resets_stale_drift_report_and_preserves_other_cases` | 178-257 | AC-4, AC-5 | `OVERLOADED` (`TEST_DRIFT`, B2) |

## 6. Observation Traceability

N/A — `spec.status` is `implemented` (Phase 3 not applicable).

## 7. Findings

### 7.1 Blocking Findings (2)

| ID | Category | Location | Finding |
|----|----------|----------|---------|
| B1 | `TEST_DRIFT` | `tests/test_state_machine_hardening.py:139-174` | `test_t5_validate_gate_and_display_path_use_get_working_dir` only checks that `verify_audit_evidence`'s `root` and `today` parameters are `KEYWORD_ONLY`, omitting any assertion that direct calls to `verify_audit_evidence(spec)` resolve `root=None` against `Path.cwd()` and `today=None` against `date.today()` as required by AC-3 and T-5. |
| B2 | `TEST_DRIFT` | `tests/test_state_machine_hardening.py:178-257` | `test_t6_reaudit_resets_stale_drift_report_and_preserves_other_cases` is overloaded across two acceptance criteria, asserting both AC-4 (`transition` re-audit `drift_report` reset) and AC-5 (`docs/context/state_machine.md` text) inside a single test function. |

### 7.2 Non-Blocking Observations (2)

| ID | Category | Location | Observation |
|----|----------|----------|-------------|
| N1 | INFO | `src/poseidon/spec_state_machine.py:33-35`, `docs/context/state_machine.md:10,48` | The `"observed"` entry in `_EVIDENCE_REQUIRED_STATUSES` and its `US-034` context bullet appear in `git diff HEAD` because US-034 is uncommitted in the same working tree and are outside US-035 scope. |
| N2 | INFO | `tests/test_state_machine_hardening.py:178-257` | `test_t6` does not assert the already-`pending` (case-insensitive) branch or single-`_atomic_write` count for AC-4, and AC-5's unnamed doc terms and external test/lint commands mirror Goldfish Audit 1 warnings W7 and W8. |

## 8. Navigator Overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|

None.
