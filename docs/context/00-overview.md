# Repository Overview

## Stack
- Language(s): Python 3.10+
- Frameworks: Typer (CLI), Rich (terminal UI), Textual (TUI), LiteLLM (optional API executor), Herdr-core (optional persistent agent delegation)
- Package manager: uv (hatchling build backend)

## Bounded contexts
1. `cli` — `src/poseidon/main.py`, `status.py`, `doctor.py`, `snapshots.py`, `lens.py`, `provision.py` — Typer-based command-line interface with subcommands for run, status, demo, tui, doctor, config, mcp, models, checks, snapshot, lens, workspace, provision, clean
2. `orchestrator` — `src/poseidon/core.py`, `scope_gate.py`, `tdd_evidence.py` — PhaseRunner coordinates state machine, pre-turn bootstrapping, prompt builder, execution engine, write-scope gate, and TDD evidence across Keel Nav phases
3. `config` — `src/poseidon/config_manager.py` — Role/executor/model resolution from optional config.yaml with validation
4. `execution` — `src/poseidon/execution_engine.py`, `delegator.py`, `herdr_delegator.py` — Runs inference via LiteLLM API or delegates to local CLIs (Claude Code, Codex, OpenCode, Antigravity) or persistent Herdr terminals
5. `state_machine` — `src/poseidon/spec_state_machine.py` — Manages spec frontmatter, status transitions, and atomic artifact writes
6. `prompt` — `src/poseidon/prompt_builder.py` — Builds message lists (hot memory) from cold memory, spec, context, graph context, and artifact ownership instructions
7. `artifacts` — `src/poseidon/artifacts.py` — Validates and reads executor-owned artifacts (audit, drift, observation, spec) with frontmatter verification
8. `model_router` — `src/poseidon/model_router.py` — Maps phases to orchestration roles (planner, coder, reviewer) and resolves model identifiers
9. `shared_kernel` — `src/poseidon/types.py`, `utils.py`, `metrics.py`, `evidence.py`, `checks.py`, `goldfish_contract.py`, `exceptions.py`, `console.py`, `failures.py`, `_litellm.py` — Shared types, utilities, exceptions, logging, observability, evidence manifests, declarative checks, Goldfish contract validators, and constants used by ≥2 contexts
10. `workspace` — `src/poseidon/workspace.py` — Opt-in ICM/Obsidian workspace export, Obsidian mirroring, manifest, and deterministic link/walk checks (US-004)
11. `hygiene` — `src/poseidon/hygiene.py` — Retention planning and safe moves for generated audit/scratch artifacts (US-004)

## Global commands
- Install: `uv sync --extra dev`
- Test: `.venv\Scripts\python.exe -m pytest`
- Lint: `.venv\Scripts\python.exe -m ruff check .`
- Run CLI: `poseidon --help` (via `uv run poseidon` or installed binary)

## Phase 0 status
- [x] Reconnaissance
- [x] Contexts detected (11)
- [x] Per-context documentation
- [x] Dependency map
- [x] Risk register

## Handoff → Phase 1
Mandatory reading for `01-sdd-spec-writer`:
- `docs/context/00-overview.md`
- `docs/context/01-dependency-map.md`
- `docs/context/<user-story-context>.md`