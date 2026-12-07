# Risk Register

| ID | Context | Risk | Evidence | Severity |
|----|---------|------|----------|----------|
| R1 | execution | Optional dependency on `litellm` not guarded at import time | `_import_litellm()` raises only at call site; tests patch `poseidon.core.litellm.completion` | medium |
| R2 | execution | Herdr delegation relies on external `hc` binary and JSON-RPC protocol | `herdr_delegator.py` spawns `hc connect` subprocess; protocol changes break delegation | high |
| R3 | execution | Local CLI delegation assumes specific CLI flags (`-p`, `exec`, `run`) | `delegator.py` hardcodes command lines; CLI updates may break | medium |
| R4 | orchestrator | PhaseRunner couples all phase kinds in one class (620 lines) | Single `run()` method handles spec, goldfish, tdd, odd, drift, context phases | medium |
| R5 | state_machine | Frontmatter parsing uses regex, not a YAML parser for structure | `_split_frontmatter`, `_STATUS_PATTERN` regex; edge cases with malformed YAML | low |
| R6 | config | Config validation duplicates logic in `_load_and_validate` and `create_default_config` | Two code paths for similar validation; divergence risk | low |
| R7 | shared_kernel | `utils.log_event` uses global mutable state (`_LOG_ENABLED`, `_LOG_FILE`) | Not thread-safe across processes; `threading.Lock` only protects file write | low |
| R8 | artifacts | Artifact validation trusts file mtime with 2-second tolerance | `was_written_since` uses `_MTIME_TOLERANCE_SECONDS = 2.0`; clock skew possible | low |
| R9 | herdr_delegator | Complex terminal lifecycle (persistent, headless, headless_in_terminal) | 947 lines with multiple execution modes; state spread across instance vars | high |
| R10 | shared_kernel | OTLP export remains opt-in and separate from the core JSONL path | `export_otlp_spans` only runs with `POSEIDON_OTLP_ENDPOINT`; OpenTelemetry is imported lazily and the exporter has a 5 s timeout | low |

## Uncovered zones
- `src/poseidon/tui.py` — Textual TUI (16k lines, not analyzed in detail)
- `src/poseidon/demo.py` — Offline walkthrough demo
- `src/poseidon/mcp_client.py`, `mcp_manager.py` — MCP client/manager
- `examples/health_api/` — FastAPI fixture for US-002

## Change hotspots (git churn estimate)
- `src/poseidon/main.py` — CLI command surface, frequent additions
- `src/poseidon/herdr_delegator.py` — Complex delegation logic, protocol evolution
- `src/poseidon/core.py` — Phase orchestration, new phase kinds
- `src/poseidon/config_manager.py` — Configuration schema evolution