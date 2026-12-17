---
effective_verdict: no-drift
spec_id: US-022
spec_version_audited: 0.1.0
audit_path: specs/US-022-ci-reproducible.audit.1.md
drift_round: 1
generated_at: 2026-12-16
generated_by: 05-drift-control
code_scope:
  base_sha: "bce94ec"
  type: files
  files:
    - .github/workflows/ci.yml
    - tests/test_ci_workflow.py
    - CONTRIBUTING.md
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# Drift Report: US-022 — Reproducible CI matrix and wheel smoke

## 1. Gates (G1–G12)

| Gate | Criterion | Result | Evidence |
|------|-----------|--------|----------|
| G1 | `spec.status` ∈ {`implemented`, `observed`} at load | ✅ PASS | Spec frontmatter: `status: implemented` |
| G2 | Audit `effective_verdict: audited` | ✅ PASS | `specs/US-022-ci-reproducible.audit.1.md` frontmatter: `effective_verdict: audited` |
| G3 | `spec.goldfish_audit` points to existing file | ✅ PASS | Audit file exists at declared path |
| G4 | Code scope declared and Navigator-approved | ✅ PASS | Scope provided in invocation: 3 files, base `bce94ec` |
| G5 | Every AC in §2 appears in forward traceability | ✅ PASS | All 6 ACs mapped in §2 below |
| G6 | Every production file appears in backward traceability | ✅ PASS | Both production files (ci.yml, CONTRIBUTING.md) anchored in §3 |
| G7 | Every test appears in test traceability | ✅ PASS | All 5 tests (T-1..T-5) mapped in §4 |
| G8 | Every finding has category, location, one-sentence body | ✅ PASS | No findings (zero findings) |
| G9 | Verdict computed mechanically from §7 and §8 counts | ✅ PASS | B=0, O=0, A=0 → `no-drift` per verdict table |
| G10 | Spec metadata updated per verdict table | ✅ PASS | §8 specifies `status: certified`, `drift_report:` path |
| G11 | No file outside `specs/` and spec metadata modified | ✅ PASS | Report only writes to `specs/US-022.drift.1.md` and spec frontmatter |
| G12 | Report body ≤ 250 lines | ✅ PASS | Report is ~120 lines |

## 2. Forward Traceability: Spec → Code & Test

| AC | Spec Location | Implementation (file:lines) | Test (Test ID) | Test Asserts AC Observable | Verdict |
|----|---------------|----------------------------|----------------|----------------------------|---------|
| AC-1 | §2 row 1 | `.github/workflows/ci.yml:1-15` (triggers, permissions, concurrency, job ids, timeouts) | T-1 `test_t1_workflow_contract` | Yes: asserts `on`, permissions, concurrency, jobs `lint`/`test`/`package`, timeouts | **match** |
| AC-2 | §2 row 2 | `.github/workflows/ci.yml:17-39` (lint job: ubuntu-latest, Python 3.12, `uv lock --check`, `uv sync --locked --extra dev`, `uv run ruff check .`) | T-2 `test_t2_lint_job_contract` | Yes: asserts runner, Python version, all three commands present | **match** |
| AC-3 | §2 row 3 | `.github/workflows/ci.yml:41-67` (test job: matrix os/python, fail-fast false, runs-on `${{ matrix.os }}`, locked sync, pytest, import/version smoke) | T-3 `test_t3_test_matrix_and_steps_contract` | Yes: asserts matrix, fail-fast, runs-on, locked sync, pytest command, smoke step | **match** |
| AC-4 | §2 row 4 | `.github/workflows/ci.yml:69-96` (package job: ubuntu-latest, Python 3.12, wheel build, fresh venv wheel-only install, dual version smoke vs pyproject.toml) | T-4 `test_t4_package_wheel_smoke_contract` | Yes: asserts wheel build, fresh venv, no `--extra`/editable, both console script and module version, dynamic version from pyproject | **match** |
| AC-5 | §2 row 5 | `.github/workflows/ci.yml` (guardrails: no secrets, no LLM tokens, no coverage, no release.yml, only checkout@v4/setup-uv@v5) | T-5 `test_t5_guardrails_and_contributing_docs` | Yes: regex asserts no `secrets.`, no LLM/model tokens, no coverage/codecov, no release.yml, only allowed actions | **match** |
| AC-6 | §2 row 6 | `CONTRIBUTING.md:39-47` (new CI section: lint, test matrix, package, `--locked`, no stale `227`) | T-5 `test_t5_guardrails_and_contributing_docs` | Yes: asserts CONTRIBUTING.md lacks `227`, contains lint/package/windows/ubuntu/3.10/3.13/--locked/wheel keywords | **match** |

**All 6 ACs: implementation exists, test exists, test asserts the AC's observable result → `match`.**

## 3. Backward Traceability: Code → Spec

| Production File | Scope Anchor (Spec Section) | Justification |
|-----------------|----------------------------|---------------|
| `.github/workflows/ci.yml` | §3.1 Input contract; §2 AC-1, AC-2, AC-3, AC-4, AC-5 | Every job and step maps to declared ACs; guardrails map to AC-5 |
| `CONTRIBUTING.md` | §3.1 Input contract; §2 AC-6 | New CI section documents all three jobs and matrix per AC-6 |

**No production file in scope lacks a spec anchor. `tests/test_ci_workflow.py` is a test file — not subject to backward check per protocol.**

## 4. Test Traceability (T-1..T-5 → ACs)

| Test ID | Test Name | Maps to AC(s) | Classification | Notes |
|---------|-----------|---------------|----------------|-------|
| T-1 | `test_t1_workflow_contract` | AC-1 | **match** | Single AC, asserts AC-1 observables |
| T-2 | `test_t2_lint_job_contract` | AC-2 | **match** | Single AC, asserts AC-2 observables |
| T-3 | `test_t3_test_matrix_and_steps_contract` | AC-3 | **match** | Single AC, asserts AC-3 observables |
| T-4 | `test_t4_package_wheel_smoke_contract` | AC-4 | **match** | Single AC, asserts AC-4 observables |
| T-5 | `test_t5_guardrails_and_contributing_docs` | AC-5, AC-6 | **match** | Covers two ACs by spec design (§4 test plan); both asserted in one test function; consistent with spec intent, no drift |

**No ORPHAN, OVERLOADED (by spec design), or DISABLED tests. All 5 tests trace to declared ACs.**

## 5. Observation Traceability

**Not applicable.** Spec `status: implemented` (no Phase 3 observation). Section 6 of spec is empty. No observations to trace.

## 6. Findings Summary

| Finding ID | Category | Location | One-Sentence Description | Blocking | Override |
|------------|----------|----------|--------------------------|----------|----------|
| *(none)* | — | — | — | — | — |

**Counts:** `findings_blocking: 0`, `findings_overridden: 0`, `findings_unaddressed: 0`

## 7. Verdict

- **B** (blocking findings) = 0
- **O** (overridden findings) = 0
- **A** = B − O = 0
- **OBSERVATION_BLOCKED** = false (no Phase 3)

Per verdict table: **B = 0 → `no-drift`** → new spec status: **`certified`**.

## 8. Spec Metadata Update (to be applied)

| Field | Current Value | New Value |
|-------|---------------|-----------|
| `status` | `implemented` | `certified` |
| `drift_report` | `pending` | `specs/US-022-ci-reproducible.drift.1.md` |

## 9. Handoff

✅ Drift certified: `specs/US-022-ci-reproducible.drift.1.md` (0 blocking).
📁 Spec status: **certified**. Report: `specs/US-022-ci-reproducible.drift.1.md`.
🎉 Keel Nav flow complete for US-022. The artifact is certified.