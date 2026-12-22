---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-032
spec_version: 0.2.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-032-status-audit-evidence.audit.2.md
drift_report: specs/US-032-status-audit-evidence.drift.1.md
write_scope:
  - src/poseidon/status.py
  - src/poseidon/main.py
  - tests/test_status.py
  - docs/context/cli.md
  - docs/usage.md
  - docs/es/usage.md
  - docs/pt/usage.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_status.py'
---

## 1. [M] User Story

**As a** Poseidon operator
**I want** `poseidon status` to show whether each spec's audit evidence is valid (`ok`), absent (`missing`), or invalid (`invalid`)
**so that** a hand-edited or stale audit pointer is visible locally without running a phase

**Explicit out of scope:**
- Changes to `verify_audit_evidence`, `goldfish_contract.py`, `spec_state_machine.py`, gate statuses, transitions, `core.py`, `checks.py`, or `evidence.py`
- Changes to `main.py` beyond the `status` detail string, new CLI flags, config keys, hash fields, writes, network or model calls
- Demo behavior, README, CHANGELOG, assets, dependencies, or docs outside the four listed docs files

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `SpecInfo` in `poseidon.status` and `collect_spec_info(spec_path, root)` | called for any spec | `SpecInfo` has a new final field `audit_evidence: Literal["ok", "missing", "invalid"]` whose `__post_init__` raises `ValueError("invalid audit_evidence")` for any other value; `collect_spec_info` keeps its signature and read-only behavior and computes it by catching `Exception` (not `BaseException`) around unchanged `verify_audit_evidence(spec_path, root=root)`: `"ok"` when it returns, `"missing"` only when it raises a `GateError` whose message is exactly `GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: goldfish audit report not found`, otherwise `"invalid"`; verifier failures never propagate from `collect_spec_info` and nothing is written |
| AC-2 | a workspace with specs, config and optional audit evidence | `poseidon status` runs | each spec detail is exactly `{status} · audits={audit_rounds}/3 · drift={drift} · audit={audit_evidence}` (existing middle dot U+00B7 via unchanged `_configure_utf8_output()`); the existing `status · audits=N/3 · drift=...` prefix is preserved, empty-workspace placeholder and config-error exit 1 behavior are unchanged |
| AC-3 | specs with a valid historical `audited` report (`audited_at` other than today, all report checks passing and `effective_verdict: audited`), missing report (`goldfish_audit: pending` or nonexistent path), unsafe/traversal `goldfish_audit` path, wrong `.drift.` or non-positive audit-round filename, rejected or incoherent report, malformed spec metadata, or unreadable spec | `collect_spec_info` and `poseidon status` run | valid historical `audited` report gives `audit=ok`; missing report gives `audit=missing`; invalid metadata/path/round/report/effective verdict and unreadable/malformed specs give `audit=invalid`; status remains local/read-only with no writes, network, `PhaseRunner`, or heavy imports |
| AC-4 | implementation complete | verification runs | new tests cover AC-1..AC-3 in `tests/test_status.py`; `docs/context/cli.md`, `docs/usage.md`, `docs/es/usage.md`, and `docs/pt/usage.md` document audit values ok, missing and invalid; full `pytest -q` passes including docs guards, `ruff check .` passes, and no dependencies are added |

## 3. [M] Interface Contracts

### 3.1 Input contract

- Existing unchanged `verify_audit_evidence(spec_path: Path | str, *, root: Path | None = None, today: date | None = None) -> None` in `poseidon.spec_state_machine` is the single evidence validator; it does not gain parameters or change its checks, historical mode, or messages. Its contract is to raise `GateError` with the exact prefix `GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: ` for validation failures; the missing-report message is exactly `GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: goldfish audit report not found`, and other failures use the same prefix with a detail from the US-031 contract. Historical mode means the US-031 call to `validate_goldfish_report(..., historical=True)`: `audited_at` may be any valid ISO date (not only today), every other Goldfish report check remains enforced, and the report `effective_verdict` must be `"audited"`.
- Existing `collect_spec_info(spec_path: Path, root: Path) -> SpecInfo` in `poseidon.status` keeps its signature and resolves `root` as before. It calls `verify_audit_evidence(spec_path, root=root)` (no new `today` parameter, default `date.today()` in the verifier) and must not duplicate metadata, path, round, report-validation, or effective-verdict checks. It catches `Exception` (not `BaseException`): `isinstance(exc, GateError)` with `str(exc) == "GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: goldfish audit report not found"` maps to `"missing"`, and every other exception (other `GateError` messages, `PoseidonError`, `OSError` or unexpected `Exception` subclasses) maps to `"invalid"`, so verifier failures never escape `collect_spec_info`. Classification is independent of the spec's lifecycle `status` field.
- `SpecInfo` keeps frozen dataclass behavior and existing fields `path: str`, `status: str`, `audit_rounds: int`, `drift: str`, and adds final field `audit_evidence: Literal["ok", "missing", "invalid"]` (from `typing`); `__post_init__` raises `ValueError("invalid audit_evidence")` for any other value. `poseidon.status` imports only existing modules plus `verify_audit_evidence`, `GateError` and `Literal`; it must not import `poseidon.core`, `litellm`, or OpenTelemetry.

### 3.2 Output contract / side effects

- `status_command` in `poseidon.main` renders each discovered spec row with detail exactly `f"{info.status} · audits={info.audit_rounds}/3 · drift={info.drift} · audit={info.audit_evidence}"`, preserving the existing prefix and appending `audit=<value>`. The existing U+00B7 separator and `_configure_utf8_output()` behavior stay unchanged, with no ASCII fallback. No other status rows, output sections, placeholders, exit codes, or commands change.
- `collect_spec_info` and `poseidon status` are strictly local and read-only: no file writes, no network, no model/`PhaseRunner` use; unreadable or malformed specs keep existing `status`/`drift` fallbacks and yield `audit_evidence == "invalid"` without raising. No config keys, CLI flags, state transitions, gate behavior, demo behavior, `verify_audit_evidence` code, or `goldfish_contract.py` behavior change.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `collect_spec_info` returns `SpecInfo` with final field `audit_evidence`; valid historical report via `write_audit_report` gives `ok`, missing report gives `missing`, other validator failures and an injected unexpected `Exception` give `invalid`; constructing `SpecInfo` with another value raises `ValueError("invalid audit_evidence")`; `verify_audit_evidence` is called with `(spec_path, root=root)` and keeps its unchanged contract |
| T-2 | AC-2 | integration | CLI `poseidon status` output contains exact `status · audits=N/3 · drift=verdict · audit=<value>` for ok, missing and invalid with the old prefix preserved; empty workspace placeholder and invalid-config exit 1 behavior remain unchanged |
| T-3 | AC-3 | unit/integration | evidence matrix covers historical `audited` report (`audited_at` other than today), `goldfish_audit: pending`/nonexistent report, unsafe/traversal path, wrong `.drift.`/non-positive round filename, rejected/incoherent report, malformed spec metadata, and unreadable spec; status writes no files, uses no network or `PhaseRunner`, and keeps module import isolation |
| T-4 | AC-4 | integration | docs/context/cli.md, docs/usage.md, docs/es/usage.md, and docs/pt/usage.md document audit values ok, missing and invalid; full `pytest -q` including docs guards and `ruff check .` pass; no dependencies added |

**Expected initial state:** all **RED** (`FAIL`).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Section 1 has As-a/I-want/So-that format | [x] |
| G2 | Out-of-scope list is non-empty | [x] |
| G3 | 3-7 acceptance criteria, all testable | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Section 3 is complete with all required signatures | [x] |
| G6 | Total file <= max_lines (200) | [x] |
| G7 | No sections added or reordered | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-032
- `spec_version`: 0.2.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending