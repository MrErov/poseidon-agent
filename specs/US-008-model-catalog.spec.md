---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-008
spec_version: 0.4.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-08
status: certified
goldfish_audit: specs/US-008-model-catalog.audit.4.md
drift_report: specs/US-008-model-catalog.drift.1.md
---

# SPEC: US-008 — Model Catalog Validation

## 1. [M] User Story

**As a** Poseidón user configuring OpenCode-backed roles and agents,
**I want** `poseidon models check` to validate every OpenCode model reference against the installed `opencode models` catalog,
**so that** invalid IDs are reported before a phase or subagent fails at runtime.

**Bounded context:** cli (`docs/context/cli.md`); touchpoint: ConfigManager (`docs/context/config.md`) and the OpenCode agents directory.

**Explicit out of scope:**
- Validating LiteLLM/API model IDs or any remote catalog; importing LiteLLM; calling model completion.
- Changing Doctor, phases, gates, events, JSONL/traces/metrics, config schema/defaults or model routing.
- Auto-fixing/installing/refreshing; writing config or agent files; project-level `.opencode` agents or `opencode.json` inline agents.
- Printing environment variables, credentials or the catalog command's stderr.

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | At least one OpenCode model reference and an `opencode` binary | `poseidon models check` runs | It executes exactly `opencode models` once (timeout from `fetch_catalog`, default 30 s; argv, no shell), parses non-empty stdout lines as the catalog, and matches after stripping one `#variant` suffix; output keeps the original string. Missing binary, timeout, non-zero exit or empty catalog → stderr names `opencode` and `not found\|timed out\|exited <code>\|returned no models`, exit 2, no traceback or stderr passthrough. Zero references → no subprocess, `catalog_size=0`, `checked=0`, `entries=[]`, informational message, exit 0. |
| AC-2 | `config.yaml` with roles | the check runs | Only OpenCode-bound references are validated: (a) role `model` when the effective executor is `opencode`; (b) the effective Herdr model when the effective executor is `herdr` and the effective agent is `opencode`. Effective executor = `runtime`, else `executor`, else `api`; effective agent = `agent`, else `role.executor` when `runtime=herdr`, else `claude-code`. Herdr model precedence: role `model`, role `herdr.agent_model`, global `herdr.agent_model`. Empty/whitespace values are skipped; `api`, `claude-code`, `codex`, non-OpenCode Herdr agents and `model_routing` are not checked. A config validation error → exit 2. |
| AC-3 | An agents directory | the check runs | Top-level `*.md` files with a nonempty (after stripping) `model:` frontmatter string are validated; missing/`null`/empty `model:` is ignored; any other non-string `model:` or unreadable/malformed frontmatter is reported as `unreadable` with the file path (exit 1), never a traceback. A missing or non-directory agents dir produces no agent rows. Default dir is `$XDG_CONFIG_HOME/opencode/agents` when set, else `~/.config/opencode/agents`; `--agents-dir` overrides it. |
| AC-4 | A mix of valid and invalid references | the check runs | Human output shows source, model and `valid\|invalid\|unreadable` per reference plus a summary (catalog size, checked count) and exits 0 only if all are valid, 1 if any finding exists. `--json` prints one parseable object with `ok`, `catalog:"opencode"`, `catalog_size`, `checked` and `entries[{source,model,status}]` where status is `valid\|invalid\|unreadable` and `model` is `null` for unreadable; `ok` is `true` only when every entry is `valid` (zero references included) and `false` for any finding or catalog/config error. Catalog/config errors produce `{ok:false,error:"catalog-unavailable"\|"config-invalid",detail:string}` and exit 2. JSON contains no Rich markup. |
| AC-5 | Any invocation | the check runs | No files are written, no config/agent is edited, no model/phase runs, and `model_catalog.py` imports no `poseidon.core`, `litellm` or `PhaseRunner`; the check path never constructs a PhaseRunner. The only subprocess is `opencode models`; Poseidón makes no network call of its own and renders only paths/model IDs, never environment or credentials. Existing `models list`, Doctor and run behavior are unchanged. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

```
poseidon models check [--json] [--agents-dir PATH]
```

- `--json`: machine output on stdout; human diagnostics on stderr.
- `--agents-dir`: default resolved as AC-3; top-level `*.md` only.
- Reads `config.yaml` through `ConfigManager`; no new config key.
- New `poseidon.model_catalog`: `fetch_catalog(*, which=shutil.which, runner=subprocess.run, timeout=30.0) -> tuple[str, ...]`; `timeout` is forwarded unchanged to the single `runner` call. `collect_references(config, agents_dir) -> list[ModelReference]`; `evaluate(references, catalog) -> ModelCheckResult`.
- `ModelReference`: `source: str`, `model: str | None`; `CheckEntry`: same plus `status: valid|invalid|unreadable`; `ModelCheckResult`: `catalog: str` (constant `"opencode"`), `entries: tuple[CheckEntry, ...]`, `checked: int`, `invalid: int`, `catalog_size: int`. `checked = len(entries)`; `invalid` counts entries whose status is not `valid`; `catalog_size` is the number of unique non-empty IDs returned by `fetch_catalog`, or `0` when no fetch occurs. `model` is `None` for unreadable. `source` is `config.yaml:roles.<role>.model`, `config.yaml:roles.<role>.herdr.agent_model`, `config.yaml:herdr.agent_model` or an agent path (`~`-relative when under home, else absolute).
- `fetch_catalog` uses `which("opencode")` and `runner([binary, "models"], capture_output=True, text=True, timeout=timeout, check=False)`; it never passes `--refresh` or a shell.

### 3.2 Output contract / side effects

- Human rows: `source`, original `model` string (`(unreadable)` when `null`), `valid|invalid|unreadable`; summary line `catalog=opencode models=<catalog_size> checked=<checked>` using integer values.
- Exit codes: `0` all valid or nothing to check; `1` invalid model or unreadable agent; `2` catalog unavailable or config invalid.
- No persistence, events, writes or network. Rendering stays in `main.py`; `model_catalog.py` only collects and evaluates.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Exact argv, one call, timeout/missing/non-zero/empty errors with named message fragments, `#variant` matching while preserving the original string, zero-reference short circuit. |
| T-2 | AC-2 | unit | Role models for `opencode` validated; `api`/`claude-code`/`codex`, empty models and `model_routing` ignored. |
| T-3 | AC-2 | unit | Herdr effective agent/model precedence: role model, role `herdr.agent_model`, global value; non-OpenCode agents skipped. |
| T-4 | AC-3 | unit | Default/XDG/`--agents-dir` resolution, valid/invalid models, missing dir, missing/`null`/empty model ignored, non-string/malformed frontmatter unreadable. |
| T-5 | AC-4 | integration | Human table rows/summary and exit codes 0/1, including unreadable. |
| T-6 | AC-4 | integration | JSON schema and exit codes for valid, invalid, unreadable and catalog/config error cases; no Rich markup. |
| T-7 | AC-5 | integration | No writes/file changes, only `opencode models` subprocess, blocked socket/PhaseRunner, no core/litellm imports. |
| T-8 | AC-1, AC-2, AC-4 | integration | Config-error exit 2, no `opencode` invocation when there is nothing to check, and AC-1 message fragments (`opencode` plus the failure category), not exact full strings. |
| T-9 | AC-5 | integration | `models list`, Doctor, `run` phase-resolution/config precedence and `ConfigManager.resolve`/`ModelRouter.resolve` regressions; no `model_catalog` import from core. |

**Expected initial state:** T-1..T-8 **RED** (`FAIL`); T-9 (existing-behavior regression) **GREEN**.

---

## 5. [O] Dependencies and Risks

- **Depends on:** `ConfigManager` precedence, OpenCode's `opencode models` output and PyYAML.
- **Main risk:** catalog format/availability varies (Windows `.cmd` shim, empty cache), variants cause false negatives, or catalog errors expose stderr/environment values.
- **Mitigation:** one bounded argv call, strict non-empty line parsing, `#variant` stripping, missing agents dir is not an error, and no stderr/environment rendering.

---

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
Return to the Navigator with the failing gate and the reason.

---

## 8. [M] Traceability Metadata

- us_id: US-008 · spec_version: 0.4.0 · created_by: 01-sdd-spec-writer · created_at: 2026-12-08 · status: certified · goldfish_audit: specs/US-008-model-catalog.audit.4.md · drift_report: specs/US-008-model-catalog.drift.1.md
