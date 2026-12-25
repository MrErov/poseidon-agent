---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-044
spec_version: 0.1.2
created_by: 01-sdd-spec-writer
created_at: 2026-12-24
status: certified
goldfish_audit: specs/US-044-status-json-goldfish-resume-guard.audit.3.md
drift_report: specs/US-044-status-json-goldfish-resume-guard.drift.2.md
write_scope:
  [src/poseidon/status.py, src/poseidon/main.py, src/poseidon/core.py,
   docs/harness-contract.md, docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, docs/context/orchestrator.md, docs/context/state_machine.md,
   tests/test_status.py, tests/test_cli.py, tests/test_session_resume.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_status.py tests/test_cli.py tests/test_session_resume.py tests/test_human_override.py tests/test_context_docs_budget.py tests/test_docs_links.py'
---

## 1. [M] User Story

**As a** harness integrator or CI operator driving Poseidon from outside the terminal
**I want** `poseidon status --json` (with optional `--spec`) to emit a versioned deterministic status contract and Phase 1b (`goldfish`) to reject `--resume` fail-closed
**so that** external harnesses read exact next actions, state-machine gates, and blockers without parsing YAML, and blind spec audits cannot resume prior session history

**Bounded context:** `cli`, `orchestrator`, and `state_machine` (references: `docs/context/cli.md`, `docs/context/orchestrator.md`, `docs/context/state_machine.md`)

**Explicit out of scope:**
- Adding `--json` to `poseidon run` (`US-047`), adding `poseidon audit` (`US-048`), or changing legacy JSON payloads of `models check --json` / `checks verify --json`
- Adding a CLI `approve` command, blocking explicit `--context` in Phase 1b (`US-041` stays intact as an operator escape hatch), or claiming OS-level/absolute isolation
- Adding fields to the frozen `SpecInfo` dataclass (pinned by `tests/test_status.py`) or modifying files in the sibling `keel-nav` repository

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a valid workspace (0/1/N specs) or explicit confined regular non-symlink `--spec <path>` (inside or outside `specs/`) | `poseidon status --json [--spec <path>]` or plain `poseidon status [--spec <path>]` runs | with `--json`: stdout has only deterministic JSON (`schema_version: 1`, `ok: true`, `sort_keys=True`, `indent=2`, trailing newline, no ANSI, empty stderr), exit `0`, `phases[]` in canonical order `("0","1a","1b","2","3","4")`, `specs[]` sorted by POSIX `path` (or single entry when `--spec` is given); without `--json`: `--spec` filters table `Spec` rows to that single spec, and omitting `--spec` preserves existing Rich output |
| AC-2 | specs across all 6 `SpecStatus` values (`draft\|audited\|approved\|implemented\|observed\|certified`), `unknown`, `audit_evidence` (`ok\|missing\|invalid`), and `audit_rounds` (`0..3+`) | each entry in `specs[]` is serialized | `next_action` is strictly `run:1b\|run:2\|run:3\|run:4\|none`, `gate` reflects only the state machine (`blocked` iff `blockers` is non-empty, `pass` iff empty), `blockers[]` is lexicographically sorted using only Section 3 codes, and `requires_navigator_approval` is a separate boolean per Section 3 |
| AC-3 | invalid `config.yaml`, confined nonexistent/non-regular/symlink `--spec`, outside-workspace `--spec` (absolute outside root / `..` / escaping symlink), or unreadable confined regular spec | `poseidon status [--json] [--spec <path>]` runs | `config.yaml` is validated first; unreadable confined regular spec exits `0` (`unknown` + `blockers: ["spec-unreadable"]`); with `--json`, invalid config (`config-invalid`), outside-workspace `--spec` (`spec-outside-workspace`), and confined nonexistent/non-regular/symlink `--spec` (`spec-not-found`, never following symlinks) emit Error JSON with static safe `detail` on **stdout** (empty stderr, zero secrets/URLs) and exit `2`; without `--json`, `ConfigError` keeps exit `1` and invalid `--spec` prints to stderr and exits `2` |
| AC-4 | `poseidon.status` imported in a clean Python process and `poseidon status --json` invoked read-only | import isolation, parity, and read-only checks run | `poseidon.status` never imports `poseidon.core`, `litellm`, or `opentelemetry`; `poseidon.status.MAX_AUDIT_ROUNDS == poseidon.core.MAX_AUDIT_ROUNDS`; `SpecInfo` fields remain unchanged; no files are written and no network calls occur |
| AC-5 | Phase 1b (`1b`, `goldfish`, `02-egm-goldfish-audit`) invoked with any non-None `--resume` / `resume_session` (including `""`/`"   "`) | `PhaseRunner.run` (`api`) or `poseidon run --executor herdr --resume` runs | fails closed with `InputValidationError` (CLI exits `1` printing error on stderr) before cold memory, `MAX_AUDIT_ROUNDS`, `validate_spec_for_goldfish`, session load, or model/Herdr calls; `tests/test_human_override.py` mocked-runner CLI forwarding stays green; `docs/{,es/,pt/}usage.md` Herdr `--resume` example uses `--phase 2` |
| AC-6 | documentation updated | `docs/harness-contract.md` and context docs are inspected | `docs/harness-contract.md` defines `schema_version: 1`, success/error JSON envelopes, exit codes (`0`/`2`), types, `path` format, ordering, `gate` vs `requires_navigator_approval` (drivers must require `false` before Phase 2; no CLI `approve` exists), `--context` escape hatch in 1b, and the engine-owned `.meta-skills/02..05` Keel Nav variant; `docs/context/state_machine.md` includes `certified`; `docs/context/{cli,orchestrator}.md` stay `<= 5500` chars |

## 3. [M] Interface Contracts

### 3.1 Input contract

- CLI: `poseidon status [--json] [--spec PATH]`. Precedence: `ConfigManager().default_role` validates `config.yaml` first (`config-invalid` wins over `--spec` errors). Next, explicit `--spec` is checked against `root = get_working_dir().resolve()` without following symlinks for reads: (1) if the raw path escapes `root` (`..` escape, absolute outside `root`) or `candidate.resolve()` is not inside `root` → `spec-outside-workspace`; (2) else if any path component from `root` to `candidate` is a symlink (`is_symlink()`, including confined symlinks), or `candidate` is missing or not `S_ISREG` via `os.lstat` → `spec-not-found`; (3) else it is accepted (inside or outside `specs/`) and filters `specs[]` / Rich `Spec` rows to that single entry. Unreadable confined regular specs reuse `collect_spec_info` fallbacks verbatim: `status="unknown"`, `drift="unknown"`, `audit_evidence="invalid"`, `audit_rounds` = sibling + archived `<name>.audit.*.md` count on disk (`exit 0`).
- Pure helpers in `src/poseidon/status.py` (`SCHEMA_VERSION = 1`, `MAX_AUDIT_ROUNDS = 3`): `spec_status_entry(info: SpecInfo) -> dict[str, Any]`, `build_status_payload(*, default_role: str, observability: ObservabilityStatus, phases: list[dict[str, Any]], specs: list[SpecInfo]) -> dict[str, Any]`, `render_status_json(payload: dict[str, Any]) -> str`.
- `SpecStatus`: `draft|audited|approved|implemented|observed|certified`. Rules per entry (`path`: workspace-relative POSIX, no leading `./` or `/`; `specs[]` sorted by `path`; `phases[]` ordered `0, 1a, 1b, 2, 3, 4`):
  - `next_action`: `unknown|certified -> none`; `draft -> run:1b`; `{audited,approved,implemented,observed}` with `audit_evidence != ok -> run:1b`; `{audited,approved}` with `ok -> run:2`; `implemented` with `ok -> run:3`; `observed` with `ok -> run:4`.
  - `blockers` (lexicographically sorted state-machine blocks only): `"spec-unreadable"` (`status == unknown`); `"audit-evidence-missing"` / `"audit-evidence-invalid"` (`status in {audited,approved,implemented,observed,certified}` and `audit_evidence != ok`; for `certified`, `gate: "blocked"` + `next_action: "none"` intentionally flags broken integrity for CI without auto-reopening); `"audit-limit-reached"` (`next_action == run:1b` and `audit_rounds >= MAX_AUDIT_ROUNDS`).
  - `gate`: `"blocked"` iff `len(blockers) > 0`, else `"pass"` (pure state-machine gate).
  - `requires_navigator_approval`: `true` iff `(status == audited and audit_evidence == ok)` or `(next_action == run:1b and audit_rounds >= MAX_AUDIT_ROUNDS)`, else `false` (separate driver policy signal; no CLI `approve` command exists).
- Phase 1b resume guard: `PhaseRunner.run` raises `InputValidationError` when `resume_session is not None` and canonical phase is `"1b"`, immediately after executor/cancel validation and before `MAX_AUDIT_ROUNDS`, cold memory, `validate_spec_for_goldfish`, session load, or model calls (keeping `tests/test_human_override.py` mocked-runner CLI forwarding intact); `main.py` raises `InputValidationError` (caught as `PoseidonError`, printed to stderr, exit `1`) for `executor == "herdr"` + `resume is not None` on canonical `"1b"` before `herdr_delegator.resume()`.

### 3.2 Output contract / side effects

- Success JSON on **stdout** (`exit 0`, empty stderr): `{"default_role": str, "observability": {"jsonl": bool, "metrics": bool, "traces": bool}, "ok": true, "phases": [{"id": str, "label": str, "ready": bool}], "schema_version": 1, "specs": [{"audit_evidence": "ok|missing|invalid", "audit_rounds": int, "blockers": list[str], "drift": str, "gate": "pass|blocked", "max_audit_rounds": int, "next_action": "run:1b|run:2|run:3|run:4|none", "path": str, "requires_navigator_approval": bool, "status": str}]}`. `phases[].id`/`label` come from `main._PHASES`, `ready` is `(.meta-skills/<file>).is_file()`, and `drift` is the exact `collect_spec_info(...).drift` value (`pending|no-drift|drifted|drifted-accepted|observation-blocked|missing-report|invalid-path|unknown`).
- Error JSON on **stdout** (`exit 2`, empty stderr): `{"detail": str, "error": "config-invalid|spec-not-found|spec-outside-workspace", "ok": false, "schema_version": 1}` with fixed static `detail` strings (`"invalid config.yaml"`, `"spec not found or not a regular file"`, `"spec path is outside workspace"`) so raw config contents, secrets, and OTLP URLs are never disclosed.
- Engine-owned `.meta-skills/02..05` Keel Nav variant (documented in `docs/harness-contract.md`): bundled `.meta-skills/02..05` follow the Keel Nav protocol while delegating spec frontmatter transitions (`status`, `goldfish_audit`, `drift_report`) exclusively to `SpecStateMachine` (ADR-0001) instead of agent self-edits.
- Read-only `status`: zero file writes, zero network calls, zero secret/endpoint disclosure.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | `poseidon status --json` (0/1/N specs) and `--spec` (inside or outside `specs/`) emit sorted `schema_version: 1` JSON on stdout without ANSI (`exit 0`), ordered `phases[]` and POSIX `specs[]`; plain `poseidon status [--spec]` preserves Rich table / filters rows |
| T-2 | AC-2 | unit | Exhaustive matrix over all 6 `SpecStatus` + `unknown` × `audit_evidence` × `audit_rounds` verifies `next_action`, state-machine `gate`⇔sorted `blockers[]`, `requires_navigator_approval`, and unreadable fallback values/types |
| T-3 | AC-3 | integration | Config precedence over `--spec`; unreadable confined spec exits `0` (`unknown` + `spec-unreadable`); with `--json`, `config-invalid`, confined nonexistent/non-regular/confined-symlink `spec-not-found`, and outside-workspace/escaping-symlink `spec-outside-workspace` emit stdout JSON with static safe `detail` (`exit 2`, empty stderr, zero secret/URL leakage); without `--json`, `ConfigError` keeps `exit 1` and invalid `--spec` exits `2` on stderr |
| T-4 | AC-4 | unit | Clean subprocess import proves `poseidon.status` avoids `core`/`litellm`/`opentelemetry`, asserts `status.MAX_AUDIT_ROUNDS == core.MAX_AUDIT_ROUNDS`, `SpecInfo` fields unchanged, and `--json` is read-only |
| T-5 | AC-5 | integration | `PhaseRunner.run` (`api`) and CLI (`herdr`, exit `1` on stderr) fail closed with `InputValidationError` across `1b`, `goldfish`, and `02-egm-goldfish-audit` with any non-None `--resume` (including `""`/`"   "`) before preflight/audit-limit/sessions; `test_human_override.py` passes; `usage.md` EN/ES/PT uses `--phase 2` |
| T-6 | AC-6 | unit | Contract test verifies `docs/harness-contract.md` required sections/invariants (success/error envelopes, exit codes, engine-owned `.meta-skills/02..05` variant), `docs/context/state_machine.md` lists `certified`, and `test_docs_links.py` + `test_context_docs_budget.py` pass |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** None (Wave 1 lead spec; unblocks `US-045` release contents and Wave 2 `US-047`/`US-049`).
- **Main risk:** Breaking `tests/test_status.py` (`SpecInfo` fields / `exit 1` on invalid config without `--json`) or `tests/test_human_override.py` (`--resume` CLI mock).
- **Mitigation:** Keep `SpecInfo` untouched, serialize via pure helpers in `status.py` with `MAX_AUDIT_ROUNDS` parity test, keep plain `ConfigError` at `exit 1`, and enforce API `1b` resume guard inside `PhaseRunner.run` (Herdr guard in `main.py`).

## 6. [O] Observation Notes (ODD)

- **Observed (Navigator approved 2026-12-24, see `specs/US-044-status-json-goldfish-resume-guard.observation.md`):**
  - `poseidon status --json --spec specs/US-044-status-json-goldfish-resume-guard.spec.md` returns valid `schema_version: 1` JSON (`exit 0`, empty stderr, `next_action: "run:3"`, `gate: "pass"`, covered by T-1).
  - Outside-workspace `--spec ../fuera.spec.md` exits `2` with `spec-outside-workspace` JSON on stdout (covered by T-3).
  - `poseidon run --phase 1b --executor herdr --resume t19` exits `1` fail-closed on stderr (covered by T-5).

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

- `us_id`: US-044
- `spec_version`: 0.1.2
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-24
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
