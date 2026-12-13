---
audit: goldfish
version: 0.1.0
spec_id: US-013
spec_version_audited: 0.7.0
verdict: rejected
effective_verdict: audited
findings_blocking: 5
findings_warning: 3
findings_info: 5
audited_at: 2026-12-12
audited_by: 02-egm-goldfish-audit
audit_round: 7
---

# GOLDFISH AUDIT: US-013 — Checks Sidecar for Spec Integrity

## Verdict

**rejected** — 5 blocking, 3 warning, 5 info.

## Blocking findings (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | CONTRADICTION | §3.1 `verify_checks` vs §3.2 | §3.1 allows two synthetic results (`id="manifest"` for manifest/verifier/journal issues, `id="checks"` for unexpected errors), while §3.2 says "checks equals sidecar checks plus at most one" synthetic total. |
| B2 | GAP | §3.1 `spec_status` | The check type is `spec_status(equals)` only, but verification uses the `spec_path` parameter for confinement (AC-2, §3.1); the check type definition does not document this dependency. |
| B3 | HIDDEN_ASSUMPTION | §3.1 `manifest_field`, AC-3 | Assumes the US-012 manifest has exactly the 12 listed fields with the listed types; the audit context only mentions a "22-field schema-v1 builder" without enumerating fields. |
| B4 | HIDDEN_ASSUMPTION | §3.1 `verify_checks`, AC-3 | Assumes `verify_run_manifest(manifest, root=root, events=events)` returns an iterable of problem strings suitable for `"; ".join(problems)`; the context only says "non-raising verifier". |
| B5 | CONTRADICTION | §3.1 `load_checks` vs `verify_checks`, AC-6 | `load_checks` validates path syntax including "no `..`, absolute, backslash or drive prefix", while AC-6 expects `verify_checks` to fail those with `unsafe path`; if `load_checks` rejects them, `verify_checks` never receives them. |

## Warnings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | SCOPE_CREEP | §3.1 `verify_checks` | The interface contract mixes the library function (which receives `events`) with CLI details (journal reading, `run_id` filtering, `POSEIDON_LOG_JSON=1`, `events=None`). |
| W2 | AMBIGUITY | §3.1 reserved ids | "ids `manifest` and `checks` are reserved" but two synthetic results use them, and §3.2 says "at most one" synthetic total; whether both can appear simultaneously is ambiguous. |
| W3 | GAP | §3.1 confinement, AC-6 | Cross-platform path handling for Windows is not addressed in the confinement logic (`root.joinpath(*path.split("/"))` then `resolve()`); junctions and case-insensitivity are not mentioned. |

## Info (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | INFO | §2 AC-2 | `spec_path` outside root fails `unsafe path`, but `spec_status` has no path field; the confinement applies to the `spec_path` parameter. The design could be clearer. |
| I2 | INFO | §3.1 equality | `type(a) is type(b) and a == b` after `json.loads`/`yaml.safe_load` prevents boolean/integer confusion — good decision. |
| I3 | INFO | §5 Risks | TOCTOU is acknowledged as an accepted limitation; the sidecar proves consistency, not authorship. |
| I4 | INFO | §4 Test Plan | All 7 ACs are covered by 8 tests with a unit/integration/e2e split. |
| I5 | INFO | §7 Exit Gate | All 7 gates are marked satisfied. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O8 | B1, W2 | Navigator | 2026-12-12 | v0.8.0 states that there is **at most one synthetic result in total**: `id="manifest"` for manifest/verifier/journal problems, or `id="checks"` for an unexpected internal error; they never coexist. | B1/W2 resolved in v0.8.0 |
| O9 | B2, I1 | Navigator | 2026-12-12 | `spec_status(equals)` reads the spec at the `spec_path` parameter; v0.8.0 documents it in the check type and in AC-2. | B2/I1 resolved in v0.8.0 |
| O10 | B3 | Navigator | 2026-12-12 | US-012 schema v1 is implemented, tested and certified at commit e92b719: 22 fields, with `attempt`/`event_count` integers, the path fields `str | None`, and the other listed fields strings/null. `v0.8.0` declares the 12-field subset and its types. The audit context did not include the enumeration. | B3; no code change |
| O11 | B4 | Navigator | 2026-12-12 | `verify_run_manifest` returns `list[str]` and never raises (US-012 spec AC-6, `evidence.py:255-298`, tests T-7/T-8). `"; ".join(problems)` is defined over that list. The audit context only said "non-raising". | B4; no code change |
| O12 | B5 | Navigator | 2026-12-12 | `load_checks` rejects syntactic path violations early; `verify_checks` still enforces resolution-time confinement for direct library callers that bypass `load_checks` and for symlink escapes, which are syntactically valid. v0.8.0 states both layers. | B5 resolved in v0.8.0 |
| O13 | W1 | Navigator | 2026-12-12 | The journal paragraph describes the CLI consumer, not `verify_checks`; v0.8.0 labels it "CLI consumer" to keep the library contract separate. | W1 resolved in v0.8.0 |
| O14 | W3 | Navigator | 2026-12-12 | On Windows, `Path.resolve` follows junctions and path comparison is case-insensitive; symlink creation may require privileges and the tests skip those assertions when unavailable. v0.8.0 documents this. | W3 resolved in v0.8.0 |

## Auditor's note

Spec is detailed and well-structured but has five blocking contradictions/gaps that must be resolved before Phase 2. The synthetic-result count mismatch (B1) and the `load_checks`/`verify_checks` path validation contradiction (B5) are direct logical conflicts. The two hidden assumptions (B3, B4) depend on US-012 interfaces not fully specified in the provided context. The `spec_status` check type gap (B2) leaves the confinement parameter undocumented in the interface contract.

**Navigator decision:** v0.8.0 resolves B1, B2, B5, W1, W2 and W3 by contract wording. B3 and B4 are accepted against the certified US-012 implementation (commit e92b719) and the documented verifier contract. `effective_verdict: audited`; the raw verdict remains `rejected` for traceability.
