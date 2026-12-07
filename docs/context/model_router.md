# CONTEXT: model_router

## Purpose
ModelRouter maps Keel Nav phases to orchestration roles (planner, coder, reviewer) and resolves model identifiers from config.yaml or built-in defaults.

## Responsibilities
- Define default model routing (NVIDIA NIM models for planner, coder, reviewer)
- Map phase aliases to canonical phase IDs (shared `PHASE_ALIASES` with ConfigManager)
- Map canonical phase IDs to orchestration roles (`PHASE_TO_ROLE`)
- Resolve model for a phase with optional explicit override

## Public interface
- `ModelRouting` — Dataclass (planner, coder, reviewer, default model strings)
- `DEFAULT_MODEL_ROUTING` — Built-in defaults (Kimi K2, Nemotron 3 Ultra, Mistral Large)
- `PHASE_ALIASES` — Dict mapping aliases to canonical IDs (e.g., "spec" -> "1a", "goldfish" -> "1b")
- `PHASE_TO_ROLE` — Dict mapping phase ID to role (0->planner, 1a->planner, 1b->reviewer, 2->coder, 3->planner, 4->planner)
- `ModelRouter(routing)` — Constructor with ModelRouting
- `ModelRouter.resolve_role(role)` — Returns model for role, falls back to default
- `ModelRouter.resolve(phase, explicit_model)` — Returns model for phase (explicit > routing > default)

## Dependencies
- Internal: shared_kernel (dataclasses)
- External: None (pure Python)

## Persistence / State
- No persistence; stateless resolution
- Configuration sourced from ConfigManager.get_model_routing()

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_model_router.py`
- Run: Via `poseidon run` (delegated by PhaseRunner) and `poseidon models list`

## Gotchas / Observed tech debt
- `PHASE_ALIASES` duplicated in ConfigManager (single source of truth would be better)
- Hardcoded NVIDIA NIM model identifiers in defaults; no provider abstraction
- Role fallback to `default` is silent; no warning when role not configured
- Phase-to-role mapping is fixed; no config-driven customization

## Last updated
2026-12-04 (skill 0.1.0)