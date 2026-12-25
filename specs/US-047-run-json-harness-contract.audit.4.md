---
audit: goldfish
version: 0.1.0
spec_id: US-047
spec_version_audited: 0.1.3
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 3
findings_info: 3
audited_at: 2026-12-25
audited_by: 02-egm-goldfish-audit
audit_round: 4
---

# GOLDFISH AUDIT: US-047 — `poseidon run --json` harness contract

## Verdict

**audited** — 0 blocking, 3 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | CONTRADICTION | AC-4 vs. docs/context/orchestrator.md | AC-4 states unconditionally that detailed `CompletionError`/`DelegationError` diagnostics go to `.poseidon/traces/<run_id>.jsonl`, whereas `docs/context/orchestrator.md` states raw scrubbed traces are written only when `POSEIDON_TRACE=1` and §3.1 only writes them to `stderr_console`. |
| W2 | AMBIGUITY | AC-4, §3.1 (`sanitize_run_detail`), T-4 | AC-4 and T-4 reference "plain/variant `http://`/`https://` URLs" without defining "variant", and the literal regex `https?://[^\s"'<>]+` in §3.1 does not specify case-insensitive matching for uppercase or mixed-case schemes. |
| W3 | HIDDEN_ASSUMPTION | AC-4, §3.1 (`classify_run_error`) | AC-4 asserts that the non-static validation error codes (`gate-blocked`, `scope-violation`, `tdd-evidence-failed`, `policy-violation`, `artifact-invalid`, `illegal-transition`, `invalid-input`) never echo CLI/provider stdout, yet neither §3.1 nor §4 defines a contract or test ensuring those exceptions (such as `TestEvidenceError` or `ArtifactValidationError`) cannot embed raw output fragments. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | CONTRADICTION | AC-1, AC-3, §3.1 (`herdr --resume`) | AC-3 states `config-invalid` exits `2` with empty `stderr`, whereas §3.1 routes any exception from `herdr_delegator.resume()` through `classify_run_error` after AC-1 routes Herdr `--resume` progress to `stderr`. |
| I2 | AMBIGUITY | AC-3, §3.1 (`PhaseRunner.run`), §3.2 (`model`) | §3.1 rejects missing or blank `--model` for `api`, whereas AC-3 (`model or null`) and §3.2 (`""` → `null`) do not specify whether a whitespace-only `--model` is emitted verbatim or collapsed to `null`. |
| I3 | GAP | AC-3, §4 (T-3) | T-3 does not explicitly list test cases for `ArtifactSaveError`, native Click/Typer unknown-option parse errors excluded by AC-3, or asserting resolved non-`null` `executor`/`model` on errors raised after `ConfigManager().resolve(...)` succeeds. |

## 8. Navigator overrides

None.

## Auditor's note

Spec structure, 19-key schema parity, pre-check ordering, error code mapping, and AC-to-test traceability are internally consistent against `docs/context/cli.md` and `docs/context/orchestrator.md`. The three warnings flag minor cross-doc/redaction assumptions the Navigator should verify before or during Phase 2.
