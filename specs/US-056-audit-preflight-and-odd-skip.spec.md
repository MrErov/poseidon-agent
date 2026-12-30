---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-056
spec_version: 0.1.2
created_by: 01-sdd-spec-writer
created_at: 2026-12-30
status: certified
goldfish_audit: specs/US-056-audit-preflight-and-odd-skip.audit.3.md
drift_report: specs/US-056-audit-preflight-and-odd-skip.drift.1.md
write_scope:
  [src/poseidon/goldfish_contract.py, src/poseidon/status.py, src/poseidon/main.py,
   skills/poseidon-harness-driver/SKILL.md, docs/harness-contract.md,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md, docs/context/cli.md,
   tests/test_audit_preflight_and_odd_skip.py,
   tests/test_harness_driver_skill.py, tests/test_run_json.py, tests/test_human_decisions.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_audit_preflight_and_odd_skip.py tests/test_audit_command.py tests/test_status.py tests/test_harness_driver_skill.py tests/test_run_json.py tests/test_human_decisions.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-056` — Offline `poseidon audit --preflight` Probe & Automatic Phase 3 Skip Without Section 6

## 1. [M] User Story

**As a** developer and coding-agent driver running Poseidon across specs
**I want** an offline zero-LLM `poseidon audit --preflight` probe (paired with a single-agent `Propose -> Probe -> Compose` rescue protocol at `3/3`) and automatic `next_action: "run:4"` routing when an `implemented` spec omits Section 6 (Observation-Driven Development)
**so that** spec defects are caught locally in milliseconds before spending audit tokens and backend-only specs proceed from Phase 2 straight to Phase 4 Drift Control without unnecessary Phase 3 pauses

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Multi-LLM parallel spec proposal loops, raising `MAX_AUDIT_ROUNDS = 3`, or changing `status --json` / `run --json` / `audit --json` schema v1 key sets
- Modifying `src/poseidon/core.py`, `.meta-skills/00..05`, `pyproject.toml`, `build.spec`, or `CHANGELOG.md`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a spec Markdown string with or without a `## 6. [O]` / `## 6. [M]` heading (bare or titled, with blank lines, single/multi-line HTML comments, or placeholder lines `None.`, `N/A`, `na`, `TBD`), or an unreadable spec file | `has_observation_section(spec_content)` and `collect_spec_info` + `spec_status_entry` run | `has_observation_section` returns `True` iff a Section 6 heading contains at least one substantive non-placeholder line after stripping HTML comments; `SpecInfo.has_observation` defaults to `True` (and `collect_spec_info` falls back to `True` on unreadable specs); for `status == "implemented"` with `audit_evidence == "ok"`, `spec_status_entry` returns `next_action == "run:3"` when `has_observation` is `True` and `next_action == "run:4"` when `has_observation` is `False`, keeping the exact 10-key `specs[]` schema |
| AC-2 | a valid confined spec in a workspace (with no API keys, no `config.yaml`, and no LLM calls) | `poseidon audit --preflight [--spec PATH] [--json]` runs | runs offline in read-only mode without calling `load_dotenv`, `ConfigManager`, or importing/instantiating `PhaseRunner`, validates `--executor` if provided (ignoring valid `--executor` plus `--model`, `--role`, `--herdr-agent`, `--debug`, `--approved-by`, `--override-reason` during execution), consumes zero audit rounds, writes zero files, exits `0`, prints summary (and any warnings) to `stdout` in plain mode, and under `--json` emits canonical 19-key JSON (`schema_version: 1`, `ok: true`, `exit_code: 0`, `phase: "1b"`, `executor: null`, `model: null`, `verdict: null`, `artifacts: []`, `run_id: null`, `duration_seconds >= 0.0`, `usage: null`, refreshed spec state; non-blocking warnings on `stderr` only) |
| AC-3 | `--preflight` combined with `--force` or invalid `--spec`/`--executor`, or a spec failing `validate_spec_for_goldfish`, `parse_write_scope`, or `parse_test_command` | `poseidon audit --preflight [--spec PATH] [--json]` runs | `--preflight --force` is checked first and fails closed with exit `2` (`--json`: 19-key `error: "invalid-arguments"`, `detail: "--preflight cannot be combined with --force"`, empty `stderr`; plain: `stderr` error); invalid `--executor` or unconfined/missing `--spec` keep existing exit `2` pre-checks; failing `probe_spec_preflight` checks exit `1` (`--json`: 19-key `error: "invalid-input"`, sanitized `detail`, `gate: "blocked"`, `next_action: "none"`; plain: `stderr` errors; any warnings also printed to `stderr`) with zero files written |
| AC-4 | a valid spec with `> 10` `write_scope` entries, omitted `test_command`, or raw pipe characters outside Markdown tables and fenced code blocks | `probe_spec_preflight` and `poseidon audit --preflight [--json]` run | returns zero blocking errors and non-empty warning messages referencing 1-indexed file line numbers `<L>` for raw pipes (still exits `0`; warnings routed to `stderr` under `--json` so `stdout` stays pure canonical JSON) |
| AC-5 | driver skill, docs, and existing `run:3` tests updated | `test_command` runs | `skills/poseidon-harness-driver/SKILL.md` (`<= 250` lines, unchanged 8-item `consumes_commands`) documents `--preflight`, `"--preflight cannot be combined with --force"`, the 3-stage single-agent `Propose -> Probe -> Compose` protocol on `audit-limit-reached`, and `run:4` skip without Section 6; `docs/harness-contract.md` documents `--preflight` and Section `6` `run:4` skip; `docs/{,es/,pt/}usage.md` include `"poseidon audit --preflight"`; `docs/context/cli.md` (`<= 5500` chars) includes `"--preflight"` and `"US-056"`; updated `test_harness_driver_skill.py`, `test_run_json.py`, `test_human_decisions.py`, and doc suites pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/goldfish_contract.py` (export `has_observation_section`, `probe_spec_preflight` in `__all__`; no `core`/`litellm`/`opentelemetry` imports; imports `parse_write_scope` from `poseidon.scope_gate` and `parse_test_command` from `poseidon.tdd_evidence`, both free of `core`/`litellm`/`opentelemetry`):
  - `has_observation_section(spec_content: str) -> bool`: strips YAML frontmatter if present, locates the first heading matching `^## 6\. \[[MO]\](?:\s+.*)?$`, slices lines until the next `^## ` heading (or EOF), strips single- and multi-line HTML comments via `re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)`, then drops lines whose stripped text after removing leading `-`, `*`, `>`, spaces and trailing `.` is empty or case-insensitively in `{"none", "n/a", "na", "tbd"}`; returns `True` iff at least one substantive line remains.
  - `probe_spec_preflight(spec_path: Path, *, root: Path, today: Optional[date] = None) -> tuple[list[str], list[str]]`: read-only `(errors, warnings)`:
    1. Reads UTF-8 text from `spec_path` (`OSError`/`UnicodeError` appends error and returns).
    2. Calls `validate_spec_for_goldfish(text, root=root, today=today or date.today())` (`InputValidationError` appended to `errors`).
    3. Calls `parse_write_scope(spec_path)` (`InputValidationError` appended to `errors`; if `len(patterns) > 10`, appends warning `"write_scope has <N> entries (>10); consider splitting the spec"`).
    4. Calls `parse_test_command(spec_path)` (`InputValidationError` appended to `errors`; if `None`, appends warning `"test_command is omitted in frontmatter"`).
    5. Scans body lines after frontmatter with 1-indexed file line numbers `<L>` outside fenced code blocks (toggling on stripped lines starting with triple backticks or `~~~`) and outside Markdown table rows (stripped lines starting with a pipe character): for each remaining line containing a pipe character, appends warning `"raw pipe character found outside Markdown tables (line <L>); prefer commas or 'or' for Goldfish tables"`.
- `src/poseidon/status.py`: `SpecInfo` adds `has_observation: bool = True`; `collect_spec_info(spec_path, root)` computes `has_observation = has_observation_section(raw_text)` when readable else `True`; `spec_status_entry(info)` sets `next_action = "run:3" if info.has_observation else "run:4"` when `status == "implemented"` and `audit_evidence == "ok"`.
- `src/poseidon/main.py` (`audit_command`): adds `preflight: Annotated[bool, typer.Option("--preflight", help="Run offline deterministic spec preflight checks without invoking an LLM or consuming an audit round.")] = False`. Pre-check order: (1) `if preflight and force:` -> `_fail_invalid_args("--preflight cannot be combined with --force")` (exit `2`); (2) existing `--executor`, blank `--spec`, single-spec discovery, and `resolve_confined_spec` (all exit `2`). When `preflight` is `True`: ignores valid `--executor` as well as `--model`, `--role`, `--herdr-agent`, `--debug`, `--approved-by`, `--override-reason` during execution; bypasses `load_dotenv`, `ConfigManager`, and `PhaseRunner` (lazy-imported only in `_run_phase_json`/`_run_phase_plain`); runs `probe_spec_preflight(resolved_spec, root=root)`.
- `skills/poseidon-harness-driver/SKILL.md` (`Propose -> Probe -> Compose` rescue protocol, triggered **only** on `audit-limit-reached` `3/3` by the single active driver agent, never multi-LLM parallel runs): (1) **Propose**: summarize recurring blockers from `audit.3.md` and propose 2 concrete options to the Navigator (simplify conflicting abstraction or split spec); (2) **Probe**: validate the revised draft offline via `poseidon audit --preflight --spec <path> --json`; (3) **Compose**: only after preflight exits `0`, request the single authorized R4 override (`--force --approved-by Navigator`).

### 3.2 Output contract / side effects

- `poseidon audit --preflight` performs zero file writes, zero audit-round increments, and zero LLM calls.
- Under `--json`, emits all 19 schema-v1 keys (`artifacts`, `blockers`, `detail`, `duration_seconds`, `error`, `executor`, `exit_code`, `gate`, `model`, `next_action`, `ok`, `phase`, `requires_navigator_approval`, `run_id`, `schema_version`, `spec`, `spec_status`, `usage`, `verdict`): both exit `0` and exit `1` set `schema_version: 1`, `phase: "1b"`, `executor: null`, `model: null`, `spec: spec_rel`, `verdict: null`, `artifacts: []`, `run_id: null`, `duration_seconds >= 0.0`, `usage: null`; exit `0` sets `ok: true`, `exit_code: 0`, refreshed `spec_status`/`gate`/`next_action`/`blockers`/`requires_navigator_approval`, `error: null`, `detail: null` (warnings on `stderr` only); exit `1` sets `ok: false`, `exit_code: 1`, `spec_status: null`, `gate: "blocked"`, `next_action: "none"`, `blockers: []`, `requires_navigator_approval: false`, `error: "invalid-input"`, `detail: sanitize_run_detail("; ".join(errors))` (warnings printed to `stderr` in both `--json` and plain modes). Plain exit `0` prints summary + warnings to `stdout`; plain exit `1` prints errors + warnings to `stderr`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit/integration | Verifies `has_observation_section` across absent §6, bare/titled §6, single- and multi-line HTML comments, placeholder lines (`None.`, `N/A`, `na`, `TBD`), and substantive §6; verifies `SpecInfo.has_observation` default `True`, unreadable-spec fallback `True`, `collect_spec_info` + `spec_status_entry` returning `"run:4"` without §6 and `"run:3"` with §6 on `implemented` specs, and unchanged 10-key `status --json` schema (`test_audit_preflight_and_odd_skip.py`) |
| T-2 | AC-2 | integration | Verifies `poseidon audit --preflight` (plain and `--json`) on a valid spec with no `config.yaml`, no API keys, valid `--executor`/`--model`/`--role`/`--herdr-agent`/`--debug`/`--approved-by`/`--override-reason` ignored, `load_dotenv` and `ConfigManager` patched to fail if called, and `poseidon.core` blocked in `sys.modules` so `PhaseRunner` cannot be imported or called: exits `0`, writes zero files, consumes zero audit rounds, and emits canonical 19-key JSON (`test_audit_preflight_and_odd_skip.py`) |
| T-3 | AC-3 | unit/integration | Verifies `--preflight --force` fires first with exit `2` (`invalid-arguments`, empty `stderr` on `--json`, plain `stderr`), invalid `--executor`/unconfined `--spec` exit `2`, and invalid Goldfish spec (`>120` lines / missing AC-test mapping), malformed `write_scope`, or non-string `test_command` exit `1` (`invalid-input`, sanitized `detail` free of URLs/ANSI, warnings on `stderr`) with zero files written (`test_audit_preflight_and_odd_skip.py`) |
| T-4 | AC-4 | unit/integration | Verifies non-blocking warnings for `write_scope > 10` entries, omitted `test_command`, and raw pipe characters outside Markdown tables with exact 1-indexed file line `<L>` (ignoring table rows and fenced code blocks): exits `0` with pure JSON on `stdout` and warnings on `stderr` (`test_audit_preflight_and_odd_skip.py`) |
| T-5 | AC-5 | unit/integration | Verifies `SKILL.md` (`<= 250` lines, 8-item `consumes_commands`, `--preflight`, `"--preflight cannot be combined with --force"`, 3-stage `Propose -> Probe -> Compose`, §6 `run:4` skip), `docs/harness-contract.md` (`--preflight` + §6 `run:4`), `docs/{,es/,pt/}usage.md` (`"poseidon audit --preflight"`), and `docs/context/cli.md` (`<= 5500` chars, `"--preflight"`, `"US-056"`); updated `test_harness_driver_skill.py`, `test_run_json.py`, `test_human_decisions.py`, and doc suites pass via `test_command` (`test_audit_preflight_and_odd_skip.py`) |

**Expected initial state:** all tests in `tests/test_audit_preflight_and_odd_skip.py` (T-1..T-5) are **RED** (`FAIL`); existing suites stay **GREEN** (with the 3 updated `run:3` tests aligned to §6 presence).

## 5. [O] Dependencies and Risks

- **Depends on:** `US-023` (`goldfish_contract.py`), `US-044` (`status.py`), `US-048` (`audit_command`), `US-049`/`US-055` (`SKILL.md`).
- **Main risk:** existing tests expecting `next_action == "run:3"` on `implemented` specs without §6, or `docs/context/cli.md` exceeding `5500` chars.
- **Mitigation:** `SpecInfo.has_observation` defaults to `True` for direct unit-test construction, the 3 affected integration tests (`test_harness_driver_skill.py`, `test_run_json.py`, `test_human_decisions.py`) are explicitly in `write_scope`, and `test_context_docs_budget.py` guards `<= 5500` chars.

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

- `us_id`: US-056
- `spec_version`: 0.1.2
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-30
- `status`: draft
- `goldfish_audit`: specs/US-056-audit-preflight-and-odd-skip.audit.1.md
- `drift_report`: pending
