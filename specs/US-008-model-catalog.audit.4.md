---
audit: goldfish
version: 0.1.0
spec_id: US-008
spec_version_audited: 0.4.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 3
findings_info: 1
audited_at: 2026-12-08
audited_by: 02-egm-goldfish-audit
audit_round: 4
---

# GOLDFISH AUDIT: US-008 — Model Catalog Validation

## Verdict

**audited** — 0 blocking, 3 warning, 1 info.

## Blocking findings (0)

None.

## Warnings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | AC-1; T-1 | The matching rule does not state whether the single `#variant` suffix is removed from the reference, the catalog ID, or both, while T-1 repeats the same wording and therefore leaves differing match results unspecified for variant-bearing catalog entries. |
| W2 | GAP | AC-3; T-4 | AC-3 assigns no-row behavior to a non-directory agents path, but T-4 names only a missing directory, leaving the non-directory branch without an explicit test. |
| W3 | GAP | AC-5; T-5–T-7 | AC-5 prohibits environment/credential rendering, but T-5–T-7 name no disclosure assertion for human output, JSON output, or config-error `detail`, leaving that safety requirement without explicit coverage. |

## Info (1)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | CONTRADICTION | §3.1; §3.2 | §3.1 places `fetch_catalog` and its subprocess in `model_catalog.py`, whereas §3.2 describes that module as only collecting and evaluating. |

## 8. Navigator overrides

None.

## Auditor's note

No additional observations.
