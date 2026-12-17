---
audit: goldfish
version: 0.1.0
spec_id: US-022
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 4
findings_info: 3
audited_at: 2026-12-16
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-022 — Reproducible CI matrix and wheel smoke

## Verdict

**audited** — 0 blocking, 4 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | GAP | AC-4, Test Plan T-4 | AC-4 requires runtime verification ("installed console script and `python -m poseidon --version` both print `poseidon` plus the version") but T-4 is a unit test that only parses YAML; no test verifies the wheel actually installs and the CLI works in a clean environment. |
| W2 | HIDDEN_ASSUMPTION | AC-4 | AC-4 hardcodes "currently `poseidon 4.5.0`" as if the version were stable, while T-4 correctly compares against `pyproject.toml`; the AC text implies a fixed version that will drift. |
| W3 | CONTRADICTION | Test Plan T-4 | T-4 is labeled "unit" but its description asserts runtime behavior (fresh-venv wheel-only install, console script smoke, module version smoke) which cannot be verified without executing the workflow steps. |
| W4 | AMBIGUITY | AC-5 | Guardrail "no `secrets.` reference" uses incorrect GitHub Actions syntax — secrets are referenced as `${{ secrets.NAME }}`, not bare `secrets.`; the pattern to forbid is unclear. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | VOCABULARY_MISMATCH | User Story (bounded context) | Bounded context `ci` references `docs/context/00-overview.md` but that document lists 11 contexts and `ci` is not among them (the user story calls it "workflow infrastructure"). |
| I2 | AMBIGUITY | AC-1 | AC-1 requires "each with `timeout-minutes`" for all three jobs but specifies no minimum values; implementer must choose arbitrarily. |
| I3 | SCOPE_CREEP_RISK | Test Plan T-5 | T-5 combines AC-5 (workflow guardrails) and AC-6 (CONTRIBUTING.md content) in a single test; separate tests would improve isolation and failure diagnosis. |

## 8. Navigator overrides

None.

## Auditor's note

Spec is complete and implementable. Warnings W1–W3 reflect the inherent limitation of offline YAML-only tests for a workflow whose critical success criterion (wheel installs and CLI runs) is a runtime property; the spec's own Risks section acknowledges this. Navigator should ensure the implementer adds the `package` job steps matching the locally verified commands and validates the first live push as evidence.