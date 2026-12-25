# CONTEXT: state_machine

## Purpose
SpecStateMachine manages specification frontmatter, enforces valid state transitions, verifies Goldfish audit evidence before Phase 2, and performs atomic writes for specs and artifacts.

## Responsibilities
- Read spec status from YAML frontmatter (`status` field)
- Validate gate: block TDD phase unless spec status is `audited`, `approved`, or `implemented` (re-entry)
- **US-031:** for allowed `audited`/`approved`/`implemented` statuses, `validate_gate` calls `verify_audit_evidence` fail-closed before returning the status; an unsafe/missing/invalid `goldfish_audit` report raises `GateError` (`GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: ...`) with no completion call, no files written and spec bytes unchanged
- **US-034:** `_EVIDENCE_REQUIRED_STATUSES` includes `observed` so Phase 3 (`odd`, allowed `approved`/`implemented`) and Phase 4 (`drift`, allowed `implemented`/`observed`) also fail closed on missing/invalid audit evidence
- **US-035:** `validate_gate` and `_display_path` resolve their root via `get_working_dir()` (`verify_audit_evidence` keeps `Path.cwd()`/`date.today()` defaults and keyword-only parameters); `_atomic_write` uses `tempfile.mkstemp` in `path.parent` (closing `fd` and unlinking on error, wrapping `OSError` as `ArtifactSaveError`); `_set_frontmatter_field` matches column-0 top-level keys only and preserves `#` inside single/double quotes while preserving unquoted trailing `# comment`; `transition(..., SpecStatus.AUDITED)` resets an existing non-`pending` `drift_report` to `pending` when `current != SpecStatus.DRAFT` and `report_field != "drift_report"`
- Verify historical reports with `validate_goldfish_report(..., historical=True)` (skips only the `audited_at == today` check; `audited_at` must still be a valid date and every other check remains enforced)
- Perform atomic state transitions per `VALID_TRANSITIONS` map
- Update frontmatter fields (`status`, `goldfish_audit`, `drift_report`) preserving comments and formatting
- Atomic write via temp file + `os.replace`

## Public interface
- `SpecStateMachine(console)` — Constructor with optional Rich console
- `read_status(spec_path)` — Returns `SpecStatus` enum (defaults to DRAFT)
- `read_frontmatter_fields(spec_path)` — Returns all frontmatter fields as dict
- `verify_audit_evidence(spec_path, *, root=None, today=None)` — Read-only US-031 evidence check: validates spec `us_id`/`spec_version`/`goldfish_audit`, safe workspace-relative POSIX path inside `root.resolve()`, existing regular report file, `<name>.audit.<N>.md` round via `round_for_path` N>0, `validate_goldfish_report(..., historical=True)` and `effective_verdict == "audited"`; raises `GateError` with the exact evidence detail on failure
- `validate_gate(spec_path, allowed_statuses)` — Raises `GateError` if status not allowed or, for `audited`/`approved`/`implemented`, if audit evidence is invalid (US-031)
- `transition(spec_path, target_status, report_path, report_field)` — Atomic transition with optional report linking
- `_atomic_write(path, content)` — Internal atomic write helper

## Dependencies
- Internal: shared_kernel (types: SpecStatus, VALID_TRANSITIONS, _split_frontmatter, _STATUS_PATTERN; utils: `get_working_dir`), exceptions, artifacts (`round_for_path`), goldfish_contract (`validate_goldfish_report`)
- External: pyyaml, re, os, tempfile, pathlib, datetime

## Persistence / State
- Reads/writes `specs/<spec>.spec.md` and artifact files
- No in-memory state beyond console reference

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_core.py` (indirectly via PhaseRunner)
- Run: Via `poseidon run` phases that transition state (1b, 2, 3, 4)

## Gotchas / Observed tech debt
- Frontmatter parsing uses regex (`_split_frontmatter`, `_STATUS_PATTERN`) not a proper YAML parser for structure
- `_set_frontmatter_field` does string replacement with regex; preserves comments but fragile on edge cases
- `VALID_TRANSITIONS` covers all six `SpecStatus` values (`draft`, `audited`, `approved`, `implemented`, `observed`, `certified`): `DRAFT -> AUDITED` only; `AUDITED -> {APPROVED, IMPLEMENTED, OBSERVED}`; `APPROVED -> {IMPLEMENTED, OBSERVED, CERTIFIED}`; `IMPLEMENTED -> {OBSERVED, CERTIFIED}`; `OBSERVED -> CERTIFIED`; `CERTIFIED` is terminal
- `transition` treats `AUDITED` specially (always allowed from any state) for Goldfish audit
- No schema validation of frontmatter beyond status field
- **US-031:** `verify_audit_evidence` is fail-closed for all three allowed gate statuses; a hand-edited `status: audited` without a valid historical Goldfish report no longer passes Phase 2. It is read-only and reuses `validate_goldfish_report` with `historical=True`; it does not add a config key, hash field or approval ledger.

## Last updated
2026-12-24 (US-034, US-035, US-044)