# CONTEXT: prompt

## Purpose
PromptBuilder constructs the message list (hot memory) for a phase run from cold memory, specification, context, graph context, artifact ownership instructions, and optional resumed history.

## Responsibilities
- Build message list with system prompt (cold memory) and user prompt (intro + context + artifact ownership + graph context + specification)
- Format messages for CLI stdin delivery (`format_for_cli`)
- Fetch Graphify MCP context for `spec`/`goldfish` phases when `GRAPHIFY_MCP_URL` and `GRAPHIFY_MCP_TOKEN` are set
- Support API session resume by prepending prior message history (excluding system message)

## Public interface
- `PromptBuilder(console)` — Constructor with optional Rich console
- `build_messages(phase, spec_path, cold_memory, specification, context, graph_context, artifact_path, preserve_spec_state, phase_kind, resumed_messages)` — Returns `list[dict[str, str]]`
- `format_for_cli(messages)` — Serializes messages with `--- ROLE ---` delimiters for stdin
- `fetch_graph_context_if_needed(phase_kind, spec_file, context_file)` — Returns Graphify context string or empty

## Dependencies
- Internal: shared_kernel (utils.get_working_dir), mcp_client (fetch_graph_context -> version.get_version)
- External: pathlib, os

## Persistence / State
- No persistent state; stateless message construction
- Graphify MCP call is best-effort (tolerant failure)

## Commands
- Build: N/A (library module)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_prompt_builder.py`
- Run: Via `poseidon run` (delegated by PhaseRunner)

## Gotchas / Observed tech debt
- Artifact ownership instructions hardcoded per `phase_kind` (only `drift` has frontmatter contract)
- `preserve_spec_state` adds "do not change status/goldfish_audit/drift_report" instruction for TDD phase
- Graphify MCP integration is opt-in (URL + token required): Streamable HTTP JSON-RPC 2.0 `initialize` -> `notifications/initialized` -> `tools/call query_graph`, 10 s per-request timeout, JSON/SSE parsing, tolerant failure returns empty without logging; no retries or session reconnection
- Resumed messages filtering removes system role to avoid duplication; assumes first message is system

## Last updated
2026-12-17 (skill 0.1.0)