---
audit: goldfish
version: 0.1.0
spec_id: US-044
spec_version_audited: 0.1.2
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 4
findings_info: 3
audited_at: 2026-12-24
audited_by: 02-egm-goldfish-audit
audit_round: 3
---

# GOLDFISH AUDIT: US-044 — Status JSON & Goldfish Resume Guard

## Verdict

**audited** — 0 blocking, 4 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.1 / docs/context/cli.md | §3.1 calls `candidate.resolve()` (which traverses symlink metadata to classify escaping symlinks as `spec-outside-workspace`), whereas `docs/context/cli.md` states read-only modules "never follow symlinks" without the "for reads" qualification. |
| W2 | AMBIGUITY | §3.2 / AC-3 | §3.2 defines the Error JSON envelope keys and static `detail` strings on stdout, but does not state whether Error JSON must also match AC-1's `sort_keys=True`, `indent=2`, trailing-newline, and no-ANSI serialization rules. |
| W3 | AMBIGUITY | §2 AC-6 / §3.1 | AC-6 summarizes `requires_navigator_approval` solely as requiring `false` before Phase 2, omitting the second §3.1 condition where it is also `true` for `next_action == run:1b` at `audit_rounds >= MAX_AUDIT_ROUNDS`. |
| W4 | GAP | §4 T-5 / §2 AC-5 | T-5 states the Phase 1b resume guard fires "before preflight/audit-limit/sessions", omitting the cold-memory loading and model/Herdr call checks listed in AC-5. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | HIDDEN_ASSUMPTION | §3.2 | The engine-owned `.meta-skills/02..05` Keel Nav variant cites `ADR-0001`, which is not defined or referenced in the provided context docs (`cli.md`, `orchestrator.md`, `state_machine.md`). |
| I2 | AMBIGUITY | §3.1 | The contract for `build_status_payload` does not state whether the helper sorts `specs` by POSIX `path` internally or expects the caller to pass them pre-sorted. |
| I3 | GAP | §4 T-6 | T-6 does not name which test file in `write_scope` hosts the `docs/harness-contract.md` and `docs/context/state_machine.md` contract assertions. |

## 8. Navigator overrides

None.

## Auditor's note

All six acceptance criteria map cleanly to tests T-1 through T-6, and the state-machine transition rules, `blockers`, `gate`, `requires_navigator_approval`, and Phase 1b resume guards are internally consistent across §2 and §3. Warnings record minor specification precision gaps for Navigator awareness before Phase 2.
