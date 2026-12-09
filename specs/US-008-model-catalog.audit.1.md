---
audit: goldfish
version: 0.1.0
spec_id: US-008
spec_version_audited: 0.1.0
verdict: rejected
effective_verdict: rejected
findings_blocking: 4
findings_warning: 3
findings_info: 1
audited_at: 2026-12-08
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-008 — Model Catalog Validation

## Verdict

**rejected** — 4 blocking, 3 warning, 1 info.

## Blocking findings (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | GAP | AC-4; §3.1–§3.2 | The required JSON `catalog` value and human `catalog=<name>` have neither a defined value nor a source in `fetch_catalog` or `ModelCheckResult`. |
| B2 | AMBIGUITY | AC-3; §3.1; T-4 | An agent frontmatter `model:` that is present but empty or non-string is neither explicitly ignored nor classified as malformed, leaving its finding and exit behavior undefined. |
| B3 | AMBIGUITY | AC-4; §3.1–§3.2 | The malformed-file marker `(unreadable)` is not assigned to any output field, while JSON `model` is `null` and `CheckEntry.status` is restricted to `valid\|invalid`. |
| B4 | GAP | AC-5; T-7–T-8 | No planned test verifies AC-5's requirement that existing Doctor and run behavior remain unchanged. |

## Warnings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.1 `fetch_catalog` | The injectable `timeout=30.0` parameter has no defined relationship to the separately mandated `runner(..., timeout=30, ...)` call. |
| W2 | UNTESTABLE | AC-1; T-1 | `Actionable error` has no observable content criterion, so T-1 cannot determine whether the required human diagnostic is sufficiently actionable. |
| W3 | AMBIGUITY | AC-1; AC-4 | It is undefined whether output `model` preserves the original `#variant` reference or exposes the stripped ID used for matching. |

## Info (1)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | GAP | T-8; AC-5 | T-8's `models list` regression belongs to AC-5 but its Covered AC cell omits AC-5. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|

None.

## Auditor's note

No overrides applied in round 1.
