---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-052
spec_version: 0.1.1
created_by: 01-sdd-spec-writer
created_at: 2026-12-26
status: certified
goldfish_audit: specs/US-052-mcp-stdio-server.audit.2.md
drift_report: specs/US-052-mcp-stdio-server.drift.1.md
write_scope:
  [src/poseidon/mcp_server.py, src/poseidon/main.py,
   docs/harness-contract.md, docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, tests/test_mcp_server.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_mcp_server.py tests/test_cli.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-052` — Read-Only MCP Stdio Server (`poseidon mcp serve`)

## 1. [M] User Story

**As an** external Agent Harness (Claude Code, Codex, OpenCode, Cursor, Antigravity) that supports Model Context Protocol (MCP)
**I want** a zero-dependency, offline, strictly read-only `poseidon mcp serve` stdio server exposing Poseidon's certified governance inspection contracts
**so that** any MCP client can query spec status, driver skill text, and declarative check verification natively without parsing shell output or gaining self-approval / mutation powers

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Exposing any mutating, LLM-invoking, or human-decision tool over MCP (`approve`, `observe`, `run`, `audit`, `clean`, `provision`, `snapshot`)
- Adding new third-party dependencies (e.g., `mcp` SDK) or HTTP/SSE transports (stdio JSON-RPC 2.0 NDJSON only)
- Modifying `pyproject.toml`, `build.spec`, `src/poseidon/core.py`, `src/poseidon/status.py`, `src/poseidon/checks.py`, `src/poseidon/provision.py`, `src/poseidon/human_decisions.py`, or `CHANGELOG.md`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a client speaking MCP `2024-11-05` JSON-RPC 2.0 NDJSON over stdio | `initialize`, `notifications/initialized`, unknown notifications, `ping`, `tools/list`, malformed JSON, invalid requests, or unknown methods are sent to `handle_message` / `serve_stdio` | `initialize` returns `protocolVersion: "2024-11-05"`, `capabilities: {"tools": {}}`, and `serverInfo: {"name": "poseidon-agent", "version": get_version()}`; valid JSON-RPC 2.0 objects without `"id"` (even unknown methods) return `None` and emit no output; `ping` returns `{}`; `tools/list` returns `{"tools": list(TOOLS)}` with exact 3 tools (`poseidon_status`, `poseidon_skill_print`, `poseidon_checks_verify`), each with `readOnlyHint: true` and `destructiveHint: false` and zero mutating or human-decision tools; parse errors return `-32700` (`id: null`), invalid requests (even without `"id"`) return `-32600`, unknown methods return `-32601`, invalid params return `-32602`; responses are single-line UTF-8 JSON ending with `\n` and zero ANSI |
| AC-2 | a workspace with `specs/*.spec.md` (and optional invalid `config.yaml`, symlinked `specs/` dir or spec file, or missing/unconfined `spec` arg) | `tools/call` invokes `poseidon_status` (with or without `spec` arg) or `poseidon_skill_print` | `poseidon_status` returns `isError: false` with `content[0].text` matching `build_status_payload` JSON (schema v1; symlinked `specs/` dir yields `specs: []`, symlinked entries skipped); on `ConfigError` or invalid/unconfined/missing `spec`, returns `isError: true` with `build_status_error_payload` JSON (static detail, no raw paths or secrets); `poseidon_skill_print` returns `isError: false` with `read_bundled_driver_skill()` text or `isError: true` with `"bundled driver skill unavailable"` on `ProvisionError` |
| AC-3 | a workspace with a confined spec and sibling `.checks.yaml` (with or without optional confined JSON `manifest`) | `tools/call` invokes `poseidon_checks_verify` with `spec` (and optional `manifest`) | validates `spec` via `resolve_confined_spec`, derives sidecar via `checks_path_for_spec(resolved_spec)` checked with `os.lstat` (non-symlink regular file), resolves optional `manifest` relative to `workspace` (never CWD) checking all components via `os.lstat` and parsing a JSON object via `json.loads`; calls `load_checks` and `verify_checks(..., root=workspace, spec_path=resolved_spec, manifest=manifest_data, include_manifest_check=False)` returning `isError: false` with JSON `{"ok": bool, "spec": rel_posix, "checks": [{"id", "ok", "detail"}]}`; missing/invalid/unconfined spec, sidecar, or manifest returns `isError: true` with a plain static text error from §3.2; calling any unknown tool returns JSON-RPC `-32602` |
| AC-4 | `poseidon mcp serve [--workspace PATH]` invoked via CLI or clean subprocess | valid workspace receives UTF-8 NDJSON then EOF, or invalid/symlinked `--workspace` is passed | calls `_configure_utf8_output()` and reconfigures `sys.stdin` to UTF-8 when `reconfigure` exists, validates workspace via `os.lstat` (non-symlink existing dir), serves NDJSON on stdin/stdout with zero writes, zero network calls, zero subprocesses, empty `stderr`, and exits `0` on EOF; invalid/symlinked `--workspace` prints `"Error: mcp serve: invalid workspace directory\n"` to `stderr` with empty `stdout` and exits `2`; clean import of `poseidon.mcp_server` never imports `poseidon.core`, `litellm`, or `opentelemetry` |
| AC-5 | documentation updated | doc assertions in `tests/test_mcp_server.py` and standalone doc suites in `test_command` run | `docs/harness-contract.md` and `docs/{,es/,pt/}usage.md` include `"poseidon mcp serve"`; `docs/context/cli.md` includes `"mcp serve"` and `"US-052"` within `5500` chars; `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- New module `src/poseidon/mcp_server.py` (stdlib plus internal `config_manager` [`ConfigError`, `ConfigManager`], `status` [`build_status_error_payload`, `build_status_payload`, `collect_spec_info`, `observability_status`, `resolve_confined_spec`], `provision` [`ProvisionError`, `read_bundled_driver_skill`, `resolve_effective_skill`], `checks` [`ChecksError`, `checks_path_for_spec`, `load_checks`, `verify_checks`], and `version` [`get_version`] only; never imports `poseidon.core`, `litellm`, `opentelemetry`; exports `PROTOCOL_VERSION`, `TOOLS`, `handle_message`, `serve_stdio` in `__all__`):
  - `PROTOCOL_VERSION: str = "2024-11-05"`.
  - `TOOLS: tuple[dict[str, Any], ...]` — exact 3 dicts with `name`, `description`, `annotations: {"readOnlyHint": True, "destructiveHint": False}`, and `inputSchema` (`type: "object"`, `additionalProperties: False`):
    - `poseidon_status`: `properties: {"spec": {"type": "string"}}` (optional `spec`).
    - `poseidon_skill_print`: `properties: {}`.
    - `poseidon_checks_verify`: `properties: {"spec": {"type": "string"}, "manifest": {"type": "string"}}`, `required: ["spec"]`.
  - `handle_message(raw_line: str, workspace: Path) -> dict[str, Any] | None`: blank line returns `None`; invalid JSON returns `-32700` with `id: None`; non-dict, `jsonrpc != "2.0"`, or non-string/empty `method` returns `-32600` (using request `id` only if dict and `id` is `str`, `int` not `bool`, or `None`, else `None`); valid JSON-RPC 2.0 object without `"id"` is a notification returning `None`; `tools/list` returns `{"tools": list(TOOLS)}`; `tools/call` requires `params` dict, `name` str, and `arguments` dict (default `{}` when omitted), rejecting unknown tool names or extra/mistyped tool args with `-32602`.
  - `serve_stdio(workspace: Path, in_stream: TextIO, out_stream: TextIO) -> None`: iterates `in_stream`, writes `json.dumps(resp, ensure_ascii=False, separators=(",", ":")) + "\n"` and flushes `out_stream` for each non-`None` response.
  - `poseidon_status` checks `workspace / "specs"` via `os.lstat` (`not S_ISLNK` and `S_ISDIR`; else `specs: []`) and each `*.spec.md` via `os.lstat` (`not S_ISLNK` and `S_ISREG`).
  - `poseidon_checks_verify` resolves `spec` via `resolve_confined_spec(spec, workspace)`, sidecar via `checks_path_for_spec(resolved_spec)` (`os.lstat` non-symlink regular file), optional `manifest` relative to `workspace` (never CWD, every traversed component and file checked via `os.lstat`, parsed via `json.loads` as a JSON object `dict`), and calls `verify_checks(checks, root=workspace, spec_path=resolved_spec, manifest=manifest_data, include_manifest_check=False)`.
- CLI in `src/poseidon/main.py`:
  - `@mcp_app.command("serve") def mcp_serve(workspace: Annotated[Path | None, typer.Option("--workspace", help="Workspace root directory (default: current directory).")] = None) -> None`: calls `_configure_utf8_output()` and `sys.stdin.reconfigure(encoding="utf-8")` when available, resolves `root = workspace if workspace is not None else get_working_dir()`, checks `os.lstat(root)` (`not S_ISLNK` and `S_ISDIR`, else writes `"Error: mcp serve: invalid workspace directory\n"` to `sys.stderr` and exits `2`), then calls `serve_stdio(root.resolve(), sys.stdin, sys.stdout)`.

### 3.2 Output contract / side effects

- Strictly read-only: zero file writes, zero network calls, zero subprocesses, never follows symlinks for workspace, `specs/`, specs, `.checks.yaml`, or manifests.
- `stdout` carries ONLY single-line UTF-8 JSON-RPC 2.0 responses (zero banners, zero ANSI); `stderr` is empty on valid runs.
- Tool error text (`isError: True`): `poseidon_status` emits `build_status_error_payload` JSON; `poseidon_skill_print` emits `"bundled driver skill unavailable"`; `poseidon_checks_verify` emits plain static text (`"invalid spec path"`, `"spec not found"`, `"checks file unavailable"`, `"invalid checks file"`, `"invalid manifest path"`, `"manifest unavailable"`).
- Required doc markers: `"poseidon mcp serve"` in `docs/harness-contract.md` and `docs/{,es/,pt/}usage.md`; `"mcp serve"` and `"US-052"` in `docs/context/cli.md` (`<= 5500` chars).

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Verifies `initialize`, `notifications/initialized` and unknown notifications (no output), `ping`, `tools/list` (`{"tools": ...}`, exact 3 read-only tools, zero mutating/approve/observe tools), JSON-RPC errors (`-32700`, `-32600`, `-32601`, `-32602`), and NDJSON framing in `serve_stdio` (`test_mcp_server.py`) |
| T-2 | AC-2 | unit | Verifies `poseidon_status` (all specs, single confined `spec`, symlinked `specs/` dir, symlinked spec entry, invalid `config.yaml`, missing/unconfined `spec`) and `poseidon_skill_print` (success matching `SKILL.md`, unavailable `ProvisionError`) (`test_mcp_server.py`) |
| T-3 | AC-3 | unit | Verifies `poseidon_checks_verify` (passing and failing `.checks.yaml`, optional workspace-relative confined manifest with `include_manifest_check=False`, missing/symlinked/unconfined spec/sidecar/manifest returning exact §3.2 plain static errors, unknown tool returning `-32602`) (`test_mcp_server.py`) |
| T-4 | AC-4 | integration | Invokes `poseidon mcp serve` via `CliRunner` and real UTF-8 subprocess stdio (EOF clean exit `0`, empty `stderr`, zero writes/network/subprocesses, invalid/symlinked `--workspace` exit `2`), plus clean subprocess import isolation proving `poseidon.mcp_server` avoids `core`/`litellm`/`opentelemetry` (`test_mcp_server.py`) |
| T-5 | AC-5 | unit | Asserts `"poseidon mcp serve"` in `docs/harness-contract.md` and `docs/{,es/,pt/}usage.md`, `"mcp serve"` and `"US-052"` in `docs/context/cli.md` (`<= 5500` chars) in `tests/test_mcp_server.py`; standalone suites (`test_context_docs_budget.py`, `test_docs_links.py`, `test_docs_sync.py`) pass via `test_command` |

**Expected initial state:** all tests in `tests/test_mcp_server.py` (T-1..T-5) are **RED** (`FAIL`); pre-existing suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-044` (`status.py`), `US-035`/`US-036` (`checks.py`), `US-051` (`read_bundled_driver_skill`).
- **Main risk:** Any accidental `print()` or Rich console output to `stdout` corrupts JSON-RPC stdio framing for MCP clients.
- **Mitigation:** `mcp_server.py` writes exclusively via `out_stream.write(...)`, never imports `rich`, and tests assert every line on `stdout` parses as valid JSON-RPC 2.0 with zero ANSI.

## 6. [O] Observation Notes (ODD)

- Navigator runs real `.venv\Scripts\poseidon.exe mcp serve` subprocess piping `initialize`, `notifications/initialized`, `tools/list`, `tools/call` (`poseidon_status`, `poseidon_skill_print`) and confirms valid NDJSON responses, `exit 0`, and empty `stderr`.

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Interface contracts complete or N/A justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-052
- `spec_version`: 0.1.1
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-26
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
