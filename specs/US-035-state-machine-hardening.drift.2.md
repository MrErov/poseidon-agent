---
report: drift-control
version: 0.1.0
spec_id: US-035
spec_version: 0.1.0
audit_report: specs/US-035-state-machine-hardening.audit.1.md
drift_round: 2
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
certified_at: 2026-12-22
certified_by: 05-drift-control
---

# DRIFT CONTROL REPORT: US-035 — SpecStateMachine hardening

## 1. Gate Check & Verdict

| Check | Result | Evidence |
|-------|--------|----------|
| `spec.status` in `{implemented, observed}` | PASS | `status: implemented` |
| Audit `effective_verdict: audited` | PASS | `specs/US-035-state-machine-hardening.audit.1.md` (`effective_verdict: audited`, 0 blocking) |
| `spec.goldfish_audit` exists | PASS | `specs/US-035-state-machine-hardening.audit.1.md` present |
| Section 6 non-empty if `observed` | N/A | `spec.status` is `implemented` |
| `code_scope` declared | PASS | Frontmatter `write_scope` (3 files) verified against `git diff HEAD` |

**Computed Verdict:** `no-drift` (`B = 0`, `O = 0`, `A = 0`).

## 2. Code Scope

Declared via `spec.write_scope` (against `HEAD` `8ce1220`):
- `src/poseidon/spec_state_machine.py` (production)
- `docs/context/state_machine.md` (context documentation)
- `tests/test_state_machine_hardening.py` (tests)

*Scope note:* The working tree also contains uncommitted changes from sibling stories US-034, US-036, US-037, and US-038 (outside US-035 scope). Within the scoped files, the `"observed"` entry in `_EVIDENCE_REQUIRED_STATUSES` (`src/poseidon/spec_state_machine.py:33-35`) and the `**US-034:**` bullet (`docs/context/state_machine.md:10`) belong to sibling US-034.

## 3. Forward Traceability (Spec -> Code & Tests)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test(s) | Assertion Check | Verdict |
|----|------------------------------|---------|-----------------|---------|
| AC-1 | `src/poseidon/spec_state_machine.py:237-263` (`_atomic_write`) | `test_t1_atomic_write_uses_mkstemp_and_leaves_no_temp`, `test_t2_atomic_write_cleans_up_on_replace_error`, `test_t2_atomic_write_closes_fd_if_fdopen_fails` | Verifies `mkstemp` hidden temp naming in `path.parent`, UTF-8 replacement, pre-existing `<path>.tmp` preservation, `os.replace`/`os.fdopen` `OSError` cleanup, `os.close(fd)`, and `ArtifactSaveError` | `match` |
| AC-2 | `src/poseidon/spec_state_machine.py:283-327,345-381` (`_split_value_and_comment`, `_unquote_scalar`, `_set_frontmatter_field`) | `test_t3_set_frontmatter_field_ignores_nested_indented_keys`, `test_t4_set_frontmatter_field_preserves_hash_in_quotes_and_comments` | Verifies column-0 matching, indented nested keys untouched, append when absent, `#` preserved inside single/double quotes (`\"`, `\\`, `''`) with `only_if` matching unquoted trimmed value, and trailing unquoted `# comment` preserved | `match` |
| AC-3 | `src/poseidon/spec_state_machine.py:31,76-143,172-187,383-388` (`validate_gate`, `_display_path`, `verify_audit_evidence`) | `test_t5_validate_gate_and_display_path_use_get_working_dir` | Verifies `validate_gate` and `_display_path` use `get_working_dir()` when `cwd` differs, while `verify_audit_evidence` retains keyword-only `root=None -> Path.cwd()` and `today=None -> date.today()` | `match` |
| AC-4 | `src/poseidon/spec_state_machine.py:189-235,329-343` (`transition`, `_get_top_level_field`) | `test_t6_reaudit_resets_stale_drift_report_and_preserves_other_cases` | Verifies `status`=`audited`, `goldfish_audit` updated, stale `drift_report` reset to `pending` in single `_atomic_write`; verifies `DRAFT`, absent, `PENDING` (case-insensitive), and `report_field="drift_report"` leave `drift_report` untouched | `match` |
| AC-5 | `docs/context/state_machine.md:9,11-12,23,27-28,45,48` | `test_t6_state_machine_doc_reflects_us035` | Doc covers hardened write, frontmatter update, `get_working_dir()`, and re-audit `drift_report` reset while keeping `US-031`, `verify_audit_evidence`, `historical`; test verifies `US-035`, `mkstemp`, `get_working_dir`, and all three preserved terms | `match` |

### 3.2 Interface Contracts

| Contract (§3) | Implementation (`file:line`) | Verdict |
|---------------|------------------------------|---------|
| `_atomic_write(self, path: Path, content: str) -> None`; `mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")`; closes `fd` on `fdopen` failure; unlinks temp; raises `ArtifactSaveError(f"Could not write atomically to {path}: {exc}")` on `OSError` | `src/poseidon/spec_state_machine.py:237-263` | `match` |
| `_set_frontmatter_field(cls, content, field, value, *, only_if=None) -> str`; column-0 regex `^{re.escape(field)}[ \t]*:[ \t]*` (`IGNORECASE \| MULTILINE`); quote-safe ` #` split (`\\` in `"..."`, `''` in `'...'`); `only_if` case-insensitive on unquoted stripped value; appends `{field}: {value}\n` if absent | `src/poseidon/spec_state_machine.py:283-327,345-381` | `match` |
| `validate_gate(self, spec_path: str \| None, allowed_statuses: set[str]) -> SpecStatus` unchanged signature/messages; calls `verify_audit_evidence(Path(spec_path), root=get_working_dir(), today=date.today())` | `src/poseidon/spec_state_machine.py:172-187` | `match` |
| `_display_path(path: Path) -> str` calls `path.relative_to(get_working_dir()).as_posix()`, falling back to `path.as_posix()` on `ValueError` | `src/poseidon/spec_state_machine.py:383-388` | `match` |
| `verify_audit_evidence(spec_path: Path \| str, *, root: Path \| None = None, today: date \| None = None) -> None` unchanged | `src/poseidon/spec_state_machine.py:76-143` | `match` |
| `transition(..., SpecStatus.AUDITED, ...)` resets existing non-`pending` top-level `drift_report` to `pending` when `current != SpecStatus.DRAFT` and `report_field != "drift_report"` in one `_atomic_write` | `src/poseidon/spec_state_machine.py:215-235,329-343` | `match` |
| `docs/context/state_machine.md` reflects US-035 and preserves US-031 terms | `docs/context/state_machine.md:9,11-12,23,27-28,45,48` | `match` |

## 4. Backward Traceability (Code -> Spec)

| File & Symbol / Change | Lines | Spec Anchor | Verdict |
|------------------------|-------|-------------|---------|
| `src/poseidon/spec_state_machine.py` (`import tempfile`) | L7 | AC-1, §3.2 | `match` |
| `src/poseidon/spec_state_machine.py` (`from poseidon.utils import get_working_dir`) | L31 | AC-3, §3.1 | `match` |
| `src/poseidon/spec_state_machine.py` (`_EVIDENCE_REQUIRED_STATUSES` `"observed"`) | L33-L35 | Sibling US-034 (pre-existing uncommitted change) | `out-of-scope (US-034)` |
| `src/poseidon/spec_state_machine.py` (`validate_gate`) | L184-L186 | AC-3, §3.1 | `match` |
| `src/poseidon/spec_state_machine.py` (`transition` re-audit reset) | L219-L224 | AC-4, §3.2 | `match` |
| `src/poseidon/spec_state_machine.py` (`_atomic_write`) | L237-L263 | AC-1, §3.1, §3.2 | `match` |
| `src/poseidon/spec_state_machine.py` (`_split_value_and_comment`, `_unquote_scalar`) | L283-L327 | AC-2, §3.1 (trivially inferable private helpers) | `match` |
| `src/poseidon/spec_state_machine.py` (`_get_top_level_field`) | L329-L343 | AC-4, §3.2 (trivially inferable private helper) | `match` |
| `src/poseidon/spec_state_machine.py` (`_set_frontmatter_field`) | L345-L381 | AC-2, §3.1 | `match` |
| `src/poseidon/spec_state_machine.py` (`_display_path`) | L383-L388 | AC-3, §3.1 | `match` |
| `docs/context/state_machine.md` (`**US-034:**` bullet) | L10 | Sibling US-034 (pre-existing uncommitted change) | `out-of-scope (US-034)` |
| `docs/context/state_machine.md` (`**US-035:**` bullet, Dependencies, Last updated) | L11,L27-L28,L48 | AC-5, §3.2 | `match` |

## 5. Test Traceability

| Test (`tests/test_state_machine_hardening.py`) | Lines | Mapped AC | Status | Verdict |
|------------------------------------------------|-------|-----------|--------|---------|
| `test_t1_atomic_write_uses_mkstemp_and_leaves_no_temp` | L20-L43 | AC-1 | Active | `match` |
| `test_t2_atomic_write_cleans_up_on_replace_error` | L47-L63 | AC-1 | Active | `match` |
| `test_t2_atomic_write_closes_fd_if_fdopen_fails` | L66-L85 | AC-1 | Active | `match` |
| `test_t3_set_frontmatter_field_ignores_nested_indented_keys` | L89-L107 | AC-2 | Active | `match` |
| `test_t4_set_frontmatter_field_preserves_hash_in_quotes_and_comments` | L111-L131 | AC-2 | Active | `match` |
| `test_t5_validate_gate_and_display_path_use_get_working_dir` | L135-L183 | AC-3 | Active | `match` |
| `test_t6_reaudit_resets_stale_drift_report_and_preserves_other_cases` | L187-L295 | AC-4 | Active | `match` |
| `test_t6_state_machine_doc_reflects_us035` | L298-L308 | AC-5 | Active | `match` |

All 8 test functions map 1-to-1 to a single AC; zero orphan, zero overloaded, zero disabled tests.

## 6. Observation Traceability

N/A — `spec.status` is `implemented`; Phase 3 observation does not apply to US-035.

## 7. Findings

### 7.1 Blocking Findings (0)

None.

### 7.2 Non-Blocking Notes (2)

- **N1** (`tests/test_state_machine_hardening.py:298-308`): `test_t6_state_machine_doc_reflects_us035` asserts `US-035`, `mkstemp`, `get_working_dir`, and the three preserved US-031 terms per §4 T-6 and Audit W7; manual inspection of `docs/context/state_machine.md:11` confirms all four US-035 behaviors are documented.
- **N2** (`src/poseidon/spec_state_machine.py:33-35`, `docs/context/state_machine.md:10`): Uncommitted sibling story US-034 accounts for `"observed"` in `_EVIDENCE_REQUIRED_STATUSES` and the `**US-034:**` documentation line in the shared working tree.

## 8. Navigator Overrides

None.

## 9. Quality Gates

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | `spec.status` was `implemented` or `observed` at load | PASS |
| G2 | Audit `effective_verdict: audited` | PASS |
| G3 | Code scope declared (§2) | PASS |
| G4 | Every AC in §2 appears in forward traceability (§3.1) | PASS |
| G5 | Every production file appears in backward traceability (§4) | PASS |
| G6 | Every test appears in test traceability (§5) | PASS |
| G7 | Every finding has category, location, one-sentence body | PASS |
| G8 | Verdict computed mechanically from §7 and §8 counts (`B=0, O=0, A=0`) | PASS |
| G9 | Report verdict computed per verdict table (`no-drift`) | PASS |
| G10 | Only the drift report is written; code, tests, and spec are untouched | PASS |
| G11 | Report body <= 250 lines | PASS |
| G12 | No fix proposed, no code modified, no test modified | PASS |
