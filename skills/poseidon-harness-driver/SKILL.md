---
name: poseidon-harness-driver
version: 0.1.0
schema_version: 1
description: Deterministic, fail-closed harness driver skill for external agents and CI pipelines orchestrating Poseidon Agent via certified schema-v1 JSON contracts.
compatible_with:
  - claude-code
  - codex
  - opencode
  - antigravity
  - cursor
  - generic-ci
consumes_commands:
  - "poseidon status --json"
  - "poseidon status --json --spec <path>"
  - "poseidon audit --json --spec <path>"
  - "poseidon run --phase 0 --json"
  - "poseidon run --phase 1a --json --spec <path> --context <navigator-story.md>"
  - "poseidon run --phase 2 --json --spec <path>"
  - "poseidon run --phase 3 --json --spec <path>"
  - "poseidon run --phase 4 --json --spec <path>"
---

# Poseidon Harness Driver Skill (`schema_version: 1`)

Drive Poseidon Agent strictly through its certified `schema_version: 1` JSON CLI contracts. Never scrape Rich terminal output, never bypass `SpecStateMachine`, never leak secrets or raw traces, and never self-approve human checkpoints.

> **Distribution:** Bundled in wheels and PyInstaller binaries (`skills/poseidon-harness-driver/SKILL.md`); inspect or redirect it read-only via `poseidon skill print` (preserving `.meta-skills/00..05` 6-file parity).

## 1. Consumed Commands & Flag Rules

| Purpose | Canonical Command | Notes |
|---|---|---|
| Discover workspace | `poseidon status --json` | Read-only; `stdout` JSON, empty `stderr` |
| Inspect single spec | `poseidon status --json --spec <path>` | Read-only; confined relative POSIX `<path>` |
| Phase `0` (bootstrap) | `poseidon run --phase 0 --json` | Explicit Navigator instruction only; no `--spec` (`spec: null`, `verdict: null`) |
| Phase `1a` (spec writer) | `poseidon run --phase 1a --json --spec <path> --context <navigator-story.md>` | Explicit Navigator instruction + Navigator-supplied Markdown story file only (`spec` non-null saved path, `verdict: null`) |
| Phase `1b` (blind audit) | `poseidon audit --json --spec <path>` | **Always** use `poseidon audit --json` (never `run --phase 1b`, never `--context`/`--resume`); use `poseidon audit --preflight --json --spec <path>` for offline zero-LLM spec validation |
| Phase `2` (TDD) | `poseidon run --phase 2 --json --spec <path>` | Unattended/external-executor dispatch when `gate == "pass"` and `requires_navigator_approval == false` (`verdict: null`); in-session coding agents implementing TDD directly within `write_scope` close the gate via `poseidon run --phase 2 --verify-only --json --spec <path>` (zero-LLM, runs `test_command`, writes `.tdd.<N>.evidence.json` + `.tdd.<N>.md`) |
| Phase `3` (ODD) | `poseidon run --phase 3 --json --spec <path>` | Explicit Navigator instruction only; never auto-dispatched from `next_action` |
| Phase `4` (drift) | `poseidon run --phase 4 --json --spec <path>` | Only when `gate == "pass"`, `requires_navigator_approval == false`, and `next_action == "run:4"` |

- **Subcommand flag separation:** `poseidon audit` accepts only `--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug` (and Typer's automatic `--no-debug`; the driver needs neither), `--force`, `--approved-by`, `--override-reason`, `--preflight`, `--json`. `--scope-gate`, `--test-command`, `--allow-unverified-tdd`, and `--verify-only` (Phase `2` only) exist **only** on `poseidon run`.
- **`--context` applicability:** mandatory on `1a` (`--context <navigator-story.md>` provided by Navigator; driver never fabricates content), optional (omitted by default) on `0`, `2`, `3`, `4`, and **forbidden** on `1b`.

## 2. Strict Envelope Schemas & Fail-Closed Parsing

Parse `stdout` **only** as one canonical JSON object (`stderr` carries Rich progress, Markdown, and diagnostics only).

### 2.1 `poseidon status --json [--spec <path>]` (no top-level `phase` key; fixed non-null types)
- **Success (`exit 0`, empty `stderr`, 6 keys):** `default_role` (str), `observability` (3 bool keys: `jsonl`, `metrics`, `traces`), `ok` (`true`), `phases` (list of 3-key objects: `id` in `0, 1a, 1b, 2, 3, 4`, `label` str, `ready` bool), `schema_version` (`1`), `specs` (list of 10-key objects).
- **`specs[]` entry (10 keys):**
  - `path` (confined relative POSIX str), `audit_rounds` (int), `max_audit_rounds` (int)
  - `status`: `draft`, `audited`, `approved`, `implemented`, `observed`, `certified`, `unknown`
  - `audit_evidence`: `ok`, `missing`, `invalid`
  - `drift`: `pending`, `no-drift`, `drifted`, `drifted-accepted`, `observation-blocked`, `missing-report`, `invalid-path`, `unknown`
  - `gate`: `pass`, `blocked` (`"blocked"` iff `blockers` is non-empty)
  - `blockers`: sorted list from `spec-unreadable`, `audit-evidence-missing`, `audit-evidence-invalid`, `audit-limit-reached`
  - `next_action`: `run:1b`, `run:2`, `run:3`, `run:4`, `none`
  - `requires_navigator_approval` (bool): `true` iff `(status == "audited" and audit_evidence == "ok") or (next_action == "run:1b" and audit_rounds >= max_audit_rounds)`
- **Error (`exit 2`, empty `stderr`, 4 keys):** `schema_version` (`1`), `ok` (`false`), `error` (`config-invalid`, `spec-outside-workspace`, `spec-not-found`), `detail` (`"invalid config.yaml"`, `"spec path is outside workspace"`, `"spec not found or not a regular file"`).

### 2.2 `poseidon audit --json` & `poseidon run --json` (exact 19 keys)
Keys: `artifacts`, `blockers`, `detail`, `duration_seconds`, `error`, `executor`, `exit_code`, `gate`, `model`, `next_action`, `ok`, `phase`, `requires_navigator_approval`, `run_id`, `schema_version`, `spec`, `spec_status`, `usage`, `verdict`.

- **Shared enums:** `blockers`, `gate`, and `next_action` share the exact enums and semantics of `status --json` `specs[]`. On any error (`ok: false`), they are always `blockers: []`, `gate: "blocked"`, `next_action: "none"`.
- **Exit codes & channels:**
  - `exit 0` (`ok: true`, `error: null`, `detail: null`): canonical 19-key JSON on `stdout`, Rich/Markdown/progress on `stderr`. Note: `1b` `rejected`, `4` `drifted`, and `4` `observation-blocked` all exit `0` — always decide from `verdict`/`spec_status`/`gate`/`blockers`/`next_action`/`requires_navigator_approval`.
  - `exit 2` (`ok: false`, empty `stderr`, static `detail` only):
    - `invalid-arguments`: `"--json cannot be combined with --interactive"`, `"--json requires --phase"`, `"invalid --executor value"`, `"--spec must not be blank"`, `"audit requires --spec when specs/ does not contain exactly one spec"`, `"spec path is outside workspace"`, `"spec not found or not a regular file"`, `"--preflight cannot be combined with --force"`, `"--verify-only cannot be combined with --interactive"`, `"--verify-only requires --phase 2"`, `"--verify-only cannot be combined with --resume"`, `"--verify-only cannot be combined with --allow-unverified-tdd"`, or `"--verify-only cannot be combined with --scope-gate"`.
    - `config-invalid`: `"invalid config.yaml"`.
    - Native Click/Typer unknown-option parse errors emit empty `stdout` and error text on `stderr` (`exit 2`).
  - `exit 1` (`ok: false`, Rich/diagnostics on `stderr`):
    - Sanitized engine `detail`: `invalid-input`, `gate-blocked`, `scope-violation`, `tdd-evidence-failed`, `policy-violation`, `artifact-invalid`, `illegal-transition`.
    - `executor-failed`: fixed static `detail` `"executor execution failed"` on `stdout`; inspect `stderr` (and `.poseidon/traces/<run_id>.jsonl` path reference if `POSEIDON_TRACE=1`) for diagnostics without echoing secrets.
    - `internal-error`: fixed static `detail` `"unexpected run failure"`.

### 2.3 Fail-Closed Parse & Nullability Stop
**STOP & escalate immediately** if any check fails:
- `stdout` is empty, invalid JSON, contains ANSI escape sequences, or has trailing non-JSON text.
- `schema_version != 1`, or any top-level or nested object has missing/extra keys (except `usage`, where any non-empty subset of `{prompt_tokens, completion_tokens, cost_usd}` is valid and keys outside those 3 are rejected).
- Process exit code disagrees with envelope (`status`: `ok: true` ↔ `exit 0`, `ok: false` ↔ `exit 2`; `run`/`audit`: `exit_code ==` process exit and `ok == (exit_code == 0)`).
- Any value is outside its enum: `error` (11 `run`/`audit` or 3 `status`), `executor` (`api`, `antigravity`, `claude-code`, `codex`, `opencode`, `herdr`), `status`, `audit_evidence`, `drift`, `spec_status`, `next_action`, `gate`, `blockers`, per-phase `verdict`, `phase` (`0, 1a, 1b, 2, 3, 4`; reject custom/unknown), or `phases[].id`.
- Any `run`/`audit` nullability rule is violated:
  - **Always non-null:** `schema_version` (`1`), `ok` (bool), `exit_code` (`0/1/2`), `gate`, `next_action`, `blockers` (list), `requires_navigator_approval` (bool), `artifacts` (sorted unique confined relative POSIX regular non-symlink paths; `[]` on errors), `duration_seconds` (`>= 0`; `0.0` on pre-execution errors).
  - **`error` & `detail`:** both `null` on `exit 0`; both non-empty strings on `exit 1` or `2`.
  - **`phase`:** canonical non-null on every driver invocation (`null` only on `run --json` without `--phase`, which the driver never invokes).
  - **`executor` & `model`:** `null` before `ConfigManager().resolve(...)` succeeds (`invalid-arguments`, `config-invalid`); after resolution, `executor` is in the 6 valid executors and `model` is a non-empty string or `null` when inapplicable (e.g. local CLI without `--model`).
  - **`spec`:** confined relative POSIX regular non-symlink path when one exists/was produced; `null` on Phase `0`, pre-spec errors, or absent/unconfined/symlinked spec.
  - **`spec_status`:** `null` on Phase `0`, all errors, and spec-less success; otherwise valid `status` enum.
  - **`verdict`:** `null` on errors and Phases `0`, `1a`, `2`; on `1b` success `audited` or `rejected`; on `3` success `approved`, `observed`, or `null`; on `4` success `no-drift`, `drifted`, `drifted-accepted`, `observation-blocked`, or `null`.
  - **`run_id`:** non-empty string after `run_context` init; `null` on pre-`run_context`/pre-execution errors, `invalid-arguments`, `config-invalid`, or `herdr --resume`.
  - **`usage`:** `null` when unreported (local CLI without tokens, pre-execution errors, `herdr --resume`); otherwise non-empty dict subset of `prompt_tokens` (int `>= 0`), `completion_tokens` (int `>= 0`), `cost_usd` (number `>= 0`).

## 3. Deterministic Decision Loop

- **(0) Entry, cardinality & explicit-only phases:** Start with `poseidon status --json`.
  - Without `--spec`: `len(specs) == 1` → `target = specs[0].path` (pass `--spec <path>` on all subsequent commands); `len(specs) == 0` → no auto-dispatch (run `0` or `1a` only on explicit Navigator instruction; else **STOP & escalate**); `len(specs) > 1` → **STOP & escalate** asking Navigator to select `--spec <path>`.
  - With `--spec <path>`: `specs` must contain exactly 1 entry whose `path` equals the confined relative POSIX path; otherwise **STOP & escalate**.
  - Phases `0`, `1a` (requires Navigator-provided `--context <navigator-story.md>`; if missing, **STOP & escalate**), and `3` never dispatch from `next_action` — only on explicit Navigator instruction. After Phase `0` `exit 0`, re-query `poseidon status --json` without `--spec` and re-enter Rule `(0)` cardinality. After Phase `1a` `exit 0`, re-query `poseidon status --json --spec <path>` requiring 1 exact-path entry before `(1)`–`(5)`. After explicit Phase `3` `exit 0`, re-query `poseidon status --json --spec <path>`, report checkpoint, and **STOP & escalate** so Navigator dispatches Phase `4`.
- **(1) Approval gate:** If `requires_navigator_approval == true` → **STOP & escalate**.
- **(2) Blocked gate (`gate == "blocked"`, `requires_navigator_approval == false`):** If `next_action == "run:1b"`, `audit_rounds < max_audit_rounds`, and non-empty `blockers` consists exclusively of `audit-evidence-missing` and/or `audit-evidence-invalid` → run `poseidon audit --json --spec <path>`. If `blockers` contains `spec-unreadable`, `audit-limit-reached`, or any other value, or `next_action != "run:1b"` → **STOP & escalate**.
- **(3) Open gate (`gate == "pass"`, `requires_navigator_approval == false`):**
  - `run:1b` → `poseidon audit --json --spec <path>`
  - `run:2` → `poseidon run --phase 2 --json --spec <path>` (or `poseidon run --phase 2 --verify-only --json --spec <path>` after an active coding-agent driver implements RED → GREEN directly in-session within `write_scope`)
  - `run:3` → **STOP & escalate** (human observation gate when Section `6` is present; specs without Section `6` route directly to `run:4` from `implemented`)
  - `run:4` → `poseidon run --phase 4 --json --spec <path>`
  - `none` with `status == "certified"` → **COMPLETE**
- **(4) Post-run `exit 0`:**
  - `0` (`verdict: null`) → re-query `poseidon status --json` without `--spec` and re-enter Rule `(0)`.
  - `1a` or `2` (`verdict: null`) → re-query `poseidon status --json --spec <path>` (require 1 exact-path entry, else **STOP & escalate**) and dispatch from refreshed state.
  - `1b` `audited` → **STOP & escalate** for Navigator Phase `2` approval.
  - `1b` `rejected` → **STOP & report** audit artifact for spec revision. If `audit-limit-reached` (`3/3`) is in `blockers`, apply the single-agent **Propose → Probe → Compose** rescue protocol before requesting an override: (1) **Propose** 2 concrete options to the Navigator from `audit.3.md` (simplify conflicting abstraction or split spec); (2) **Probe** the revised draft offline via `poseidon audit --preflight --json --spec <path>` (zero LLM, zero audit rounds); (3) **Compose** and request the single authorized R4 override (`--force --approved-by Navigator`) only after preflight exits `0`.
  - `3` (any verdict `approved`, `observed`, or `null` after explicit Navigator-authorized run) → re-query `poseidon status --json --spec <path>`, report checkpoint, and **STOP & escalate** before Phase `4`.
  - `4` `no-drift` or `drifted-accepted` with `spec_status == "certified"` → **COMPLETE**; otherwise (`spec_status != "certified"`, `drifted`, `observation-blocked`, or `verdict: null`) → **STOP & escalate**.
- **(5) Errors & catch-all:** Any `exit 1`, `exit 2`, fail-closed parse error, or unlisted `(gate, blockers, next_action, status)` (including `next_action == "none"` with `status != "certified"`) → **STOP & escalate**. Never guess or blind-retry.

## 4. Security & Governance Rules (Non-Negotiable)

1. **Blind Phase `1b`:** Never pass `--context` or `--resume` to Phase `1b`; always invoke `poseidon audit --json --spec <path>` instead of `poseidon run --phase 1b`.
2. **No autonomous governance/override flags:** Never emit `--force`, `--approved-by`, `--override-reason` (on `audit`/`run`) or `--scope-gate`, `--scope-gate off`, `--test-command`, `--allow-unverified-tdd` (on `run` only) unless explicitly authorized by the Navigator for that invocation. Never fabricate `--approved-by`.
3. **No self-approval or auto-advancing human checkpoints:** Never self-approve or auto-advance (i) Phase `2` when `requires_navigator_approval == true`, (ii) Phase `3` or human observation (`observed` is never assumed, self-labeled, or self-approved; always STOP at `run:3` and after any explicit Phase `3` run before Phase `4`), or (iii) overrides when `requires_navigator_approval == true`. Never invoke `poseidon approve` or `poseidon observe` autonomously; run them only after explicit Navigator approval in the current session (recording the Navigator's name and verdict verbatim).
4. **Strictly non-interactive:** Never pass `-i` or `--interactive`.
5. **No secret or raw-config disclosure:** Never read, print, or echo secrets, `.env`, `config.yaml` contents, OTLP/webhook URLs, or raw traces from `.poseidon/traces/`.
6. **Single state owner (`SpecStateMachine`):** Never edit spec frontmatter (`status`, `goldfish_audit`, `drift_report`) directly to unlock gates (ADR-0001).
7. **Navigator-authorized continuous flow (interactive sessions only):** When the Navigator explicitly asks to run a spec straight through in the current interactive session (never in unattended CI), the driver may advance from `1b` (`verdict: audited`, `0` blocking) directly to Phase `2` without pausing for `poseidon approve`, and may run `poseidon approve` or `poseidon observe` when explicitly directed by the Navigator — stopping only on real failures or blockers (`rejected` at audit limit, `gate: blocked`, `drifted`, executor/test errors) or before git commit, push, tag, or release.

## 5. Navigator Checkpoint Report

At every **STOP**, **COMPLETE**, or failure, report these structured fields to the Navigator:
`spec`, `spec_status`, `verdict`, `gate`, `blockers`, `next_action`, `requires_navigator_approval`, `artifacts`, `run_id`, plus `error` and `detail` on failure.
