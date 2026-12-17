---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-021
spec_version: 0.4.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: certified
goldfish_audit: specs/US-021-lens-evidence-signal.audit.4.md
drift_report: specs/US-021-lens-evidence-signal.drift.1.md
---

# SPEC: `US-021` — Historical evidence and Lens CI signal

---

## 1. [M] User Story

**As a** Navigator or CI maintainer,
**I want** `poseidon lens replay RUN_ID` to verify immutable historical evidence (structure, provenance, event chain), report post-run changes of mutable workspace files as historical, count only declared sidecar checks, and exit nonzero when evidence cannot be verified or a declared check fails,
**so that** normal spec lifecycle updates stop looking like tampering, `CHECKS` matches the sidecar, and CI gets a deterministic machine signal.

**Bounded context:** `cli` and `shared_kernel` (references: `docs/context/cli.md`, `docs/context/shared_kernel.md`).

**Explicit out of scope:**
- Changing the US-012 manifest schema, adding fields or snapshots, signatures/HMAC/PKI/WORM, or claiming tamper detection for mutable content.
- F5 Goldfish robustness; US-022 CI workflow; changes to `core.py`, prompts, artifacts, runners, journal, live mode or executor behavior.
- New CLI flags (`--strict`/`--json`), machine formats, auto-fix/retries/rewrites, changing US-013 reserved ids.
- Context doc updates; the Navigator updates `cli.md`/`shared_kernel.md` at certification, after Phase 2.

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | A manifest that is valid except that spec/config/artifact content hashes differ from the current workspace files, and a sibling sidecar whose declared checks all pass | `lens replay RUN_ID` | `EVIDENCE ok historical: <names>` with changed names in fixed order `spec, config, artifact`, then `CHECKS ok passed=N failed=0`; exit 0 |
| AC-2 | A manifest with a structural/schema problem, invalid `human_override`, missing file, missing hash or event-chain mismatch | `lens replay RUN_ID` | `EVIDENCE invalid: <detail>` using the current verifier strings; exit 1 |
| AC-3 | A manifest whose event chain is invalid and a sibling sidecar with 3 declared checks, all passing | `lens replay RUN_ID` | `EVIDENCE invalid: ...`, then `CHECKS ok passed=3 failed=0` (no synthetic result counted); exit 1 |
| AC-4 | Valid evidence and a sibling sidecar with 3 declared checks, 1 failing | `lens replay RUN_ID` | `FAIL <id>: <detail>` (or `FAIL <id>`), then `CHECKS failed passed=2 failed=1`; exit 1 |
| AC-5 | Valid evidence and no sibling sidecar | `lens replay RUN_ID` | `CHECKS missing`; exit 0 |
| AC-6 | Valid evidence and a malformed or unreadable sibling sidecar | `lens replay RUN_ID` | `CHECKS invalid: <detail>` where detail is the unchanged `ChecksError` string (e.g. `schema_version must be 1: 2`); exit 1 |
| AC-7 | No evidence manifest for the run | `lens replay RUN_ID` | `EVIDENCE missing`; exit 1 |

---

## 3. [M] Interface Contracts

### 3.1 Manifest verifier (`src/poseidon/evidence.py`)
`verify_run_manifest(manifest, *, root=Path("."), events=None, historical=False) -> list[str]` never raises. `historical=False` (default) is the current US-012 behavior exactly: structural and `human_override` problems; per name in `spec, config, artifact`, `missing file: <path>`, `missing hash: <name>`, `hash mismatch: <name>`; then `event count mismatch: expected N, got M` and `event chain head mismatch`. `historical=True` omits only the three `hash mismatch: <name>` results; every other problem and literal string is unchanged. `historical_changes(manifest, *, root=Path(".")) -> list[str]` is non-raising (read-only `hash_file` calls, no writes; each file is hashed once per call and the result reflects the bytes read during that call, so concurrent writers are outside the contract): for name in fixed order `spec, config, artifact`, append the name iff `manifest[f"{name}_path"]` is a string, `manifest[f"{name}_hash"]` is a 64-char lowercase hex string, `root / path` is a file, and `hash_file` differs. A non-dict/malformed manifest returns `[]` as a public defense for direct callers (T-1); §3.2 calls it only after a clean verification, so that path is not reached there. A missing file or missing hash is not a historical change (the verifier reports it). Both functions are exported in `__all__`.

### 3.2 Lens evidence (`src/poseidon/lens.py`)
`read_manifest(root, run_id, events, *, historical=False)` keeps its `(manifest | None, line)` return. Unreadable or non-object JSON -> `EVIDENCE invalid: manifest unreadable`. Otherwise it calls `verify_run_manifest(data, root=Path(root), events=events, historical=historical)`: problems -> `EVIDENCE invalid: <p1>; <p2>`; no problems and `historical_changes` non-empty -> `EVIDENCE ok historical: <n1>, <n2>` in fixed order; no problems and no changes -> `EVIDENCE ok`. `replay_report(root, run_id) -> ReplayReport`, a frozen dataclass with `lines: list[str]` and `exit_code: int`, first calls `read_run_events(root, run_id)` for the displayed events and skipped count, then `read_manifest(root, run_id, events, historical=True)` (no CLI flag), then `checks_lines(root, manifest, events)`, and builds the US-018 line order `RUN <id>`, event lines, EVIDENCE, CHECKS, `events=N skipped=M`; it sets the exit code per §3.4. `replay_lines(root, run_id) -> list[str]` returns `replay_report(...).lines` unchanged for existing callers. Replay performs zero writes.

### 3.3 Checks (`src/poseidon/checks.py` and Lens)
`verify_checks(checks, *, root, spec_path, manifest=None, events=None, include_manifest_check=True)` and its `_verify` helper gain the keyword. `True` (default) keeps current US-013 behavior: declared checks in sidecar order plus at most one synthetic `manifest` result when manifest verification fails. `False` evaluates the same declared checks but never appends the synthetic result; `manifest_field`/`manifest_artifact` still use the manifest, and an internal error still returns the single `checks` result. Lens `checks_lines` calls `verify_checks(..., include_manifest_check=False)`, so `CHECKS` counts only declared checks; `checks verify` in `main.py` calls `verify_checks` without the keyword, so it keeps `True` and its behavior is unchanged. `CHECKS skipped` when the manifest is None or `spec_path` fails the existing US-018 §3.5 guard (relative POSIX, no `.`/`..`, backslash, leading `/` or drive prefix). Only `spec_path` controls checks usability; unsafe `config_path`/`artifact_path` are reported by `EVIDENCE`, not by `CHECKS`. The guard is intentional and narrower than OS filenames because US-012 paths are relative POSIX; it is reachable with `EVIDENCE invalid` (an unsafe path yields `missing file`) and T-4 covers `../escape.spec.md`. `CHECKS missing` when the sidecar is absent; `CHECKS invalid: <detail>` where detail is `str(ChecksError)` unchanged; otherwise one `FAIL <id>: <detail>` per failed declared check in sidecar order (`FAIL <id>` when detail is empty), then `CHECKS ok passed=P failed=0` or `CHECKS failed passed=P failed=F` with P/F counting declared checks only.

### 3.4 CLI exit contract (`src/poseidon/main.py`)
`lens_replay` calls `replay_report(get_working_dir().resolve(), RUN_ID)`, prints `report.lines` to stdout and exits `report.exit_code`: 0 iff the EVIDENCE line is `EVIDENCE ok` or starts with `EVIDENCE ok historical: ` and no CHECKS line starts with `CHECKS failed` or `CHECKS invalid:`. `CHECKS ok|missing|skipped` do not by themselves fail the replay, but `EVIDENCE missing|invalid` always exits 1; `CHECKS failed|invalid` exits 1. Evidence/checks failures leave stderr empty; only `lens: <detail>` errors write stderr (exit 1), and wrong arity stays `lens: invalid arguments` (exit 1). `lens live` is unchanged. This supersedes the US-018 AC-3/AC-4 "never changes exit code" clauses.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1, AC-2 | unit | Historical verifier ignores spec/config/artifact content mismatches but still reports structural, missing file/hash, human_override and event-chain problems; default mode returns the exact current strings; `historical_changes` order, malformed direct input and missing-file edge cases |
| T-2 | AC-1, AC-2, AC-7 | unit | `read_manifest` exact lines: plain `EVIDENCE ok`, one/multiple historical names in fixed order, invalid, missing; zero writes |
| T-3 | AC-3 | unit | `include_manifest_check=False` omits the synthetic result; default `True` still appends it; invalid evidence plus a 3/3 sidecar gives `CHECKS ok passed=3 failed=0` and exit 1 |
| T-4 | AC-4, AC-5, AC-6 | integration | CLI exit matrix for failed check, missing sidecar, invalid sidecar and skipped checks, including a manifest with `spec_path: ../escape.spec.md`; exact stdout lines, empty stderr, contracted exit codes |
| T-5 | AC-1–AC-7 | e2e | `replay_lines` equals `replay_report.lines`, historical changes plus a passing sidecar yield EVIDENCE historical + CHECKS ok + exit 0, isolation imports and zero writes hold; migrate US-018 exit-code assertions preserving their output assertions; full suite green |

**Expected initial state:** all **RED** (`FAIL`).

---

## 5. [O] Dependencies and Risks

- **Depends on:** US-012 (`evidence.py`), US-013 (`checks.py`), US-018 (`lens.py`), US-020 (certified).
- **Main risk:** historical mode could hide real content tampering; **mitigation:** only the three content-hash mismatches are historical, structure/provenance/event chain stay strict, and sidecar `file_hash` remains the way to pin content.
- **Main risk:** the exit-code change breaks callers that expected 0; **mitigation:** AC-1–AC-7 pin the matrix and T-5 migrates US-018 assertions without weakening output checks.
- **Docs:** `docs/context/cli.md` and `shared_kernel.md` are updated by the Navigator at certification, after Phase 2; they are not a Phase 2 code deliverable.

---

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

us_id: US-021
spec_version: 0.4.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: draft
goldfish_audit: specs/US-021-lens-evidence-signal.audit.3.md
drift_report: pending
