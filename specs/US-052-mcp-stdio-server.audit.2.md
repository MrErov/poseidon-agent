---
audit: goldfish
version: 0.1.0
spec_id: US-052
spec_version_audited: 0.1.1
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 5
findings_info: 4
audited_at: 2026-12-26
audited_by: 02-egm-goldfish-audit
audit_round: 2
---

# GOLDFISH AUDIT: US-052 — Read-Only MCP Stdio Server (`poseidon mcp serve`)

## Verdict

**audited** — 0 blocking, 5 warning, 4 info.

## Blocking findings (0)

None.

## Warnings (5)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | §3.1, AC-3 | `§3.1` marks `spec` as `required` in `poseidon_checks_verify`'s `inputSchema` and rejects "extra/mistyped tool args" with `-32602`, leaving unspecified whether an omitted `spec` argument returns `-32602` or falls under `AC-3`'s `isError: true` phrasing for a "missing" spec. |
| W2 | GAP | §3.2, T-3 | `§3.2` lists six exact plain static error strings for `poseidon_checks_verify` and `T-3` asserts exact matches, without mapping which specific failure condition (such as symlinked sidecar, malformed JSON manifest, non-object JSON manifest, or empty path) produces which string. |
| W3 | GAP | §3.1 | `§3.1` requires importing `resolve_effective_skill` from `provision`, but no AC, contract rule, or test references any call to or behavior depending on it. |
| W4 | GAP | §3.2, AC-2 | `docs/context/cli.md` states that read-only/contract modules never follow symlinks, yet `§3.2` lists `workspace`, `specs/`, specs, `.checks.yaml`, and manifests without stating whether a symlinked `config.yaml` is rejected via `os.lstat` before invoking `ConfigManager`. |
| W5 | GAP | §3.1, AC-1 | `§3.1` restricts `id` types only when building `-32600` responses for non-dict, bad-`jsonrpc`, or bad-`method` inputs, leaving unspecified whether an invalid `id` type (`bool`, `float`, `list`, `dict`) on an otherwise valid request returns `-32600`. |

## Info (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | GAP | AC-2, AC-3, §3.2 | `tools/call` contracts specify `content[0].text` and `isError` without stating the `"type": "text"` field on MCP content items. |
| I2 | AMBIGUITY | AC-3, §3.1 | `poseidon_checks_verify` loads and parses an optional `manifest` JSON object yet passes `include_manifest_check=False` to `verify_checks` without stating the expected behavior when a `.checks.yaml` contains manifest-related checks. |
| I3 | AMBIGUITY | AC-1, §3.1 | `§3.1` defines `params` validation only for `tools/call`, leaving unspecified whether `initialize` ignores client `protocolVersion`/`params`, whether `ping`/`tools/list` reject unexpected `params`, and whether `notifications/initialized` sent with an `"id"` returns `-32601`. |
| I4 | HIDDEN_ASSUMPTION | AC-4, T-4 | `AC-4` requires "zero writes, zero network calls, zero subprocesses" during `poseidon mcp serve`, but `T-4` does not state how zero network calls and zero subprocesses are observed on the real subprocess invocation path. |

## 8. Navigator overrides

None.

## Auditor's note

Spec meets all Section 7 gates (113 lines, 5 ACs mapped 1:1 to T-1..T-5, aligned with `docs/context/cli.md`, no out-of-scope smuggling). No blocking gaps were found; the warnings above identify edge-case ambiguities worth tracking during Phase 2 test authoring.
