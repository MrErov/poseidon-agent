---
audit: goldfish
version: 0.1.0
spec_id: US-045
spec_version_audited: 0.1.2
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 7
findings_info: 6
audited_at: 2026-12-24
audited_by: 02-egm-goldfish-audit
audit_round: 3
---

# GOLDFISH AUDIT: US-045 — PyPI Release and When Not to Use

## Verdict

**audited** — 0 blocking, 7 warning, 6 info.

## Blocking findings (0)

None.

## Warnings (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | SCOPE_CREEP | §1 / AC-5 / §3.2 / T-5 | Documenting the engine-owned `.meta-skills/02..05` Keel Nav variant in `docs/{,es/,pt/}architecture.md` appears in `write_scope`, AC-5, §3.2, and T-5, but is absent from the §1 User Story. |
| W2 | AMBIGUITY | AC-4 / §3.1 | AC-4 says the localized "When NOT to use" heading appears "before" Quickstart with "§3.1 per-locale topic tokens", whereas §3.1 says "immediately before" and lists one cross-locale token set without stating whether `"Claude Code"`/`"Codex"` or `"prototyp"`/`"prototip"` are OR-ed, AND-ed, or mapped one-to-one per bullet. |
| W3 | AMBIGUITY | AC-5 / §3.2 / T-5 | AC-5 and T-5 do not define the exact observable strings or localized equivalents required in `docs/{,es/,pt/}architecture.md` for the `.meta-skills/02..05` Keel Nav variant or for proving standalone binaries are preserved. |
| W4 | AMBIGUITY | AC-3 / T-3 | AC-3 and T-3 require "zero static API tokens" in `publish-pypi` without specifying which YAML keys, secret names, or credential strings are prohibited. |
| W5 | GAP | AC-3 / T-3 | AC-3 explicitly requires existing `on:` triggers (`push.tags: ['v*']` and `workflow_dispatch`) to remain intact, whereas T-3 only states that existing binary-job tests stay green without naming `on:` trigger verification. |
| W6 | UNTESTABLE | AC-1 / T-1 | Because `uv lock --check --offline` is guarded by "when `uv` is on `PATH`", `test_command` (which runs pytest via `.venv\Scripts\python.exe`) can exit `0` without verifying `uv.lock` consistency. |
| W7 | HIDDEN_ASSUMPTION | AC-3 / §3.1 | The release smoke check asserts `poseidon --version` equals `poseidon $version`, although `docs/context/cli.md` does not document a `--version` flag or its output format. |

## Info (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | HIDDEN_ASSUMPTION | AC-1 / AC-5 / §3.1 | AC-1 and AC-5 rely on `pyproject.toml` defining an `api` optional-dependency extra (`poseidon-agent[api]`), which is neither verified by AC-1 nor documented in `docs/context/cli.md`. |
| I2 | GAP | AC-2 / §3.1 | §3.1 omits a `CHANGELOG.md` contract entry even though AC-2 defines strict heading-order and bullet-prefix requirements for it. |
| I3 | GAP | §3.1 / AC-3 / T-3 | §3.1 specifies Python 3.12 setup, `uv` setup, `.venv-smoke/bin/poseidon`, and `version` parsing from `pyproject.toml`, none of which are named in AC-3 or T-3. |
| I4 | AMBIGUITY | AC-4 / §3.1 | AC-4 forbids `git+https://` in a README "quickstart command" without specifying placement context for `v4.8.0` and `4.8.x`, whereas §3.1 forbids any `git+https://` "install line" across READMEs, `installation.md`, and `quickstart.md`. |
| I5 | HIDDEN_ASSUMPTION | §3.2 | §3.2 cites `SpecStateMachine` and `ADR-0001`, neither of which appears by name in `docs/context/cli.md` or `docs/context/00-overview.md` (`00-overview.md` lists only the `state_machine` context and `src/poseidon/spec_state_machine.py`). |
| I6 | AMBIGUITY | §1 | §1 declares bounded context "`cli` plus repository packaging, release automation, and public documentation", adding labels outside the 11 bounded contexts listed in `docs/context/00-overview.md`. |

## 8. Navigator overrides

None.

## Auditor's note

Spec is well-scoped for Phase 2 with no blocking gaps or contradictions against its out-of-scope list; the warnings primarily flag unpinned assertion details across AC-3/AC-4/AC-5, conditional lockfile verification, and the `architecture.md` documentation item absent from §1.
