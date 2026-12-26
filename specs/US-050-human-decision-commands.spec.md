---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-050
spec_version: 0.1.2
created_by: 01-sdd-spec-writer
created_at: 2026-12-26
status: certified
goldfish_audit: specs/US-050-human-decision-commands.audit.3.md
drift_report: specs/US-050-human-decision-commands.drift.1.md
write_scope:
  [src/poseidon/human_decisions.py, src/poseidon/main.py,
   templates/observation-report.template.md,
   docs/harness-contract.md, docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, skills/poseidon-harness-driver/SKILL.md,
   tests/test_human_decisions.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_human_decisions.py tests/test_harness_driver_skill.py tests/test_status.py tests/test_audit_command.py tests/test_run_json.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-050` — Audited Human-Decision Commands (`approve` & `observe`)

## 1. [M] User Story

**As a** human Navigator reviewing audited specs and ODD vertical slices
**I want** non-interactive offline CLI commands `poseidon approve` and `poseidon observe` (with `--json` support and an observation report template) backed by `SpecStateMachine`
**so that** human approval (`audited` to `approved`) and observation (`approved` or `implemented` to `observed`) happen atomically with verified audit evidence and opt-in JSONL provenance instead of hand-editing YAML frontmatter

**Bounded context:** `cli`, `state_machine`, and `shared_kernel` (references: `docs/context/cli.md`, `docs/context/state_machine.md`, `docs/context/shared_kernel.md`)

**Explicit out of scope:**
- Modifying `src/poseidon/core.py`, `src/poseidon/status.py`, `src/poseidon/run_output.py`, `src/poseidon/spec_state_machine.py`, `src/poseidon/provision.py`, `.meta-skills/*`, `build.spec`, `pyproject.toml`, or `CHANGELOG.md`
- Adding new third-party dependencies, adding new fields to spec YAML frontmatter, calling any LLM or network service, or allowing external harnesses to invoke `approve` or `observe` autonomously
- Changing existing `status --json`, `run --json`, or `audit --json` envelopes

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a confined regular non-symlink spec in `status: audited` with valid historical Goldfish audit evidence (`verify_audit_evidence` passes, `audit=ok`) | `poseidon approve --spec PATH --approved-by NAME [--reason TEXT] [--json]` runs | transitions spec `status` atomically to `approved` via `SpecStateMachine` (no new spec frontmatter keys), emits best-effort `human_approval` to `.poseidon/logs/poseidon.log.jsonl` via `poseidon.utils.log_event` when `POSEIDON_LOG_JSON=1`, exits `0`, prints plain confirmation on `stdout` (empty `stderr`) or with `--json` prints the canonical 16-key `schema_version: 1` envelope on `stdout` (`ok: true`, `command: "approve"`, `spec` workspace-relative POSIX, `spec_status: "approved"`, `gate: "pass"`, `next_action: "run:2"`, `requires_navigator_approval: false`, `artifact: null`, `verdict: null`, empty `stderr`, zero ANSI) |
| AC-2 | a confined regular non-symlink spec in `status: approved` or `implemented` with valid historical Goldfish audit evidence | `poseidon observe --spec PATH --verdict approved\|failed\|blocked --observed-by NAME [--notes TEXT] [--json]` runs | atomically writes/overwrites `specs/<spec_name>.observation.md` (failing closed if `specs/` is a symlink/non-dir or target is a symlink/non-regular file) using YAML-serialized frontmatter and headings per §3.1 and `templates/observation-report.template.md`, emits best-effort `human_observation` via `poseidon.utils.log_event` when `POSEIDON_LOG_JSON=1`, transitions spec `status` to `observed` **only** when normalized `verdict == "approved"` (leaving `status` unchanged on `failed` or `blocked`), exits `0`, and outputs plain confirmation or canonical 16-key `--json` envelope on `stdout` (empty `stderr`) with refreshed `spec_status_entry` fields per §3.2 |
| AC-3 | raw `\r`/`\n`/`\x00` or blank `--approved-by`/`--observed-by`, blank `--reason`/`--notes`, invalid `--verdict`, outside-workspace or missing/symlink `--spec`, wrong current `status` (`draft`/`approved`/`implemented`/`observed`/`certified` for `approve`; `draft`/`audited`/`observed`/`certified` for `observe`), missing/invalid audit evidence, symlinked `specs/` dir or observation target, or `transition()` `ArtifactSaveError` | `poseidon approve` or `poseidon observe` runs (plain or `--json`) | pre-check, gate, transition-legality, and target-validation errors perform zero writes; if `observe` `transition()` raises `ArtifactSaveError` after writing the observation file, the observation file is rolled back (previous bytes restored atomically or newly created file unlinked); handler argument/path errors exit `2` (`invalid-arguments`, `spec-outside-workspace`, `spec-not-found` with exact static `detail`, `actor/reason/spec` all `null`, empty `stderr` in `--json`; native Click/Typer omitted-required-option errors keep Click exit `2` on `stderr`); gate/transition/save errors exit `1` (`gate-blocked`, `illegal-transition`, `artifact-save-failed` with sanitized `detail`, `actor/reason/spec` all `null`, empty `stderr` in `--json`); plain mode prints error to `stderr` with matching exit code (`2` or `1`) |
| AC-4 | `poseidon.human_decisions` imported in a clean Python process and CLI invoked offline | import isolation and offline checks run | `poseidon.human_decisions` never imports `poseidon.core`, `litellm`, or `opentelemetry`; `approve` and `observe` call `_configure_utf8_output()`, never invoke `questionary`, and make zero network or subprocess calls |
| AC-5 | documentation and template updated | doc assertions in `tests/test_human_decisions.py` plus driver, budget, link, and sync suites run | `templates/observation-report.template.md` exists; `docs/harness-contract.md` documents `poseidon approve` and `poseidon observe` (16-key schema v1, exit codes, error codes) and updates the no-CLI-approve note; `skills/poseidon-harness-driver/SKILL.md` §4 forbids autonomous `approve`/`observe` while keeping `consumes_commands` unchanged; `docs/{,es/,pt/}usage.md` document both commands; `docs/context/cli.md` stays `<= 5500` chars; `test_harness_driver_skill.py`, `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- CLI commands on `app` in `src/poseidon/main.py` (calling `_configure_utf8_output()`, zero `questionary`, resolving workspace via `root = get_working_dir().resolve()`):
  - `poseidon approve --spec PATH --approved-by NAME [--reason TEXT] [--json]`
  - `poseidon observe --spec PATH --verdict <approved, failed, blocked> --observed-by NAME [--notes TEXT] [--json]`
  - Native Click/Typer omitted-required-option (`--spec`, `--approved-by`, `--verdict`, `--observed-by`) or unknown-option parse errors exit `2` on `stderr` before the handler runs.
  - Strict handler pre-check order before domain call: (1) check raw `--approved-by` / `--observed-by` for `\r`, `\n`, `\x00` **before** `.strip()`, then verify stripped actor is non-empty; check optional `--reason` / `--notes` (when provided, `.strip()` must be non-empty; stripped value is used in JSON, report, and JSONL); for `observe`, normalize `verdict = verdict.strip().lower()` in `approved, failed, blocked` (`invalid-arguments`, exit `2`); (2) resolve `--spec` via `poseidon.status.resolve_confined_spec(spec, root)` (`spec-outside-workspace` or `spec-not-found`, exit `2`, static `detail` from `build_status_error_payload`).
- Pure isolated module `src/poseidon/human_decisions.py` (imports `ArtifactSaveError`, `GateError`, `IllegalTransitionError`, `InputValidationError` from `poseidon.exceptions`; zero `poseidon.core`, `litellm`, or `opentelemetry` imports; `root=None` defaults to `get_working_dir().resolve()`):
  - Exports `SCHEMA_VERSION = 1`, `OBSERVE_VERDICTS = frozenset({"approved", "failed", "blocked"})`, `OBSERVE_ALLOWED_STATUSES = frozenset({"approved", "implemented"})`, `approve_spec`, `observe_spec`, `build_decision_payload`, `render_decision_json`.
  - `approve_spec(spec_path: Path, *, approved_by: str, reason: str | None = None, root: Path | None = None, today: date | None = None) -> dict[str, Any]`: checks raw actor for `\r`/`\n`/`\x00` before `.strip()`, validates non-empty actor and optional non-blank stripped `reason` (`InputValidationError`), checks `SpecStateMachine().read_status(spec_path) == SpecStatus.AUDITED` (`IllegalTransitionError`), runs `verify_audit_evidence(spec_path, root=root, today=today)` (`GateError`), calls `SpecStateMachine().transition(spec_path, SpecStatus.APPROVED)`, logs best-effort `log_event("human_approval", spec=spec_rel, approved_by=actor, reason=clean_reason, spec_status="approved")`, returns refreshed `spec_status_entry(collect_spec_info(spec_path, root))` plus `actor`, `reason: clean_reason`, `artifact: None`, `verdict: None`.
  - `observe_spec(spec_path: Path, *, verdict: str, observed_by: str, notes: str | None = None, root: Path | None = None, today: date | None = None) -> dict[str, Any]`: normalizes `verdict = verdict.strip().lower()` in `OBSERVE_VERDICTS`, validates raw actor for `\r`/`\n`/`\x00` before `.strip()` and optional non-blank stripped `notes` (`InputValidationError`), checks `read_status(spec_path).value in OBSERVE_ALLOWED_STATUSES` (`IllegalTransitionError`), runs `verify_audit_evidence(spec_path, root=root, today=today)` (`GateError`), checks `specs_dir = root / "specs"` via `os.lstat` (if missing, `mkdir(parents=True, exist_ok=True)`; if symlink, non-dir, or `OSError`, raises `ArtifactSaveError`) and `target = specs_dir / f"{spec_name}.observation.md"` (`spec_name = spec_path.name[:-8]` if `.spec.md` else `spec_path.stem`) via `os.lstat` (if present and symlink, non-regular, or `OSError`, raises `ArtifactSaveError`; if regular file, reads `previous_bytes` first for rollback). Atomically writes `target` (`tempfile.mkstemp(dir=target.parent)` + `os.replace`, closing `fd`, unlinking temp file on error, wrapping any `OSError` as `ArtifactSaveError`) with `yaml.safe_dump`-serialized frontmatter (`phase: odd`, `spec_id`, `spec_version`, `verdict`, `effective_verdict` equal to `verdict`, `observed_by`, `observed_at` ISO `YYYY-MM-DD`) and `# ODD Observation: <spec_id>`, `## Verdict` (`**<verdict>**`), `## Notes` (stripped `notes` or `None.`) matching `templates/observation-report.template.md`. When `verdict == "approved"`, calls `SpecStateMachine().transition(spec_path, SpecStatus.OBSERVED)` (updating only `status`); if `transition()` fails, rolls back `target` (atomically restores `previous_bytes` or unlinks new file) before re-raising `ArtifactSaveError`. Logs best-effort `log_event("human_observation", spec=spec_rel, observed_by=actor, verdict=verdict, artifact=artifact_rel, notes=clean_notes, spec_status=...)`, returns refreshed `spec_status_entry` plus `actor`, `reason: clean_notes`, `artifact: artifact_rel`, `verdict`.
  - `build_decision_payload(*, command: str, ok: bool, exit_code: int, spec: str | None, spec_status: str | None, verdict: str | None, gate: str, next_action: str, blockers: list[str], requires_navigator_approval: bool, actor: str | None, reason: str | None, artifact: str | None, error: str | None, detail: str | None) -> dict[str, Any]` and `render_decision_json(payload: Mapping[str, Any]) -> str`.

### 3.2 Output contract / side effects

- Canonical 16-key `schema_version: 1` JSON on `stdout` (`json.dumps(..., indent=2, sort_keys=True, ensure_ascii=False) + "\n"`, empty `stderr`, zero ANSI): `actor`, `artifact`, `blockers`, `command` (`"approve"` or `"observe"`), `detail`, `error`, `exit_code` (`0`, `1`, `2`), `gate` (`"pass"` or `"blocked"`), `next_action`, `ok`, `reason`, `requires_navigator_approval`, `schema_version` (`1`), `spec`, `spec_status`, `verdict`.
- Success (`ok: true`, `exit_code: 0`, `error: null`, `detail: null`): `spec` is workspace-relative POSIX (`collect_spec_info(spec_path, root).path`); `gate`, `blockers`, `next_action`, `spec_status`, and `requires_navigator_approval` come verbatim from refreshed `spec_status_entry(collect_spec_info(spec_path, root))` (so `observe --verdict failed` or `blocked` keeps `spec_status` at `implemented`/`approved` with `gate: "pass"`, `next_action: "run:3"` or `"run:2"`, `requires_navigator_approval: false`, and `verdict: "failed"` or `"blocked"`). Plain mode writes one line to `stdout` (`Approved <spec> -> approved (by <actor>)` or `Observed <spec> -> <spec_status> (verdict=<verdict>, artifact=<artifact>, by <actor>)`) and empty `stderr`.
- Errors (all errors set `ok: false`, `actor: null`, `reason: null`, `spec: null`, `spec_status: null`, `artifact: null`, `verdict: null`, `gate: "blocked"`, `next_action: "none"`, `blockers: []`, `requires_navigator_approval: false`, empty `stderr` in `--json`):
  - `exit 2`: `invalid-arguments` (fixed static detail: `"--approved-by must not be blank"`, `"--observed-by must not be blank"`, `"--approved-by contains invalid characters"`, `"--observed-by contains invalid characters"`, `"--reason must not be blank"`, `"--notes must not be blank"`, or `"--verdict must be one of: approved, failed, blocked"`), `spec-outside-workspace` (`"spec path is outside workspace"`), `spec-not-found` (`"spec not found or not a regular file"`).
  - `exit 1`: `gate-blocked` (`GateError`), `illegal-transition` (`IllegalTransitionError`), `artifact-save-failed` (`ArtifactSaveError`) with sanitized single-line `detail` capped at `500` chars via `run_output.sanitize_run_detail`.
- JSONL provenance: emitted via `poseidon.utils.log_event` to `.poseidon/logs/poseidon.log.jsonl` only when `POSEIDON_LOG_JSON=1` (never to `stdout`/`stderr`, best-effort). `approve` updates only `status` in `spec_path`; `observe` writes/overwrites `specs/<spec_name>.observation.md` and updates only `status` when `verdict == "approved"`, rolling back the observation file if `transition()` fails; pre-check/gate/legality/target errors write zero files.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | `poseidon approve` (plain & `--json`) transitions `audited` spec with valid audit evidence to `approved`, emits plain confirmation or canonical 16-key JSON (`exit 0`, empty `stderr`, workspace-relative POSIX `spec`, `next_action: "run:2"`, `requires_navigator_approval: false`), preserves comments without adding frontmatter keys, and writes `human_approval` to `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1` |
| T-2 | AC-2 | integration | `poseidon observe` (plain & `--json`) across normalized `approved`, `failed`, and `blocked` (incl. mixed-case/whitespace input, YAML-special actor chars, stripped/omitted `--notes` → `None.`, `**<verdict>**` body, and repeat overwrite) from both `approved` and `implemented` specs atomically writes `specs/<name>.observation.md`, transitions `status` only on `approved` (`next_action: "run:4"`), keeps refreshed `spec_status_entry` fields on `failed`/`blocked`, and writes `human_observation` to `.poseidon/logs/poseidon.log.jsonl` when `POSEIDON_LOG_JSON=1` |
| T-3 | AC-3 | integration | Raw leading/trailing `\r`/`\n`/`\x00` or blank actors, blank reason/notes, invalid `--verdict`, outside-workspace/missing/symlink `--spec` (`exit 2`, static details, `actor/reason/spec: null`), wrong statuses (`illegal-transition`, `exit 1`), missing/invalid audit evidence (`gate-blocked`, `exit 1`), symlinked `specs/` dir or observation target (`artifact-save-failed`, `exit 1`), and rollback of new/overwritten observation file when `transition()` raises `ArtifactSaveError` |
| T-4 | AC-4 | unit | Clean subprocess import proves `poseidon.human_decisions` never imports `core`/`litellm`/`opentelemetry`; `approve` and `observe` call `_configure_utf8_output()`, never call `questionary`, and make zero network/subprocess calls |
| T-5 | AC-5 | unit | Verifies `templates/observation-report.template.md`, `docs/harness-contract.md` `approve`/`observe` contract, `skills/poseidon-harness-driver/SKILL.md` §4 prohibition, trilingual `docs/{,es/,pt/}usage.md`, and `docs/context/cli.md` (`<= 5500` chars); existing regression suites pass |

**Expected initial state:** new tests in `tests/test_human_decisions.py` (T-1..T-5) are **RED** (`FAIL`); pre-existing suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-031`/`US-034` (`verify_audit_evidence`, `SpecStateMachine`), `US-044` (`status.py`), `US-047` (`run_output.sanitize_run_detail`), `US-049` (`SKILL.md`).
- **Main risk:** Pushing `docs/context/cli.md` (`5451` chars) over the `5500`-char budget, or breaking `test_harness_driver_skill.py` when adding §4 prohibition.
- **Mitigation:** Trim non-literal wording in `cli.md` without removing any `REQUIRED_LITERALS`, keep `SKILL.md` `consumes_commands` unchanged and `<= 250` lines, and verify `test_context_docs_budget.py` + `test_harness_driver_skill.py`.

## 6. [O] Observation Notes (ODD)

- Navigator runs a real zero-mock CLI smoke in a temp dir outside the repo: `poseidon approve --spec ... --approved-by Navigator --json` (`audited` to `approved`, `exit 0`), `poseidon observe --spec ... --verdict approved --observed-by Navigator --json` (`implemented` to `observed`, writes `.observation.md`, `exit 0`), plus negative `draft` spec (`illegal-transition`, `exit 1`) and outside-workspace `--spec` (`spec-outside-workspace`, `exit 2`).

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

- `us_id`: US-050
- `spec_version`: 0.1.2
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-26
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
