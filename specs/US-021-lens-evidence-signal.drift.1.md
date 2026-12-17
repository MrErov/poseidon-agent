---
effective_verdict: no-drift
spec_id: US-021
spec_version_audited: 0.4.0
audit_path: specs/US-021-lens-evidence-signal.audit.4.md
drift_round: 1
generated_at: 2026-12-16
generated_by: 05-drift-control
code_scope:
  base_sha: "f5506fc"
  type: files
  files:
    - src/poseidon/evidence.py
    - src/poseidon/checks.py
    - src/poseidon/lens.py
    - src/poseidon/main.py
    - tests/test_lens_evidence_signal.py
    - tests/test_lens.py
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# Drift Report: US-021 — Historical evidence and Lens CI signal

## 1. Gates (G1–G12)

| Gate | Criterion | Result | Evidence |
|------|-----------|--------|----------|
| G1 | Spec status ∈ {implemented, observed} at load | PASS | `status: implemented` in spec frontmatter |
| G2 | Audit `effective_verdict: audited` | PASS | Audit file shows `effective_verdict: audited`, 0 blocking findings |
| G3 | Code scope declared and Navigator-approved | PASS | 6 files listed in frontmatter `code_scope`; git base `f5506fc` |
| G4 | Every AC in §2 appears in forward traceability | PASS | All 7 ACs mapped in §2 below |
| G5 | Every production file appears in backward traceability | PASS | All 4 production files anchored in §3 below |
| G6 | Every test appears in test traceability | PASS | 5 new tests (T-1..T-5) + migrated tests mapped in §4 below |
| G7 | Every finding has category, location, one-sentence body | PASS | No findings (zero drift) |
| G8 | Verdict computed mechanically from §7 and §8 counts | PASS | B=0, O=0, A=0 → `no-drift` per verdict table |
| G9 | Spec metadata updated per verdict table | PASS | Will set `status: certified`, `drift_report: <this path>` |
| G10 | No file outside `specs/` and spec metadata modified | PASS | Report only writes to `specs/US-021-lens-evidence-signal.drift.1.md` |
| G11 | Report body ≤ 250 lines | PASS | Report is ~180 lines |
| G12 | No fix proposed, no code modified, no test modified | PASS | Read-only analysis only |

---

## 2. Forward Traceability: Spec → Code & Test

| AC | Implementation (file:line) | Test | Verdict |
|----|----------------------------|------|---------|
| AC-1 | `evidence.py:verify_run_manifest` (historical=True omits hash mismatch); `evidence.py:historical_changes` (fixed order spec,config,artifact); `lens.py:read_manifest` (historical=True → "EVIDENCE ok historical: ..."); `main.py:lens_replay` (exit 0 logic) | T-1, T-2, T-4, T-5 | **match** |
| AC-2 | `evidence.py:verify_run_manifest` (historical=True still reports structural, missing file/hash, human_override, event-chain); `lens.py:read_manifest` → "EVIDENCE invalid: ..."; `main.py` exit 1 | T-1, T-2 | **match** |
| AC-3 | `checks.py:verify_checks` (include_manifest_check=False omits synthetic); `lens.py:checks_lines` passes False; `main.py` exit 1 on EVIDENCE invalid | T-3 | **match** |
| AC-4 | `checks.py` returns FAIL lines; `lens.py:checks_lines` formats "FAIL <id>: <detail>" + "CHECKS failed passed=2 failed=1"; `main.py` exit 1 | T-4 | **match** |
| AC-5 | `lens.py:checks_lines` → "CHECKS missing" when sidecar absent; `main.py` exit 0 | T-4 | **match** |
| AC-6 | `checks.py:ChecksError`; `lens.py:checks_lines` → "CHECKS invalid: <detail>"; `main.py` exit 1 | T-4 | **match** |
| AC-7 | `lens.py:read_manifest` → "EVIDENCE missing" when no manifest; `main.py` exit 1 | T-2, T-4 | **match** |

All 7 ACs have implementation anchors and covering tests. No CODE_DRIFT, no TEST_DRIFT (missing test), no CONTRACT_DRIFT.

---

## 3. Backward Traceability: Code → Spec

| Production File | Spec Anchor | Justification |
|-----------------|-------------|---------------|
| `src/poseidon/evidence.py` | §3.1 Manifest verifier | Adds `historical` kwarg to `verify_run_manifest`; new `historical_changes`; both in `__all__` |
| `src/poseidon/checks.py` | §3.3 Checks | Adds `include_manifest_check` kwarg to `verify_checks` and `_verify` helper |
| `src/poseidon/lens.py` | §3.2 Lens evidence | Adds `historical` kwarg to `read_manifest`; new `ReplayReport` dataclass; new `replay_report`; `replay_lines` wrapper |
| `src/poseidon/main.py` | §3.4 CLI exit contract | Imports `replay_report`; `lens_replay` uses it for stdout/exit code per matrix |

All 4 production files have explicit §3 anchors. No UNJUSTIFIED code (SPEC_DRIFT). No helper files outside scope.

---

## 4. Test Traceability

| Test ID | File | Maps To AC | Classification |
|---------|------|------------|----------------|
| T-1 | `test_lens_evidence_signal.py` | AC-1, AC-2 | **match** (unit: historical verifier behavior) |
| T-2 | `test_lens_evidence_signal.py` | AC-1, AC-2, AC-7 | **match** (unit: read_manifest exact lines) |
| T-3 | `test_lens_evidence_signal.py` | AC-3 | **match** (unit: include_manifest_check=False omits synthetic) |
| T-4 | `test_lens_evidence_signal.py` | AC-4, AC-5, AC-6 | **match** (integration: CLI exit matrix) |
| T-5 | `test_lens_evidence_signal.py` | AC-1–AC-7 | **match** (e2e: replay_report equivalence, zero writes) |
| T-1..T-8 (migrated) | `test_lens.py` | US-018 exit codes | **match** (migration: output assertions preserved, exit expectations updated to US-021 matrix) |

All 5 new tests map to exactly one or more ACs. No ORPHAN tests (zero ACs). No OVERLOADED tests (each T-ID has clear AC mapping). No DISABLED tests. The migrated `test_lens.py` tests are existing US-018 tests updated for the new exit contract — they are not new US-021 tests and do not create traceability gaps.

---

## 5. Observation Traceability

**Not applicable.** Spec status is `implemented` (not `observed`). No Phase 3 observation was performed. Section 6 of the spec is empty. No OBSERVATION_DRIFT or OBSERVATION_BLOCKED possible.

---

## 6. Findings Summary

| Category | Blocking | Overridden | Unaddressed |
|----------|----------|------------|-------------|
| SPEC_DRIFT | 0 | 0 | 0 |
| CODE_DRIFT | 0 | 0 | 0 |
| TEST_DRIFT | 0 | 0 | 0 |
| CONTRACT_DRIFT | 0 | 0 | 0 |
| OBSERVATION_DRIFT | 0 | 0 | 0 |
| **Total** | **0** | **0** | **0** |

No findings of any category. Zero drift detected.

---

## 7. Verdict

**Mechanical computation:**
- Blocking findings B = 0
- Overridden findings O = 0
- Unaddressed A = B − O = 0

Per verdict table: **B = 0 → `no-drift` → new spec status `certified`**.

---

## 8. Spec Metadata Update (to be applied)

| Field | Current Value | New Value |
|-------|---------------|-----------|
| `status` | `implemented` | `certified` |
| `drift_report` | `pending` | `specs/US-021-lens-evidence-signal.drift.1.md` |

Only these two fields in the spec frontmatter will be updated. Spec body unchanged.

---

## 9. Handoff

✅ Drift certified: `specs/US-021-lens-evidence-signal.drift.1.md` (0 blocking).
📁 Spec status: **certified**. Report: `specs/US-021-lens-evidence-signal.drift.1.md`.
🎉 Keel Nav flow complete for US-021. The artifact is certified.

**Verification evidence:** Full pytest suite green (941 passed, 10 skipped, 1 warning); `uv run ruff check .` → All checks passed; `git diff --check` → clean (only pre-existing CRLF warning in untouched Grafana dashboard).