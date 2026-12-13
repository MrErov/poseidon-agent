---
audit: goldfish
version: 0.1.0
spec_id: US-012
spec_version_audited: 0.9.0
verdict: rejected
effective_verdict: audited
findings_blocking: 2
findings_warning: 3
findings_info: 3
audited_at: 2026-12-12
audited_by: 02-egm-goldfish-audit
audit_round: 9
---

# GOLDFISH AUDIT: US-012 — Run Evidence Manifest (SHA-256)

## Verdict

**rejected** — 2 blocking, 3 warning, 3 info. Navigator override applied: v0.10.0 closes both blockers; the remaining warnings are documented or accepted.

## Blocking findings (2)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| B1 | HIDDEN_ASSUMPTION | AC-6, §3.1 verifier | The verifier assumes `run_id` is a UUID for filtering, but `write_run_manifest` only validates the regex `^[A-Za-z0-9._-]+$`; a non-UUID id accepted by the writer breaks the filtering assumption. |
| B2 | HIDDEN_ASSUMPTION | AC-6, §3.1 verifier | The verifier assumes no same-id interleaving in the global JSONL file, but the sink is process-global and not process-safe; concurrent processes could interleave events with the same `run_id`. |

## Warnings (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.1 `verify_run_manifest` | The verifier requires the exact run-start working directory as `root`; misuse could yield silent verification failures. |
| W2 | GAP | AC-7, §3.1 `write_run_manifest` | A manifest write failure logs an error only when JSONL is enabled; OTLP-only or no-sink deployments have an observability gap. |
| W3 | GAP | AC-4, §3.1 timing | The spec mandates the write after metrics-export and OTLP-flush but does not specify orchestrator behavior if those steps raise; T-4/T-9 assume success. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | INFO | Frontmatter | `spec_version: 0.9.0` is a draft; not a defect. |
| I2 | INFO | Frontmatter | `goldfish_audit` references a prior round not present in this session. |
| I3 | INFO | §1 | The out-of-scope list is comprehensive and well-bounded. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|
| O1 | B1 | Navigator | 2026-12-12 | v0.10.0 declares `run_id` is generated as UUIDv4 by `_build_run_context()`; the writer regex is a path-safety check, not a format guarantee. | Contract clarified; no code change beyond the spec. |
| O2 | B2 | Navigator | 2026-12-12 | v0.10.0 declares one writer per `run_id` and cites the documented non-process-safe JSONL sink; US-012 adds no cross-process locking by design. | Accepted limitation. |
| O3 | W1 | Navigator | 2026-12-12 | A wrong `root` yields missing/mismatch problems, not a false `[]`; the contract already requires the run-start working directory. | No change. |
| O4 | W2 | Navigator | 2026-12-12 | The manifest write runs after the OTLP flush by design; JSONL is the only sink available at that point, so the failure is observable when JSONL is enabled. Terminal metrics, cleanup and notify still run. | Accepted limitation. |
| O5 | W3 | Navigator | 2026-12-12 | The existing orchestrator's metrics export is wrapped and `flush_otlp_events` is best-effort; v0.10.0 states both steps never raise, so the manifest step is always attempted. | Contract clarified. |
| O6 | I2 | Navigator | 2026-12-12 | Prior rounds are archived under `.poseidon/archive/specs/` for traceability; the current round is self-contained. | Informational only. |

## Auditor's note

Both blocking findings are about implicit writer/verifier assumptions. v0.10.0 makes `run_id` generation and the single-writer model explicit; the remaining warnings are either documented verifier behavior or accepted observability limits. The Navigator accepts the audit for Phase 2.
