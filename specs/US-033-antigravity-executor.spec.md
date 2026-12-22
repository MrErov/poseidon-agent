---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 200
us_id: US-033
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-22
status: certified
goldfish_audit: specs/US-033-antigravity-executor.audit.1.md
drift_report: specs/US-033-antigravity-executor.drift.1.md
write_scope:
  - src/poseidon/config_manager.py
  - src/poseidon/types.py
  - src/poseidon/execution_engine.py
  - src/poseidon/delegator.py
  - src/poseidon/doctor.py
  - src/poseidon/main.py
  - config.yaml
  - tests/test_antigravity_executor.py
  - docs/executors.md
  - docs/es/executors.md
  - docs/pt/executors.md
  - docs/context/execution.md
  - docs/context/config.md
  - docs/context/00-overview.md
  - docs/context/01-dependency-map.md
  - docs/quickstart.md
  - docs/es/quickstart.md
  - docs/pt/quickstart.md
  - docs/installation.md
  - docs/es/installation.md
  - docs/pt/installation.md
  - docs/usage.md
  - docs/es/usage.md
  - docs/pt/usage.md
  - README.md
  - README.es.md
  - README.pt.md
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_antigravity_executor.py'
---

## 1. [M] User Story

**As a** Poseidon operator with an Antigravity CLI subscription,
**I want** `antigravity` as a local executor that runs phases through `agy` with per-role model IDs
**so that** `config.yaml` can route phases to Antigravity models without spending LiteLLM API tokens.

**Bounded context:** `execution` (reference: `docs/context/execution.md`)

**Explicit out of scope:**
- Herdr agent mapping, persistent terminals, or `--resume` for Antigravity
- Changes to `model_catalog.py`, `poseidon models check`, MCP, provision, workspace, policies, or API executor behavior
- New config keys, approval flags, `--effort`/`--mode` options, dependency changes, or Antigravity OAuth/quota management
- Translating phase prompts to Antigravity agent files or editing diagram assets

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `config.yaml` with a role using `executor: antigravity` and a model, or CLI `--executor antigravity --model M` | `ConfigManager.resolve`, `poseidon run`, or `poseidon config init` runs | `antigravity` is a valid executor; role/CLI model precedence is preserved; `config init` offers Antigravity, binds roles to `executor: antigravity` without API models, and prints the `agy` prerequisite and env override |
| AC-2 | `LocalCLIDelegator.execute(prompt, "antigravity", model=M)` with prompt text | the CLI is invoked | executable resolves from explicit mapping, `POSEIDON_ANTIGRAVITY_BIN`, PATH `agy`, or `~/.gemini/bin/agy(.exe)`; argv is `[agy, "--input-format", "stream-json", "--output-format", "stream-json"]` plus `["--model", M]` when set; stdin is one NDJSON `{"event":"user","message":{"content":<prompt>}}` line; no prompt appears in argv; `shell=False`; no approval flags are added; timeout/tree-kill behavior is unchanged |
| AC-3 | Antigravity emits stream-json events, fails, or writes the phase artifact | response handling completes | last `result` event with `status: SUCCESS` returns its text `response`; nonzero exit, missing `result`, non-`SUCCESS` status, missing/non-string response, or empty output raise `DelegationError` with actionable details; a valid artifact written by `agy` is adopted as-is, an invalid written artifact fails without overwrite, and no artifact falls back to returned response text |
| AC-4 | `ExecutionEngine.execute` or `PhaseRunner.run` with `executor="antigravity"` | a phase is executed | it is treated as a local executor (not API/Herdr): prompt is formatted for CLI, delegated to `LocalCLIDelegator`, `last_usage` is cleared, no LiteLLM call occurs, `DelegationError` surfaces as `CompletionError`, and PhaseRunner artifact adoption/save paths work unchanged |
| AC-5 | configured Antigravity executor or repo docs/tests | `poseidon doctor`, checks, or full verification run | doctor recognizes `antigravity` with label `Antigravity`, binary `agy`, and `POSEIDON_ANTIGRAVITY_BIN` (override, PATH, or home fallback); local executor needs no API key; docs/READMEs document Antigravity; new and existing tests pass, `ruff check .` passes, no dependencies added; `config.yaml` defaults architect to `gemini-4-neon-high` and tester to `claude-sonnet-5-5-medium` with `1b` on architect |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `ConfigManager._VALID_EXECUTORS` gains `"antigravity"`; role keys and `resolve()` precedence stay unchanged.
- `LocalCLIDelegator` maps `antigravity` to binary `agy` and env var `POSEIDON_ANTIGRAVITY_BIN`. Resolution order: `executables` mapping, env override, `shutil.which("agy")`, then `Path.home() / ".gemini" / "bin" / ("agy.exe"|"agy")` if the file exists.
- Antigravity argv: `[executable, "--input-format", "stream-json", "--output-format", "stream-json"]` plus `["--model", model.strip()]` when a non-blank model is given. Stdin: `json.dumps({"event": "user", "message": {"content": prompt}}, ensure_ascii=False) + "\n"`.
- `doctor` extended check uses the same resolution idea offline: override path validation first, then `which("agy")`, then the home fallback; failure detail includes `POSEIDON_ANTIGRAVITY_BIN`.
- No new top-level or role config keys; `config init` writes existing schema (`executor: antigravity`).

### 3.2 Output contract / side effects

- Parse stdout NDJSON line-by-line as JSON objects; keep the last object with `event == "result"` and a dict `result`. Require `status == "SUCCESS"` and string `response`; return response text (stripped by existing empty-output check). Malformed/unknown lines are ignored; absence of a result is an error.
- Artifact ownership stays first: if `artifact_path` is supplied and `read_owned_artifact` succeeds, return file content and set `last_artifact_path`; if file changed but invalid, raise without touching it; only then extract response text and fail if empty. Existing fatal-marker scan still runs on raw stdout/stderr when no artifact exists.
- Adding `antigravity` to `types._LOCAL_EXECUTORS` and `execution_engine._LOCAL_EXECUTORS` enables generic PhaseRunner local validation, artifact paths, and save/adopt branches without changing API/Herdr paths.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit/CLI | Config resolves antigravity role/model and CLI overrides; `config init` offers and writes antigravity roles with prerequisite text |
| T-2 | AC-2 | unit | Delegator argv/stdin NDJSON for antigravity with and without model; executable resolution via env, PATH, home fallback; missing binary error names env var; no prompt in argv |
| T-3 | AC-3 | unit | Stream-json SUCCESS parse, error status, missing result, empty response, nonzero exit, artifact adoption/invalid artifact/fallback behavior |
| T-4 | AC-4 | unit/CLI | ExecutionEngine accepts antigravity and skips LiteLLM; PhaseRunner/CLI run phase 0 through antigravity with mocked subprocess and saves output |
| T-5 | AC-5 | unit/CLI | Doctor checks Antigravity override/PATH/home fallback and label; local executor ready without API keys; docs/config defaults verified by full suite |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** existing local executor artifact adoption (US-020), ConfigManager/doctor/executor plumbing, Antigravity CLI stream-json contract verified locally (`agy` 1.6.2).
- **Main risk:** `agy` is not on PATH on Windows (`~/.gemini/bin/agy.exe`) and stream-json output is an envelope, not plain text; prompts could exceed Windows command-line limits.
- **Mitigation:** home install fallback plus env override; prompts are sent via stdin NDJSON, never argv; parser rejects non-SUCCESS results with the CLI error; no permission flags forced (Antigravity's own permissions apply).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3-7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length <= 200 lines | [x] |
| G7 | No sections added outside this template | [x] |

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
Return to the Navigator with the failing gate and the reason.

## 8. [M] Traceability Metadata

- `us_id`: US-033
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-22
- `status`: certified
- `goldfish_audit`: specs/US-033-antigravity-executor.audit.1.md
- `drift_report`: specs/US-033-antigravity-executor.drift.1.md
