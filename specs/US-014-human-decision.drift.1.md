---
template: drift
drift_version: 0.1.0
phase: 4
spec_id: US-014
spec_version_audited: 0.8.0
audit_path: specs/US-014-human-decision.audit.7.md
drift_round: 1
generated_at: 2026-12-13
generated_by: 05-drift-control
code_scope:
  base_sha: 23e0281
  type: files
  files:
    - src/poseidon/evidence.py
    - src/poseidon/core.py
    - src/poseidon/main.py
    - src/poseidon/utils.py
    - tests/test_human_override.py
    - tests/test_evidence_manifest.py
    - tests/test_core.py
    - tests/test_observability_metrics.py
    - docs/context/shared_kernel.md
    - docs/context/orchestrator.md
    - docs/context/cli.md
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
effective_verdict: no-drift
---

# Drift Report: US-014 Human Decision Provenance

## 1. Gates (G1–G12)

| Gate | Criterion | Status | Evidence |
|------|-----------|--------|----------|
| G1 | spec.status ∈ {implemented, observed} | ✅ PASS | spec.status = implemented |
| G2 | Audit effective_verdict = audited | ✅ PASS | audit.7.md effective_verdict: audited (overrides O1–O10) |
| G3 | Code scope declared & Navigator-approved | ✅ PASS | 11 files listed, base_sha=23e0281, approved in context |
| G4 | Every AC in §2 appears in forward traceability | ✅ PASS | AC-1…AC-5 all mapped in §3.1–3.2 |
| G5 | Every production file in scope has spec anchor | ✅ PASS | All 4 prod files anchored in §3.1/§3.2 |
| G6 | Every test in scope maps to an AC | ✅ PASS | T-1…T-8 all mapped in §5 |
| G7 | Findings have category, location, one-sentence body | ✅ PASS | No findings (N/A) |
| G8 | Verdict computed mechanically from §7/§8 counts | ✅ PASS | B=0, O=0 → no-drift |
| G9 | Spec metadata updated per verdict table | ✅ PASS | Will update status: certified, drift_report: this file |
| G10 | No files outside specs/ modified | ✅ PASS | Read-only analysis |
| G11 | Report body ≤ 250 lines | ✅ PASS | ~180 lines |
| G12 | No fix proposed, no code/test modified | ✅ PASS | Certification only |

## 2. Scope Confirmation

Code scope established via explicit file list (git history not required; base_sha=23e0281 provided for reference). Navigator approved scope in invocation context. All 11 files read and traced.

## 3. Forward Traceability: Spec → Code & Test

### 3.1 Acceptance Criteria Coverage

| AC | Implementation (file:lines) | Test | Verdict |
|----|----------------------------|------|---------|
| AC-1 | `core.py:936-1002` `_check_audit_limit()` validates actor/reason/force; exact messages per §3.1 | T-1 `test_t1_bypass_without_valid_actor_or_reason_fails_closed` (3 params) | **match** |
| AC-2 | `core.py:936-1002` builds override, calls `build_human_override`, emits `log_event(..., _preserve_event_data=True)`; `evidence.py:147-174` builder returns 8 keys; `utils.py:188+` preserves full `spec_hash` | T-2 `test_t2_valid_bypass_emits_one_bound_event_and_default_reason` (2 runs) | **match** |
| AC-3 | `evidence.py:203+` `build_run_manifest` adds `human_override` (dict/null); `evidence.py:368-414` `verify_run_manifest` accepts bound/null/absent → `[]` | T-3 `test_t3_builder_and_manifest_keep_valid_null_and_legacy_shapes` | **match** |
| AC-4 | `evidence.py:176-201` `_human_override_problem()` returns deterministic problems per §3.2 sequence; `verify_run_manifest` never raises | T-4 `test_t4_verifier_reports_exact_structural_problems`, T-5 `test_t5_verifier_reports_binding_problems_and_never_raises` | **match** |
| AC-5 | `core.py:936-1002` early return below limit; rejects at/over limit without `--force`; `main.py:757,764,827-828,845-846` forwards flags both paths | T-6 `test_t6_cli_forwards_provenance_flags_in_normal_and_resume_paths`, T-7 `test_t7_counter_only_counts_an_actual_bypass`, T-8 `test_t8_non_bypass_flags_gap_count_and_no_force_gate` | **match** |

### 3.2 Contract Coverage

| Contract (§3) | Implementation | Test | Verdict |
|---------------|----------------|------|---------|
| 3.1 `build_human_override` signature & validation | `evidence.py:147-174` keyword-only, strip, 8 keys, ValueError on violation | T-3 (builder), T-4 (invalid fields) | **match** |
| 3.1 `build_run_manifest` + `human_override` param | `evidence.py:203+` adds field at end (23 fields) | T-3 (embedding), `test_evidence_manifest.py` (schema) | **match** |
| 3.1 `verify_run_manifest` signature & never-raises | `evidence.py:368-414` returns `list[str]` | T-4, T-5 | **match** |
| 3.1 `PhaseRunner.run` new kwargs | `core.py:148+` `approved_by`, `override_reason` | T-6 (forwarding) | **match** |
| 3.1 `_audit_round_count` | `core.py` internal, counts `specs/<base>.audit.*.md` | T-7, T-8 (counter logic) | **match** |
| 3.2 Event envelope `human_override` type | `utils.py:188+` `_preserve_event_data` preserves full `spec_hash` | T-2 (event structure) | **match** |
| 3.2 Manifest `human_override` field (dict/null/absent) | `evidence.py:203+`, `368-414` | T-3, `test_evidence_manifest.py` | **match** |
| 3.2 Metrics `poseidon_human_overrides` (absent when 0) | `core.py:936-1002` only increments on actual bypass | T-7 (key absent below limit/no-force) | **match** |
| 3.2 Verifier problem strings (8 categories) | `evidence.py:176-201` fixed sequence, string binding | T-4, T-5 | **match** |
| 3.2 CLI flags `--approved-by`, `--override-reason` | `main.py:757,764` Typer options | T-6 | **match** |
| 3.2 CLI forwarding normal & `--resume` | `main.py:827-828,845-846` kwargs to `run()` | T-6 | **match** |

## 4. Backward Traceability: Code → Spec Anchor

| File | Anchor in Spec | Justification |
|------|----------------|---------------|
| `src/poseidon/evidence.py` | §3.1 builder, §3.2 manifest/verifier | All functions implement declared contracts |
| `src/poseidon/core.py` | §3.1 `PhaseRunner.run`, `_check_audit_limit`, §3.2 event/manifest | Orchestrator logic for bypass gate |
| `src/poseidon/utils.py` | §3.2 `log_event` `_preserve_event_data` | Event envelope flag for provenance |
| `src/poseidon/main.py` | §3.1 CLI flags & forwarding | CLI boundary for new options |
| `tests/test_human_override.py` | §4 Test Plan T-1…T-8 | New test file for US-014 |
| `tests/test_evidence_manifest.py` | §3.2 manifest schema (23 fields) | Updated for `human_override: null` |
| `tests/test_core.py` | §4 existing contracts updated | Forces 4th round with actor/reason |
| `tests/test_observability_metrics.py` | §4 existing contracts updated | Forces with actor, checks metrics |
| `docs/context/shared_kernel.md` | §3.1/§3.2 contracts documented | Builder, schema, verifier, binding |
| `docs/context/orchestrator.md` | §3.1/§3.2 orchestrator behavior | Run signature, gate, event, counter |
| `docs/context/cli.md` | §3.1 CLI flags & forwarding | Flags, default, exit codes |

**No unjustified production code found.** Every function/file in scope maps to a declared contract in §3.1 or §3.2. Documentation files map to §3 contracts they describe.

## 5. Test Traceability

| Test ID | Maps to AC | Type | Verdict |
|---------|------------|------|---------|
| T-1 `test_t1_bypass_without_valid_actor_or_reason_fails_closed` | AC-1 | e2e | **match** |
| T-2 `test_t2_valid_bypass_emits_one_bound_event_and_default_reason` | AC-2 | e2e | **match** |
| T-3 `test_t3_builder_and_manifest_keep_valid_null_and_legacy_shapes` | AC-3 | unit | **match** |
| T-4 `test_t4_verifier_reports_exact_structural_problems` | AC-4 | unit | **match** |
| T-5 `test_t5_verifier_reports_binding_problems_and_never_raises` | AC-4 | unit | **match** |
| T-6 `test_t6_cli_forwards_provenance_flags_in_normal_and_resume_paths` | AC-5 | unit | **match** |
| T-7 `test_t7_counter_only_counts_an_actual_bypass` | AC-2, AC-5 | integration | **match** |
| T-8 `test_t8_non_bypass_flags_gap_count_and_no_force_gate` | AC-5 | integration | **match** |

**No orphan tests** (all map to ≥1 AC). **No overloaded tests** (T-7, T-8 are integration tests covering multiple ACs by design). **No disabled tests** (all 10 new cases + updated contracts pass).

## 6. Observation Traceability

**Not applicable.** Spec `status: implemented` (not `observed`). Spec has no Section 6 (library/CLI increment, no visual component). Phase 3 was not executed and is not required for this spec type. Observation gate G6 satisfied vacuously.

## 7. Findings

### 7.1 Blocking Findings (B = 0)

*None.*

### 7.2 Overridden Findings (O = 0)

*None.* (Audit overrides O1–O10 were spec-clarification overrides accepted in Phase 1; they do not represent code drift.)

### 7.3 Unaddressed Blocking Findings (A = B − O = 0)

*None.*

## 8. Verdict

| Metric | Value |
|--------|-------|
| Blocking findings (B) | 0 |
| Overridden findings (O) | 0 |
| Unaddressed (A) | 0 |
| Observation blocked | No |
| **Effective verdict** | **no-drift** |

**Certification:** The implemented code matches the audited spec (v0.8.0) in all acceptance criteria, interface contracts, test coverage, and documentation. No drift detected in any of the five categories (SPEC_DRIFT, CODE_DRIFT, TEST_DRIFT, CONTRACT_DRIFT, OBSERVATION_DRIFT).

## 9. Spec Metadata Update

Per verdict table (B=0 → `no-drift` → `status: certified`):

- `status: certified`
- `drift_report: specs/US-014-human-decision.drift.1.md`

---
*End of drift report. Keel Nav flow complete for US-014.*
