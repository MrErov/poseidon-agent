"""US-052: Tests for the read-only MCP stdio server (`poseidon mcp serve`)."""

from __future__ import annotations

import io
import json
import os
import socket
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from poseidon.main import app
from poseidon.provision import ProvisionError, read_bundled_driver_skill
from poseidon.status import (
    build_status_error_payload,
    build_status_payload,
    collect_spec_info,
    observability_status,
)
from poseidon.version import get_version

REPO_ROOT = Path(__file__).resolve().parents[1]

_DRAFT_SPEC = """---
template: spec
us_id: US-001
status: draft
goldfish_audit: pending
drift_report: pending
---
# SPEC: US-001
"""


def _write_spec(root: Path, rel: str = "specs/US-001.spec.md", content: str = _DRAFT_SPEC) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _snapshot_tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _patch_symlink_lstat(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    real_lstat = os.lstat
    target_norm = os.path.normcase(os.path.abspath(str(target)))

    class _FakeStat:
        def __init__(self, mode: int) -> None:
            self.st_mode = mode

    def fake_lstat(path: Any, *args: Any, **kwargs: Any) -> Any:
        if os.path.normcase(os.path.abspath(str(path))) == target_norm:
            return _FakeStat(stat.S_IFLNK | 0o777)
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", fake_lstat)


# --- T-1 (AC-1): Protocol handshake, notifications, tools/list, JSON-RPC errors, NDJSON framing ---


def test_t1_mcp_protocol_handshake_tools_list_errors_and_ndjson_framing(tmp_path: Path) -> None:
    from poseidon.mcp_server import PROTOCOL_VERSION, TOOLS, handle_message, serve_stdio

    assert PROTOCOL_VERSION == "2024-11-05"

    # initialize
    init_resp = handle_message(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
        tmp_path,
    )
    assert init_resp == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "poseidon-agent", "version": get_version()},
        },
    }

    # notifications/initialized & unknown notifications produce None
    assert (
        handle_message(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            tmp_path,
        )
        is None
    )
    assert (
        handle_message(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/custom_unknown"}),
            tmp_path,
        )
        is None
    )
    assert handle_message("   \n", tmp_path) is None

    # ping
    ping_resp = handle_message(
        json.dumps({"jsonrpc": "2.0", "id": "ping-1", "method": "ping"}),
        tmp_path,
    )
    assert ping_resp == {"jsonrpc": "2.0", "id": "ping-1", "result": {}}

    # tools/list
    list_resp = handle_message(
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        tmp_path,
    )
    assert list_resp == {"jsonrpc": "2.0", "id": 2, "result": {"tools": list(TOOLS)}}
    tool_names = [t["name"] for t in TOOLS]
    assert tool_names == [
        "poseidon_status",
        "poseidon_skill_print",
        "poseidon_checks_verify",
    ]
    for tool in TOOLS:
        assert tool["annotations"] == {"readOnlyHint": True, "destructiveHint": False}
        assert tool["inputSchema"]["type"] == "object"
        assert tool["inputSchema"]["additionalProperties"] is False
        for forbidden in ("approve", "observe", "run", "audit", "clean", "provision", "snapshot"):
            assert forbidden not in tool["name"]

    # -32700 parse error
    parse_err = handle_message("{not-json", tmp_path)
    assert parse_err is not None
    assert parse_err["id"] is None
    assert parse_err["error"]["code"] == -32700

    # -32600 invalid request (non-dict, bad jsonrpc, missing/empty method, invalid id types)
    for bad_raw, expected_id in [
        ("[1, 2, 3]", None),
        (json.dumps({"jsonrpc": "1.0", "id": 3, "method": "ping"}), 3),
        (json.dumps({"jsonrpc": "2.0"}), None),
        (json.dumps({"jsonrpc": "2.0", "id": 4, "method": ""}), 4),
        (json.dumps({"jsonrpc": "2.0", "id": True, "method": "ping"}), None),
        (json.dumps({"jsonrpc": "2.0", "id": 1.5, "method": "ping"}), None),
        (json.dumps({"jsonrpc": "2.0", "id": [1], "method": "ping"}), None),
        (json.dumps({"jsonrpc": "2.0", "id": {"k": 1}, "method": "ping"}), None),
    ]:
        err = handle_message(bad_raw, tmp_path)
        assert err is not None
        assert err["id"] == expected_id
        assert err["error"]["code"] == -32600

    # -32601 unknown method
    unknown_method = handle_message(
        json.dumps({"jsonrpc": "2.0", "id": 5, "method": "resources/list"}),
        tmp_path,
    )
    assert unknown_method is not None
    assert unknown_method["id"] == 5
    assert unknown_method["error"]["code"] == -32601

    # -32602 invalid params on tools/call
    for bad_call in [
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": "bad"},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": 123}},
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {"name": "poseidon_status", "arguments": "bad"},
        },
        {
            "jsonrpc": "2.0",
            "id": 9,
            "method": "tools/call",
            "params": {"name": "poseidon_status", "arguments": {"extra": 1}},
        },
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "poseidon_status", "arguments": {"spec": 123}},
        },
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "poseidon_skill_print", "arguments": {"x": 1}},
        },
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {"name": "poseidon_checks_verify", "arguments": {}},
        },
        {
            "jsonrpc": "2.0",
            "id": 13,
            "method": "tools/call",
            "params": {"name": "poseidon_checks_verify", "arguments": {"spec": 42}},
        },
    ]:
        err = handle_message(json.dumps(bad_call), tmp_path)
        assert err is not None
        assert err["id"] == bad_call["id"]
        assert err["error"]["code"] == -32602

    # NDJSON framing via serve_stdio
    in_stream = io.StringIO(
        "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"})
        + "\n"
        + "{bad\n"
    )
    out_stream = io.StringIO()
    serve_stdio(tmp_path, in_stream, out_stream)
    raw_out = out_stream.getvalue()
    assert "\x1b" not in raw_out
    assert raw_out.endswith("\n")
    lines = raw_out.splitlines()
    assert len(lines) == 3
    parsed = [json.loads(line) for line in lines]
    assert [msg["id"] for msg in parsed] == [1, 2, None]


# --- T-2 (AC-2): poseidon_status & poseidon_skill_print ---


def test_t2_poseidon_status_and_skill_print_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import poseidon.mcp_server as mcp_server

    spec1 = _write_spec(tmp_path, "specs/US-001.spec.md")
    spec2 = _write_spec(tmp_path, "specs/US-002.spec.md")

    # poseidon_status (all specs)
    resp = mcp_server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "poseidon_status"},
            }
        ),
        tmp_path,
    )
    assert resp is not None
    result = resp["result"]
    assert result["isError"] is False
    assert result["content"][0]["type"] == "text"
    payload = json.loads(result["content"][0]["text"])
    expected = build_status_payload(
        default_role="tester",
        observability=observability_status(os.environ),
        phases=payload["phases"],
        specs=[collect_spec_info(spec1, tmp_path), collect_spec_info(spec2, tmp_path)],
    )
    assert payload == expected
    assert len(payload["phases"]) == 6

    # poseidon_status (single confined spec)
    single_resp = mcp_server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "poseidon_status",
                    "arguments": {"spec": "specs/US-001.spec.md"},
                },
            }
        ),
        tmp_path,
    )
    assert single_resp is not None
    assert single_resp["result"]["isError"] is False
    single_payload = json.loads(single_resp["result"]["content"][0]["text"])
    assert [s["path"] for s in single_payload["specs"]] == ["specs/US-001.spec.md"]

    # missing spec -> spec-not-found
    missing_resp = mcp_server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "poseidon_status",
                    "arguments": {"spec": "specs/missing.spec.md"},
                },
            }
        ),
        tmp_path,
    )
    assert missing_resp is not None
    assert missing_resp["result"]["isError"] is True
    assert json.loads(missing_resp["result"]["content"][0]["text"]) == build_status_error_payload(
        "spec-not-found"
    )

    # unconfined spec -> spec-outside-workspace
    outside_resp = mcp_server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "poseidon_status",
                    "arguments": {"spec": "../outside.spec.md"},
                },
            }
        ),
        tmp_path,
    )
    assert outside_resp is not None
    assert outside_resp["result"]["isError"] is True
    assert json.loads(outside_resp["result"]["content"][0]["text"]) == build_status_error_payload(
        "spec-outside-workspace"
    )

    # symlinked spec entry skipped
    with monkeypatch.context() as mp:
        _patch_symlink_lstat(mp, spec2)
        sym_entry_resp = mcp_server.handle_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "poseidon_status", "arguments": {}},
                }
            ),
            tmp_path,
        )
        assert sym_entry_resp is not None
        assert sym_entry_resp["result"]["isError"] is False
        sym_entry_payload = json.loads(sym_entry_resp["result"]["content"][0]["text"])
        assert [s["path"] for s in sym_entry_payload["specs"]] == ["specs/US-001.spec.md"]

    # symlinked specs/ dir yields specs: []
    with monkeypatch.context() as mp:
        _patch_symlink_lstat(mp, tmp_path / "specs")
        sym_dir_resp = mcp_server.handle_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {"name": "poseidon_status", "arguments": {}},
                }
            ),
            tmp_path,
        )
        assert sym_dir_resp is not None
        assert sym_dir_resp["result"]["isError"] is False
        assert json.loads(sym_dir_resp["result"]["content"][0]["text"])["specs"] == []

    # invalid config.yaml -> config-invalid without leaking contents
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text("bad_key: https://secret-token@example.com\n", encoding="utf-8")
    bad_cfg_resp = mcp_server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "poseidon_status", "arguments": {}},
            }
        ),
        tmp_path,
    )
    assert bad_cfg_resp is not None
    assert bad_cfg_resp["result"]["isError"] is True
    bad_cfg_text = bad_cfg_resp["result"]["content"][0]["text"]
    assert "secret-token" not in bad_cfg_text
    assert json.loads(bad_cfg_text) == build_status_error_payload("config-invalid")
    cfg_path.unlink()

    # symlinked config.yaml -> config-invalid
    cfg_path.write_text("version: 2\n", encoding="utf-8")
    with monkeypatch.context() as mp:
        _patch_symlink_lstat(mp, cfg_path)
        sym_cfg_resp = mcp_server.handle_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {"name": "poseidon_status", "arguments": {}},
                }
            ),
            tmp_path,
        )
        assert sym_cfg_resp is not None
        assert sym_cfg_resp["result"]["isError"] is True
        assert json.loads(sym_cfg_resp["result"]["content"][0]["text"]) == (
            build_status_error_payload("config-invalid")
        )
    cfg_path.unlink()

    # poseidon_skill_print success
    skill_resp = mcp_server.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {"name": "poseidon_skill_print", "arguments": {}},
            }
        ),
        tmp_path,
    )
    assert skill_resp is not None
    assert skill_resp["result"]["isError"] is False
    assert skill_resp["result"]["content"][0]["type"] == "text"
    assert skill_resp["result"]["content"][0]["text"] == read_bundled_driver_skill()

    # poseidon_skill_print ProvisionError
    with monkeypatch.context() as mp:
        def _boom() -> str:
            raise ProvisionError("unavailable")

        mp.setattr(mcp_server, "read_bundled_driver_skill", _boom)
        skill_err = mcp_server.handle_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": "poseidon_skill_print", "arguments": {}},
                }
            ),
            tmp_path,
        )
        assert skill_err is not None
        assert skill_err["result"]["isError"] is True
        assert skill_err["result"]["content"][0]["text"] == "bundled driver skill unavailable"


# --- T-3 (AC-3): poseidon_checks_verify & unknown tool ---


def test_t3_poseidon_checks_verify_and_unknown_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.mcp_server import handle_message

    workspace = tmp_path / "ws"
    other_cwd = tmp_path / "other"
    workspace.mkdir()
    other_cwd.mkdir()

    _write_spec(workspace, "specs/US-001.spec.md")
    (workspace / "README.md").write_text("hello\n", encoding="utf-8")
    checks_file = workspace / "specs" / "US-001.checks.yaml"
    checks_file.write_text(
        "schema_version: 1\n"
        "checks:\n"
        "  - id: readme-exists\n"
        "    type: file_exists\n"
        "    path: README.md\n"
        "  - id: status-draft\n"
        "    type: spec_status\n"
        "    equals: draft\n",
        encoding="utf-8",
    )

    # Passing checks
    pass_resp = handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "poseidon_checks_verify",
                    "arguments": {"spec": "specs/US-001.spec.md"},
                },
            }
        ),
        workspace,
    )
    assert pass_resp is not None
    assert pass_resp["result"]["isError"] is False
    pass_data = json.loads(pass_resp["result"]["content"][0]["text"])
    assert pass_data == {
        "ok": True,
        "spec": "specs/US-001.spec.md",
        "checks": [
            {"id": "readme-exists", "ok": True, "detail": "ok"},
            {"id": "status-draft", "ok": True, "detail": "ok"},
        ],
    }

    # Failing checks + workspace-relative manifest (resolved from workspace, not CWD)
    # with include_manifest_check=False
    checks_file.write_text(
        "schema_version: 1\n"
        "checks:\n"
        "  - id: missing-file\n"
        "    type: file_exists\n"
        "    path: nope.txt\n"
        "  - id: manifest-phase\n"
        "    type: manifest_field\n"
        "    field: phase\n"
        "    equals: '2'\n",
        encoding="utf-8",
    )
    manifest_file = workspace / "evidence" / "manifest.json"
    manifest_file.parent.mkdir(parents=True, exist_ok=True)
    manifest_file.write_text(json.dumps({"phase": "2"}), encoding="utf-8")

    monkeypatch.chdir(other_cwd)
    fail_resp = handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "poseidon_checks_verify",
                    "arguments": {
                        "spec": "specs/US-001.spec.md",
                        "manifest": "evidence/manifest.json",
                    },
                },
            }
        ),
        workspace,
    )
    assert fail_resp is not None
    assert fail_resp["result"]["isError"] is False
    fail_data = json.loads(fail_resp["result"]["content"][0]["text"])
    assert fail_data["ok"] is False
    assert fail_data["spec"] == "specs/US-001.spec.md"
    assert [c["id"] for c in fail_data["checks"]] == ["missing-file", "manifest-phase"]
    assert fail_data["checks"][0]["ok"] is False
    assert fail_data["checks"][1] == {"id": "manifest-phase", "ok": True, "detail": "ok"}

    # Exact 6 static error texts
    def _call_verify(args: dict[str, Any]) -> dict[str, Any]:
        r = handle_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 99,
                    "method": "tools/call",
                    "params": {"name": "poseidon_checks_verify", "arguments": args},
                }
            ),
            workspace,
        )
        assert r is not None
        return r["result"]

    # 1. invalid spec path (outside workspace or non-.spec.md)
    res = _call_verify({"spec": "../escape.spec.md"})
    assert res == {"isError": True, "content": [{"type": "text", "text": "invalid spec path"}]}

    # 2. spec not found (missing or symlinked)
    res = _call_verify({"spec": "specs/missing.spec.md"})
    assert res == {"isError": True, "content": [{"type": "text", "text": "spec not found"}]}

    # 3. checks file unavailable (missing or symlinked sidecar)
    _write_spec(workspace, "specs/US-002.spec.md")
    res = _call_verify({"spec": "specs/US-002.spec.md"})
    assert res == {
        "isError": True,
        "content": [{"type": "text", "text": "checks file unavailable"}],
    }

    with monkeypatch.context() as mp:
        _patch_symlink_lstat(mp, checks_file)
        res = _call_verify({"spec": "specs/US-001.spec.md"})
        assert res == {
            "isError": True,
            "content": [{"type": "text", "text": "checks file unavailable"}],
        }

    # 4. invalid checks file
    checks_file.write_text("schema_version: 999\nchecks: []\n", encoding="utf-8")
    res = _call_verify({"spec": "specs/US-001.spec.md"})
    assert res == {"isError": True, "content": [{"type": "text", "text": "invalid checks file"}]}

    # Restore valid checks file for manifest tests
    checks_file.write_text(
        "schema_version: 1\n"
        "checks:\n"
        "  - id: status-draft\n"
        "    type: spec_status\n"
        "    equals: draft\n",
        encoding="utf-8",
    )

    # 5. invalid manifest path (escaping or symlinked)
    res = _call_verify({"spec": "specs/US-001.spec.md", "manifest": "../outside.json"})
    assert res == {"isError": True, "content": [{"type": "text", "text": "invalid manifest path"}]}

    with monkeypatch.context() as mp:
        _patch_symlink_lstat(mp, manifest_file)
        res = _call_verify(
            {"spec": "specs/US-001.spec.md", "manifest": "evidence/manifest.json"}
        )
        assert res == {
            "isError": True,
            "content": [{"type": "text", "text": "invalid manifest path"}],
        }

    # 6. manifest unavailable (missing, bad JSON, non-object JSON)
    res = _call_verify({"spec": "specs/US-001.spec.md", "manifest": "evidence/nope.json"})
    assert res == {"isError": True, "content": [{"type": "text", "text": "manifest unavailable"}]}

    bad_manifest = workspace / "evidence" / "bad.json"
    bad_manifest.write_text("[1, 2, 3]", encoding="utf-8")
    res = _call_verify({"spec": "specs/US-001.spec.md", "manifest": "evidence/bad.json"})
    assert res == {"isError": True, "content": [{"type": "text", "text": "manifest unavailable"}]}

    # Unknown tool returns JSON-RPC -32602
    unknown_tool = handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 100,
                "method": "tools/call",
                "params": {"name": "poseidon_approve", "arguments": {}},
            }
        ),
        workspace,
    )
    assert unknown_tool is not None
    assert unknown_tool["id"] == 100
    assert unknown_tool["error"]["code"] == -32602


# --- T-4 (AC-4): CLI integration, real UTF-8 subprocess, read-only & import isolation ---


def test_t4_cli_mcp_serve_integration_and_import_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.mcp_server import serve_stdio

    workspace = tmp_path / "ws"
    workspace.mkdir()
    _write_spec(workspace, "specs/US-001.spec.md")
    before = _snapshot_tree(workspace)

    # CliRunner: invalid workspace (missing & file & symlink) -> exit 2, empty stdout, exact stderr
    runner = CliRunner()
    missing_ws = tmp_path / "does-not-exist"
    res_missing = runner.invoke(app, ["mcp", "serve", "--workspace", str(missing_ws)])
    assert res_missing.exit_code == 2
    assert res_missing.stdout == ""
    assert res_missing.stderr == "Error: mcp serve: invalid workspace directory\n"

    file_ws = tmp_path / "not-a-dir.txt"
    file_ws.write_text("x", encoding="utf-8")
    res_file = runner.invoke(app, ["mcp", "serve", "--workspace", str(file_ws)])
    assert res_file.exit_code == 2
    assert res_file.stdout == ""
    assert res_file.stderr == "Error: mcp serve: invalid workspace directory\n"

    with monkeypatch.context() as mp:
        _patch_symlink_lstat(mp, workspace)
        res_sym = runner.invoke(app, ["mcp", "serve", "--workspace", str(workspace)])
        assert res_sym.exit_code == 2
        assert res_sym.stdout == ""
        assert res_sym.stderr == "Error: mcp serve: invalid workspace directory\n"

    # Zero network calls / zero subprocesses in-process guard
    with monkeypatch.context() as mp:
        def _forbid(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("network/subprocess forbidden")

        mp.setattr(socket, "create_connection", _forbid)
        mp.setattr(subprocess, "Popen", _forbid)
        mp.setattr(subprocess, "run", _forbid)

        in_buf = io.StringIO(
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
            + "\n"
            + json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "poseidon_status", "arguments": {}},
                }
            )
            + "\n"
        )
        out_buf = io.StringIO()
        serve_stdio(workspace, in_buf, out_buf)
        assert len(out_buf.getvalue().splitlines()) == 2

    # Real UTF-8 subprocess stdio test
    ndjson_input = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize"}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "poseidon_status", "arguments": {}},
                }
            ),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "poseidon_skill_print", "arguments": {}},
                }
            ),
        ]
    ) + "\n"

    proc = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-c",
            "from poseidon.main import app; app()",
            "mcp",
            "serve",
            "--workspace",
            str(workspace),
        ],
        input=ndjson_input,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    assert "\x1b" not in proc.stdout
    out_lines = proc.stdout.splitlines()
    assert len(out_lines) == 4
    responses = [json.loads(line) for line in out_lines]
    assert [r["id"] for r in responses] == [1, 2, 3, 4]
    assert responses[0]["result"]["protocolVersion"] == "2024-11-05"
    assert len(responses[1]["result"]["tools"]) == 3
    assert responses[2]["result"]["isError"] is False
    assert responses[3]["result"]["isError"] is False
    assert _snapshot_tree(workspace) == before

    # Clean subprocess import isolation (plus AST check since poseidon/__init__.py imports core)
    iso = subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            "-c",
            (
                "import sys, poseidon.mcp_server; "
                "bad = [m for m in ('litellm', 'opentelemetry') "
                "if m in sys.modules or any(k.startswith(m + '.') for k in sys.modules)]; "
                "assert not bad, bad"
            ),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert iso.returncode == 0, iso.stderr

    import ast

    source = (REPO_ROOT / "src" / "poseidon" / "mcp_server.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = ("poseidon.core", "litellm", "opentelemetry", "rich")
    assert not any(
        name == prefix or name.startswith(prefix + ".")
        for name in imported
        for prefix in forbidden
    )


# --- T-5 (AC-5): Documentation contracts ---


def test_t5_documentation_contracts_for_mcp_serve() -> None:
    for rel in (
        "docs/harness-contract.md",
        "docs/usage.md",
        "docs/es/usage.md",
        "docs/pt/usage.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "poseidon mcp serve" in text, f"missing 'poseidon mcp serve' in {rel}"

    cli_doc = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert "mcp serve" in cli_doc
    assert "US-052" in cli_doc
    assert len(cli_doc) <= 5500
