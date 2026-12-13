---
audit: goldfish
version: 0.1.0
spec_id: US-014
spec_version_audited: 0.7.0
verdict: rejected
effective_verdict: audited
findings_blocking: 10
findings_warning: 6
findings_info: 5
audited_at: 2026-12-13
audited_by: 02-egm-goldfish-audit
audit_round: 7
---

# GOLDFISH AUDIT: US-014 — Human Decision Provenance for Audit-Limit Override

## Verdict

**rejected** — 10 blocking, 6 warning, 5 info.

## Blocking findings (10)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | §3.1 vs §2 AC-2 | `_audit_round_count` counts audit files "regardless of numbering gaps" but AC-2 assumes sequential `audit.4.md`; `_next_audit_number` behavior with gaps is unspecified, so the next artifact may not be `audit.4.md`. |
| B2 | GAP | §3.1 | `_next_audit_number` is referenced but its behavior with numbering gaps is never defined; the spec assumes it produces sequential numbers. |
| B3 | UNTESTABLE | §2 AC-1 | "Before any model/executor call" is an implementation detail, not an observable result; the AC should specify only observable outcomes (no artifact, no event, no manifest, no metric). |
| B4 | AMBIGUITY | §3.1 | Typer-specific parsing behavior (`--override-reason` as `str \| None`, empty string handling) is described as contract; the spec should define the CLI→PhaseRunner contract, not the Typer implementation. |
| B5 | CONTRADICTION | §3.1 vs §2 AC-3 | `spec_input_hash` is captured "before execution" but manifest is built after; if the spec file changes between capture and manifest build, binding fails — the race condition is not addressed. |
| B6 | GAP | §3.2 | "Actual bypass with an actor" for `poseidon_human_overrides` counter is not precisely defined (exact conjunction of `force=True`, `approved_by` non-blank, `audit_rounds >= limit`). |
| B7 | HIDDEN_ASSUMPTION | §3.1 | "limit is MAX_AUDIT_ROUNDS (currently 3)" hardcodes the constant's value; the spec should reference the constant, not its current value. |
| B8 | GAP | §3.2 | `verify_run_manifest` error message `human_override: invalid <field>` lacks the exact field-name vocabulary; the fixed validation order is given but the error template is not. |
| B9 | CONTRADICTION | §2 AC-5 vs §3.1 | AC-5 says flags are "forwarded" at/over limit without `--force`; §3.1 says "no provenance is built" — it is unclear whether `PhaseRunner.run` validates and rejects or silently ignores the forwarded flags. |
| B10 | UNTESTABLE | §2 AC-3 | "Legacy schema-v1 manifest without human_override, all otherwise intact" — "intact" is not a precise fixture description for test implementation. |

## Warnings (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.1 | "Mapping order is not contractual" but validation uses a "fixed sequence independent of mapping order" — the relationship between map order and validation order is confusing. |
| W2 | SCOPE_CREEP | §3.1 | Detailed Typer parsing behavior couples the spec to Typer; the contract should be the values passed to `PhaseRunner.run`. |
| W3 | HIDDEN_ASSUMPTION | §3.2 | "New manifests always carry it; absent is treated as null" assumes forward compatibility but doesn't specify how the builder handles reading old manifests that lack the field. |
| W4 | AMBIGUITY | §2 AC-2 | AC-2 states `audit_rounds=MAX_AUDIT_ROUNDS` and `limit=MAX_AUDIT_ROUNDS`; but `audit_rounds` is the count of existing audit files, which equals the limit only at exactly the limit — if more files exist, they diverge. |
| W5 | GAP | §3.2 | `poseidon_human_overrides` counter's metrics mapping structure is undefined (Prometheus? custom?); "exported metrics mapping" is not specified. |
| W6 | HIDDEN_ASSUMPTION | §3.1 | Assumes `main.py` API `--resume` path exists and forwards kwargs unchanged; the spec should not depend on CLI implementation details. |

## Info (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | §1 | Out-of-scope list is unusually long and defensive, suggesting scope-creep anxiety rather than clear boundaries. |
| I2 | AMBIGUITY | §3.1 | `created_at` format `%Y-%m-%dT%H:%M:%SZ` does not specify whether fractional seconds are allowed (ISO 8601 permits them). |
| I3 | GAP | §3.2 | String binding of `spec_path` does not normalize relative forms (e.g., `./specs/...` vs `specs/...`); a mismatch would fail verification. |
| I4 | STYLE | §3.1 | "Currently 3" appears multiple times; should reference `MAX_AUDIT_ROUNDS` consistently. |
| I5 | GAP | §4 T-8 | Test T-8 exercises gap handling (`audit.1` + `audit.3` count as 2) but the spec does not specify `_next_audit_number` behavior with gaps. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | B1 | Navigator | 2026-12-13 | AC-2 uses exactly `MAX_AUDIT_ROUNDS` sequential artifacts, so the existing naming deterministically yields `audit.4.md`; gap naming is out of scope and unchanged. | v0.8.0 §1, §3.1 |
| O2 | B2 | Navigator | 2026-12-13 | `_next_audit_number` is not being redefined or changed; the contract no longer specifies gap naming. | v0.8.0 §1, §3.1 |
| O3 | B3 | Navigator | 2026-12-13 | Fail-closed before the executor is observable by mocking the executor/completion and is the central safety property; absence of artifacts alone would not prove it. | AC-1, T-1 |
| O4 | B4 | Navigator | 2026-12-13 | v0.8.0 removes Typer-specific wording and defines only the CLI/runner values: omitted is `None`, supplied preserves the string including empty. | v0.8.0 §3.1 |
| O5 | B5 | Navigator | 2026-12-13 | Binding compares the same captured `spec_input_hash`, never a fresh hash; later file mutation cannot change either compared value. Spec-file TOCTOU is out of scope. | v0.8.0 §1, §3.1 |
| O6 | B6 | Navigator | 2026-12-13 | v0.8.0 §3.2 explicitly references the §3.1 predicate plus non-blank actor/reason for the counter. | v0.8.0 §3.2 |
| O7 | B7 | Navigator | 2026-12-13 | The contract references `MAX_AUDIT_ROUNDS` symbolically; the numeric value 3 appears only as the current test fixture. | v0.8.0 §2, §3.1 |
| O8 | B8 | Navigator | 2026-12-13 | v0.8.0 defines `<field>` as exactly one of the eight key names and specifies missing/invalid versus extra-key behavior. | v0.8.0 §3.2 |
| O9 | B9 | Navigator | 2026-12-13 | v0.8.0 clarifies that forwarded flags still pass through the existing gate; at/over the limit without `--force` the runner rejects before provenance. | v0.8.0 §3.1 |
| O10 | B10 | Navigator | 2026-12-13 | v0.8.0 AC-3/T-3 uses the same valid non-bypass manifest with the field removed; no vague external fixture is required. | v0.8.0 AC-3, T-3 |

Warnings W1–W6 are accepted as non-blocking: validation order is deliberately independent of mapping order, the CLI boundary is tested through `main.py`, absent means `None`, the AC-2 fixture is exactly at the limit, `counters` is now named, and the existing API `--resume` path is covered by T-6.

## Auditor's note

The spec has strong structural clarity but ten blocking findings — primarily contradictions between counting semantics and artifact naming, untestable implementation-detail ACs, and Typer-coupled contracts — prevent it from entering Phase 2. Resolve the blocking items and request a new audit round.