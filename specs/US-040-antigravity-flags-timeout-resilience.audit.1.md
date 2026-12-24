---
audit: goldfish
version: 0.1.0
spec_id: US-040
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 7
findings_info: 6
audited_at: 2026-12-23
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-040 — Antigravity flags & timeout resilience

## Verdict

**audited** — 0 blocking, 7 warning, 6 info.

## Blocking findings (0)

None.

## Warnings (7)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | CONTRADICTION | §1 vs §2 AC-2, §3.1 | Section 1 states the timeout precedence fallback as `role.timeout_seconds > cli_timeout_seconds > 300.0`, whereas AC-2 and §3.1 specify `role.timeout_seconds > cli_timeout_seconds > None` and never define or confirm a `300.0` default anywhere in Sections 2–4 or `docs/context/execution.md`. |
| W2 | HIDDEN_ASSUMPTION | §2 AC-4, frontmatter `write_scope` | AC-4 requires `log_event("artifact_adopted_after_timeout", phase=phase, executor=executor, artifact_path=self._display_path(artifact_path))` to pass `validate_event`, but neither the spec nor `docs/context/orchestrator.md` states the `validate_event` contract or includes its defining module in `write_scope`. |
| W3 | GAP | §2 AC-2, §3.1, §4 T-2 | Section 3.1 specifies that `cli_timeout_seconds` and `roles.<name>.timeout_seconds` accept `None` (treated as unset), while AC-2 omits `None` from both its accepted and rejected lists and T-2 includes no test case for YAML `null`/`None` (unlike `policies`/`policy_mode` in `docs/context/config.md`, which reject `null`). |
| W4 | AMBIGUITY | §2 AC-3 | AC-3 passes `modified_since=started_at` to `read_owned_artifact` and defines stale as `mtime < started_at` without specifying when `started_at` is captured or its clock source (wall-clock matching `st_mtime` vs monotonic). |
| W5 | AMBIGUITY | §2 AC-3 | AC-3 handles structurally invalid artifacts via `if ... read_owned_artifact(...) returns (path, content, _)` without stating whether `read_owned_artifact` returns `None` or raises an exception that `execute` must catch. |
| W6 | GAP | §2 AC-3, §3.2, §4 T-3 | AC-3 and §3.2 require US-039 partial `last_step_count` and opt-in `write_cli_trace(..., timed_out=True)` handling to run after `_kill_process_tree` and before `read_owned_artifact` on timeout, yet T-3 does not cover verifying trace or `last_step_count` behavior on timeout (including when an artifact is subsequently adopted). |
| W7 | HIDDEN_ASSUMPTION | §2 AC-4, §3.1 | AC-4 relies on checking `delegator.adopted_after_timeout is True` in `PhaseRunner._run_phase`, while §3.1 directs `main.py` to pass `delegator=None` when `execution.timeout_seconds is None`, without specifying how `PhaseRunner` accesses `adopted_after_timeout` on the default delegator instance created for runs without a configured timeout. |

## Info (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | AMBIGUITY | §2 AC-4 | AC-4 requires printing a yellow warning with `markup=False` without specifying the exact message text or required keywords (unlike US-037 in `docs/context/orchestrator.md`). |
| I2 | GAP | §2 AC-2, §3.1 | The spec does not state whether `create_default_config()` omits, emits, or preserves `cli_timeout_seconds` and `roles.<name>.timeout_seconds` (unlike US-030's explicit note for `evidence_mode` in `docs/context/config.md`). |
| I3 | AMBIGUITY | §2 AC-5, §4 T-5 | AC-5 and T-5 do not state whether each listed token (`US-040`, `--disable-slash-commands`, `cli_timeout_seconds`, `artifact_adopted_after_timeout`) belongs only in its corresponding domain doc or in all three context docs. |
| I4 | GAP | §2 AC-3 | AC-3 specifies that `adopted_after_timeout` stays `False` when timeout artifact adoption fails but does not state whether `last_artifact_path` stays `None` (reset at the start of `execute`). |
| I5 | AMBIGUITY | §2 AC-2, §3.1 | The `poseidon run` guard `execution.timeout_seconds is not None and executor != "herdr"` constructs a `LocalCLIDelegator` even when `executor == "api"`, although Section 1 scopes the timeout to local CLIs. |
| I6 | AMBIGUITY | §2 AC-2 | AC-2 states `role.timeout_seconds > cli_timeout_seconds > None` without explicitly stating that `role.timeout_seconds` applies when the active role is resolved via `phase_roles` or `default_role` as well as an explicit `role` argument (per `docs/context/config.md`). |

## 8. Navigator overrides

None.

## Auditor's note

No blocking contradictions, untestable ACs, or scope-smuggling patterns were found across the spec and the three referenced context docs. Note W2 in particular before Phase 2 in case `validate_event` maintains an event allowlist outside `write_scope`.
