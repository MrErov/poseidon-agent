---
effective_verdict: no-drift
spec_id: US-012
spec_version_audited: 0.10.0
audit_path: specs/US-012-evidence-manifest.audit.9.md
drift_round: 1
generated_at: 2026-12-12
generated_by: 05-drift-control
code_scope:
  type: files
  base_sha: d0e61fc
  files:
    - src/poseidon/evidence.py
    - src/poseidon/utils.py
    - src/poseidon/core.py
    - tests/test_evidence_manifest.py
    - docs/context/shared_kernel.md
    - docs/context/orchestrator.md
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# DRIFT CONTROL REPORT: US-012 — Run Evidence Manifest (SHA-256)

## 1. Verdict

**Verdict:** `no-drift`

| Counter | Value |
|---------|-------|
| Blocking drift findings | 0 |
| Warning drift findings | 0 |
| Info drift findings | 4 |
| Navigator overrides | 0 |
| Spec version audited | 0.10.0 |
| Code scope audited | files from `d0e61fc` |

Spec v0.10.0, audit v9 (`effective_verdict: audited` via O1–O6). The report is
read-only: no code, test or spec body was modified.

---

## 2. Code scope

**Method:** explicit-list

```
Files: 6

src/poseidon/evidence.py
src/poseidon/utils.py
src/poseidon/core.py
tests/test_evidence_manifest.py
docs/context/shared_kernel.md
docs/context/orchestrator.md
```

`src/poseidon/config_manager.py` is an unchanged declared consumer: `core.py`
uses its existing `ConfigManager.config_path` and `ConfigManager.load()` API.
It is outside the changed-file scope and was not modified.

---

## 3. Gates (G1–G12)

| Gate | Criterion | Status | Evidence |
|------|-----------|--------|----------|
| G1 | Spec status ∈ {implemented, observed} at load | PASS | `status: implemented` |
| G2 | Audit `effective_verdict: audited` | PASS | Audit v9 with O1–O6 |
| G3 | Code scope declared | PASS | 6 files, `base_sha: d0e61fc` |
| G4 | Every AC appears in forward traceability | PASS | §4.1 covers AC-1…AC-7 |
| G5 | Every production file appears in backward traceability | PASS | §5 covers 3 production files |
| G6 | Every test appears in test traceability | PASS | §6 covers T-1…T-10 |
| G7 | Every finding has category, location and body | PASS | §7 blocking/warning empty; 4 info |
| G8 | Verdict computed from §7 and §8 counts | PASS | B=0, O=0, A=0 → no-drift |
| G9 | Spec metadata updated per verdict table | PASS | `status: certified`, `drift_report` set |
| G10 | Only `specs/` and spec metadata modified | PASS | Drift report + two frontmatter fields |
| G11 | Report body ≤ 250 lines | PASS | 219 lines |
| G12 | No fix proposed, no code/test modified | PASS | Read-only analysis |

---

## 4. Spec → Code traceability

### 4.1 Acceptance criteria

| AC | Spec clause | Implemented in | Test | Verdict |
|----|-------------|----------------|------|---------|
| AC-1 | Pure schema-v1 builder with exactly 22 fields, separate input/current spec hashes, nulls, `ValueError` on missing/wrong-type keys | `evidence.py:93-161` | T-1 | match |
| AC-2 | Streaming SHA-256 for regular files and file symlinks; `None` for every other path or `OSError`; never raises | `evidence.py:35-54` | T-2 | match |
| AC-3 | Canonical ordered chain `(count, head)`, initial 64 zeros, JSONL-only advancement, resettable snapshot | `evidence.py:56-66`; `utils.py:49,57-58,88-89,97-103,236-249`; `core.py:472` | T-3, T-10 | match |
| AC-4 | Manifest after metrics/flush and before cleanup/notify; success hashes; JSONL chain or 0/zeros when disabled | `core.py:169-187,265-312,441-498,671`; `evidence.py:164-199` | T-4, T-9 | match |
| AC-5 | Failure and preflight-block manifests with `status: error`, original `error_type`, artifact null or preserved | `core.py:188-264,287-312,441-498` | T-5, T-6 | match |
| AC-6 | Structural failure → one `invalid manifest`; otherwise one problem per file hash/count/head; never raises | `evidence.py:206-298` | T-7 | match |
| AC-7 | Writer failure → one `error` mentioning the manifest, unchanged result/artifact, terminal steps still run | `core.py:492-498` | T-8 | match |

### 4.2 Interface contracts

| Contract (§3) | Implemented in | Matches? |
|---------------|----------------|----------|
| `hash_file(path) -> str \| None` | `evidence.py:35-54` | yes |
| `build_run_manifest(*, ...) -> dict` | `evidence.py:93-161` | yes |
| `write_run_manifest(manifest, evidence_dir=None) -> Path` | `evidence.py:164-199` | yes |
| `verify_run_manifest(manifest, *, root=Path("."), events=None) -> list[str]` | `evidence.py:255-298` | yes |
| `hash_event_chain(events) -> tuple[int, str]` | `evidence.py:56-66` | yes |
| `event_chain_snapshot() -> tuple[int, str]` | `utils.py:101-103` | yes |
| Builder requires six context keys + `phase` + `outcome.status/error_type`; extra context keys ignored | `evidence.py:69-118` | yes |
| `created_at` defaults to UTC `%Y-%m-%dT%H:%M:%SZ` | `evidence.py:135-136` | yes |
| Input-time `spec_input_hash`; manifest-time `spec_hash`/`artifact_hash`; config hash at load | `core.py:179-187,441-498` | yes |
| Caller resolves paths against run-start `get_working_dir()`; manifest stores POSIX-relative paths | `core.py:170,417-429,455-471` | yes |
| Writer `run_id` regex, temp file in same directory, `os.replace`, temp removed on failure | `evidence.py:168-199` | yes |
| Verifier order: schema_version → kind → hash_algorithm → required types; first failure wins | `evidence.py:206-252` | yes |
| Verifier file checks: null+null skipped, non-null path + null hash = missing, hash mismatch | `evidence.py:267-282` | yes |
| Verifier validates `spec_input_hash` shape but does not re-hash it | `evidence.py:241-246` | yes |
| Events are caller-filtered dicts in file order; verifier recomputes count/head | `evidence.py:284-295` | yes |
| Chain recurrence, initial head, JSONL-only advancement, reset, `parent_span_id` event-only | `utils.py:49,57-58,88-89,97-103,236-249` | yes |
| JSONL appends serialized by `_LOG_LOCK`; UTF-8 with `ensure_ascii=False` | `utils.py:236-249` | yes |
| Run context set before config load/preflight | `core.py:174,194,205` | yes |
| Terminal order metrics → flush → manifest → cleanup → notify | `core.py:265-312` | yes |
| Write failure logs one `error` with class-name `error_type` and CLI `phase` | `core.py:492-498` | yes |
| Files UTF-8 JSON, sorted keys, 2-space indent, trailing newline under `.poseidon/evidence/<run_id>.json` | `evidence.py:174-199` | yes |
| No new event types/schema/config keys/dependencies; new API limited to evidence + `event_chain_snapshot` | `evidence.py:1-33`; `utils.py:984` | yes |

---

## 5. Code → Spec traceability

| File | Spec anchor | Justification | Verdict |
|------|-------------|---------------|---------|
| `src/poseidon/evidence.py` | §3.1–§3.2; AC-1/2/3/6 | Hashing, chain recurrence, builder, writer and verifier | justified |
| `src/poseidon/utils.py` | §3.1 `event_chain_snapshot`; §3.2 chain invariants | Thread-local chain state, JSONL-only advancement, reset, public snapshot | justified |
| `src/poseidon/core.py` | §3.1 hash timing; §3.2 terminal side effects; AC-4/5/7 | Path resolution, input/config hashing, terminal manifest write, failure isolation | justified |
| `tests/test_evidence_manifest.py` | §4 test plan | T-1…T-10 derived from the declared test plan | justified |
| `docs/context/shared_kernel.md` | §5 documentation sync | Evidence API, chain state and invariants | justified |
| `docs/context/orchestrator.md` | §5 documentation sync | Terminal order, manifest path and failure behavior | justified |

No production file lacks a spec anchor. `config_manager.py` was not modified;
its existing public API is the declared consumer surface.

---

## 6. Test → AC traceability

| Test ID | File | Maps to AC | Verdict |
|---------|------|------------|---------|
| T-1 `test_t1_builder_is_pure_and_exact` | `tests/test_evidence_manifest.py` | AC-1 | match |
| T-2 `test_t2_hash_file_regular_and_edge_cases` | `tests/test_evidence_manifest.py` | AC-2 | match |
| T-3 `test_t3_hash_event_chain_is_deterministic_and_tamper_sensitive` | `tests/test_evidence_manifest.py` | AC-3 | match |
| T-4 `test_t4_success_manifest_timing_hashes_and_chain` | `tests/test_evidence_manifest.py` | AC-4 | match |
| T-5 `test_t5_phase_failure_writes_error_manifest_and_propagates` | `tests/test_evidence_manifest.py` | AC-5 | match |
| T-6 `test_t6_preflight_block_writes_manifest_without_execution_events` | `tests/test_evidence_manifest.py` | AC-5 | match |
| T-7 `test_t7_verifier_clean_tampered_and_malformed` | `tests/test_evidence_manifest.py` | AC-6 | match |
| T-8 `test_t8_writer_failure_is_isolated_and_temp_files_are_cleaned` | `tests/test_evidence_manifest.py` | AC-7 | match |
| T-9 `test_t9_jsonl_disabled_manifest_has_empty_chain` (2 params) | `tests/test_evidence_manifest.py` | AC-4 | match |
| T-10 `test_t10_event_chain_snapshot_matches_journal_and_resets` | `tests/test_evidence_manifest.py` | AC-3 | match |

**No orphan tests:** every test maps to an AC. **No disabled tests:** 11/11
GREEN. Full suite: 674 passed, 9 skipped. `ruff check src tests` clean.

---

## 7. Observation traceability

**Not applicable** — the spec has no Section 6 and is a library increment
(hashing, builder, writer, verifier). Phase 3 was not executed; `status` was
`implemented`, not `observed`. This is documented here rather than pretending
a human observation occurred.

---

## 8. Drift findings

### 8.1 Blocking

None.

### 8.2 Warning

None.

### 8.3 Info

| ID | Category | Location | Finding |
|----|----------|----------|---------|
| I1 | CONTRACT | `evidence.py:56-66`, `utils.py:236-249` | The chain recurrence is implemented twice to keep `utils` private and avoid a shared-kernel dependency; T-3/T-10 cross-check both implementations. |
| I2 | SPEC | `core.py:180-187` | `config_path` is null when the effective config file is absent, consistent with AC-1's "null for absent paths/hashes"; when present it is stored POSIX-relative. |
| I3 | OBSERVATION | `.poseidon/archive/evidence/` | Dogfooding: the Phase 4 run wrote a manifest that verified `[]` before the Navigator normalized the raw tool-call draft; normalization intentionally invalidates that raw artifact hash, so the raw draft and manifest are archived together. |
| I4 | OBSERVATION | §7 | Phase 3 skipped by design (no Section 6); recorded as N/A, not as observation drift. |

---

## 9. Navigator overrides

None. The verdict is mechanical: B=0, O=0, A=0.

---

## 10. Certification

**Spec status after this report:** `certified`

**Statement:**

> The audit compared spec v0.10.0 against the six-file scope from `d0e61fc` on
> 2026-12-12. All seven acceptance criteria and every declared contract are
> implemented and covered by the test plan. There are zero blocking findings,
> zero overrides and zero unaddressed findings; the verdict is `no-drift`.

**Signature:**

```yaml
us_id: US-012
drift_report: 'specs/US-012-evidence-manifest.drift.1.md'
verdict: no-drift
certified_by: 05-drift-control
certified_at: 2026-12-12
spec_version: 0.10.0
```
