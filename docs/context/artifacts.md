# CONTEXT: artifacts

## Purpose
Artifact helpers validate, locate, and read executor-owned artifacts (audit, drift, observation, spec) with frontmatter verification and mtime-based freshness checks.

## Responsibilities
- `artifact_prefix(name)` — Extract prefix shared by artifact rounds (e.g., `spec.audit.`)
- `round_for_path(path)` — Extract round number from artifact filename
- `find_artifact_candidates(expected)` — Find sibling artifacts of same kind, newest round first
- `validate_artifact_content(path, content, phase_kind)` — Validates frontmatter; returns metadata (audit_round, findings)
- `was_written_since(path, since)` — Mtime check with 2-second tolerance
- `read_owned_artifact(expected, phase_kind, modified_since)` — Reads trusted artifact written by current run; falls back to candidates
- Artifact naming: `<stem>.spec.md`, `<stem>.audit.<round>.md`, `<stem>.drift.<round>.md`; specs have no round suffix
- Templates live in `templates/*.md` (`spec.template.md`, `test-plan.template.md`, `drift-report.template.md`)

## Public interface
- `artifact_prefix(name: str) -> str`
- `round_for_path(path: Path) -> int`
- `find_artifact_candidates(expected: Path) -> list[Path]`
- `validate_artifact_content(path: Path, content: str, phase_kind: str | None) -> dict[str, Any]`
- `was_written_since(path: Path, since: float) -> bool`
- `read_owned_artifact(expected: Path, phase_kind: str | None, modified_since: float | None) -> tuple[Path, str, dict] | None`

## Dependencies
- Internal: shared_kernel (types._split_frontmatter), exceptions (DelegationError)
- External: pyyaml, re, pathlib

## Persistence / State
- Reads artifact files from `specs/` directory
- No writes; validation only
- Retention: only the latest audit round per spec stays in `specs/`; older
  rounds move to `.poseidon/archive/specs/` (gitignored, local history)

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest` (indirect via delegator/herdr tests)
- Run: Via `poseidon run` phases that produce artifacts (1a, 1b, 3, 4)

## Gotchas / Observed tech debt
- Frontmatter validation requires `effective_verdict` (or `verdict`) for goldfish/drift phases
- Goldfish artifacts must have matching `audit_round` in frontmatter
- `_MTIME_TOLERANCE_SECONDS = 2.0` for clock skew; may adopt stale files on slow filesystems
- `find_artifact_candidates` sorts by round number then mtime; assumes naming convention `<prefix><round>.md` for audits/drifts, not specs
- Drift frontmatter includes `audit_path` (repo-relative path to the audit it reviews, e.g., `specs/US-001-observability.audit.38.md`)
- Only validates frontmatter structure; no semantic validation of findings content

## Last updated
2026-12-04 (skill 0.1.0)