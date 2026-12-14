---
audit: goldfish
version: 0.1.0
spec_id: US-015
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 6
findings_info: 3
audited_at: 2026-12-13
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-015 — Security Posture Doctor

## Verdict

audited — 0 blocking, 6 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | AC-2, §3.2 | "role-sorted" does not define the sort key (alphabetical by role name? priority?); test determinism depends on this. |
| W2 | HIDDEN_ASSUMPTION | AC-2, §3.2 | Config schema for roles/executors is assumed (API, direct local, Herdr/OpenCode, other Herdr agent) but not defined; approval row logic depends on undisclosed config structure. |
| W3 | GAP | AC-1, §3.2 | AC-1 references "extended checks" and "Hygiene" sections from base doctor (US-007) for positioning, but this spec does not define or reference the base doctor's output structure; integration point is not contractually specified. |
| W4 | AMBIGUITY | §3.2 approval details | "Herdr/OpenCode auto true/false" vs "other Herdr agent" distinction is unclear — what config property determines whether a Herdr agent "is" OpenCode for auto_apply purposes? |
| W5 | UNTESTABLE | AC-1, §3.1 | "perform no network, subprocess, integration import or write" is a negative requirement; T-8 can only verify absence of obvious calls, not guarantee absence. |
| W6 | AMBIGUITY | AC-5, §3.2 | Policy `enforce` emits `pass` with message "binding deny rules can block"; `pass` typically means "check passed", creating semantic confusion with a message about blocking capability. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | §3.2 entire | Output contract specifies exact messages, ordering, and statuses at implementation level; reads as pre-written code rather than requirement — verify this is intentional for a pure function. |
| I2 | GAP | §3.2 Credentials | Credential suffix list (`_API_KEY`, `_TOKEN`, `_SECRET`, `_PASSWORD`) excludes common patterns like `_SECRET_KEY`, `_ACCESS_KEY`, `_PRIVATE_KEY`; explicit in spec but worth confirming threat model. |
| I3 | AMBIGUITY | AC-6, §3.2 | Behavior for valid config with `roles: {}` vs missing `roles` key vs `roles: []` not distinguished; AC-6 only covers `config={}`. |

## 8. Navigator overrides

No blocking overrides required. Warnings accepted: v0.2.0 clarifies W1–W4 and I3; W5 is verified through instrumented boundaries, W6 intentionally uses `pass` for an enforced posture, and I2 keeps the deliberately minimal suffix list.

## Auditor's note

Spec is detailed and internally consistent; all ACs have test coverage. Warnings center on integration assumptions (US-007/US-011), config schema opacity, and a few semantic ambiguities that the spec writer can resolve without structural changes. No blocking issues.
