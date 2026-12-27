"""US-052: Strictly read-only MCP stdio server (JSON-RPC 2.0 NDJSON)."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any, TextIO

from poseidon.checks import (
    ChecksError,
    checks_path_for_spec,
    load_checks,
    verify_checks,
)
from poseidon.config_manager import ConfigError, ConfigManager
from poseidon.provision import (
    ProvisionError,
    read_bundled_driver_skill,
    resolve_effective_skill,
)
from poseidon.status import (
    build_status_error_payload,
    build_status_payload,
    collect_spec_info,
    observability_status,
    resolve_confined_spec,
)
from poseidon.version import get_version

_PHASES: tuple[tuple[str, str, str], ...] = (
    ("0", "Context Bootstrap", "00-context-bootstrap.md"),
    ("1a", "Spec Writer", "01-sdd-spec-writer.md"),
    ("1b", "Goldfish Audit", "02-egm-goldfish-audit.md"),
    ("2", "TDD Cycle", "03-tdd-cycle.md"),
    ("3", "ODD Vertical Slice", "04-odd-vertical-slice.md"),
    ("4", "Drift Control", "05-drift-control.md"),
)

PROTOCOL_VERSION: str = "2024-11-05"

TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "poseidon_status",
        "description": (
            "Inspect workspace spec statuses, phases, and observability flags (read-only)."
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "name": "poseidon_skill_print",
        "description": "Print the bundled Poseidon harness driver skill text (read-only).",
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "poseidon_checks_verify",
        "description": (
            "Verify declarative .checks.yaml sidecar for a workspace-confined spec (read-only)."
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "string"},
                "manifest": {"type": "string"},
            },
            "required": ["spec"],
            "additionalProperties": False,
        },
    },
)

__all__ = [
    "PROTOCOL_VERSION",
    "TOOLS",
    "handle_message",
    "serve_stdio",
]


def _is_valid_id(value: Any) -> bool:
    return (
        value is None
        or isinstance(value, str)
        or (isinstance(value, int) and not isinstance(value, bool))
    )


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": code, "message": message},
    }


def _result_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _validate_tool_call(params: Any) -> tuple[str, dict[str, Any]] | None:
    if not isinstance(params, dict):
        return None
    name = params.get("name")
    if not isinstance(name, str) or not name:
        return None
    arguments = params.get("arguments", {})
    if not isinstance(arguments, dict):
        return None

    if name == "poseidon_status":
        if set(arguments) - {"spec"}:
            return None
        if "spec" in arguments and not isinstance(arguments["spec"], str):
            return None
        return name, arguments

    if name == "poseidon_skill_print":
        if arguments:
            return None
        return name, arguments

    if name == "poseidon_checks_verify":
        if set(arguments) - {"spec", "manifest"}:
            return None
        if "spec" not in arguments or not isinstance(arguments["spec"], str):
            return None
        if "manifest" in arguments and not isinstance(arguments["manifest"], str):
            return None
        return name, arguments

    return None


def _tool_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {
        "isError": is_error,
        "content": [{"type": "text", "text": text}],
    }


def _discover_confined_specs(root: Path) -> list[Path]:
    specs_dir = root / "specs"
    try:
        dir_mode = os.lstat(specs_dir).st_mode
    except OSError:
        return []
    if stat.S_ISLNK(dir_mode) or not stat.S_ISDIR(dir_mode):
        return []

    found: list[Path] = []
    try:
        entries = sorted(specs_dir.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []
    for entry in entries:
        if not entry.name.endswith(".spec.md"):
            continue
        try:
            mode = os.lstat(entry).st_mode
        except OSError:
            continue
        if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
            continue
        found.append(entry)
    return found


def _call_poseidon_status(workspace: Path, arguments: dict[str, Any]) -> dict[str, Any]:
    root = workspace.resolve()
    cfg_path = root / "config.yaml"
    try:
        cfg_mode = os.lstat(cfg_path).st_mode
    except FileNotFoundError:
        default_role = ConfigManager.DEFAULT_ROLE
    except OSError:
        return _tool_result(
            json.dumps(build_status_error_payload("config-invalid"), sort_keys=True),
            is_error=True,
        )
    else:
        if stat.S_ISLNK(cfg_mode) or not stat.S_ISREG(cfg_mode):
            return _tool_result(
                json.dumps(build_status_error_payload("config-invalid"), sort_keys=True),
                is_error=True,
            )
        try:
            default_role = ConfigManager(cfg_path).default_role
        except ConfigError:
            return _tool_result(
                json.dumps(build_status_error_payload("config-invalid"), sort_keys=True),
                is_error=True,
            )

    spec_arg = arguments.get("spec")
    if spec_arg is not None:
        resolved_spec, error_code = resolve_confined_spec(spec_arg, root)
        if error_code is not None or resolved_spec is None:
            return _tool_result(
                json.dumps(
                    build_status_error_payload(error_code or "spec-not-found"),
                    sort_keys=True,
                ),
                is_error=True,
            )
        specs = [resolved_spec]
    else:
        specs = _discover_confined_specs(root)

    phase_entries = [
        {
            "id": phase_id,
            "label": label,
            "ready": resolve_effective_skill(skill_file, root)[1] != "missing",
        }
        for phase_id, label, skill_file in _PHASES
    ]
    payload = build_status_payload(
        default_role=default_role,
        observability=observability_status(os.environ),
        phases=phase_entries,
        specs=[collect_spec_info(spec_path, root) for spec_path in specs],
    )
    return _tool_result(json.dumps(payload, sort_keys=True, ensure_ascii=False))


def _call_poseidon_skill_print() -> dict[str, Any]:
    try:
        text = read_bundled_driver_skill()
    except ProvisionError:
        return _tool_result("bundled driver skill unavailable", is_error=True)
    return _tool_result(text)


def _load_confined_manifest(
    manifest_arg: str, root: Path
) -> tuple[dict[str, Any] | None, str | None]:
    if not manifest_arg or not manifest_arg.strip():
        return None, "invalid manifest path"
    raw = Path(manifest_arg)
    candidate = raw if raw.is_absolute() else root / raw
    try:
        resolved = candidate.resolve()
    except (OSError, RuntimeError):
        return None, "invalid manifest path"
    if not resolved.is_relative_to(root):
        return None, "invalid manifest path"

    if raw.is_absolute():
        try:
            rel_parts = raw.relative_to(root).parts
        except ValueError:
            rel_parts = resolved.relative_to(root).parts
    else:
        rel_parts = raw.parts

    cursor = root
    for part in rel_parts:
        if part in {"", "."}:
            continue
        if part == "..":
            cursor = cursor.parent
            if not cursor.is_relative_to(root):
                return None, "invalid manifest path"
            continue
        cursor = cursor / part
        try:
            mode = os.lstat(cursor).st_mode
        except FileNotFoundError:
            return None, "manifest unavailable"
        except OSError:
            return None, "invalid manifest path"
        if stat.S_ISLNK(mode):
            return None, "invalid manifest path"

    try:
        final_mode = os.lstat(cursor).st_mode
    except FileNotFoundError:
        return None, "manifest unavailable"
    except OSError:
        return None, "invalid manifest path"
    if stat.S_ISLNK(final_mode):
        return None, "invalid manifest path"
    if not stat.S_ISREG(final_mode):
        return None, "manifest unavailable"

    try:
        data = json.loads(cursor.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None, "manifest unavailable"
    if not isinstance(data, dict):
        return None, "manifest unavailable"
    return data, None


def _call_poseidon_checks_verify(
    workspace: Path, arguments: dict[str, Any]
) -> dict[str, Any]:
    root = workspace.resolve()
    spec_arg = arguments["spec"]
    resolved_spec, error_code = resolve_confined_spec(spec_arg, root)
    if error_code == "spec-outside-workspace":
        return _tool_result("invalid spec path", is_error=True)
    if error_code is not None or resolved_spec is None:
        return _tool_result("spec not found", is_error=True)

    try:
        checks_path = checks_path_for_spec(resolved_spec)
    except ChecksError:
        return _tool_result("invalid spec path", is_error=True)

    try:
        checks_mode = os.lstat(checks_path).st_mode
    except OSError:
        return _tool_result("checks file unavailable", is_error=True)
    if stat.S_ISLNK(checks_mode) or not stat.S_ISREG(checks_mode):
        return _tool_result("checks file unavailable", is_error=True)

    try:
        checks = load_checks(checks_path)
    except ChecksError:
        return _tool_result("invalid checks file", is_error=True)

    manifest_data: dict[str, Any] | None = None
    if "manifest" in arguments:
        manifest_data, manifest_err = _load_confined_manifest(arguments["manifest"], root)
        if manifest_err is not None:
            return _tool_result(manifest_err, is_error=True)

    results = verify_checks(
        checks,
        root=root,
        spec_path=resolved_spec,
        manifest=manifest_data,
        include_manifest_check=False,
    )
    payload = {
        "ok": all(r.ok for r in results),
        "spec": resolved_spec.relative_to(root).as_posix(),
        "checks": [
            {"id": r.id, "ok": r.ok, "detail": r.detail} for r in results
        ],
    }
    return _tool_result(json.dumps(payload, ensure_ascii=False))


def handle_message(raw_line: str, workspace: Path) -> dict[str, Any] | None:
    if not raw_line.strip():
        return None
    try:
        msg = json.loads(raw_line)
    except ValueError:
        return _error_response(None, -32700, "Parse error")

    if not isinstance(msg, dict):
        return _error_response(None, -32600, "Invalid Request")

    has_id = "id" in msg
    raw_id = msg.get("id")
    if has_id and not _is_valid_id(raw_id):
        return _error_response(None, -32600, "Invalid Request")
    req_id = raw_id if has_id else None

    if msg.get("jsonrpc") != "2.0":
        return _error_response(req_id, -32600, "Invalid Request")

    method = msg.get("method")
    if not isinstance(method, str) or not method:
        return _error_response(req_id, -32600, "Invalid Request")

    if not has_id:
        return None

    if method == "initialize":
        return _result_response(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "poseidon-agent",
                    "version": get_version(),
                },
            },
        )
    if method == "ping":
        return _result_response(req_id, {})
    if method == "tools/list":
        return _result_response(req_id, {"tools": list(TOOLS)})
    if method == "tools/call":
        validated = _validate_tool_call(msg.get("params"))
        if validated is None:
            return _error_response(req_id, -32602, "Invalid params")
        name, arguments = validated
        if name == "poseidon_status":
            return _result_response(req_id, _call_poseidon_status(workspace, arguments))
        if name == "poseidon_skill_print":
            return _result_response(req_id, _call_poseidon_skill_print())
        return _result_response(req_id, _call_poseidon_checks_verify(workspace, arguments))

    return _error_response(req_id, -32601, "Method not found")


def serve_stdio(workspace: Path, in_stream: TextIO, out_stream: TextIO) -> None:
    for raw_line in in_stream:
        response = handle_message(raw_line, workspace)
        if response is not None:
            out_stream.write(
                json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n"
            )
            out_stream.flush()
