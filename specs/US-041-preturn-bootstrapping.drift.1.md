---
audit: drift
version: 0.1.0
spec_id: US-041
spec_version_audited: 0.1.0
drift_round: 1
verdict: drifted
effective_verdict: drifted
findings_blocking: 3
findings_overridden: 0
findings_unaddressed: 3
audited_at: 2026-12-24
audited_by: 05-drift-control
---

# DRIFT CONTROL REPORT: US-041 — Pre-turn Bootstrapping (Phase 1b & Phase 4)

## 1. Gate Check

| Check | Result | Evidence |
|-------|--------|----------|
| `spec.status` ∈ {`implemented`, `observed`} | PASS | `specs/US-041-preturn-bootstrapping.spec.md` (`status: implemented`) |
| Audit `effective_verdict: audited` | PASS | `specs/US-041-preturn-bootstrapping.audit.2.md` (`effective_verdict: audited`) |
| `spec.goldfish_audit` exists | PASS | `specs/US-041-preturn-bootstrapping.audit.2.md` |
| Section 6 non-empty if `observed` | N/A | `spec.status` is `implemented` |
| `code_scope` established | PASS | Spec `write_scope` (6 files), matched against `git diff --stat HEAD` (`1609649`) + untracked test file |

## 2. Code Scope

Base commit: `1609649` (`git diff --stat HEAD` + untracked `tests/test_preturn_bootstrapping.py`). Declared `write_scope` (6 files, exact match):

- `src/poseidon/goldfish_contract.py` (modified)
- `src/poseidon/core.py` (modified)
- `src/poseidon/prompt_builder.py` (modified)
- `tests/test_preturn_bootstrapping.py` (added)
- `docs/context/orchestrator.md` (modified)
- `docs/context/prompt.md` (modified)

`tests/test_prompt_builder.py` and `tests/test_goldfish_contract.py` remain untouched per AC-5.

## 3. Forward Check (Spec → Code & Tests)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test (`Test ID` / function) | Verdict | Notes |
|----|------------------------------|-----------------------------|---------|-------|
| AC-1 | `src/poseidon/core.py:682-701` | T-1 (`test_t1_explicit_context_preserved_and_other_phases_pass_none`) | `TEST_DRIFT` | Implementation matches; test only exercises Phase `0` (`spec_path=None`) and never runs Phases `1a`, `2`, or `3` without `context_path` (B1). |
| AC-2 | `src/poseidon/goldfish_contract.py:15-25`, `src/poseidon/core.py:695-699,1066-1123` | T-2 (`test_t2_goldfish_bootstrapping_loads_confined_docs_and_audit_round`) | `TEST_DRIFT` | Implementation matches; test asserts ordering/isolation/round but never tests rejecting symlinks or escaping paths (B2). |
| AC-3 | `src/poseidon/core.py:96,695-701,1066-1095,1125-1210` | T-3 (`test_t3_drift_bootstrapping_loads_audit_report_and_bounded_write_scope`) | `TEST_DRIFT` | Implementation matches; test asserts cap/overflow/exclusions/`InputValidationError` but never tests skipping symlinks or rejecting unconfined `goldfish_audit` paths (B3). |
| AC-4 | `src/poseidon/prompt_builder.py:128-136` | T-4 (`test_t4_prompt_builder_includes_preloaded_line_only_when_applicable`, `test_t4_prompt_builder_omits_preloaded_line_for_other_phases`) | `match` | Exact line emitted inside `POSEIDON ARTIFACT OWNERSHIP` only when `artifact_path` is set, `phase_kind in {"goldfish", "drift"}`, and `context` is non-blank. |
| AC-5 | `docs/context/orchestrator.md:24,31,70`, `docs/context/prompt.md:8,39` | T-5 (`test_t5_context_docs_document_us041_bootstrapping`) | `match` | Both context docs document all required US-041 details and US-029 clarification; existing test suites are unchanged. |

### 3.2 Interface Contracts

| Contract (§3) | Implementation (`file:line`) | Verdict |
|---------------|------------------------------|---------|
| `goldfish_contract.CONTEXT_DOC_PATTERN` in `__all__` and `_CONTEXT_DOC_PATTERN` alias | `src/poseidon/goldfish_contract.py:15-25` | `match` |
| `core.MAX_BOOTSTRAPPED_SCOPE_FILES = 25` | `src/poseidon/core.py:96` | `match` |
| `PhaseRunner._bootstrap_goldfish_context(self, spec_file, specification, context_file) -> str` | `src/poseidon/core.py:1097-1123` | `match` |
| `PhaseRunner._bootstrap_drift_context(self, spec_file, context_file) -> str` | `src/poseidon/core.py:1125-1210` | `match` |
| Confinement, no symlink traversal, safe skipping, read-only `parse_write_scope` without enabling `scope_gate` | `src/poseidon/core.py:1066-1095,1148-1208` | `match` |
| `PromptBuilder.build_messages` signature unchanged; conditional ownership line | `src/poseidon/prompt_builder.py:72-84,128-136` | `match` |
| Read-only bootstrapping (no file writes or spec/artifact mutation) | `src/poseidon/core.py:695-701,1066-1210` | `match` |
| Context docs (`docs/context/orchestrator.md`, `docs/context/prompt.md`) | `docs/context/orchestrator.md:24,31,70`, `docs/context/prompt.md:8,39` | `match` |

## 4. Backward Check (Code → Spec)

| Production File | Changed Symbols / Regions | Spec Anchor | Verdict |
|-----------------|---------------------------|-------------|---------|
| `src/poseidon/goldfish_contract.py` | `__all__`, `CONTEXT_DOC_PATTERN`, `_CONTEXT_DOC_PATTERN` (`L15-L25`) | AC-2, §3.1 | `match` |
| `src/poseidon/core.py` | `fnmatch`/`CONTEXT_DOC_PATTERN`/`EXCLUDED_DIRS` imports, `MAX_BOOTSTRAPPED_SCOPE_FILES` (`L96`), `_run_phase` dispatch (`L695-L701`), `_bootstrap_goldfish_context` (`L1097-L1123`), `_bootstrap_drift_context` (`L1125-L1210`), `_read_confined_file` (`L1066-L1095`, private confinement helper derived from §3.1) | AC-1, AC-2, AC-3, §3.1, §3.2 | `match` |
| `src/poseidon/prompt_builder.py` | Pre-loaded context instruction in `PromptBuilder.build_messages` (`L128-L136`) | AC-4, §3.1, §3.2 | `match` |
| `docs/context/orchestrator.md` | US-029 clarification (`L24`), US-041 summary (`L31`), Last updated (`L70`) | AC-5, §3.2 | `match` |
| `docs/context/prompt.md` | US-041 instruction note (`L8`), Last updated (`L39`) | AC-5, §3.2 | `match` |

## 5. Test Traceability

| Test (`tests/test_preturn_bootstrapping.py`) | Line | Mapped AC | Verdict |
|----------------------------------------------|------|-----------|---------|
| `test_t1_explicit_context_preserved_and_other_phases_pass_none` | L55-L134 | AC-1 | `TEST_DRIFT` (weaker: omits Phases `1a`, `2`, `3`) |
| `test_t2_goldfish_bootstrapping_loads_confined_docs_and_audit_round` | L139-L209 | AC-2 | `TEST_DRIFT` (weaker: omits symlink and escaping-path rejection) |
| `test_t3_drift_bootstrapping_loads_audit_report_and_bounded_write_scope` | L214-L314 | AC-3 | `TEST_DRIFT` (weaker: omits symlink skipping and unconfined `goldfish_audit` rejection) |
| `test_t4_prompt_builder_includes_preloaded_line_only_when_applicable` | L320-L362 | AC-4 | `match` |
| `test_t4_prompt_builder_omits_preloaded_line_for_other_phases` | L365-L377 | AC-4 | `match` |
| `test_t5_context_docs_document_us041_bootstrapping` | L382-L405 | AC-5 | `match` |

## 6. Observation Traceability

Not applicable (`spec.status` is `implemented`; Phase 3 observation was not required).

## 7. Findings

### 7.1 Blocking Findings (3)

| ID | Category | Location | Finding |
|----|----------|----------|---------|
| B1 | `TEST_DRIFT` | `tests/test_preturn_bootstrapping.py:127-134` | `test_t1_explicit_context_preserved_and_other_phases_pass_none` only verifies `context=None` for Phase `0` (`spec_path=None`) and omits assertions for Phases `1a`, `2`, and `3` required by AC-1 and T-1. |
| B2 | `TEST_DRIFT` | `tests/test_preturn_bootstrapping.py:139-209` | `test_t2_goldfish_bootstrapping_loads_confined_docs_and_audit_round` never asserts rejection of symlinks or escaping paths in `docs/context/*.md` references as required by AC-2 and T-2. |
| B3 | `TEST_DRIFT` | `tests/test_preturn_bootstrapping.py:214-314` | `test_t3_drift_bootstrapping_loads_audit_report_and_bounded_write_scope` never asserts skipping symlinks during the `write_scope` inventory walk or rejecting an unconfined `goldfish_audit` path as required by AC-3 and T-3. |

## 8. Navigator Overrides

None.

## 9. Verdict Computation

- Blocking findings (`B`): `3`
- Overridden findings (`O`): `0`
- Unaddressed blocking findings (`A = B - O`): `3`
- Computed `effective_verdict`: **`drifted`** (`B > 0` and `A > 0`)
