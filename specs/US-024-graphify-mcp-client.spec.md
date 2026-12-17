---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-024
spec_version: 0.3.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-17
status: certified
goldfish_audit: specs/US-024-graphify-mcp-client.audit.3.md
drift_report: specs/US-024-graphify-mcp-client.drift.1.md
---

# SPEC: `US-024` — Authenticated Graphify MCP client

## 1. [M] User Story

**As a** Navigator running Poseidon phases 1a (spec) and 1b (Goldfish audit) with the API executor,
**I want** Poseidon to talk to Graphify's remote MCP endpoint using a Streamable HTTP JSON-RPC 2.0 handshake with a bearer token, parse JSON or SSE responses, and extract graph context text,
**so that** Graphify code-graph context is injected into spec and Goldfish prompts instead of failing silently with HTTP 401 from an unauthenticated raw POST.

**Bounded context:** prompt (reference: `docs/context/prompt.md`)

**Explicit out of scope:**
- OAuth browser flows, dynamic client registration, token refresh, credential storage or new dependencies
- Session reconnection or retry after expiry; no re-initialization on session timeout
- New CLI commands/flags, `doctor`, `mcp sync/list`, config schema changes, or a new repository-selection env var
- Changing gates, state machine, artifact contracts, prompt layout beyond the Graphify block, or phases other than 1a/1b
- Live network calls in tests; `.meta-skills/`, spec templates, READMEs, or `docs/context/*` updates

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Either `GRAPHIFY_MCP_URL` or `GRAPHIFY_MCP_TOKEN` is unset or empty after `strip()` | `fetch_graph_context(query)` is called | No HTTP request is made and `""` is returned |
| AC-2 | Both env vars are non-empty after `strip()` and the endpoint is reachable | `fetch_graph_context(query)` runs | Up to three sequential HTTP POST JSON-RPC 2.0 requests go to `GRAPHIFY_MCP_URL` verbatim, each with a 10.0 s per-request timeout and headers `Authorization: Bearer` token, `Content-Type: application/json`, `Accept: application/json, text/event-stream`: (1) initialize id 1 with `protocolVersion: "2025-03-26"`, `capabilities: {}`, `clientInfo: {"name":"poseidon","version":get_version()}`; on a 2xx JSON-RPC response id 1 without `error` (JSON or SSE) capture non-blank `Mcp-Session-Id` response header; (2) notifications/initialized without id (2xx required, body ignored); (3) tools/call id 2 with `{"name":"query_graph","arguments":{"question": query}}`; post-initialize requests add `MCP-Protocol-Version: 2025-03-26` and `Mcp-Session-Id` when captured |
| AC-3 | tools/call returns a JSON-RPC 2.0 JSON response | `fetch_graph_context(query)` completes | Selects the response message with id 2; from its `result.content` includes only items that are dicts with `type == "text"` and `text` a str containing at least one non-whitespace character, joins those raw `text` values with `\n`; all other items (missing/non-list content, non-dict, missing/wrong type, non-str/null/blank text, extra keys) are ignored; no valid items or missing result yields `""` |
| AC-4 | tools/call returns `Content-Type: text/event-stream` | `fetch_graph_context(query)` completes | Parses SSE events: `data:` lines (one optional leading space stripped) in one event are joined with `\n` before JSON parsing, blank line ends the event, non-`data:` lines (`event:`, `id:`), `:` comments and invalid-JSON frames are ignored; selects only the JSON-RPC response message with id 2 (other ids/notifications ignored), then applies AC-3; no id 2 frame yields `""` |
| AC-5 | Any step fails: HTTP non-2xx (401/403/4xx/5xx), timeout/connection error, malformed JSON/SSE, JSON-RPC `error` object, missing/mismatched id, `result.isError: true`, or no valid text | `fetch_graph_context(query)` completes | Returns `""` without raising, stops immediately (failed initialize -> 1 POST; failed notification -> 2 POSTs; failed tools/call -> 3 POSTs), emits no log records, and the token never appears in the returned string or `caplog.text`; repository errors surfacing as HTTP/JSON-RPC errors follow this same generic rule without message-pattern matching |
| AC-6 | Phase kind is `spec` or `goldfish` and `GRAPHIFY_MCP_URL` is set | `fetch_graph_context_if_needed` / `build_messages` runs | Non-empty client text is returned and wrapped as `--- CODE GRAPH START (Graphify MCP) ---\n<text>\n--- CODE GRAPH END (Graphify MCP) ---`; when the client returns `""` (AC-1/3/4/5), no CODE GRAPH block is injected |
| AC-7 | Phase kind is not in `{"spec", "goldfish"}`, or `GRAPHIFY_MCP_URL` is unset/empty after `strip()` | `fetch_graph_context_if_needed` runs | Returns `""` without calling the Graphify client; no CODE GRAPH block is injected |

## 3. [M] Interface Contracts

### 3.1 Input contract

```
Env: GRAPHIFY_MCP_URL (endpoint, opt-in; may include ?repo=owner/name), GRAPHIFY_MCP_TOKEN (bearer; both required together after strip())
Depends on existing poseidon.version.get_version() -> str (src/poseidon/version.py, returns __version__, currently 4.6.0; no new version module)
API: fetch_graph_context(query: str) -> str; PromptBuilder.fetch_graph_context_if_needed(phase_kind, spec_file, context_file) -> str
```

Requests (up to 3 sequential POSTs to `GRAPHIFY_MCP_URL` verbatim; each timeout 10.0 s, worst case 30 s):
1. `{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"poseidon","version":"4.6.0"}}}` (version from `get_version()`)
2. `{"jsonrpc":"2.0","method":"notifications/initialized"}` (2xx required, body ignored)
3. `{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"query_graph","arguments":{"question": query}}}`

All three requests carry the same headers (uniform client contract): `Authorization: Bearer` with the token, `Content-Type: application/json`, `Accept: application/json, text/event-stream`. Post-initialize requests add `MCP-Protocol-Version: 2025-03-26` and `Mcp-Session-Id` read case-insensitively from the initialize HTTP response header when its value is non-blank after strip; omit otherwise. Initialize must return 2xx with a JSON-RPC response id 1 and no `error` (JSON or SSE). Each next request is sent only after the prior step succeeds; any failure returns `""` immediately (AC-5). Repository selection is configured only by URL (`?repo=owner/name`); no `repository_id` is sent. No retry, reconnection or token refresh.

### 3.2 Output contract / side effects

- Returns joined `result.content` text items or `""`; never raises, emits no logs, never leaks the token
- No files, state or artifacts are written by the client; `.env.example` documents commented `GRAPHIFY_MCP_URL` (including `?repo=` hint) and `GRAPHIFY_MCP_TOKEN` without secrets
- `PromptBuilder.fetch_graph_context_if_needed` keeps its URL-only and `spec`/`goldfish` phase gating; `build_messages` wraps only non-empty graph context in the existing CODE GRAPH block

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1, AC-7 | unit | Env gating (unset/empty/whitespace URL or token -> `""`, no HTTP call); prompt-builder non-target phase or blank URL returns `""` without client call or block |
| T-2 | AC-2, AC-3 | unit | Mocked JSON happy path: exact initialize -> initialized -> tools/call payloads with `clientInfo.version == get_version()`; headers incl. Authorization on all three requests; 10.0 s per-request timeout; `?repo=` URL preserved; `Mcp-Session-Id` from initialize response header propagated to notification and tools/call and omitted when absent/blank; AC-3 text extraction, malformed-item ignore cases and `""` when no valid text |
| T-3 | AC-2, AC-4 | unit | Mocked SSE happy path: initialize SSE response id 1 with session header; tools/call SSE frames with multi-line `data:` reassembled, non-data/comments/invalid JSON ignored, only id 2 selected (id 1 ignored), AC-3 extraction; no id 2 frame -> `""` |
| T-4 | AC-5 | unit | Failure and stop-on-failure: HTTP 401/403/404/500, ConnectError/timeout, malformed JSON/SSE, JSON-RPC error, missing/mismatched id, tool `isError`, empty content; initialize failure -> 1 POST, notification failure -> 2 POSTs, tools/call failure -> 3 POSTs; `""`, no exception, no log records, token absent from result and `caplog.text` |
| T-5 | AC-6 | integration | Prompt integration: phases `spec`/`goldfish` with URL set wrap non-empty client text in the exact CODE GRAPH block; empty/failed client result injects no block; migrate legacy `test_mcp_client.py` assertions preserving intent |
| T-6 | AC-1..AC-7 | e2e | Regression: full pytest suite (baseline 1122 passed, 10 skipped) and ruff clean |

**Expected initial state:** all **RED** (`FAIL`).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

- `us_id: US-024`
- `spec_version: 0.3.0`
- `created_by: 01-sdd-spec-writer`
- `created_at: 2026-12-17`
- `status: draft`
- `goldfish_audit: specs/US-024-graphify-mcp-client.audit.2.md`
- `drift_report: pending`
