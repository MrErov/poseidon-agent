# CONTEXT: artifacts

## Purpose
Artifact helpers validate, locate, and read executor-owned artifacts (audit, drift, observation, spec) with frontmatter verification and mtime-based freshness checks.

## Responsibilities
- `artifact_prefix(name)` — Extract prefix shared by artifact rounds (e.g., `spec.audit.`)
- `round_for_path(path)` — Extract round number from artifact filename
- `find_artifact_candidates(expected)` — Find sibling artifacts of same kind, newest round first
- `validate_artifact_content(path, content, phase_kind)` — Strict validation for owned artifacts: delegates `spec`/`goldfish`/`drift`/`tdd` to `artifact_contract.validate_artifact` (converting `ArtifactValidationError` to path-specific `DelegationError`), keeps frontmatter requirement for `odd`, returns metadata (audit_round, findings)
- `was_written_since(path, since)` — Mtime check with 2-second tolerance
- `read_owned_artifact(expected, phase_kind, modified_since)` — Reads trusted artifact written by current run; falls back to candidates
- Artifact naming: `<stem>.spec.md`, `<stem>.audit.<round>.md`, `<stem>.drift.<round>.md`; specs have no round suffix
- Templates live in `templates/*.md` (`spec.template.md`, `test-plan.template.md`, `drift-report.template.md`); **US-037** aligns `templates/spec.template.md` (`<= 120` lines, `max_lines: 120`, `## 8. [M] Traceability Metadata`, no validator-rejected boilerplate, keeping `write_scope: []` and `test_command: ""`) so filled specs pass `validate_spec_for_goldfish`
- **US-037:** `artifact_contract._VERDICTS[_DRIFT]` includes `observation-blocked` alongside `no-drift`, `drifted`, and `drifted-accepted`
- Workspace mirror (`WorkspaceManager`): exports specs, retained audits, drifts, `docs/context/*.md` and `templates/*.md` into an opt-in ICM or Obsidian vault at `workspace.root` outside the repository; writes a deterministic manifest, adds `## Relations`, rewrites links and validates reachability without modifying canonical artifacts

## Public interface
- `artifact_prefix(name: str) -> str`
- `round_for_path(path: Path) -> int`
- `find_artifact_candidates(expected: Path) -> list[Path]`
- `validate_artifact_content(path: Path, content: str, phase_kind: str | None) -> dict[str, Any]`
- `was_written_since(path: Path, since: float) -> bool`
- `read_owned_artifact(expected: Path, phase_kind: str | None, modified_since: float | None) -> tuple[Path, str, dict] | None`
- `WorkspaceConfig.normalize(raw, repo_root)` — Validate and normalize `workspace` config
- `WorkspaceManager(config, repo_root)` — `init()`, `export(force=False)`, `check()`
- `auto_export_if_enabled(config, phase)` — Best-effort export after a phase

## Dependencies
- Internal: artifact_contract (validate_artifact), shared_kernel (types._split_frontmatter), exceptions (ArtifactValidationError, DelegationError)
- External: pyyaml, re, pathlib

## Persistence / State
- Reads artifact files from `specs/` directory
- No writes; validation only
- Retention: only the latest audit round per spec stays in `specs/`; older
  rounds move to `.poseidon/archive/specs/` (gitignored, local history)
- Workspace mirror writes only under `workspace.root` (outside the repo) and records exported files in a manifest; it never edits canonical specs, audits or drifts

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest` (indirect via delegator/herdr tests)
- Run: Via `poseidon run` phases that produce artifacts (1a, 1b, 3, 4)

## Gotchas / Observed tech debt
- Frontmatter base contracts for spec/goldfish/drift/tdd are inherited from `artifact_contract.validate_artifact`; odd still requires parseable frontmatter
- Goldfish artifacts must have matching `audit_round` in frontmatter; the full Goldfish semantic contract runs in `validate_phase_artifact`/`PhaseRunner`, not in `validate_artifact_content`
- `_MTIME_TOLERANCE_SECONDS = 2.0` for clock skew; may adopt stale files on slow filesystems
- US-030 TDD evidence (kind `tdd-evidence`) is stored at `specs/<name>.tdd.<N>.evidence.json` and linked from the US-012 manifest via nullable `tdd_evidence_path` / `tdd_evidence_hash` fields
- `find_artifact_candidates` sorts by round number then mtime; assumes naming convention `<prefix><round>.md` for audits/drifts, not specs
- Drift frontmatter includes `audit_path` (repo-relative path to the audit it reviews, e.g., `specs/US-001-observability.audit.38.md`)
- Delegator-facing helper keeps skipping invalid sibling candidates through `DelegationError`
- Only validates contract/frontmatter structure; no semantic validation of findings content
- Workspace diagnostics use POSIX paths, 1-based line numbers, and stderr; `check` is read-only and never traverses `## Relations` links
- Workspace export covers exactly five source globs; files outside them stay in the repository and are never mirrored

## Last updated
2026-12-22 (US-037)