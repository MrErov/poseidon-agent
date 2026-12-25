# Harness Contract (Schema v1)

This document defines the stable machine-readable contract for external harnesses and CI pipelines driving Poseidon Agent.

## Versioning Policy

- Every harness JSON response includes `"schema_version": 1`.
- Breaking changes (removing/renaming keys, narrowing allowed enum values, or changing exit-code semantics) increment `schema_version`.
- Output is always deterministic JSON on `stdout` (`sort_keys=True`, `indent=2`, trailing newline, no ANSI codes) with empty `stderr`.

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
| `implemented` | `ok` | any | `run:3` | `[]` | `pass` | `false` |
| `observed` | `ok` | any | `run:4` | `[]` | `pass` | `false` |
| `audited\|approved\|implemented\|observed` | `missing\|invalid` | `< 3` | `run:1b` | `["audit-evidence-<state>"]` | `blocked` | `false` |
| `audited\|approved\|implemented\|observed` | `missing\|invalid` | `>= 3` | `run:1b` | `["audit-evidence-<state>", "audit-limit-reached"]` | `blocked` | `true` |
| `certified` | `ok` | any | `none` | `[]` | `pass` | `false` |
| `certified` | `missing\|invalid` | any | `none` | `["audit-evidence-<state>"]` | `blocked` | `false` |
| `unknown` | `invalid` | disk count | `none` | `["spec-unreadable"]` | `blocked` | `false` |

**Key invariants:**

1. **`gate` is strictly the state-machine gate:** `"blocked"` iff `len(blockers) > 0`, `"pass"` iff `len(blockers) == 0`. It never mixes human-approval policy into engine readiness.
2. **`requires_navigator_approval` is a separate driver policy signal:**
   - `true` when `status == "audited"` and `audit_evidence == "ok"`: drivers must require `requires_navigator_approval == false` (or explicit Navigator confirmation) before invoking Phase 2. No CLI `approve` command exists today.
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

## Phase 1b Blind Isolation & Keel Nav Variant

- **Fail-closed `--resume` rejection:** Phase 1b (`1b`, `goldfish`, `02-egm-goldfish-audit`) rejects any non-None `--resume` / `resume_session` (including empty/whitespace strings) with `InputValidationError` across both `api` and `herdr` before cold memory, `MAX_AUDIT_ROUNDS`, spec preflight, session load, or model calls.
- **`--context` escape hatch:** explicit `--context` remains supported in Phase 1b (`US-041`) as an operator escape hatch; future `poseidon audit` and harness drivers should not expose it. Context isolation is not OS sandboxing.
- **Engine-owned `.meta-skills/02..05` Keel Nav variant:** bundled `.meta-skills/02..05` follow the Keel Nav protocol while delegating spec frontmatter transitions (`status`, `goldfish_audit`, `drift_report`) exclusively to `SpecStateMachine` (ADR-0001) rather than agent self-edits.
