---
audit: goldfish
version: 0.1.0
spec_id: US-018
spec_version_audited: 0.4.0
verdict: rejected
effective_verdict: audited
findings_blocking: 9
findings_warning: 4
findings_info: 3
audited_at: 2026-12-16
audited_by: 02-egm-goldfish-audit
audit_round: 4
---

# GOLDFISH AUDIT: US-018 — Poseidon Lens

## Verdict

**rejected** — 9 blocking, 4 warning, 3 info.

## Blocking findings (9)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | §3.2 vs §3.6 | v0 lines (no run_id) are excluded from replay with explicit RUN_ID but included in live without --run; live with --run RUN_ID filtering logic for v0 lines is unspecified — exact equality cannot match missing run_id. |
| B2 | HIDDEN_ASSUMPTION | §3.2 | Test seam mandates importing module-private `_tail_once` (not in `__all__`), coupling T-5 to implementation detail and violating encapsulation. |
| B3 | UNTESTABLE | §3.6 / T-5 | KeyboardInterrupt handling tested by injecting exception, not by exercising actual signal path; real CLI behavior untested. |
| B4 | GAP | §3.3 | Event line format uses `<event>` but field list (event, run_id, phase_id, phase, attempt, status) does not clarify what `<event>` is — event type? whole object? US-010 schema not referenced. |
| B5 | CONTRADICTION | §3.4 vs §3.5 | §3.4 says verify_run_manifest returns problems for missing US-012 fields; §3.5 says checks run even if 3.4 reported problems, but checks usability requires spec_path from manifest — if manifest lacks spec_path, checks cannot run, yet spec says they do. Interface of verify_run_manifest unspecified. |
| B6 | HIDDEN_ASSUMPTION | §3.5 | Assumes checks_path_for_spec(root / spec_path) accepts Path and returns Path; signature/behavior not contracted here (deferred to US-013). |
| B7 | GAP | §3.2 vs §3.6 | Missing journal error specified for replay (§3.2) but not for live mode (§3.6) which also reads the journal. |
| B8 | AMBIGUITY | §3.6 | Negative count -> exit 1 per spec, but Typer validates `ge=0` at parse time with exit 2; non-integer also exit 2. Spec contradicts Typer behavior. |
| B9 | SCOPE_CREEP | §3.7 | Mandates exact test count (8) and naming (T-1..T-8) in test file — constrains TDD phase (Skill 03) beyond AC requirements. |

## Warnings (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.3 | `<event>` in output format not mapped to US-010 field names; unclear if it's the `event` key value or something else. |
| W2 | HIDDEN_ASSUMPTION | §3.4 | "unreadable" vs "missing" distinction not sharp — permission errors, IO errors conflated. |
| W3 | HIDDEN_ASSUMPTION | §3.5 | ChecksError from load_checks not defined in this spec; depends on US-013 contract. |
| W4 | BIAS | §3.2 | Poll interval declared non-contractual preemptively — indicates spec written to avoid test flakiness rather than define behavior. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | INFO | §3.7 | Dependencies on poseidon.utils, poseidon.evidence, poseidon.checks align with context (US-010/012/013). |
| I2 | INFO | §4 / T-8 | "socket/Popen guards and fresh-process imports" for isolation proof — valid but potentially flaky test strategy. |
| I3 | INFO | §5 | Acknowledged risk: private APIs in utils/evidence/checks may change; spec depends on them anyway. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | B1 | Navigator | 2026-12-16 | v0.4.0 states v0 lines can never match an explicit RUN_ID; live `--run` excludes them by exact equality and live without `--run` prints them. The rules are complementary. | Section 3.2, 3.6 |
| O2 | B2 | Navigator | 2026-12-16 | `_tail_once` is an explicit module-private test seam, not public API; importing it from tests does not couple production callers. | Section 3.2, T-5 |
| O3 | B3 | Navigator | 2026-12-16 | Injecting `KeyboardInterrupt` deterministically covers the catch-and-exit-0 branch; OS signal delivery is out of scope and cannot be deterministic in unit tests. | Section 3.6, T-5 |
| O4 | B4 | Navigator | 2026-12-16 | v0.5.0 states `<event>` is the value of the US-010 `event` key, alongside the other five fields read by name. | Section 3.3 |
| O5 | B5 | Navigator | 2026-12-16 | Evidence verification and checks usability are independent by design: a manifest without usable `spec_path` yields EVIDENCE problems and CHECKS skipped. v0.4.0 states this intent. | Section 3.4, 3.5 |
| O6 | B6 | Navigator | 2026-12-16 | `checks_path_for_spec` is a certified US-013 API that accepts a Path and returns the sibling sidecar Path; US-018 consumes it without changing it. | Section 3.5 |
| O7 | B7 | Navigator | 2026-12-16 | v0.5.0 states that live also fails `lens: journal missing` at start; the error is shared by both actions. | Section 3.2, 3.6 |
| O8 | B8 | Navigator | 2026-12-16 | The implementation parses `--count` as an int without a Typer range constraint and validates `N<0` itself, so exit 1 with `invalid count` is compatible; non-integer remains Typer exit 2. | Section 3.1, 3.6 |
| O9 | B9 | Navigator | 2026-12-16 | Eight test IDs are the project's TDD seed convention (US-017 uses the same) and map to the ACs; no production scope is added. | Section 4 |


Warnings accepted: W1 is covered by O4; W2 defines unreadable as OSError/UnicodeDecodeError/JSONDecodeError with missing handled separately; W3 relies on the certified US-013 `ChecksError`; W4 keeps the poll interval non-contractual while `_tail_once` defines observable behavior. I2 is the project's standard fresh-process isolation test; I3 is an acknowledged risk.
## Auditor's note

Nine blocking findings — primarily contradictions between replay/live filtering logic, untestable signal handling, underspecified event format, and hidden assumptions about US-010/012/013 interfaces. Spec cannot enter Phase 2 until these are resolved.
