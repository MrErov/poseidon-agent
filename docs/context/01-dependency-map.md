# Dependency Map

| Context | Depends on | Depended on by | Coupling |
|---------|-----------|----------------|----------|
| cli | orchestrator, config, shared_kernel (`checks`, `evidence`), `snapshots` | — | low |
| orchestrator | config, execution, state_machine, prompt, artifacts, model_router, shared_kernel (`goldfish_contract`, `evidence`), `scope_gate`, `snapshots` | cli | medium |
| config | shared_kernel | cli, orchestrator, execution | low |
| execution | shared_kernel | orchestrator | medium |
| state_machine | shared_kernel | orchestrator, artifacts | low |
| prompt | shared_kernel | orchestrator | low |
| artifacts | shared_kernel | orchestrator, execution | low |
| model_router | shared_kernel | orchestrator, config | low |
| shared_kernel | — | cli, orchestrator, config, execution, state_machine, prompt, artifacts, model_router, workspace | low |
| workspace | shared_kernel | cli, orchestrator | low |
| hygiene | — | cli, orchestrator | low |

## External services
- LiteLLM — LLM API abstraction for `api` executor — configured via `model` CLI arg or `config.yaml` model_routing
- Herdr-core (`hc` CLI) — Persistent agent delegation for `herdr` executor — configured via `config.yaml` herdr section
- Local CLIs (Claude Code, Codex, OpenCode, Antigravity) — Local subscription executors — PATH/`~/.gemini/bin/agy(.exe)` or `POSEIDON_*_BIN` env vars
- Graphify MCP — Optional code graph context for spec/goldfish phases — `GRAPHIFY_MCP_URL` + `GRAPHIFY_MCP_TOKEN` env vars (opt-in; both required)
- Kubernetes — Consumes `/health` endpoint (fixture in `examples/health_api/`)
- OpenTelemetry Collector / Prometheus / Grafana — Optional OTLP metrics pipeline and dashboard (US-005), configured by `POSEIDON_OTLP_METRICS_ENDPOINT`; local example in `examples/observability/`

## Data stores
- File system (specs/, .poseidon/, config.yaml) — All contexts
- `.poseidon/logs/poseidon.log.jsonl` — Structured JSONL logging (utils.py) — POSEIDON_LOG_JSON=1
- `.poseidon/traces/<run_id>.jsonl` — Opt-in scrubbed raw CLI traces (utils.py / delegator.py) — POSEIDON_TRACE=1
- `.poseidon/evidence/` — Schema-v1 run evidence manifests (evidence.py / core.py)
- `.poseidon/scope-gate/` — Post-hoc write-scope evaluation reports (scope_gate.py / core.py)
- `.poseidon/snapshots/` — Content-addressed local workspace snapshots (snapshots.py)
- `docs/observability/grafana-dashboard.json` — Static Prometheus dashboard artifact (US-003 hook; US-005 live queries)
- ICM/Obsidian workspace root from `config.yaml workspace.root` — Exported mirror and manifest (US-004)
- `.poseidon/sessions/` — API session resume files (core.py)
- `.poseidon/tmp/` — Herdr prompt files (herdr_delegator.py)