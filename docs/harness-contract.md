# Harness Contract (Schema v1)

This document defines the stable machine-readable contract for external harnesses and CI pipelines driving Poseidon Agent.

## Versioning Policy

- Every harness JSON response includes `"schema_version": 1`.
- Breaking changes (removing/renaming keys, narrowing allowed enum values, or changing exit-code semantics) increment `schema_version`.
- Output is always canonical JSON on `stdout` (`sort_keys=True`, `indent=2`, `ensure_ascii=False`, trailing newline, no ANSI codes). Read-only `poseidon status --json` keeps `stderr` empty; `poseidon run --json` routes Rich progress, notices, Markdown, and detailed executor diagnostics to `stderr` (keeping `stderr` empty on `invalid-arguments` and `config-invalid`).

## `poseidon status --json [--spec PATH]`

Read-only inspection of workspace phases, observability flags (never endpoint values), and spec lifecycle state. Performs zero file writes, zero network calls, and never follows symlinks for reads.

### Success Envelope (`exit 0`)

```json
{
  "default_role": "tester",
  "observability": {
    "jsonl": false,
    "metrics": false,
    "traces": false
  },
  "ok": true,
  "phases": [
    { "id": "0", "label": "Context Bootstrap", "ready": true },
    { "id": "1a", "label": "Spec Writer", "ready": true },
    { "id": "1b", "label": "Goldfish Audit", "ready": true },
    { "id": "2", "label": "TDD Cycle", "ready": true },
    { "id": "3", "label": "ODD Vertical Slice", "ready": true },
    { "id": "4", "label": "Drift Control", "ready": true }
  ],
  "schema_version": 1,
  "specs": [
    {
      "audit_evidence": "ok",
      "audit_rounds": 1,
      "blockers": [],
      "drift": "pending",
      "gate": "pass",
      "max_audit_rounds": 3,
      "next_action": "run:2",
      "path": "specs/US-044-status-json-goldfish-resume-guard.spec.md",
      "requires_navigator_approval": true,
      "status": "audited"
    }
  ]
}
```

### Ordering and Field Formats

- `phases[]`: fixed canonical order `("0", "1a", "1b", "2", "3", "4")`. `ready: bool` reflects unified effective resolution (local regular non-symlink `.meta-skills/<file>` first, then bundled canonical skills when absent; local symlinks or non-regular conflicts fail closed as `ready: false`). Exact object keys remain `{"id", "label", "ready"}`.
- `specs[]`: sorted lexicographically by `path`. When `--spec PATH` is given, `specs[]` contains only that single confined regular file (accepted inside or outside `specs/`).
- `path`: workspace-relative POSIX string (`/` separators, no leading `./` or `/`).
- `blockers[]`: lexicographically sorted list of state-machine blocker codes.
- `max_audit_rounds`: integer matching `MAX_AUDIT_ROUNDS` (`3`).
- `drift`: recorded drift verdict string (`pending`, `no-drift`, `drifted`, `drifted-accepted`, `observation-blocked`, `missing-report`, `invalid-path`, or `unknown`).

### State-Machine Rules (`next_action`, `blockers`, `gate`, `requires_navigator_approval`)

| `status` | `audit_evidence` | `audit_rounds` | `next_action` | `blockers` | `gate` | `requires_navigator_approval` |
|---|---|---|---|---|---|---|
| `draft` | any | `< 3` | `run:1b` | `[]` | `pass` | `false` |
| `draft` | any | `>= 3` | `run:1b` | `["audit-limit-reached"]` | `blocked` | `true` |
| `audited` | `ok` | any | `run:2` | `[]` | `pass` | `true` |
| `approved` | `ok` | any | `run:2` | `[]` | `pass` | `false` |
| `implemented` | `ok` | any | `run:3` (with §6) / `run:4` (without §6) | `[]` | `pass` | `false` |
| `observed` | `ok` | any | `run:4` | `[]` | `pass` | `false` |
| `audited\|approved\|implemented\|observed` | `missing\|invalid` | `< 3` | `run:1b` | `["audit-evidence-<state>"]` | `blocked` | `false` |
| `audited\|approved\|implemented\|observed` | `missing\|invalid` | `>= 3` | `run:1b` | `["audit-evidence-<state>", "audit-limit-reached"]` | `blocked` | `true` |
| `certified` | `ok` | any | `none` | `[]` | `pass` | `false` |
| `certified` | `missing\|invalid` | any | `none` | `["audit-evidence-<state>"]` | `blocked` | `false` |
| `unknown` | `invalid` | disk count | `none` | `["spec-unreadable"]` | `blocked` | `false` |

**Key invariants:**

1. **`gate` is strictly the state-machine gate:** `"blocked"` iff `len(blockers) > 0`, `"pass"` iff `len(blockers) == 0`. It never mixes human-approval policy into engine readiness.
2. **`requires_navigator_approval` is a separate driver policy signal:**
   - `true` when `status == "audited"` and `audit_evidence == "ok"`: drivers must require `requires_navigator_approval == false` (or explicit Navigator confirmation) before invoking Phase 2. Human Navigators record approval via `poseidon approve --spec PATH --approved-by NAME [--reason TEXT] [--json]` (external harnesses must never invoke it autonomously).
   - `true` when `next_action == "run:1b"` and `audit_rounds >= MAX_AUDIT_ROUNDS` (`3`): requires Navigator override via `--force --approved-by NAME`.
3. **Unreadable confined specs** (discovered or passed via `--spec`) exit `0` with `status: "unknown"`, `drift: "unknown"`, `audit_evidence: "invalid"`, `gate: "blocked"`, `next_action: "none"`, `blockers: ["spec-unreadable"]`.

### Error Envelope (`exit 2`)

Errors emit deterministic JSON on `stdout` (empty `stderr`) with fixed static `detail` messages so raw config contents, secrets, and OTLP URLs are never disclosed:

```json
{
  "detail": "invalid config.yaml",
  "error": "config-invalid",
  "ok": false,
  "schema_version": 1
}
```

| `error` | `detail` | Trigger |
|---|---|---|
| `config-invalid` | `"invalid config.yaml"` | `config.yaml` fails parsing or validation (checked first; takes precedence over `--spec`). |
| `spec-outside-workspace` | `"spec path is outside workspace"` | Explicit `--spec` escapes workspace root (absolute outside root, `..` traversal, or escaping symlink). |
| `spec-not-found` | `"spec not found or not a regular file"` | Confined explicit `--spec` is missing, non-regular (e.g. directory), or contains a symlink component (symlinks are never followed). |

## `poseidon run --phase <PHASE> --json [...]`

Strictly non-interactive execution of any phase (`0`, `1a`, `1b`, `2`, `3`, `4`, aliases/stems/custom) across all executors (`api`, `claude-code`, `codex`, `opencode`, `antigravity`, `herdr`), plus zero-LLM `poseidon run --phase 2 --verify-only` (`US-055`) which verifies `test_command`, writes `specs/<name>.tdd.<N>.evidence.json` + `specs/<name>.tdd.<N>.md`, and transitions `status` to `implemented` without invoking an LLM (`model: null`, `usage: null`). Never invokes `questionary`.

### Canonical 19-Key Envelope (`exit 0`, `1`, or `2`)

```json
{
  "artifacts": ["specs/US-047.audit.1.md"],
  "blockers": [],
  "detail": null,
  "duration_seconds": 1.234,
  "error": null,
  "executor": "claude-code",
  "exit_code": 0,
  "gate": "pass",
  "model": null,
  "next_action": "run:2",
  "ok": true,
  "phase": "1b",
  "requires_navigator_approval": true,
  "run_id": "550e8400-e29b-41d4-a716-446655440000",
  "schema_version": 1,
  "spec": "specs/US-047.spec.md",
  "spec_status": "audited",
  "usage": null,
  "verdict": "audited"
}
```

- **Success (`ok: true`, `exit_code: 0`):** `verdict` reports `effective_verdict` when present else `verdict` (`1b`: `audited|rejected`; `3`: `approved|observed|null`; `4`: `no-drift|drifted|drifted-accepted|observation-blocked|null`; `0`/`1a`/`2`/custom/`herdr --resume`: `null`). Goldfish `rejected`, Drift `drifted`, and `observation-blocked` return `ok: true, exit_code: 0` with post-run `spec_status`, `gate`, `next_action`, `blockers`, and `requires_navigator_approval` from `spec_status_entry` (when a confined regular non-symlink spec exists; otherwise spec-less defaults `gate: "pass"`, `next_action: "none"`, `blockers: []`, `requires_navigator_approval: false`). `artifacts` lists unique sorted confined regular non-symlink POSIX paths from `{artifact_path, tdd_evidence_path}`.
- **`herdr --resume` (non-`1b`):** sets `run_id: null`, `artifacts: []`, `verdict: null`, `usage: null`, measured `duration_seconds`, and routes terminal Markdown to `stderr`.
- **Errors (`ok: false`, `gate: "blocked"`, `next_action: "none"`, `blockers: []`, `requires_navigator_approval: false`, `spec_status: null`, `verdict: null`, `artifacts: []`):**

| `error` | `exit_code` | `detail` | Trigger |
|---|---|---|---|
| `invalid-arguments` | `2` | fixed static string (`stderr` empty) | `-i`/`--interactive`, missing/blank `--phase` (even with `--resume`), invalid CLI `--executor`, or invalid `--verify-only` combination (non-Phase-2, `--interactive`, `--resume`, `--allow-unverified-tdd`, or `--scope-gate` other than `off`). |
| `config-invalid` | `2` | `"invalid config.yaml"` (`stderr` empty) | `config.yaml` fails parsing/validation (`executor`/`model` remain `null`). |
| `invalid-input` | `1` | sanitized engine message | Unknown phase, missing cold memory, local `.meta-skills` symlink conflict, missing API `--model`, Phase `1b` `--resume`, unsupported `--resume` executor, preflight/audit-limit failure. |
| `gate-blocked` | `1` | sanitized engine message | State-machine `GateError` (runs before cold-memory load). |
| `scope-violation` | `1` | sanitized engine message | `scope_gate: enforce` violation. |
| `tdd-evidence-failed` | `1` | sanitized engine message | `evidence_mode: enforce` TDD check failure. |
| `policy-violation` | `1` | sanitized engine message | `policy_mode: enforce` deny rule (`preflight`/`terminal`). |
| `artifact-invalid` | `1` | sanitized engine message | `ArtifactValidationError` or `ArtifactSaveError`. |
| `illegal-transition` | `1` | sanitized engine message | Disallowed `SpecStateMachine` transition. |
| `executor-failed` | `1` | `"executor execution failed"` | `CompletionError`/`DelegationError` (detailed diagnostics go to `stderr` and, when `POSEIDON_TRACE=1`, `.poseidon/traces/<run_id>.jsonl`). |
| `internal-error` | `1` | `"unexpected run failure"` | Unexpected runtime exception. |

- **Exclusions & sanitization:** raw prompts, cold memory, LLM/CLI response bodies, raw traces (`POSEIDON_TRACE=1` stays on disk), raw `config.yaml`, and URLs/secrets never enter JSON. `sanitize_run_detail` strips ANSI, redacts env OTLP/webhook URLs, any `http(s)://` URL, basic-auth URLs, and secret patterns (`scrub_text_secrets`), collapses whitespace, and caps at `500` chars. `usage` retains only finite non-negative `prompt_tokens`/`completion_tokens` (ints) and `cost_usd` (float) or `null`.

## `poseidon audit`

First-class non-interactive entry point for Phase 1b (`goldfish`) blind specification audits. Never calls `questionary` or the interactive wizard, and does not expose `--phase`, `--context`, `--resume`, `-i`/`--interactive`, `--scope-gate`, `--test-command`, or `--allow-unverified-tdd` (passing any disallowed flag fails natively via Click/Typer with empty `stdout`, Typer error on `stderr`, and `exit 2`).

- **Allowed options:** `--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug/--no-debug`, `--force`, `--approved-by`, `--override-reason`, `--preflight`, `--json`.
- **Offline probe (`--preflight`, `US-056`):** runs `probe_spec_preflight` read-only with zero LLM calls, zero `ConfigManager`/`PhaseRunner` invocations, and zero audit rounds (`--preflight --force` fails first with `exit 2` `"--preflight cannot be combined with --force"`). Emits exit `0` (`ok: true`, warnings on `stderr` under `--json`) or exit `1` (`invalid-input`, sanitized `detail`).
- **Spec & confinement pre-checks (before `load_dotenv`/`ConfigManager`/`PhaseRunner`):** auto-detects `--spec` only when `specs/` contains exactly one `*.spec.md`; both explicit `--spec` and the unique auto-detected candidate must pass `resolve_confined_spec(candidate, root)`. Invalid CLI `--executor`, blank `--spec`, missing `--spec` with `0` or `> 1` specs, or unconfined/missing/symlinked specs fail closed with `exit 2` (in `--json`: canonical 19-key envelope with `error: "invalid-arguments"`, `phase: "1b"`, `executor: null`, `model: null`, `spec: null`, `run_id: null`, `duration_seconds: 0.0`, `usage: null`, `artifacts: []`, empty `stderr`).
- **JSON contract (`--json`):** reuses the exact 19-key `schema_version: 1` canonical envelope from `poseidon run --json` (`phase: "1b"`), with identical exit codes (`0` for `audited`/`rejected`, `1` for post-precheck runtime/domain/executor errors, `2` for `invalid-arguments`/`config-invalid`) and `stderr` routing for Rich/Markdown/`--debug`/executor diagnostics.

## `poseidon approve` & `poseidon observe`

Non-interactive offline human-Navigator decision commands backed by `SpecStateMachine` and `verify_audit_evidence` (zero LLM, network, subprocess, or `questionary` calls). External harnesses must never invoke `poseidon approve` or `poseidon observe` autonomously.

- **`poseidon approve --spec PATH --approved-by NAME [--reason TEXT] [--json]`:** transitions a confined `audited` spec with valid historical audit evidence (`audit=ok`) atomically to `approved` without adding spec frontmatter keys, and emits best-effort `human_approval` to `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1`.
- **`poseidon observe --spec PATH --verdict approved|failed|blocked --observed-by NAME [--notes TEXT] [--json]`:** validates `approved`/`implemented` status and historical audit evidence, atomically writes/overwrites `specs/<spec_name>.observation.md` (matching `templates/observation-report.template.md`; failing closed on symlinked `specs/` or target), transitions spec `status` to `observed` only when normalized `verdict == "approved"` (rolling back the observation file if `transition()` fails), and emits best-effort `human_observation` when `POSEIDON_LOG_JSON=1`.
- **Canonical 16-key `schema_version: 1` envelope (`--json`, `stdout` only, empty `stderr`, zero ANSI):** `actor`, `artifact`, `blockers`, `command` (`"approve"` or `"observe"`), `detail`, `error`, `exit_code` (`0`, `1`, `2`), `gate`, `next_action`, `ok`, `reason`, `requires_navigator_approval`, `schema_version` (`1`), `spec`, `spec_status`, `verdict`.
- **Exit codes & error codes:**
  - `exit 0` (`ok: true`, `error: null`, `detail: null`): refreshed `spec_status_entry` fields (`approve`: `spec_status: "approved"`, `next_action: "run:2"`, `requires_navigator_approval: false`; `observe`: `spec_status: "observed"`, `next_action: "run:4"` on `approved`, unchanged `spec_status` on `failed`/`blocked`).
  - `exit 2` (`ok: false`, `actor/reason/spec/spec_status/artifact/verdict: null`, `gate: "blocked"`, `next_action: "none"`, `blockers: []`, `requires_navigator_approval: false`): `invalid-arguments` (fixed static detail), `spec-outside-workspace` (`"spec path is outside workspace"`), `spec-not-found` (`"spec not found or not a regular file"`). Native Click/Typer omitted-required-option errors exit `2` on `stderr`.
  - `exit 1` (`ok: false`, same null error fields, sanitized single-line `detail` capped at `500` chars): `gate-blocked`, `illegal-transition`, `artifact-save-failed`.

## Phase 1b Blind Isolation & Keel Nav Variant

- **Fail-closed `--resume` rejection:** Phase 1b (`1b`, `goldfish`, `02-egm-goldfish-audit`) rejects any non-None `--resume` / `resume_session` (including empty/whitespace strings) with `InputValidationError` across both `api` and `herdr` before cold memory, `MAX_AUDIT_ROUNDS`, spec preflight, session load, or model calls.
- **`--context` escape hatch:** explicit `--context` remains supported in `poseidon run --phase 1b` (`US-041`) as an operator escape hatch; `poseidon audit` does not expose `--context` or `--resume`, and harness drivers should use `poseidon audit --json`. Context isolation is not OS sandboxing.
- **Engine-owned `.meta-skills/02..05` Keel Nav variant:** bundled `.meta-skills/02..05` follow the Keel Nav protocol while delegating spec frontmatter transitions (`status`, `goldfish_audit`, `drift_report`) exclusively to `SpecStateMachine` (ADR-0001) rather than agent self-edits.

## Harness Driver Contract

External harnesses and CI agents (Claude Code, Codex, OpenCode, Antigravity, Cursor, CI) should load the canonical driver skill at [skills/poseidon-harness-driver/SKILL.md](../skills/poseidon-harness-driver/SKILL.md), bundled in wheels and PyInstaller binaries and printed read-only via `poseidon skill print` (`.meta-skills/00..05` remains unchanged at 6 canonical phase skills).

- **Deterministic loop:** start with `poseidon status --json` (enforcing `specs[]` cardinality `0`/`1`/`>1` or exact `--spec` match), dispatch `poseidon audit --json --spec <path>` for Phase `1b` and `poseidon run --phase <2|4> --json --spec <path>` only when `gate == "pass"` and `requires_navigator_approval == false`, keep Phases `0`, `1a` (`--context <navigator-story.md>`), and `3` explicit-Navigator-only (always stopping at `run:3` and after any explicit Phase `3` run before Phase `4`), and re-verify via `poseidon status --json --spec <path>`.
- **Strict fail-closed parsing:** parse `stdout` strictly as canonical `schema_version: 1` JSON (6/4-key `status` or 19-key `run`/`audit`), rejecting missing/extra keys (except partial valid `usage` subsets), ANSI/trailing text, out-of-enum fields (including `executor`, `status`, `audit_evidence`, `drift`, `spec_status`, `verdict`, `error`, `phase`), invalid nullability, or process exit-code mismatches. Both `audited` and `rejected` in Phase `1b` exit `0`; `executor-failed` emits static `detail: "executor execution failed"` on `stdout` with diagnostics on `stderr`.
- **Governance & safety invariants:** never pass `--context`/`--resume` to Phase `1b` (always use `poseidon audit --json`), never pass `-i`/`--interactive`, never emit governance/override flags (`--force`, `--approved-by`, `--override-reason`, `--scope-gate`, `--test-command`, `--allow-unverified-tdd`) autonomously, never self-approve `requires_navigator_approval == true` or Phase `3` human observation, never read/echo secrets, `.env`, `config.yaml`, or raw traces, and never edit spec frontmatter to bypass `SpecStateMachine`. Always report structured Navigator checkpoints (`spec`, `spec_status`, `verdict`, `gate`, `blockers`, `next_action`, `requires_navigator_approval`, `artifacts`, `run_id`, plus `error`/`detail` on failure).

## `poseidon mcp serve [--workspace PATH]`

Zero-dependency, offline, strictly read-only MCP (`2024-11-05`) stdio JSON-RPC 2.0 NDJSON server for external MCP clients. Exposes exactly three read-only tools (`readOnlyHint: true`, `destructiveHint: false`): `poseidon_status`, `poseidon_skill_print`, and `poseidon_checks_verify` (never exposes mutating, LLM-invoking, or human-decision tools). Writes single-line UTF-8 JSON-RPC 2.0 responses on `stdout` with empty `stderr`, zero file writes, zero network calls, and fail-closed `os.lstat` symlink checks; exits `0` on EOF and `2` on an invalid or symlinked `--workspace`.

## `poseidon ci check [--spec PATH] [--json] [--allow-drifted-accepted]`

Offline, zero-LLM, read-only CI/PR governance gate. Verifies every discovered spec in `specs/*.spec.md` (or a single confined `--spec`) is `certified`, has `audit_evidence: ok`, clean drift (`no-drift`, plus `drifted-accepted` only with `--allow-drifted-accepted`), and passing optional `.checks.yaml` sidecars. Exits `0` on pass, `1` on governance violation, and `2` on invalid workspace/`--spec` input, emitting a 7-key schema-v1 JSON envelope under `--json`.
