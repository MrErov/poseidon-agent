---
audit: goldfish
version: 0.1.0
spec_id: US-017
spec_version_audited: 0.5.0
verdict: rejected
effective_verdict: audited
findings_blocking: 8
findings_warning: 5
findings_info: 3
audited_at: 2026-12-14
audited_by: 02-egm-goldfish-audit
audit_round: 5
---

# GOLDFISH AUDIT: US-017 — Selective Rollback

## Verdict

**rejected** — 8 blocking, 5 warning, 3 info.

## Blocking findings (8)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | §3.1 vs §3.2 | §3.1 says invalid duplicate paths error deterministically before deduplication; §3.2 says CLI missing paths is `invalid arguments` before API, API `paths=[]` is `invalid rollback paths` — different error precedence for same input. |
| B2 | HIDDEN_ASSUMPTION | §3.1 | Sort order assumes POSIX forward slashes; Windows backslash paths are rejected earlier but sort behavior of mixed valid/invalid not defined. |
| B3 | UNTESTABLE | AC-5 | "per-file atomicity only" claimed but no test verifies atomicity boundary (EXDEV, partial write, crash mid-replace). |
| B4 | CONTRADICTION | §3.1 vs §3.2 | API says `root.resolve()` then "non-symlink directory" but `resolve()` follows symlinks so result cannot be symlink; CLI says "symlink root is followed by resolve, then validated" — contradictory. |
| B5 | CONTRADICTION | §3.2 vs US-016 | "Planning-time symlinks propagate US-016 `symlink: <path>` unchanged" but US-016 diff_snapshot emits error with snapshot path; spec doesn't specify which path appears in propagated error. |
| B6 | SCOPE_CREEP | §3.2 | "Temporary files are cleaned best-effort" — not in ACs, not tested, "best-effort" untestable. |
| B7 | GAP | AC-3 / §3.2 | CLI dry-run "prints exact plan" format undefined (operation lines? summary? both? order?). |
| B8 | HIDDEN_ASSUMPTION | §3.1 | Excluded component (`.poseidon`) vs symlink error precedence undefined when selected path is under snapshot storage. |

## Warnings (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.1 | Glob metacharacters `*?[` listed but `]` omitted; `[` alone not a metacharacter without `]`. |
| W2 | AMBIGUITY | §3.2 | EXDEV on `os.replace` wrapped as generic `rollback failed` losing specific cause. |
| W3 | UNTESTABLE | AC-6 | "existing snapshot/workspace/doctor/clean behavior and tests unchanged" — no regression test in plan. |
| W4 | GAP | §3.2 | "Return the same plan with `applied=True`" — `RollbackPlan` is frozen; new instance implied but not stated. |
| W5 | AMBIGUITY | §3.1 | "invalid duplicate still errors deterministically" — which error wins when list has both valid and invalid duplicates? |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | §2 Out of scope | "autonomous/LLM approval" listed but US-014 already handles approval via `--approved-by`; this spec doesn't use that mechanism. |
| I2 | AMBIGUITY | §3.1 | "parents only for recreate" — `restore` of file in non-existent parent also needs parent creation; unaddressed. |
| I3 | GAP | Test Plan | T-8 duplicates US-016 T-8 (socket/popen guards, fresh-import isolation); should reference not repeat. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | B1 | Navigator | 2026-12-15 | v0.6.0 defines exact precedence: empty sequence, then input-order validation, then dedup/sort; CLI missing operands never reaches the API. | §3.1, §3.2 |
| O2 | B2 | Navigator | 2026-12-15 | v0.6.0 validates before sorting and never sorts rejected paths, so mixed valid/invalid input has a deterministic first error. | §3.1 |
| O3 | B3 | Navigator | 2026-12-15 | v0.6.0 T-6 explicitly verifies failed temp writes preserve destinations and EXDEV aborts remaining operations; no crash-consistency claim is added. | AC-5, T-6 |
| O4 | B4 | Navigator | 2026-12-15 | v0.6.0 removes the contradictory wording: input root is resolved first, then only the resolved target's directory existence is required. | §3.1 |
| O5 | B5 | Navigator | 2026-12-15 | v0.6.0 specifies that propagated symlink paths are current workspace-relative POSIX paths, never snapshot storage paths. | §3.1, §3.2 |
| O6 | B6 | Navigator | 2026-12-15 | v0.6.0 removes untestable best-effort cleanup from the contract; no cleanup behavior is an AC. | §3.2 |
| O7 | B7 | Navigator | 2026-12-15 | v0.6.0 AC-3 and §3.2 define the full dry-run/apply output as sorted operation lines followed by exactly one count line. | AC-3, §3.2 |
| O8 | B8 | Navigator | 2026-12-15 | v0.6.0 completes structural/exclusion validation before diff, so excluded paths cannot trigger a diff symlink error; precedence is explicit. | §3.1 |

Warnings accepted: W1 intentionally rejects all four glob characters for a bounded interface; W2 chains but never renders OS-specific text; W3 is covered by running the existing suite unchanged; W4 now explicitly returns a new frozen plan; W5 follows O1's input-order rule. I2 is covered because restore/delete require the current file and parent to exist, otherwise stale.

## Auditor's note

Eight blocking findings center on contradictory error precedence, undefined symlink/root resolution, untestable atomicity claim, and missing dry-run format. Navigator resolved them through v0.6.0 and O1–O8; effective verdict is `audited`.
