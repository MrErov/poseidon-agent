# CONTEXT: cli

## Purpose
Typer CLI exposing Poseidon phase orchestration, configuration, MCP registry sync, model inspection, workspace mirroring, snapshots, lens replay, provisioning, and offline diagnostics.

## Responsibilities
- Parse subcommands (`run`, `audit`, `approve`, `observe`, `status`, `demo`, `tui`, `doctor`, `config`, `mcp`, `models`, `checks`, `snapshot`, `lens`, `workspace`, `provision`, `clean`) and interactive wizard flows
- Resolve settings via `ConfigManager` (`CLI > role > phase_roles > default_role > defaults`) and wire `PhaseRunner` (`timeout_seconds`, Herdr)
- Forward governance flags in normal and API `--resume` paths: `--force`, `--approved-by`, `--override-reason`, `--scope-gate` (`off|observe|enforce`), `--test-command`, `--allow-unverified-tdd`
- Expose read-only offline surfaces: `status` (spec status, audit counts, drift verdicts, `audit=ok|missing|invalid`, observability flags), `doctor` (binaries, deps, OTLP syntax, `--strict`, `--security`), `checks verify` (US-036: `tdd_evidence_path` in `_ALLOWED_FIELDS`, path confinement), `models check`, `lens replay|live`, `provision plan`
- Expose dry-run mutating commands requiring `--apply`: `clean`, `snapshot restore`, `provision apply` (atomic writes + local backups)

## Public interface
- `poseidon` — Typer entry point (`src/poseidon/main.py:app`)
- `poseidon run` — Run a phase (`--phase`, `--spec`, `--context`, `--role`, `--executor`, `--model`, `--resume`, `-i/--interactive`, `--json` [US-047 schema-v1 JSON via `run_output.py`, Rich/errors to `stderr`], `--force`, `--approved-by`, `--override-reason`, `--scope-gate`, `--test-command`, `--allow-unverified-tdd`)
- `poseidon audit` — Non-interactive Phase 1b blind audit (`--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug`, `--force`, `--approved-by`, `--override-reason`, `--json`; US-048: confined-spec pre-check, 19-key JSON)
- `poseidon approve` / `poseidon observe` — Offline human-Navigator decisions via `human_decisions.py` (US-050: `audited->approved`, `approved|implemented->observed` + `.observation.md`, 16-key `--json`, exit `0`/`1`/`2`)
- `poseidon status [--json] [--spec PATH]` — Phases, default role, `status · audits=N/3 · drift=verdict · audit=ok|missing|invalid`, `jsonl/traces/metrics` flags; `--json` emits schema-v1 harness contract (`next_action`, `gate`, `blockers`, `requires_navigator_approval`, exit `0`/`2`)
- `poseidon demo` / `poseidon tui` — Offline gate walkthrough / Textual TUI
- `poseidon doctor [--strict] [--security]` — Offline env (US-046 `resolve_effective_skill` for 6 canonical skills), hygiene, and trust-boundary checks
- `poseidon clean [--apply]` — Archive superseded audits and root scratch files to `.poseidon/archive/`
- `poseidon config init [--minimal --executor <cli>] [--path PATH] [--force]` / `poseidon mcp list|sync` — Interactive wizard or US-046 minimal config (no `herdr`/`model_routing`, creates `specs/`, fail-closed `os.lstat`) / MCP sync
- `poseidon models list|check [--json] [--agents-dir PATH]` — Role routing and `opencode models` catalog check (exit 0/1/2)
- `poseidon checks verify <spec> [--manifest PATH] [--json]` — Declarative `.checks.yaml` sidecar verification (exit 0/1/2)
- `poseidon workspace init|export [--force]|check` — Opt-in ICM/Obsidian mirror outside repo
- `poseidon snapshot create|list|diff|restore ID PATH... [--apply]` — Local content-addressed snapshots and selective rollback
- `poseidon lens replay RUN_ID` / `poseidon lens live [--run ID] [--from-start] [--count N]` — Read-only journal/manifest/checks replay (historical evidence aware) and tail
- `poseidon provision plan|apply [--json] [--apply]` — Repo-local OpenCode config and canonical `.meta-skills/` onboarding (bundled in PyInstaller under `_MEIPASS/poseidon/.meta-skills`)
- `poseidon skill print` — Read-only stdout printer for bundled `skills/poseidon-harness-driver/SKILL.md` (US-051)

## Dependencies
- Internal: `orchestrator` (`PhaseRunner`), `config` (`ConfigManager`), `execution` (`LocalCLIDelegator`, `HerdrDelegator`), `shared_kernel` (`types`, `utils`, `exceptions`, `console`, `checks`, `evidence`)
- External: `typer`, `rich`, `questionary`, `python-dotenv`, `textual`

## Persistence / State
- Reads `config.yaml`, `.meta-skills/`, and `specs/*.spec.md`
- Archives residue to `.poseidon/archive/`; snapshots live in `.poseidon/snapshots/`; provision backups live in `.poseidon/provision-backups/<sha256>/`
- Workspace export writes only under configured external `workspace.root`

## Commands
- Build: `uv build` (hatchling)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_cli.py`
- Run: `poseidon --help`

## Gotchas / Observed tech debt
- `src/poseidon/main.py` mixes Typer handlers and interactive wizard helpers in one large file; `--resume` supports only `herdr` and `api`
- Read-only/contract modules (`status.py`, `run_output.py`, `human_decisions.py`, `doctor.py`, `snapshots.py`, `model_catalog.py`, `lens.py`, `provision.py`) never import `poseidon.core`, `litellm`, or OpenTelemetry, never follow symlinks, and never disclose secrets/URLs
- `lens replay` uses `read_manifest(..., historical=True)` and `verify_checks(..., include_manifest_check=False)`; `build.spec` mirrors `provision.SKILL_FILES` plus `driver_skill_datas`; external driver skill: `skills/poseidon-harness-driver/SKILL.md` (US-049, US-051)

## Last updated
2026-12-24 (US-042) · 2026-12-24 (US-044) · 2026-12-25 (US-046..049) · 2026-12-26 (US-050..051)
