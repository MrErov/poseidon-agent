---
audit: goldfish
version: 0.1.0
spec_id: US-016
spec_version_audited: 0.6.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 5
findings_info: 7
audited_at: 2026-12-13
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-016 — Workspace Snapshots/Diff

## Verdict

**audited** — 0 blocking, 5 warning, 7 info.

## Blocking findings (0)

None.

## Warnings (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.1 "Creation uses a sibling temporary directory" | "Sibling" is not anchored (to the snapshot dir? the manifest? the `.poseidon/snapshots` dir?); atomic rename requires same filesystem, but the spec does not constrain the temp location. |
| W2 | AMBIGUITY | §3.1 Excluded directory components list | Case sensitivity of exclusion matching (`.git` vs `.GIT`) is not specified; behavior will differ on case-insensitive filesystems. |
| W3 | GAP | §3.2 `diff_snapshot` missing-saved-source exception | Only the file→directory case is described ("compared by the resulting file set"); directory→file and directory→symlink transitions at a saved source path are not specified. |
| W4 | HIDDEN_ASSUMPTION | §3.2 `list_snapshots` failure mode | Any directory named with a 64-hex string that lacks a valid manifest fails the entire list operation (`manifest: invalid schema`), making listing fragile to unrelated directories. |
| W5 | UNTESTABLE | §2 AC-6 / §3.2 Implementation constraint | "Existing workspace, run, doctor and clean tests stay green without modification" is a system-level regression requirement, not a unit-testable criterion for the snapshot feature itself. |

## Info (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | Entire spec | Extremely detailed implementation-specific contracts (exact JSON format, exact error strings, exact `difflib` usage, hardcoded exclusion lists) — appropriate for TDD but over-constrains implementation. |
| I2 | GAP | §3.1 `.poseidon` exclusion | Excluding `.poseidon` at any depth prevents recursive capture of snapshots themselves; good defensive design. |
| I3 | GAP | §3.1 Content-addressed ID + manifest validation | Manifest validation before ID reuse enables safe deduplication and corruption detection without rewriting valid storage. |
| I4 | GAP | §3.1 Atomic rename via temp directory | Crash-safe creation; the temp directory mechanism (though sibling-ambiguous) provides durability. |
| I5 | GAP | §3.2 Binary handling in `content=True` diff | `BINARY <path>` marker for UTF-8 decode failure on either side is a clean, testable fallback. |
| I6 | GAP | §3.2 Error message contracts | Every error variant has a unique, prefixed `detail` string (`invalid source:`, `excluded source:`, `symlink:`, `invalid snapshot id`, `snapshot not found:`, `manifest: invalid schema`, `snapshot corrupt:`, `invalid flag:`, `invalid arguments`, `invalid action:`) — excellent for automated testing. |
| I7 | SCOPE_CREEP | §3.2 No root flag | CLI always uses `get_working_dir().resolve()`; simplifies interface but removes flexibility to snapshot a subdirectory from outside. |

## 8. Navigator overrides

None.

## Auditor's note

Spec is internally consistent, passes its own §7 exit gates, and provides sufficient detail for TDD. The five warnings are ambiguities and design trade-offs that the Navigator should acknowledge before Phase 2; none prevent implementation.