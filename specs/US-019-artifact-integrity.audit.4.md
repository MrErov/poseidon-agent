audit: goldfish
version: 0.1.0
spec_id: US-019
spec_version_audited: 0.5.0
verdict: rejected
effective_verdict: audited
findings_blocking: 6
findings_warning: 1
findings_info: 2
audited_at: 2026-12-16
audited_by: 02-egm-goldfish-audit
audit_round: 4

# GOLDFISH AUDIT: US-019 — Artifact integrity for the API executor

## Verdict

**rejected** — 6 blocking, 1 warning, 2 info.

## Blocking findings (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | AMBIGUITY | AC-1, tool-call detection | "any non-empty line after `.strip()`" is ambiguous: does it mean each line individually stripped then parsed, or the whole content stripped then split into lines? The parenthetical suggests whole-content parse catches multi-line JSON, but the phrasing allows two valid implementations. |
| B2 | GAP | AC-1, spec frontmatter requirements | "any other audit/drift value is `invalid reset metadata`" does not clarify whether a missing `goldfish_audit` or `drift_report` key counts as an "other value" or should be a separate "missing key" error. |
| B3 | AMBIGUITY | AC-4, drift report path | "saves at the same computed path" does not specify what path computation is used for drift reports; no reference to a path function or convention is given. |
| B4 | GAP | Section 3.2, fence stripping regex | The regex `^```(?:markdown|md)?\s*\n(.*?)\n```\s*$` requires a newline after the opening fence (`\s*\n`); a fence like ````markdown content\n``` ```` (no newline after language specifier) would not be stripped, causing valid fenced artifacts to fail validation. |
| B5 | HIDDEN_ASSUMPTION | Section 3.3, state semantics | References `SpecStateMachine.transition` and `VALID_TRANSITIONS` in `src/poseidon/spec_state_machine.py` as justification for audited-status behavior; the spec should define behavior without coupling to implementation internals. |
| B6 | HIDDEN_ASSUMPTION | Section 3.4, CLI and evidence | Assumes `build_run_manifest` in `src/poseidon/evidence.py` accepts `None` for `artifact_path` and `artifact_hash`; this is an implementation detail not guaranteed by the spec's own contract. |

## Warnings (1)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | SCOPE_CREEP | AC-1, "Any other phase kind returns `None`" | Unknown phase kinds silently pass through without validation; this may be intentional but extends the trusted surface beyond the three named phases (spec, goldfish, drift). |

## Info (2)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | BIAS | Section 4, Test Plan | Test plan T-1..T-5 covers all ACs with appropriate detail; verdict precedence, case sensitivity, and fence edge cases are explicitly called out. |
| I2 | AMBIGUITY | Section 3.1, purity claim | "The validator is pure: no file, network or subprocess access" is a design constraint that cannot be verified by unit tests alone; it relies on code review or sandboxing. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | B1 | Navigator | 2026-12-16 | v0.6.0 §3.1 step 3 defines the algorithm unambiguously: parse the whole trimmed content first, then each non-empty line individually stripped; both parses must yield a JSON object with key `tool`. T-1 pins line-2 and pretty-JSON cases. | Section 3.1, T-1 |
| O2 | B2 | Navigator | 2026-12-16 | v0.6.0 §3.1 step 5 states that a missing key, a non-string value, or any value other than exactly `pending` all raise `invalid reset metadata`; there is no separate missing-key error. T-1/T-2 cover missing and wrong values. | Section 3.1, T-1, T-2 |
| O3 | B3 | Navigator | 2026-12-16 | v0.6.0 §3.2 defines the drift path formula `specs/<name>.drift.<N>.md` with N = 1 + existing `drift.*` siblings, identical for `drifted` and `no-drift`; T-4 asserts the numbered path. | Section 3.2, T-4 |
| O4 | B4 | Navigator | 2026-12-16 | Not a defect: v0.6.0 §3.2 defines that only an empty, `markdown` or `md` info string is stripped. ```markdown content is not a recognized fence, is validated as-is and normally fails `missing frontmatter`; the executor contract requests plain Markdown or a plain markdown fence. T-5 pins both directions. | Section 3.2, T-5 |
| O5 | B5 | Navigator | 2026-12-16 | v0.6.0 §3.3 no longer references `SpecStateMachine` or `VALID_TRANSITIONS`; it states the audited/rejected/drifted state behavior as a standalone contract of this spec. | Section 3.3 |
| O6 | B6 | Navigator | 2026-12-16 | v0.6.0 §3.4 states the manifest fields and their nullability as a requirement of this spec (US-012 contract), not as an assumption about `build_run_manifest`; no implementation internal is referenced. | Section 3.4, AC-2 |

Warnings accepted: W1 is resolved by v0.6.0 §3.1 step 7, which makes the pass-through an explicit scope boundary with its rationale (only `spec`, `goldfish` and `drift` have artifact contracts here; phase 2 evidence gating is US-020) and by the T-1 pass-through test. I1 requires no action. I2 is addressed by making purity a code-review requirement plus the no-write assertions of T-2/T-3/T-4 (v0.6.0 T-5), rather than claiming unit tests alone prove purity.

## Auditor's note

Six blocking findings center on ambiguous validation logic (B1, B2, B4), an unspecified drift path (B3), and two implementation-detail leaks (B5, B6) that make the spec unimplementable without reading source code. The warning (W1) flags a silent-pass-through for unknown phases. The spec is otherwise well-structured with good test coverage.