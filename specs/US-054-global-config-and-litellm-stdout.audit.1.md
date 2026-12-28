---
audit: goldfish
version: 0.1.0
spec_id: US-054
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 6
findings_info: 4
audited_at: 2026-12-28
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-054 — Global User Config Fallback (`~/.poseidon/config.yaml`) & LiteLLM `stdout` Isolation

## Verdict

**audited** — 0 blocking, 6 warning, 4 info.

## Blocking findings (0)

None.

## Warnings (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | GAP | §3.1 (`src/poseidon/main.py`) vs AC-2 / T-2 | AC-2 and T-2 require `config init --global` to reject a symlinked target file via `os.lstat` even with `--force` (exit `1`), whereas §3.1 specifies `os.lstat` only for `target.parent` and does not state whether `save_config(config, target)` enforces symlink or non-regular checks on `target`. |
| W2 | HIDDEN_ASSUMPTION | §3.1 (`src/poseidon/core.py`) vs AC-2 | AC-2 requires `core.py` to record `config_hash` for global config while keeping `config_manifest_path = None`, whereas §3.1 specifies only the `config_manifest_path` guard and assumes without stating that `config_abs` and `config_hash` are derived from `config_manager.config_path` rather than `working_dir / "config.yaml"`. |
| W3 | GAP | §1 / §3.2 vs AC-3 / T-3 | §1 and §3.2 state that `poseidon audit --json` `stdout` remains pure JSON when LiteLLM prints debug or failure banners, but AC-3 and T-3 cover only `_execute_api()` and `poseidon run --phase 1a --json --executor api` without stating or testing that `poseidon audit --json` routes exclusively through `_execute_api()`. |
| W4 | AMBIGUITY | §3.1 (`src/poseidon/main.py`, `doctor`) | §3.1 states `doctor` shows `Valid global configuration loaded (global)` when `config_source == "global"` without qualifying that validation succeeded or specifying `doctor`'s output and exit behavior when the global config is invalid, unreadable, or symlinked. |
| W5 | AMBIGUITY | AC-2 / §3.1 (`src/poseidon/main.py`, `config_init`) | AC-2 references running `config init --global` with or without `--force`, yet neither AC-2, §3.1, nor §3.2 defines the observable outcome when `get_global_config_path()` already exists as a regular file and `--force` is omitted. |
| W6 | GAP | Frontmatter `test_command` vs `write_scope` | `write_scope` includes `src/poseidon/core.py`, yet `test_command` omits any pre-existing `core.py`, manifest, or evidence test suite beyond the new T-2 check in `tests/test_global_config.py`. |

## Info (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | HIDDEN_ASSUMPTION | §3.1 (`src/poseidon/execution_engine.py`) | `contextlib.redirect_stdout(sys.stderr)` wraps `litellm.completion(...)` only after `_import_litellm()` returns, leaving any `stdout` output emitted during LiteLLM import unredirected. |
| I2 | AMBIGUITY | §3.1 (`src/poseidon/config_manager.py`, `get_global_config_path`) | `get_global_config_path()` does not specify whether a relative `POSEIDON_GLOBAL_CONFIG` value is accepted as-is (making lookup depend on process CWD) or rejected. |
| I3 | GAP | §3.1 (`src/poseidon/main.py`, `models_list`) | §3.1 specifies appending ` (global)` to the `Source:` line of `models_list` without stating whether `models list --json` output remains unchanged. |
| I4 | GAP | §3.1 vs AC-4 (`tests/conftest.py`) | `tests/conftest.py` appears in `write_scope`, AC-4, and T-4, but has no corresponding entry in §3.1 defining the autouse fixture's scope or environment-override mechanism. |

## 8. Navigator overrides

None.

## Auditor's note

Spec is concise, within the 120-line limit (115 lines), consistent with `docs/context/cli.md`, and maps all five ACs to concrete tests in §4. No blocking issues were found; warnings note contract omissions where Phase 2 relies on unstated existing behavior or AC-only requirements.
