# CONTEXT: config

## Purpose
ConfigManager loads, validates, and resolves role/executor/model configuration from optional `config.yaml` without imposing configuration on projects that don't use it.

## Responsibilities
- Load and validate `config.yaml` (version, default_role, roles, phase_roles, herdr, model_routing, **workspace**, **policies**, **policy_mode**)
- Resolve execution config with precedence: CLI args > role config > phase_roles > default_role > built-in defaults; valid executors include `api`, `antigravity`, `claude-code`, `codex`, `opencode`, and `herdr`
- Provide model routing (planner, coder, reviewer, default) with fallbacks
- Validate Herdr settings (timeouts, modes, launch types, error markers)
- Validate optional `workspace` config (`export: none|icm|obsidian`, `root`, `auto`) and normalize absent values: absent config file → `{}`; absent `workspace` key → `export: none`, `auto: false`, `root: null`; `workspace` without `export` → `none`; absent `auto` → `false`; unknown keys/type errors raise `ConfigValidationError`
- Create default configuration via `create_default_config()`
- **US-046: minimal config generator** — `MINIMAL_EXECUTORS` (`claude-code`, `codex`, `opencode`, `antigravity`, `api`) and `create_minimal_config(executor)` normalize `executor.strip().lower()`, reject unsupported executors (`herdr`/unknown/blank) with `ConfigValidationError`, and emit only `version`, `default_role`, `roles` (`architect`/`tester`), and `phase_roles` (omitting `herdr`, `model_routing`, and optional blocks)
- Atomically save config via `save_config()`
- **US-003/US-011 (certified): policies validation** — `_validate_policies()` checks the optional `policies` list: each rule must be a mapping with `id`, `when`, `action` and optional `stage`; `id`/`when` must be non-empty strings; `action` must be `allow` or `deny`; `stage`, when present, must be `preflight` or `terminal`; ids must be unique. Top-level `null`/non-list raises with the `policies` key; per-rule violations name the offending index and key. US-011 also validates optional top-level `policy_mode`: exact `observe` (default when absent) or `enforce`; any other value (including `null`) raises `ConfigValidationError` naming `policy_mode`.
- **US-029: scope gate config** — optional top-level `scope_gate` (`off` default when absent, `observe` or `enforce`; invalid value/type raises `ConfigValidationError` naming `scope_gate`) and `scope_gate_ignore` (absent -> `[]`; list of validated relative POSIX glob patterns; invalid type/pattern raises `ConfigValidationError` naming `scope_gate_ignore`). Both keys are accepted in `_TOP_LEVEL_KEYS`.
- **US-030: evidence mode config** — optional top-level `evidence_mode` (`off` default when absent, `warn` or `enforce`; invalid value/type raises `ConfigValidationError` naming `evidence_mode`). Accepted in `_TOP_LEVEL_KEYS` and not emitted by `create_default_config()` so existing configs stay unchanged.
- **US-040: local CLI timeout config & effort source of truth** — optional top-level `cli_timeout_seconds` and per-role `roles.<r>.timeout_seconds` accept `null` or finite `int`/`float > 0` (rejecting `bool`, `<= 0`, `NaN`, `inf`, strings with `ConfigValidationError`) and resolve into `ExecutionConfig.timeout_seconds` with precedence `role.timeout_seconds > cli_timeout_seconds > None`. `roles.<r>.model` remains the single source of truth for Antigravity effort tiers (no separate `effort` config key).

## Public interface
- `ConfigManager(config_path)` — Constructor; defaults to `get_working_dir() / "config.yaml"`
- `ConfigManager.load()` — Returns validated config dict or empty dict
- `ConfigManager.resolve(phase, role, cli_executor, cli_model)` — Returns `ExecutionConfig` dataclass
- `ConfigManager.get_model_routing()` — Returns `ModelRouting` dataclass
- `ConfigManager.default_role` — Property returning configured default role
- `create_default_config(existing)` — Builds complete valid config from partial input
- `create_minimal_config(executor)` / `MINIMAL_EXECUTORS` — Builds minimal valid config (US-046, no `herdr`/`model_routing`)
- `save_config(config, path)` — Atomic write with temp file + os.replace

## Dependencies
- Internal: shared_kernel (types, utils, exceptions, model_router, failures)
- External: pyyaml, dataclasses, pathlib, tempfile, os

## Persistence / State
- Reads `config.yaml` from working directory (or explicit path)
- No writes unless `save_config()` or `config init` command called

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_config_manager.py tests/test_config_init.py`
- Run: Via `poseidon config init` CLI command

## Gotchas / Observed tech debt
- 508 lines; validation logic duplicated between `_load_and_validate` and `create_default_config`
- Herdr settings validation (`_validate_herdr_settings`) is complex with type coercion and range checks
- `phase_roles` keys normalized to lowercase; aliases resolved via shared `PHASE_ALIASES`
- `runtime` field in role settings overrides `executor`; `herdr` subsection merged at three levels (global, role, CLI)
- Config version defaults to 2; no migration logic for version changes
- **Workspace root validation:** an absolute root is a path that `Path.is_absolute()` returns true for on the current platform (Windows: drive letter or UNC; POSIX: starts with `/`); a `~`-prefixed path is accepted and expanded with `expanduser()` before validation. Raw relative roots are rejected before expansion. After expansion, reject root when it overlaps `repo_root` in any of three cases: root == `repo_root`, root is an ancestor of `repo_root`, or root is a descendant of `repo_root`. Roots that do not overlap `repo_root` are allowed; no project-name subfolder is appended.

## Last updated
2026-12-23 (US-040) · 2026-12-25 (US-046)