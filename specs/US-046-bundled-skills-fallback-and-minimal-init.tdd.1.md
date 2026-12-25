---
phase: tdd
test_plan: "Execute US-046 T-1..T-6 tests-first - unified bundled canonical .meta-skills fallback and non-interactive poseidon config init --minimal --executor <cli>"
tests:
  - name: T-1 resolve_bundled_skill & resolve_effective_skill allowlist, _MEIPASS priority, local/bundled symlink fail-closed, and PhaseRunner._resolve_phase_file fallback/precedence
    path: tests/test_provision.py, tests/test_packaging.py, tests/test_core.py
  - name: T-2 doctor exact detail strings & exit codes and status / status --json 1:1 plain labels, schema v1 phases[], symlink fail-closed, and import isolation
    path: tests/test_cli.py, tests/test_status.py
  - name: T-3 create_minimal_config across all 5 executors and non-interactive config init --minimal --executor <cli> + specs/ creation
    path: tests/test_config_init.py
  - name: T-4 fail-closed flag pairs, unsupported executors, existing-file protection, --force overwrite, symlink/non-regular target and specs conflicts, and interactive wizard parity
    path: tests/test_config_init.py
  - name: T-5 empty workspace end-to-end minimal onboarding (config init --minimal, status --json, doctor, PhaseRunner.run("1a"))
    path: tests/test_cli.py, tests/test_core.py
  - name: T-6 trilingual docs, harness contract, and context docs assertions + budget/link/sync suites
    path: tests/test_config_init.py
passed: true
timestamp: "2026-12-25T05:25:00Z"
---

# TDD: US-046

## RED Phase

Added 36 failing test cases across `tests/test_provision.py`, `tests/test_packaging.py`, `tests/test_core.py`, `tests/test_cli.py`, `tests/test_status.py`, and `tests/test_config_init.py` covering T-1..T-6 before editing any production or documentation file. Initial `test_command` run failed with `36 failed`.

## GREEN Phase

- `src/poseidon/provision.py`: exported `resolve_bundled_skill` and `resolve_effective_skill` with `SKILL_FILES` allowlist, `_package_skills_dir` before `_source_checkout_skills_dir` precedence, `os.lstat` non-symlink `S_ISDIR`/`S_ISREG` guards, fail-closed handling for local symlinks/non-regular conflicts (bundled fallback only on `FileNotFoundError`), and `_read_canonical_skill` delegation.
- `src/poseidon/core.py`: updated `PhaseRunner._resolve_phase_file` for aliases and non-aliases to prefer local regular non-symlink `.meta-skills/`, fall back deterministically (`exact stem` -> `startswith` -> `contains` over `sorted(SKILL_FILES, key=str.lower)`) only when absent, fail closed immediately on local symlink/non-regular conflicts (never passing a symlink to `_ensure_file`), and preserve gate-before-cold-memory for genuinely absent aliases.
- `src/poseidon/config_manager.py`: exported `MINIMAL_EXECUTORS` and `create_minimal_config(executor)` emitting only `version`, `default_role`, `roles` (`architect`/`tester`), and `phase_roles` (no `herdr`, `model_routing`, or optional blocks).
- `src/poseidon/main.py`: added `--minimal` and `--executor` to `config_init` (strictly non-interactive, fail-closed `os.lstat` pre-checks on target and `<target.parent>/specs`, atomic write via `save_config`, idempotent `specs/` creation, existing interactive wizard untouched); aligned `status_command` (1:1 plain labels + exact schema v1 `phases[]`) and `doctor_command` (`M > 0` checked first, exact §3.2 strings) with `resolve_effective_skill` while leaving `status.py` and `doctor.py` untouched.
- Documentation: updated `docs/harness-contract.md`, `README{,.es,.pt}.md`, trilingual `installation`, `quickstart`, and `usage` guides, and `docs/context/{cli,config,orchestrator}.md` within the 5500-char budget.

## Verification

- `test_command` (`tests/test_provision.py`, `tests/test_provision_apply.py`, `tests/test_core.py`, `tests/test_config_init.py`, `tests/test_cli.py`, `tests/test_status.py`, `tests/test_packaging.py`, `tests/test_context_docs_budget.py`, `tests/test_docs_links.py`, `tests/test_docs_sync.py`) -> passed.
- Full `pytest tests/` -> passed.
- `.venv\Scripts\python.exe -m ruff check .` -> clean.
- `git diff --check` -> clean.
