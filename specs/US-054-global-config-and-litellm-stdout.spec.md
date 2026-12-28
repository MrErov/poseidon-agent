---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-054
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-28
status: certified
goldfish_audit: specs/US-054-global-config-and-litellm-stdout.audit.1.md
drift_report: specs/US-054-global-config-and-litellm-stdout.drift.1.md
write_scope:
  [src/poseidon/config_manager.py, src/poseidon/execution_engine.py,
   src/poseidon/core.py, src/poseidon/main.py,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md, docs/context/cli.md,
   tests/conftest.py, tests/test_global_config.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_global_config.py tests/test_config_manager.py tests/test_config_init.py tests/test_run_json.py tests/test_cli.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-054` — Global User Config Fallback (`~/.poseidon/config.yaml`) & LiteLLM `stdout` Isolation

## 1. [M] User Story

**As a** developer using Poseidon across multiple repositories with local CLIs (such as `antigravity`, `claude-code`, `codex`, or `opencode`) or LiteLLM API models
**I want** a user-global `~/.poseidon/config.yaml` fallback (with `poseidon config init --global`) and LiteLLM `stdout` isolation during API calls
**so that** every new project inherits my preferred roles and models without copy-pasting `config.yaml`, local repo configs still win without fragile deep-merges, and LiteLLM error banners never corrupt `poseidon run --json` or `poseidon audit --json` `stdout`

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Deep-merging local `config.yaml` with global `~/.poseidon/config.yaml` (strict whole-file fallback only: local wins completely when present)
- Creating `~/.poseidon/specs/` on `--global` init, modifying `src/poseidon/mcp_server.py`, `src/poseidon/provision.py`, `src/poseidon/model_router.py`, `pyproject.toml`, or `CHANGELOG.md`
- Adding new third-party dependencies or changing JSON schema v1 envelopes

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a workspace with or without local `config.yaml` and a global config at `POSEIDON_GLOBAL_CONFIG` (or `~/.poseidon/config.yaml`) | `get_global_config_path()`, `resolve_effective_config()`, and `ConfigManager()` run | `get_global_config_path()` honors non-blank `POSEIDON_GLOBAL_CONFIG` (with `expanduser`) else `Path.home() / ".poseidon" / "config.yaml"`; `resolve_effective_config(working_dir)` probes local `config.yaml` via `os.lstat` first (returning `(local, "local")` for any existing/symlink/non-ENOENT local entry without falling back), then probes global via `os.lstat` (returning `(global, "global")` if non-ENOENT, else `(local, "missing")`); `ConfigManager()` sets `config_path` and `config_source` (`"local"`, `"global"`, or `"missing"`) with whole-file fallback (zero deep-merge), while explicit `ConfigManager(path)` keeps `config_source == "local"`; `_load_and_validate()` checks `os.lstat` on `config_path` (and `config_path.parent` when `config_source == "global"`), raising `ConfigError` on symlinks or non-regular files |
| AC-2 | CLI commands `poseidon config init --global`, `poseidon doctor`, `poseidon models list`, and `PhaseRunner` evidence manifest creation | `--global` init runs (with or without `--minimal --executor`, `--force`, or conflicting `--path`), and `doctor`, `models list`, and `PhaseRunner` run with a global config active | `config init --global` writes atomically to `get_global_config_path()`, creates parent dir without creating `~/.poseidon/specs/`, rejects `--global` combined with `--path` (exit `1`), and rejects symlinked parent dir or target file via `os.lstat` even with `--force` (exit `1`); `doctor` and `models list` load the global fallback and display `(global)` in their output; `core.py` records `config_hash` for global config while keeping `config_manifest_path = None` whenever `config_source != "local"` (no home path or `..` leaked into manifests) |
| AC-3 | `ExecutionEngine._execute_api()` invoking `litellm.completion()` where LiteLLM prints debug/feedback banners to `stdout` (on success or exception such as `410 Gone`) | `_execute_api()` or `poseidon run --phase 1a --json --executor api` runs | `_execute_api()` sets `litellm.suppress_debug_info = True` and wraps `litellm.completion(...)` in `contextlib.redirect_stdout(sys.stderr)` so any LiteLLM print goes to `stderr` instead of `stdout`, preserving pure single-JSON `stdout` on `poseidon run --json` |
| AC-4 | pytest suite running on a machine where a real `~/.poseidon/config.yaml` exists | `tests/conftest.py` autouse isolation fixture and existing config/JSON suites run | `tests/conftest.py` sets `POSEIDON_GLOBAL_CONFIG` to a non-existent path inside `tmp_path` by default so real user global configs never contaminate tests; `test_config_manager.py`, `test_config_init.py`, and `test_run_json.py` pass unchanged |
| AC-5 | documentation updated | doc assertions in `tests/test_global_config.py` and standalone doc suites in `test_command` run | `docs/{,es/,pt/}usage.md` include `"poseidon config init --global"` and `"~/.poseidon/config.yaml"`; `docs/context/cli.md` includes `"--global"` and `"US-054"` within `5500` chars; `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `src/poseidon/config_manager.py` (export `GLOBAL_CONFIG_ENV_VAR`, `get_global_config_path`, `resolve_effective_config` in module symbols; no `core`/`litellm`/`opentelemetry` imports):
  - `GLOBAL_CONFIG_ENV_VAR: str = "POSEIDON_GLOBAL_CONFIG"`.
  - `get_global_config_path() -> Path`: reads `os.environ.get(GLOBAL_CONFIG_ENV_VAR, "").strip()`; if non-empty returns `Path(val).expanduser()`, else `Path.home() / ".poseidon" / "config.yaml"`.
  - `resolve_effective_config(working_dir: Path | None = None) -> tuple[Path, Literal["local", "global", "missing"]]`: computes `local_path = (working_dir if working_dir is not None else get_working_dir()) / "config.yaml"`; probes `os.lstat(local_path)`: if not `FileNotFoundError`, returns `(local_path, "local")`. Otherwise computes `global_path = get_global_config_path()` and probes `os.lstat(global_path)`: if `FileNotFoundError`, returns `(local_path, "missing")`; else returns `(global_path, "global")`.
  - `ConfigManager.__init__(self, config_path: str | Path | None = None)`: when `config_path is not None`, sets `self.config_path = Path(config_path)` and `self.config_source: Literal["local", "global", "missing"] = "local"`; when `None`, sets `self.config_path, self.config_source = resolve_effective_config()`.
  - `ConfigManager._load_and_validate()`: checks `os.lstat(self.config_path)` (`FileNotFoundError` returns `{}`; `S_ISLNK` or not `S_ISREG` or `OSError` raises `ConfigError`); when `self.config_source == "global"`, also checks `os.lstat(self.config_path.parent)` (`S_ISLNK` or not `S_ISDIR` or `OSError` raises `ConfigError`).
- `src/poseidon/execution_engine.py`:
  - `ExecutionEngine._execute_api()`: after `litellm = _import_litellm()`, sets `litellm.suppress_debug_info = True` (ignoring `AttributeError` on minimal test stubs if read-only) and executes `litellm.completion(...)` inside `contextlib.redirect_stdout(sys.stderr)`.
- `src/poseidon/core.py`:
  - When computing `config_manifest_path`, sets it to `self._relative_posix(config_abs, working_dir)` only when `config_hash is not None and config_manager.config_source == "local"`, else `None`.
- `src/poseidon/main.py`:
  - `config_init` adds `global_config: Annotated[bool, typer.Option("--global", help="Write user-global ~/.poseidon/config.yaml instead of repo-local config.yaml.")] = False`; rejects `global_config and path is not None` with error message and exit `1`; when `global_config` is `True`, sets `target = get_global_config_path()`, checks `os.lstat(target.parent)` if parent exists (rejecting symlink or non-dir with exit `1`), skips `specs/` creation under `~/.poseidon/`, and saves atomically via `save_config(config, target)`.
  - `models_list` appends ` (global)` to the `Source:` line when `manager.config_source == "global"`; `doctor` resolves config via `resolve_effective_config(working_dir)` and shows `Valid global configuration loaded (global)` when `config_source == "global"`.

### 3.2 Output contract / side effects

- Whole-file fallback only: local `config.yaml` always takes full precedence over global `~/.poseidon/config.yaml`; broken or symlinked local `config.yaml` fails closed and never falls through to global.
- `poseidon config init --global` writes only `get_global_config_path()` (creating `~/.poseidon/` if absent) and never creates `~/.poseidon/specs/` or modifies the current repo.
- `poseidon run --json` / `poseidon audit --json` keep `stdout` 100% pure JSON even when LiteLLM prints debug or failure banners.
- Required doc markers: `"poseidon config init --global"` and `"~/.poseidon/config.yaml"` in `docs/{,es/,pt/}usage.md`; `"--global"` and `"US-054"` in `docs/context/cli.md` (`<= 5500` chars).

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Verifies `get_global_config_path()` (env vs default), `resolve_effective_config()` precedence (local wins, global fallback, missing, broken/symlinked local never falls through), whole-file fallback (no deep-merge), and `ConfigError` on symlinked global file or parent dir (`test_global_config.py`) |
| T-2 | AC-2 | integration | Verifies `poseidon config init --global --minimal --executor antigravity` (writes global config, does not create `specs/`, rejects `--global --path`, rejects symlinked parent/target even with `--force`), `poseidon doctor` and `poseidon models list` showing `(global)`, and `core.py` setting `config_manifest_path = None` while keeping `config_hash` for global config (`test_global_config.py`) |
| T-3 | AC-3 | unit/integration | Verifies `ExecutionEngine._execute_api()` sets `suppress_debug_info = True` and redirects LiteLLM `stdout` prints to `stderr` on both success and error (`410 Gone`), keeping `poseidon run --phase 1a --json --executor api` `stdout` valid pure JSON (`test_global_config.py`) |
| T-4 | AC-4 | unit | Verifies `tests/conftest.py` isolates `POSEIDON_GLOBAL_CONFIG` automatically from a monkeypatched real home dir, and existing `test_config_manager.py`/`test_config_init.py`/`test_run_json.py` pass (`test_global_config.py`) |
| T-5 | AC-5 | unit | Asserts `"poseidon config init --global"` and `"~/.poseidon/config.yaml"` in `docs/{,es/,pt/}usage.md` and `"--global"` + `"US-054"` in `docs/context/cli.md` (`<= 5500` chars) in `tests/test_global_config.py`; standalone doc suites pass via `test_command` |

**Expected initial state:** all tests in `tests/test_global_config.py` (T-1..T-5) are **RED** (`FAIL`); pre-existing suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-046` (`config init --minimal`), `US-047` (`poseidon run --json`), `US-036` (manifest relative-POSIX path confinement).
- **Main risk:** Existing unit tests picking up a developer's real `~/.poseidon/config.yaml`, or global config paths leaking into repo evidence manifests.
- **Mitigation:** `tests/conftest.py` isolates `POSEIDON_GLOBAL_CONFIG` via an `autouse` fixture, and `core.py` sets `config_manifest_path = None` whenever `config_source != "local"`.

## 6. [O] Observation Notes (ODD)

- Navigator creates a global config in a temporary `POSEIDON_GLOBAL_CONFIG` path via `.venv\Scripts\poseidon.exe config init --global --minimal --executor antigravity`, runs `.venv\Scripts\poseidon.exe models list` and `.venv\Scripts\poseidon.exe doctor` from an empty temp directory with no local `config.yaml`, and verifies global config is loaded with zero repo writes.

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

- `us_id`: US-054
- `spec_version`: 0.1.0
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-28
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
