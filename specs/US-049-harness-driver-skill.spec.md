---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-049
spec_version: 0.1.5
created_by: 01-sdd-spec-writer
created_at: 2026-12-25
status: certified
goldfish_audit: specs/US-049-harness-driver-skill.audit.6.md
drift_report: specs/US-049-harness-driver-skill.drift.1.md
write_scope:
  [skills/poseidon-harness-driver/SKILL.md, docs/harness-contract.md,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, tests/test_harness_driver_skill.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_harness_driver_skill.py tests/test_provision.py tests/test_provision_apply.py tests/test_packaging.py tests/test_audit_command.py tests/test_run_json.py tests/test_status.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-049` — Harness Driver Skill

## 1. [M] User Story

**As a** harness integrator or external agent (Claude Code, Codex, OpenCode, Antigravity, CI) driving Poseidon
**I want** a canonical, self-contained harness driver skill (`skills/poseidon-harness-driver/SKILL.md`) and matching driver contract documentation built strictly on Poseidon's certified `schema_version: 1` JSON commands
**so that** external harnesses drive Poseidon's phases (`0`, `1a`, `1b`, `2`, `3`, `4`) deterministically and fail-closed without scraping Rich output, bypassing `SpecStateMachine`, leaking secrets, or self-approving human checkpoints

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Adding new CLI commands or flags, or changing `schema_version: 1` JSON envelopes (`status --json`, `run --json`, `audit --json`)
- Modifying `src/poseidon/core.py`, `src/poseidon/run_output.py`, `src/poseidon/status.py`, `src/poseidon/main.py`, `src/poseidon/provision.py`, `build.spec`, `pyproject.toml`, or `CHANGELOG.md` (pinned empty under `## [Unreleased]` by `tests/test_docs_sync.py`)
- Adding files to `.meta-skills/` (preserving `SKILL_FILES` 6-file parity, `build.spec`, the 8-item OpenCode `provision plan` / `provision apply` manifest, and `doctor` 6-skill count), creating releases/tags, or modifying external repositories

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | the repository layout | `skills/poseidon-harness-driver/SKILL.md` is parsed and `.meta-skills/` + `provision.SKILL_FILES` are inspected | `skills/poseidon-harness-driver/SKILL.md` exists, is `<= 250` lines, has valid YAML frontmatter matching the 6 pinned keys and exact literal values in §3.1 (`name`, `version`, `schema_version: 1`, non-empty `description`, `compatible_with`, and the 8 explicit `consumes_commands` entries including `--context <navigator-story.md>` on `1a`), and `.meta-skills/*.md` remains the exact 6 canonical phase files matching `provision.SKILL_FILES` (preserving `build.spec` parity and the 8-item OpenCode manifest: `config.yaml`, `opencode.json` or `opencode.jsonc`, + 6 skills) |
| AC-2 | the driver skill specification | its decision loop and strict envelope parsing rules are verified against live `poseidon.status` and `poseidon.run_output` contracts | `SKILL.md` defines rules (0)–(5) and the catch-all in §3.1 (including `specs[]` cardinality, bootstrap `0`/`1a` and Phase `3` only on explicit Navigator instruction, `run:3` STOP & escalate, post-Phase-3 STOP & escalate before `4`, post-Phase-0/1a re-entry, Rule (2) combined blockers, post-run `exit 0` actions for every phase/verdict, and `executor-failed` static `detail` with `stderr` diagnostics), enumerates all 19 `run`/`audit` keys, 6/4 `status` keys, nested `observability` (3) / `phases[]` (3) / `specs[]` (10) keys, every enum value set, shared `blockers`/`gate`/`next_action` semantics, and exact fail-closed nullability & out-of-enum rejection per §3.1 |
| AC-3 | the driver skill security section | its governance and safety rules are audited | `SKILL.md` explicitly forbids: (a) passing `--context` or `--resume` to Phase `1b` (mandating `poseidon audit --json` over `run --phase 1b`), (b) emitting governance/override flags autonomously (`--force`, `--approved-by`, `--override-reason` on `audit`/`run`, and `--scope-gate`, explicitly `--scope-gate off`, `--test-command`, `--allow-unverified-tdd` on `run` only; allowed only when explicitly authorized by Navigator; never fabricating `--approved-by`), (c) self-approving or auto-advancing: (i) Phase `2` when `requires_navigator_approval == true`, (ii) Phase `3` or human observation (`observed` is never assumed, self-labeled, or self-approved; Phase `3` is never dispatched from `next_action`, `run:3` always triggers STOP & escalate, Phase `3` runs only on explicit Navigator instruction, and any Phase `3` `exit 0` re-queries `status` and triggers STOP & escalate before Phase `4`), or (iii) overrides when `requires_navigator_approval == true`, (d) passing `-i`/`--interactive`, (e) reading/echoing secrets, `.env`, `config.yaml`, OTLP/webhook URLs, or raw traces, and (f) editing spec frontmatter directly to bypass `SpecStateMachine`; and mandates reporting structured Navigator checkpoints (`spec`, `spec_status`, `verdict`, `gate`, `blockers`, `next_action`, `requires_navigator_approval`, `artifacts`, `run_id`, plus `error` and `detail` on failure) |
| AC-4 | a real workspace driven via `CliRunner` with stubbed `LocalCLIDelegator` following the `SKILL.md` loop | `status --json`, `audit --json` (`rejected` and `audited`), `run --phase 2 --json` (`gate-blocked`, `approved` spec → `verdict: null` & `spec_status: "implemented"`, and `executor-failed`), `status --json --spec`, and `config-invalid` (across `status --json`, `audit --json`, and `run --phase 2 --json`) execute | every command obeys the exact schema-v1 envelopes, exit codes (`0`, `1`, `2`), `audited`/`rejected` exit-`0` semantics, `requires_navigator_approval` stop gate, Phase `2` `verdict: null` / `spec_status: "implemented"`, static `executor-failed` `detail` with `stderr` diagnostics, and fail-closed `config-invalid` (`exit 2`, empty `stderr`) documented in `SKILL.md` |
| AC-5 | documentation updated | doc assertions in `tests/test_harness_driver_skill.py` plus budget, link, and sync suites run | `docs/harness-contract.md` adds `## Harness Driver Contract` linking `skills/poseidon-harness-driver/SKILL.md` with the loop, strict parsing, and safety invariants; `docs/{,es/,pt/}usage.md` link to `skills/poseidon-harness-driver/SKILL.md`; `docs/context/cli.md` records `US-049` while staying `<= 5500` chars; `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- Driver skill file: `skills/poseidon-harness-driver/SKILL.md` (UTF-8 Markdown, `<= 250` lines), custom top-level YAML frontmatter: `name: poseidon-harness-driver`, `version: 0.1.0`, `schema_version: 1`, `description` (non-empty), `compatible_with: [claude-code, codex, opencode, antigravity, cursor, generic-ci]`, `consumes_commands: ["poseidon status --json", "poseidon status --json --spec <path>", "poseidon audit --json --spec <path>", "poseidon run --phase 0 --json", "poseidon run --phase 1a --json --spec <path> --context <navigator-story.md>", "poseidon run --phase 2 --json --spec <path>", "poseidon run --phase 3 --json --spec <path>", "poseidon run --phase 4 --json --spec <path>"]`.
- Consumed `poseidon status --json [--spec <path>]` (`poseidon.status.build_status_payload`, no top-level `phase` key; fixed non-null types on both envelopes):
  - Success (`exit 0`, empty `stderr`, 6 keys): `default_role` (string), `observability` (3 bool keys: `jsonl`, `metrics`, `traces`), `ok` (`true`), `phases` (list of 3-key objects: `id` in `0, 1a, 1b, 2, 3, 4`, `label` string, `ready` bool), `schema_version` (`1`), `specs` (list of 10-key objects: `audit_evidence` in `ok, missing, invalid`; `audit_rounds` int; `blockers` sorted list from `spec-unreadable, audit-evidence-missing, audit-evidence-invalid, audit-limit-reached`; `drift` in `pending, no-drift, drifted, drifted-accepted, observation-blocked, missing-report, invalid-path, unknown`; `gate` in `pass, blocked`; `max_audit_rounds` int; `next_action` in `run:1b, run:2, run:3, run:4, none`; `path` string; `requires_navigator_approval` bool, `true` iff `(status == "audited" and audit_evidence == "ok") or (next_action == "run:1b" and audit_rounds >= max_audit_rounds)`; `status` in `draft, audited, approved, implemented, observed, certified, unknown`).
  - Error (`exit 2`, empty `stderr`, 4 keys): `detail` (`"invalid config.yaml"`, `"spec path is outside workspace"`, `"spec not found or not a regular file"`), `error` (`config-invalid`, `spec-outside-workspace`, `spec-not-found`), `ok` (`false`), `schema_version` (`1`).
- Consumed `poseidon audit --json --spec <path>` (Phase `1b`) & `poseidon run --phase <0, 1a, 2, 3, 4> --json [--spec <path>]` (`poseidon.run_output.build_run_payload`):
  - Exact 19 keys (`blockers`, `gate`, `next_action` share the exact same enums & semantics as `status --json` `specs[]`; on errors they are `blockers: []`, `gate: "blocked"`, `next_action: "none"`): `artifacts`, `blockers`, `detail`, `duration_seconds`, `error`, `executor`, `exit_code`, `gate`, `model`, `next_action`, `ok`, `phase`, `requires_navigator_approval`, `run_id`, `schema_version`, `spec`, `spec_status`, `usage`, `verdict`.
  - Per-subcommand & per-phase flags and `verdict`: `audit` accepts only `--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug` (documented in `docs/context/cli.md`; `--no-debug` is Typer's automatic negation; the driver needs neither), `--force`, `--approved-by`, `--override-reason`, `--json` (no `--context`, `--resume`, `-i`); `--scope-gate`, `--test-command`, `--allow-unverified-tdd` exist only on `run`. `--context` is mandatory on `1a` (`--context <navigator-story.md>` supplied by Navigator; driver never fabricates content), optional (omitted by default) on `0`, `2`, `3`, `4`, and forbidden on `1b`. Phase `0` omits `--spec` (`spec: null`, `verdict: null`); `1a` requires `--spec <target> --context <navigator-story.md>` (`spec` non-null saved path, `verdict: null`); `1b` uses `audit --json --spec <path>` (`verdict`: `audited` or `rejected`); `2` (`--spec <path>`, `verdict: null`); `3` (`--spec <path>`, `verdict`: `approved`, `observed`, or `null`); `4` (`--spec <path>`, `verdict`: `no-drift`, `drifted`, `drifted-accepted`, `observation-blocked`, or `null`). Driver never emits `--force`, `--approved-by`, `--override-reason`, `--scope-gate` (incl. `--scope-gate off`), `--test-command`, or `--allow-unverified-tdd` autonomously.
  - Exit codes & channels: `exit 0` (`ok: true`, 19-key JSON on `stdout`, Rich/Markdown/progress on `stderr`); `exit 2` (`invalid-arguments` with fixed static detail only: `"--json cannot be combined with --interactive"`, `"--json requires --phase"`, `"invalid --executor value"`, `"--spec must not be blank"`, `"audit requires --spec when specs/ does not contain exactly one spec"`, `"spec path is outside workspace"`, or `"spec not found or not a regular file"`; `config-invalid` with `"invalid config.yaml"`: 19-key JSON on `stdout`, empty `stderr`; native Click/Typer parse errors: empty `stdout`, error on `stderr`); `exit 1` (`invalid-input`, `gate-blocked`, `scope-violation`, `tdd-evidence-failed`, `policy-violation`, `artifact-invalid`, `illegal-transition` with sanitized `detail`; `executor-failed` static `"executor execution failed"` on `stdout` + diagnostics on `stderr`; `internal-error` static `"unexpected run failure"`; Rich/diagnostics on `stderr`).
  - Deterministic driver loop & catch-all: **(0) Entry, cardinality & explicit-only phases:** start with `poseidon status --json`. Without `--spec`: `len(specs)==1` → `target = specs[0].path` (subsequent commands pass `--spec <path>`); `len==0` → no auto-dispatch (only `0` or `1a` on explicit Navigator instruction; else **STOP & escalate**); `len>1` → **STOP & escalate** asking Navigator to select `--spec <path>`. With `--spec <path>`: `specs` must contain 1 entry matching the confined relative POSIX `path`, else **STOP & escalate**. Phases `0` (`run --phase 0 --json`), `1a` (`run --phase 1a --json --spec <target> --context <navigator-story.md>`, requiring Navigator-provided Markdown file; if missing, **STOP & escalate**), and `3` (`run --phase 3 --json --spec <path>`) never dispatch from `next_action` — only on explicit Navigator instruction; after `0` `exit 0`, re-query `status --json` without `--spec` and re-enter Rule (0) cardinality; after `1a` `exit 0`, re-query `status --json --spec <path>` requiring 1 exact-path entry before (1)–(5); after explicit `3` `exit 0`, re-query `status --json --spec <path>`, report checkpoint, and **STOP & escalate** so Navigator dispatches Phase `4`. **(1)** `requires_navigator_approval == true` → **STOP & escalate**. **(2)** `gate == "blocked"` (`requires_navigator_approval == false`): if `next_action == "run:1b"`, `audit_rounds < max_audit_rounds`, and non-empty `blockers` contains only `audit-evidence-missing` and/or `audit-evidence-invalid` → `poseidon audit --json --spec <path>`; otherwise **STOP & escalate**. **(3)** `gate == "pass"` and `requires_navigator_approval == false`: `run:1b` → `audit --json --spec <path>`; `run:2` → `run --phase 2 --json --spec <path>`; `run:3` → **STOP & escalate** (human observation gate; never auto-invoke Phase `3`); `run:4` → `run --phase 4 --json --spec <path>`; `next_action == "none"` with `status == "certified"` → **COMPLETE**. **(4) Post-run `exit 0`:** `0` (`verdict: null`) → re-query `status --json` without `--spec` and re-enter Rule (0); `1a` or `2` (`verdict: null`) → re-query `status --json --spec <path>` (1 exact-path entry, else **STOP & escalate**) and dispatch from refreshed state; `1b audited` → **STOP & escalate** for Phase `2` approval; `1b rejected` → **STOP & report** artifact (escalate if `audit-limit-reached` in `blockers`); `3` (any verdict `approved`, `observed`, or `null` after explicit Navigator-authorized run) → re-query `status --json --spec <path>`, report checkpoint, and **STOP & escalate** before Phase `4`; `4` `no-drift` or `drifted-accepted` with `spec_status == "certified"` → **COMPLETE** (otherwise `spec_status != "certified"`, `drifted`, `observation-blocked`, or `verdict: null` → **STOP & escalate**). **(5)** Any `exit 1`/`exit 2` or **catch-all** unlisted `(gate, blockers, next_action, status)` (incl. `next_action == "none"` with `status != "certified"`) → **STOP & escalate** (never guess or blind-retry).
  - Exact fail-closed parse & nullability stop: stop immediately on empty/non-JSON/ANSI/trailing-text `stdout`, `schema_version != 1`, missing/extra top-level or nested keys, mismatched exit status (`status`: `ok` matches `exit 0` or `2`; `run`/`audit`: `exit_code ==` process exit and `ok == (exit_code == 0)`), out-of-enum values in `error` (11 `run`/`audit` or 3 `status`), `status`, `audit_evidence`, `drift`, `spec_status`, `next_action`, `gate`, `blockers`, per-phase `verdict`, `phase` (`0, 1a, 1b, 2, 3, 4`; reject custom/unknown), or `phases[].id`, or any nullability violation in `run`/`audit`: always non-null (`schema_version=1`, `ok` bool, `exit_code` in `0, 1, 2`, `gate`, `next_action`, `blockers` list, `requires_navigator_approval` bool, `artifacts` list, `duration_seconds >= 0` with `0.0` on pre-execution errors); `error` & `detail` both `null` on `exit 0` and non-empty strings on `exit 1` or `2`; `phase` canonical non-null on every driver invocation (`null` only on `run --json` without `--phase`, which driver never invokes); `executor` & `model` `null` before `ConfigManager().resolve(...)` succeeds (`invalid-arguments`, `config-invalid`), then `executor` in `VALID_EXECUTORS` and `model` non-empty string or `null` when inapplicable; `spec` confined relative POSIX string when regular non-symlink spec exists/was produced, else `null` (Phase `0`, pre-spec errors, missing/unconfined/symlink); `spec_status` `null` on Phase `0`, all errors, and spec-less success, else valid status enum; `verdict` `null` on errors and Phases `0`, `1a`, `2`, else phase enum; `run_id` string after `run_context` init, else `null` (pre-`run_context`/pre-execution errors, `invalid-arguments`, `config-invalid`, `herdr --resume`); `usage` `null` when unreported (local CLI without tokens, pre-execution errors, `herdr --resume`), else sanitized dict of `prompt_tokens`/`completion_tokens` (ints `>= 0`) and `cost_usd` (number `>= 0`).

### 3.2 Output contract / side effects

- No runtime code or CLI behavior changes; `skills/poseidon-harness-driver/SKILL.md` is distributed from `skills/` in the repo (not packaged in wheel/PyInstaller); `.meta-skills/` retains exactly the 6 files in `provision.SKILL_FILES` (8-item OpenCode manifest intact).
- `SKILL.md` mandates Navigator checkpoint reports containing `spec`, `spec_status`, `verdict`, `gate`, `blockers`, `next_action`, `requires_navigator_approval`, `artifacts`, `run_id`, plus `error` and `detail` on failure.
- `docs/harness-contract.md`, `docs/{,es/,pt/}usage.md`, and `docs/context/cli.md` stay synchronized, link-valid, and within `5500` chars.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Verifies `skills/poseidon-harness-driver/SKILL.md` exists, `<= 250` lines, valid YAML frontmatter asserting all 6 keys and exact pinned literal values (`name`, `version`, `schema_version == 1`, non-empty `description`, `compatible_with`, and the 8 `consumes_commands` entries incl. `--context <navigator-story.md>` on `1a`), and `.meta-skills/*.md` equals `provision.SKILL_FILES` (6 files; `test_provision.py`, `test_provision_apply.py`, `test_packaging.py` pass unchanged) |
| T-2 | AC-2 | unit | Verifies `SKILL.md` matches live `poseidon.run_output.build_run_payload` 19 keys, `poseidon.status.build_status_payload` 6/4 keys + nested `observability` (3) / `phases[]` (3) / `specs[]` (10) keys, all enum value sets, shared `blockers`/`gate`/`next_action` semantics, rules (0)–(5) + catch-all + `specs[]` cardinality + Phase `3` never-automatic/post-Phase-3 stop + post-Phase-0/1a re-entry + Rule (2) combined blockers, `invalid-arguments` static details, `executor-failed` static detail + `stderr`, and exact fail-closed nullability & out-of-enum rejection |
| T-3 | AC-3 | unit | Verifies all driver security & governance rules in `SKILL.md` (no `--context`/`--resume` in `1b`, prefer `poseidon audit --json`, per-subcommand flag distinction for `audit` vs `run`, no autonomous governance/override flags incl. `--scope-gate off`, never fabricate `--approved-by`, decoupled non-self-approval for Phase `2`, Phase `3` human observation never auto-dispatched/always stopped before Phase `4`, and overrides, no `-i`/`--interactive`, no secrets/`config.yaml`/raw traces, no `SpecStateMachine` bypass, all 11 Navigator checkpoint fields) |
| T-4 | AC-4 | integration | Runs a real `CliRunner` driver-loop sequence with stubbed `LocalCLIDelegator` (`status --json` → `audit --json` `rejected` & `audited` exit `0` → `requires_navigator_approval` stop → `run --phase 2 --json` `gate-blocked`, `approved` spec → `verdict: null` & `spec_status: "implemented"` exit `0`, and `executor-failed` static detail/`stderr` → `status --json --spec` → `config-invalid` exit `2` empty `stderr` on `status`, `audit`, and `run`) confirming 1:1 parity with `SKILL.md` |
| T-5 | AC-5 | unit | Verifies `docs/harness-contract.md` `## Harness Driver Contract`, trilingual `docs/{,es/,pt/}usage.md` links to `skills/poseidon-harness-driver/SKILL.md`, and `docs/context/cli.md` (`US-049`); `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

**Expected initial state:** new tests in `tests/test_harness_driver_skill.py` (T-1..T-5) are **RED** (`FAIL`); pre-existing regression suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-044` (`status --json`), `US-046` (bundled skills fallback), `US-047` (`run --json` 19-key envelope), `US-048` (`poseidon audit`).
- **Main risk:** Drifting between `SKILL.md` prose and live `run_output.py`/`status.py` constants, or pushing `docs/context/cli.md` (`5338` chars) past `5500` chars.
- **Mitigation:** Assert live key/error-code parity programmatically in `tests/test_harness_driver_skill.py` and keep `docs/context/cli.md` addition `<= 100` chars.

## 6. [O] Observation Notes (ODD)

- Navigator verifies `skills/poseidon-harness-driver/SKILL.md` clarity/completeness and executes a real smoke driver loop (`status --json` → `audit --json` → `status --json --spec` + negative `config-invalid` / disallowed-flag checks) in a temporary directory outside the repo.

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Interface contracts complete or N/A justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-049
- `spec_version`: 0.1.5
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-25
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
