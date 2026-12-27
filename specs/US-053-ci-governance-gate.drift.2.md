---
drift: control
version: 0.1.0
spec_id: US-053
spec_version_checked: 0.1.1
audit_report: specs/US-053-ci-governance-gate.audit.2.md
drift_round: 2
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
checked_at: 2026-12-27
checked_by: 05-drift-control
---

# DRIFT CONTROL: US-053 — Offline Deterministic CI/PR Governance Gate (`poseidon ci check`)

## 1. Gate Check

| Gate | Requirement | Status |
|------|-------------|--------|
| Spec status | `observed` ∈ {`implemented`, `observed`} | PASS |
| Goldfish audit | `specs/US-053-ci-governance-gate.audit.2.md` exists, `effective_verdict: audited` | PASS |
| Observation notes | Section 6 non-empty + `specs/US-053-ci-governance-gate.observation.md` (`effective_verdict: approved`) | PASS |
| Code scope | Declared `write_scope` (8 files) matches `git status` / `git diff --stat` | PASS |

## 2. Declared Code Scope

Base: `HEAD` (`182664d`) working-tree diff + untracked files in declared `write_scope` (8 files):

- `src/poseidon/ci_check.py` (new, 245 lines)
- `src/poseidon/main.py` (modified, +52 lines: L27–L31, L221–L267)
- `docs/harness-contract.md` (modified, +4 lines: L191–L194)
- `docs/usage.md` (modified, +3 lines: L63–L65)
- `docs/es/usage.md` (modified, +3 lines: L63–L65)
- `docs/pt/usage.md` (modified, +3 lines: L63–L65)
- `docs/context/cli.md` (modified, 52 lines total)
- `tests/test_ci_check.py` (new, 547 lines)

## 3. Forward Traceability (Spec → Code & Tests)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test (`Test ID` / function) | Verdict |
|----|------------------------------|-----------------------------|---------|
| AC-1 | `src/poseidon/ci_check.py:137-145,155-231`, `src/poseidon/main.py:249-266` | T-1 (`test_t1_ci_check_passes_certified_specs_and_json_contract`) | `match` |
| AC-2 | `src/poseidon/ci_check.py:61-145,217-231`, `src/poseidon/main.py:239-266` | T-2 (`test_t2_ci_check_fails_with_ordered_violations_and_drifted_accepted_flag`) | `match` |
| AC-3 | `src/poseidon/ci_check.py:37-58,155-207`, `src/poseidon/main.py:255-266` | T-3 (`test_t3_ci_check_exit_2_errors_in_json_and_human_modes`) | `match` |
| AC-4 | `src/poseidon/ci_check.py:1-35`, `src/poseidon/main.py:248-266` | T-4 (`test_t4_ci_check_cli_human_mode_isolation_readonly_and_us052_live`) | `match` |
| AC-5 | `docs/harness-contract.md:191-194`, `docs/{,es/,pt/}usage.md:63-65`, `docs/context/cli.md:7,10,31,52` | T-5 (`test_t5_ci_check_docs_and_context_budget_markers`) | `match` |

### 3.2 Interface Contracts (§3.1 & §3.2)

| Contract Item | Implementation (`file:line`) | Verdict |
|---------------|------------------------------|---------|
| Module exports (`__all__`, `CI_EXIT_PASS/FAIL/ERROR`, `evaluate_ci_check`, `render_ci_check_json`) | `src/poseidon/ci_check.py:23-35,148-245` | `match` |
| Import isolation (stdlib + `status`/`checks` only; no `core`/`litellm`/`opentelemetry`) | `src/poseidon/ci_check.py:1-21` | `match` |
| Single `--spec` confinement & static exit-2 error mapping (`invalid-spec-path`, `spec-not-found`, `spec-invalid`) | `src/poseidon/ci_check.py:155-174` | `match` |
| Workspace `specs/` discovery (`os.lstat`, case-insensitive sort, `no-specs-found`, `invalid-specs-dir`) | `src/poseidon/ci_check.py:175-207` | `match` |
| Per-entry governance & sidecar `.checks.yaml` checks (symlink fail-closed, ordered violations, 7-key entries) | `src/poseidon/ci_check.py:61-145` | `match` |
| Canonical 7-key JSON envelope & deterministic renderer (`indent=2, sort_keys=True` + `\n`) | `src/poseidon/ci_check.py:42-58,219-245` | `match` |
| Typer `ci` sub-app + `ci check` CLI (`--spec`, `--json`, `--allow-drifted-accepted`, UTF-8, human `PASS`/`FAIL` & `stderr`) | `src/poseidon/main.py:221-267` | `match` |
| Documentation markers & `docs/context/cli.md` ≤ 5500 chars | `docs/harness-contract.md:192`, `docs/{,es/,pt/}usage.md:64`, `docs/context/cli.md:10,31` | `match` |

*Note:* In `src/poseidon/ci_check.py:160-173`, `spec-outside-workspace` from `resolve_confined_spec` is mapped to `invalid-spec-path` (reusing `build_status_error_payload`'s static detail) and non-`.spec.md` files return `spec-invalid` (`"spec file must end with .spec.md"`), reconciling §3.1 with AC-3's exact 5-code error enum without modifying out-of-scope `status.py`.

## 4. Backward Traceability (Code → Spec)

| File in Scope | Spec Anchor | Verdict |
|---------------|-------------|---------|
| `src/poseidon/ci_check.py` | §3.1, §3.2 (public API + private helpers `_error_payload`, `_evaluate_sidecar`, `_evaluate_entry`) | `justified` |
| `src/poseidon/main.py` (L27–L31, L221–L267) | §3.1 (`ci_app`, `ci_check_command`) | `justified` |
| `docs/harness-contract.md` (L191–L194) | AC-5, §3.2 | `justified` |
| `docs/usage.md` (L63–L65) | AC-5, §3.2 | `justified` |
| `docs/es/usage.md` (L63–L65) | AC-5, §3.2 | `justified` |
| `docs/pt/usage.md` (L63–L65) | AC-5, §3.2 | `justified` |
| `docs/context/cli.md` (L7, L10, L31, L52) | AC-5, §3.2 | `justified` |

## 5. Test Traceability

| Test Function (`tests/test_ci_check.py`) | Mapped AC | Assertions Verified | Verdict |
|------------------------------------------|-----------|---------------------|---------|
| `test_t1_ci_check_passes_certified_specs_and_json_contract` (L153–L209) | AC-1 | Exit 0, exact 7-key envelope & spec items, sort order, sidecar pass/skipped, CLI `--json` & `--spec`, empty stderr, no ANSI | `match` |
| `test_t2_ci_check_fails_with_ordered_violations_and_drifted_accepted_flag` (L215–L349) | AC-2 | Exit 1, ordered violation codes, symlinked spec & sidecar, `drifted-accepted` default fail vs `--allow-drifted-accepted` pass | `match` |
| `test_t3_ci_check_exit_2_errors_in_json_and_human_modes` (L355–L434) | AC-3 | Exit 2 for all 5 static error codes in `--json` and human CLI modes, static details without path leaks | `match` |
| `test_t4_ci_check_cli_human_mode_isolation_readonly_and_us052_live` (L440–L526) | AC-4 | `_configure_utf8_output`, human `PASS`/`FAIL`, zero writes/network/subprocesses, clean import isolation, live `US-052` check | `match` |
| `test_t5_ci_check_docs_and_context_budget_markers` (L532–L547) | AC-5 | `"poseidon ci check"` in 4 docs, `"ci check"` & `"US-053"` in `docs/context/cli.md` ≤ 5500 chars | `match` |

Test helpers (`_write_certified_spec`, `_snapshot_tree`, `_patch_symlink_lstat`) support T-1..T-4; zero orphan, overloaded, or disabled tests.

## 6. Observation Traceability (§6 ODD)

| §6 Observation | Coverage | Approval on Record | Verdict |
|----------------|----------|--------------------|---------|
| Real `.venv\Scripts\poseidon.exe ci check --spec specs/US-052-mcp-stdio-server.spec.md --json` (exit `0`, 7-key `ok: true`, empty `stderr`) | Covered by `T-4` (L489–L499) | `specs/US-053-ci-governance-gate.observation.md` (`effective_verdict: approved`, `observed_by: Navigator`, `2026-12-27`) | `match` |

## 7. Findings

### 7.1 Blocking Findings (0)

None.

### 7.2 Non-Blocking Notes (0)

None.

## 8. Navigator Overrides

None.

## 9. Verdict

- Blocking findings (`B`): `0`
- Overridden findings (`O`): `0`
- Unaddressed blocking findings (`A = B - O`): `0`
- **Effective verdict:** `no-drift`
