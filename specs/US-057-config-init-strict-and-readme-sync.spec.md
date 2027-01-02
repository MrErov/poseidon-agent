---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-057
spec_version: 0.1.1
created_by: 01-sdd-spec-writer
created_at: 2027-01-02
status: certified
goldfish_audit: specs/US-057-config-init-strict-and-readme-sync.audit.2.md
drift_report: specs/US-057-config-init-strict-and-readme-sync.drift.2.md
write_scope:
  [src/poseidon/config_manager.py, src/poseidon/main.py,
   README.md, README.es.md, README.pt.md,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md, docs/context/cli.md,
   tests/test_config_init_strict.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_config_init_strict.py tests/test_config_init.py tests/test_global_config.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-057` — `poseidon config init --strict` Preset & Trilingual README Sync

## 1. [M] User Story

**As a** developer adopting Poseidon Agent in a new repository
**I want** an opt-in `--strict` flag on `poseidon config init` (setting `scope_gate: enforce` and `evidence_mode: enforce` from day one) and trilingual READMEs updated with the current `main` workflow (`--strict`, `--preflight`, `--verify-only`, automatic `next_action: "run:4"` Phase 3 skip when an `implemented` spec omits Section 6, and an optional link to Idea Gatekeeper)
**so that** teams can enable strict write-scope and TDD-evidence gates with one flag without breaking existing default configs, and public documentation accurately reflects current capabilities

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Parsing or coupling `specs/idea-eval.md` inside Poseidon runtime code
- Changing default `scope_gate` or `evidence_mode` when `--strict` is omitted
- Modifying `src/poseidon/core.py`, `pyproject.toml`, `CHANGELOG.md`, `.meta-skills/00..05`, or version `4.8.0`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `create_minimal_config(executor, *, strict=False)` in `src/poseidon/config_manager.py` | called with default `strict=False`, explicit `strict=False`, and `strict=True` across all executors in `MINIMAL_EXECUTORS` | `strict=False` omits `scope_gate` and `evidence_mode` (exact backward compatibility); `strict=True` sets `"scope_gate": "enforce"` and `"evidence_mode": "enforce"`, and `ConfigManager(path).load()` validates the saved YAML with zero errors |
| AC-2 | `poseidon config init` invoked with or without `--strict` | run in `--minimal --executor <cli>` (repo-local, `--path PATH`, or `--global`) or interactive wizard mode | with `--strict`, writes `scope_gate: enforce` and `evidence_mode: enforce` into `config.yaml`, preserves all existing `--force` and symlink/non-regular file guards, and prints `"Strict gates enabled: scope_gate=enforce, evidence_mode=enforce."` only after `save_config` succeeds; omitting `--strict` leaves both minimal and wizard outputs unchanged |
| AC-3 | trilingual READMEs (`README.md`, `README.es.md`, `README.pt.md`) updated | `test_config_init_strict.py`, `test_docs_sync.py`, and `test_docs_links.py` run | all three READMEs include `--strict` inside Quickstart, include `--preflight`, `--verify-only`, and `run:4` Phase 3 skip when Section 6 is omitted inside Features, and link `https://github.com/MrErov/idea-gatekeeper` framed as an optional independent pre-spec companion (without claiming runtime integration); all existing `v4.8.0` / `4.8.x` / link / sync checks pass |
| AC-4 | usage guides (`docs/{,es/,pt/}usage.md`) and `docs/context/cli.md` updated | `test_config_init_strict.py` and `test_context_docs_budget.py` run | `docs/{,es/,pt/}usage.md` include `"poseidon config init"` with `"--strict"`; `docs/context/cli.md` includes `"--strict"` and `"US-057"` while staying within `5500` UTF-8 characters |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/config_manager.py`:
  - `create_minimal_config(executor: str, *, strict: bool = False) -> dict[str, Any]`: validates `executor` against `MINIMAL_EXECUTORS` as before; returns the 4-key minimal dict (`version`, `default_role`, `roles`, `phase_roles`), and when `strict` is `True`, additionally sets `"scope_gate": "enforce"` and `"evidence_mode": "enforce"`.
- `src/poseidon/main.py` (`config_init`):
  - Adds `strict: Annotated[bool, typer.Option("--strict", help="Enable scope_gate: enforce and evidence_mode: enforce in the generated config.yaml.")] = False`.
  - In `--minimal` mode (repo-local, `--path`, or `--global`): passes `strict=strict` to `create_minimal_config(executor, strict=strict)` and prints `"Strict gates enabled: scope_gate=enforce, evidence_mode=enforce."` only after `save_config(config, target)` succeeds.
  - In interactive wizard mode (`--minimal` is `False`; wizard does not prompt for `scope_gate` or `evidence_mode`): when `strict` is `True`, sets `config["scope_gate"] = "enforce"` and `config["evidence_mode"] = "enforce"` before `save_config(config, target)`, and prints `"Strict gates enabled: scope_gate=enforce, evidence_mode=enforce."` only after `save_config(config, target)` succeeds.
- Trilingual docs:
  - `README.md`, `README.es.md`, `README.pt.md`: keep `v4.8.0`, `4.8.x`, and all `tests/test_docs_sync.py` required literals; Quickstart section includes `--strict`; Features section includes `--preflight`, `--verify-only`, and `run:4` (explaining that `implemented` specs without Section 6 route directly to `run:4`, skipping Phase 3); Documentation/companion reference links `https://github.com/MrErov/idea-gatekeeper` framed explicitly as optional and independent of the Poseidon runtime.
  - `docs/{,es/,pt/}usage.md`: document `poseidon config init` with `--strict` (`scope_gate: enforce`, `evidence_mode: enforce`).
  - `docs/context/cli.md` (`<= 5500` UTF-8 chars): list `--strict` on `poseidon config init` and record `US-057`.

### 3.2 Output contract / side effects

- With `--strict`, `config.yaml` contains valid top-level `scope_gate: enforce` and `evidence_mode: enforce` accepted by `ConfigManager.load()`, and stdout prints the strict-gates confirmation only on successful save.
- Without `--strict`, `create_minimal_config` and `poseidon config init` produce identical keys to prior behavior.
- No runtime files read `specs/idea-eval.md`; Idea Gatekeeper is documented strictly as an optional companion repository.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Parametrizes over all `MINIMAL_EXECUTORS`: verifies `create_minimal_config(ex)` and `create_minimal_config(ex, strict=False)` omit `scope_gate` and `evidence_mode`, while `create_minimal_config(ex, strict=True)` sets both to `"enforce"` and passes `ConfigManager(path).load()` (`test_config_init_strict.py`) |
| T-2 | AC-2 | integration | Verifies `poseidon config init --help` shows `--strict`; tests `--minimal --executor claude-code --strict` (repo-local, `--path`, and `--global`) and wizard mode with `--strict` (stubbed `_ask_question`) write both keys and print strict confirmation; tests omitting `--strict` in both minimal and wizard modes omits both keys; tests `--force` overwrite protection and symlink target rejection still exit `1` without printing confirmation (`test_config_init_strict.py`) |
| T-3 | AC-3 | unit | Slices Quickstart and Features sections of `README.md`, `README.es.md`, and `README.pt.md`: asserts `--strict` in Quickstart, `--preflight`, `--verify-only`, and `run:4` in Features, and `https://github.com/MrErov/idea-gatekeeper` with optional/independent wording (`test_config_init_strict.py`); `test_docs_sync.py` and `test_docs_links.py` pass via `test_command` |
| T-4 | AC-4 | unit | Asserts `"poseidon config init"` co-occurs with `"--strict"` in `docs/usage.md`, `docs/es/usage.md`, and `docs/pt/usage.md`, and `--strict` + `US-057` appear in `docs/context/cli.md` with `len <= 5500` (`test_config_init_strict.py`); `test_context_docs_budget.py` passes via `test_command` |

**Expected initial state:** all tests in `tests/test_config_init_strict.py` (T-1..T-4) are **RED** (`FAIL`); existing suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-029` (`scope_gate`), `US-030` (`evidence_mode`), `US-046`/`US-054` (`config init --minimal` / `--global`), `US-055`/`US-056`.
- **Main risk:** `docs/context/cli.md` exceeding the `5500`-char budget or breaking a literal assertion in `tests/test_docs_sync.py`.
- **Mitigation:** `test_command` runs `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` alongside `test_config_init_strict.py`.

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

- `us_id`: US-057
- `spec_version`: 0.1.1
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2027-01-02
- `status`: draft
- `goldfish_audit`: specs/US-057-config-init-strict-and-readme-sync.audit.1.md
- `drift_report`: pending
