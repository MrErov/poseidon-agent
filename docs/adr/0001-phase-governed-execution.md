# ADR-0001: Phase-governed execution

- Status: accepted
- Date: 2026-12-20
- Scope: US-028 (steps 1-2, certified), US-029 (step 3), US-030 (step 4)

## Context

Poseidon coordinates phase-based work (spec, Goldfish audit, TDD, ODD,
drift) across API, local CLI and Herdr executors. Before this decision, the
phase contracts had three structural gaps:

1. Phase skills and executors could edit spec lifecycle metadata
   (`status`, `goldfish_audit`, `drift_report`, `spec_version`,
   `observed_at`) directly, so a skill or CLI could diverge from Poseidon's
   state machine or bypass a gate.
2. Validation was split: API responses were checked by
   `validate_api_artifact` and goldfish reports by `validate_goldfish_report`
   in `PhaseRunner`, while executor-owned artifacts were checked only for
   frontmatter and verdict presence in `artifacts.validate_artifact_content`.
3. Nothing verified that an agent stayed within its declared write scope or
   that the TDD claims in its response were backed by executed tests.

These gaps are about process integrity, not model quality. Poseidon remains a
phase/process meta-harness: it governs phases, artifacts and transitions; it
does not orchestrate agent swarms.

## Decision

Adopt **phase-governed execution** in four incremental steps. Every new
behavior is opt-in and backward compatible: defaults keep today's behavior,
and no new runtime dependency is required.

### Step 1 — Single owner of spec state

Poseidon is the only component that writes spec lifecycle metadata.

- Skills `.meta-skills/02..05` produce only their report/verdict (or TDD
  response frontmatter). They state that Poseidon validates the artifact and
  applies the spec state transition itself, and do not instruct the agent to
  edit the spec frontmatter.
- `observed_at` is removed from skill 04; skip/deferred observation notes
  live in the observation report.
- Prompt ownership blocks tell API prompts for `goldfish`, `odd` and `drift`
  not to change spec state; TDD ownership stays as before.

Implemented by US-028 (certified; see
`specs/US-028-phase-state-validation.spec.md`).

### Step 2 — Unified artifact validation

One strict validator is shared by every executor path.

- `artifact_contract.validate_artifact(phase_kind, content)` is the generic
  pure contract validator (formerly `validate_api_artifact`; the old name
  remains as an identity alias).
- `validate_phase_artifact(..., spec_id, spec_version, audit_round, today)`
  calls `validate_artifact` first and, only for `goldfish`, also
  `validate_goldfish_report`; base-contract errors are reported first.
- `artifacts.validate_artifact_content` delegates `spec`/`goldfish`/`drift`/
  `tdd` to `validate_artifact` (wrapping failures in `DelegationError` with
  the artifact path); `odd` still requires parseable frontmatter.
- `PhaseRunner._validate_artifact` is the single runner boundary: it reads the
  spec's `us_id`/`spec_version` when the spec exists, uses
  `round_for_path(artifact_path)` and `date.today()`, and validates API saves
  and adopted local CLI/Herdr artifacts before any write, success message,
  state transition, dashboard, export or manifest update. Failures raise
  `ArtifactValidationError("artifact invalid: <detail>")` and leave the
  agent-written file and the spec untouched.
- `PromptBuilder` declares exact frontmatter contracts for `spec`, `goldfish`
  and `drift`.

Implemented by US-028 (certified).

### Step 3 — Write scope and snapshot gate

Declarative phase write scope plus a post-hoc workspace snapshot gate.

- Specs may declare `write_scope` (files/globs allowed for the phase).
- Config `scope_gate: off | observe | enforce` (default `off`) and
  `scope_gate_ignore` (paths exempt from the gate), with a `--scope-gate`
  CLI override.
- Built-in scopes are derived from the phase and spec; snapshots cover the
  workspace.
- `plan_rollback`/`apply_rollback` support selective rollback of out-of-scope
  changes from a gate run.
- Violations raise `ScopeViolationError` and write a machine-readable report
  at `.poseidon/scope-gate/<run_id>.json`.

Planned as US-029.

### Step 4 — Verifiable TDD evidence

TDD responses become verifiable against a real test command.

- Specs may declare `test_command`; config `evidence_mode: off | warn |
  enforce` (default `off`) with `--test-command` and an explicit
  `--allow-unverified-tdd --approved-by --override-reason` escape hatch.
- Poseidon runs the test command and records results in
  `specs/<name>.tdd.<N>.evidence.json`; TDD response `tests[].path` entries
  are validated, and the evidence is linked into the US-012 manifest.
- Missing or failing evidence raises `TestEvidenceError`.

Implemented by US-030.

## Non-goals

- **Not a sandbox.** The snapshot gate is post-hoc workspace integrity
  detection, not process isolation or OS-level enforcement. An agent can
  still write outside its scope; the gate observes, reports or fails after
  the fact and can roll back out-of-scope changes.
- **No default behavior change.** `scope_gate` and `evidence_mode` default to
  `off`; existing configs, CLI invocations, phase flows and artifacts keep
  working unchanged.
- **No strict contracts for `odd`/`context`** beyond the existing frontmatter
  requirement for owned odd artifacts.
- **No state-model change.** This ADR adds no lifecycle statuses and no
  `observed_at` field.
- **No new dependencies, no Idea Gatekeeper integration, no README/asset
  changes** as part of this work.
- **No swarm orchestration.** Poseidon governs phases and artifacts; it is a
  meta-harness of process, not of agents.

## Consequences

- Agents can no longer bypass a gate by editing spec metadata; a misbehaving
  skill or CLI is detected before the spec changes.
- All executors share the same validation rules, eliminating the gap between
  API responses and executor-owned artifacts.
- Legacy tests using minimal goldfish fixtures or divergent prompts were
  updated only for the intentional contract changes in US-028.
- `specs/<name>.tdd.<N>.evidence.json`, `.poseidon/scope-gate/<run_id>.json`
  and rollback helpers add new local artifacts, all opt-in.
- Because the gate and evidence checks act after execution, they give
  auditability and rollback options, not prevention. Enforce mode is
  appropriate for trusted local workflows and CI-like runs where failing the
  phase is acceptable.
