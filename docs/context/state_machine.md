# CONTEXT: state_machine

## Purpose
SpecStateMachine manages specification frontmatter, enforces valid state transitions, and performs atomic writes for specs and artifacts.

## Responsibilities
- Read spec status from YAML frontmatter (`status` field)
- Validate gate: block TDD phase unless spec status is `audited`, `approved`, or `implemented` (re-entry)
- Perform atomic state transitions per `VALID_TRANSITIONS` map
- Update frontmatter fields (`status`, `goldfish_audit`, `drift_report`) preserving comments and formatting
- Atomic write via temp file + `os.replace`

## Public interface
- `SpecStateMachine(console)` — Constructor with optional Rich console
- `read_status(spec_path)` — Returns `SpecStatus` enum (defaults to DRAFT)
- `read_frontmatter_fields(spec_path)` — Returns all frontmatter fields as dict
- `validate_gate(spec_path, allowed_statuses)` — Raises `GateError` if status not allowed
- `transition(spec_path, target_status, report_path, report_field)` — Atomic transition with optional report linking
- `_atomic_write(path, content)` — Internal atomic write helper

## Dependencies
- Internal: shared_kernel (types: SpecStatus, VALID_TRANSITIONS, _split_frontmatter, _STATUS_PATTERN), exceptions
- External: pyyaml, re, os, pathlib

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
- `VALID_TRANSITIONS` allows `DRAFT -> AUDITED` only; `AUDITED` can go to `APPROVED`, `IMPLEMENTED`, `OBSERVED`
- `transition` treats `AUDITED` specially (always allowed from any state) for Goldfish audit
- No schema validation of frontmatter beyond status field

## Last updated
2026-12-04 (skill 0.1.0)