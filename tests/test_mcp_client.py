"""US-024: Authenticated Graphify MCP client contracts (TDD seed)."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import call, patch

import httpx
import pytest

from poseidon.mcp_client import fetch_graph_context
from poseidon.version import get_version

_URL = "https://graphify.test/mcp"
_TOKEN = "secret-token"


def _base_headers(token: str = _TOKEN) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }


def _post_init_headers(
    token: str = _TOKEN, session_id: str | None = "sess-123"
) -> dict[str, str]:
    headers = {
        **_base_headers(token),
        "MCP-Protocol-Version": "2025-03-26",
    }
    if session_id is not None:
        headers["Mcp-Session-Id"] = session_id
    return headers


def _initialize_payload() -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "poseidon", "version": get_version()},
        },
    }


def _notification_payload() -> dict[str, str]:
    return {"jsonrpc": "2.0", "method": "notifications/initialized"}


def _tools_call_payload(query: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "query_graph", "arguments": {"question": query}},
    }


def _json_response(
    payload: Any,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    return httpx.Response(status_code, json=payload, headers=headers)


def _sse_response(
    body: str,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    merged = {"content-type": "text/event-stream"}
    if headers:
        merged.update(headers)
    return httpx.Response(status_code, text=body, headers=merged)


def _init_ok(
    *, session_id: str | None = "sess-123", headers: dict[str, str] | None = None
) -> httpx.Response:
    response_headers = dict(headers or {})
    if session_id is not None:
        response_headers["Mcp-Session-Id"] = session_id
    return _json_response(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "result": {"protocolVersion": "2025-03-26", "capabilities": {}},
        },
        headers=response_headers or None,
    )


def _notif_ok() -> httpx.Response:
    return httpx.Response(202)


def _tools_ok(result: Any) -> httpx.Response:
    return _json_response({"jsonrpc": "2.0", "id": 2, "result": result})


def _configure(
    monkeypatch: pytest.MonkeyPatch, *, url: str = _URL, token: str = _TOKEN
) -> None:
    monkeypatch.setenv("GRAPHIFY_MCP_URL", url)
    monkeypatch.setenv("GRAPHIFY_MCP_TOKEN", token)


def _assert_failure_is_clean(caplog: pytest.LogCaptureFixture, result: str) -> None:
    assert result == ""
    assert _TOKEN not in result
    assert _TOKEN not in caplog.text
    assert [
        record
        for record in caplog.records
        if record.name.startswith("poseidon.mcp_client")
    ] == []


@pytest.mark.parametrize(
    ("url", "token"),
    [
        (None, _TOKEN),
        ("", _TOKEN),
        ("   ", _TOKEN),
        (_URL, None),
        (_URL, ""),
        (_URL, "   "),
        (None, None),
    ],
)
def test_fetch_graph_context_requires_url_and_token(
    url: str | None,
    token: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if url is None:
        monkeypatch.delenv("GRAPHIFY_MCP_URL", raising=False)
    else:
        monkeypatch.setenv("GRAPHIFY_MCP_URL", url)
    if token is None:
        monkeypatch.delenv("GRAPHIFY_MCP_TOKEN", raising=False)
    else:
        monkeypatch.setenv("GRAPHIFY_MCP_TOKEN", token)

    with patch("poseidon.mcp_client.httpx.post") as post:
        assert fetch_graph_context("specs/US-024.spec.md") == ""

    post.assert_not_called()


def test_fetch_graph_context_trims_env_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GRAPHIFY_MCP_URL", f"  {_URL}?repo=owner/name  ")
    monkeypatch.setenv("GRAPHIFY_MCP_TOKEN", f"  {_TOKEN}  ")
    responses = [
        _init_ok(),
        _notif_ok(),
        _tools_ok({"content": [{"type": "text", "text": "ok"}]}),
    ]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context("specs/US-024.spec.md") == "ok"

    assert post.call_args_list[0].args == (f"{_URL}?repo=owner/name",)
    assert post.call_args_list[0].kwargs["headers"] == _base_headers(_TOKEN)


def test_fetch_graph_context_runs_authenticated_json_rpc_handshake(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = f"{_URL}?repo=owner/name"
    _configure(monkeypatch, url=url)
    query = "specs/US-024-graphify-mcp-client.spec.md"
    responses = [
        _init_ok(session_id="session-123"),
        _notif_ok(),
        _tools_ok(
            {
                "content": [
                    {"type": "text", "text": "core -> cli"},
                    {"type": "text", "text": "prompt -> core"},
                ]
            }
        ),
    ]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context(query) == "core -> cli\nprompt -> core"

    assert post.call_args_list == [
        call(
            url,
            json=_initialize_payload(),
            headers=_base_headers(),
            timeout=10.0,
        ),
        call(
            url,
            json=_notification_payload(),
            headers=_post_init_headers(session_id="session-123"),
            timeout=10.0,
        ),
        call(
            url,
            json=_tools_call_payload(query),
            headers=_post_init_headers(session_id="session-123"),
            timeout=10.0,
        ),
    ]


def test_notification_response_body_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    responses = [
        _init_ok(),
        httpx.Response(200, content=b"not-json"),
        _tools_ok({"content": [{"type": "text", "text": "ok"}]}),
    ]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context("q") == "ok"

    assert post.call_count == 3


@pytest.mark.parametrize(
    ("session_headers", "expected_session"),
    [
        ({}, None),
        ({"Mcp-Session-Id": "   "}, None),
        ({"MCP-SESSION-ID": "Sess-Upper"}, "Sess-Upper"),
        ({"mcp-session-id": "sess-lower"}, "sess-lower"),
    ],
)
def test_mcp_session_id_header_is_captured_case_insensitively_when_non_blank(
    session_headers: dict[str, str],
    expected_session: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    responses = [
        _json_response(
            {"jsonrpc": "2.0", "id": 1, "result": {}},
            headers=session_headers or None,
        ),
        _notif_ok(),
        _tools_ok({"content": [{"type": "text", "text": "ok"}]}),
    ]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context("q") == "ok"

    assert post.call_count == 3
    expected_headers = _post_init_headers(session_id=expected_session)
    for mock_call in post.call_args_list[1:]:
        assert mock_call.kwargs["headers"] == expected_headers


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        ({"content": [{"type": "text", "text": "core -> cli"}]}, "core -> cli"),
        (
            {
                "content": [
                    {"type": "text", "text": "first"},
                    {"type": "text", "text": "second"},
                ]
            },
            "first\nsecond",
        ),
        ({"content": [{"type": "text", "text": "  spaced  "}]}, "  spaced  "),
        (
            {
                "content": [
                    "not-a-dict",
                    {"type": "image", "text": "ignored"},
                    {"type": "text"},
                    {"type": "text", "text": None},
                    {"type": "text", "text": 7},
                    {"type": "text", "text": "   "},
                    {"type": "text", "text": "valid", "extra": True},
                ]
            },
            "valid",
        ),
        ({"content": []}, ""),
        ({"content": "not-a-list"}, ""),
        ({"content": {"type": "text", "text": "ignored"}}, ""),
        ({}, ""),
    ],
)
def test_tools_call_extracts_only_valid_text_content(
    result: dict[str, Any],
    expected: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    responses = [_init_ok(), _notif_ok(), _tools_ok(result)]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context("q") == expected

    assert post.call_count == 3


@pytest.mark.parametrize(
    "payload",
    [
        {"jsonrpc": "2.0", "id": 2},
        {"context": "core -> cli"},
        {"result": {"content": [{"type": "text", "text": "legacy"}]}},
    ],
)
def test_tools_call_without_json_rpc_result_returns_empty(
    payload: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    responses = [_init_ok(), _notif_ok(), _json_response(payload)]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context("q") == ""

    assert post.call_count == 3


def test_fetch_graph_context_parses_sse_initialize_and_tools_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    init_body = (
        ": keep-alive\n"
        "event: message\n"
        'data:{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-03-26"}}\n'
        "\n"
    )
    tools_body = (
        ": comment\n"
        "event: message\n"
        "id: evt-1\n"
        'data: {"jsonrpc":"2.0","method":"notifications/progress","params":{}}\n'
        "\n"
        "event: message\n"
        'data: {"jsonrpc":"2.0","id":1,"result":'
        '{"content":[{"type":"text","text":"wrong id"}]}}\n'
        "\n"
        "event: message\n"
        'data: {"jsonrpc":"2.0","id":2,\n'
        'data: "result":{"content":[\n'
        'data: {"type":"text","text":"multi-line frame"},\n'
        'data: {"type":"text","text":"second item"}\n'
        "data: ]}}\n"
        "\n"
        "data: not-json\n"
        "\n"
    )
    responses = [
        _sse_response(init_body, headers={"Mcp-Session-Id": "sse-session"}),
        _notif_ok(),
        _sse_response(
            tools_body,
            headers={"content-type": "Text/Event-Stream; charset=utf-8"},
        ),
    ]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context("q") == "multi-line frame\nsecond item"

    assert post.call_count == 3
    assert post.call_args_list[1].kwargs["headers"] == _post_init_headers(
        session_id="sse-session"
    )
    assert post.call_args_list[2].kwargs["headers"] == _post_init_headers(
        session_id="sse-session"
    )


def test_sse_tools_call_without_id_2_frame_returns_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure(monkeypatch)
    body = (
        'data: {"jsonrpc":"2.0","id":1,"result":{"content":[]}}\n'
        "\n"
        "data: invalid-json\n"
        "\n"
        ": trailing comment\n"
    )
    responses = [_init_ok(), _notif_ok(), _sse_response(body)]

    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        assert fetch_graph_context("q") == ""

    assert post.call_count == 3


_INIT_FAILURES: dict[str, Any] = {
    "http_401": httpx.Response(401, json={"error": "unauthorized"}),
    "http_403": httpx.Response(403),
    "http_404": httpx.Response(404),
    "http_500": httpx.Response(500),
    "connect_error": httpx.ConnectError("graphify unavailable"),
    "timeout": httpx.ReadTimeout("timed out"),
    "malformed_json": httpx.Response(
        200, content=b"not-json", headers={"content-type": "application/json"}
    ),
    "jsonrpc_error": _json_response(
        {"jsonrpc": "2.0", "id": 1, "error": {"code": -32600, "message": "bad"}}
    ),
    "missing_id": _json_response({"jsonrpc": "2.0", "result": {}}),
    "mismatched_id": _json_response({"jsonrpc": "2.0", "id": 99, "result": {}}),
    "malformed_sse": _sse_response("data: not-json\n\n"),
    "sse_error": _sse_response(
        'data: {"jsonrpc":"2.0","id":1,"error":{"code":-32600,"message":"bad"}}\n\n'
    ),
}


@pytest.mark.parametrize("failure", list(_INIT_FAILURES))
def test_initialize_failures_stop_after_one_post(
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG)
    first = _INIT_FAILURES[failure]
    if isinstance(first, Exception):
        patcher = patch("poseidon.mcp_client.httpx.post", side_effect=first)
    else:
        patcher = patch("poseidon.mcp_client.httpx.post", return_value=first)
    with patcher as post:
        result = fetch_graph_context("q")

    assert post.call_count == 1
    _assert_failure_is_clean(caplog, result)


@pytest.mark.parametrize(
    "second_failure",
    [
        httpx.Response(401),
        httpx.Response(500),
        httpx.ConnectError("notification failed"),
        httpx.ReadTimeout("notification timed out"),
    ],
    ids=["http_401", "http_500", "connect_error", "timeout"],
)
def test_notification_failure_stops_after_two_posts(
    second_failure: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG)
    with patch(
        "poseidon.mcp_client.httpx.post",
        side_effect=[_init_ok(), second_failure],
    ) as post:
        result = fetch_graph_context("q")

    assert post.call_count == 2
    _assert_failure_is_clean(caplog, result)


_TOOLS_FAILURES: dict[str, Any] = {
    "http_401": httpx.Response(401),
    "http_403": httpx.Response(403),
    "http_404": httpx.Response(404),
    "http_500": httpx.Response(500),
    "malformed_json": httpx.Response(
        200, content=b"not-json", headers={"content-type": "application/json"}
    ),
    "connect_error": httpx.ConnectError("graphify unavailable"),
    "timeout": httpx.ReadTimeout("timed out"),
    "jsonrpc_error": _json_response(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "error": {
                "code": -32602,
                "message": "multiple repositories: repository_id required",
            },
        }
    ),
    "missing_id": _json_response(
        {"jsonrpc": "2.0", "result": {"content": [{"type": "text", "text": "x"}]}}
    ),
    "mismatched_id": _json_response(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "result": {"content": [{"type": "text", "text": "x"}]},
        }
    ),
    "tool_error": _json_response(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "result": {
                "isError": True,
                "content": [{"type": "text", "text": "boom"}],
            },
        }
    ),
    "empty_content": _json_response(
        {"jsonrpc": "2.0", "id": 2, "result": {"content": []}}
    ),
    "missing_result": _json_response({"jsonrpc": "2.0", "id": 2}),
    "malformed_sse": _sse_response("data: {invalid}\n\n"),
    "sse_error": _sse_response(
        'data: {"jsonrpc":"2.0","id":2,"error":{"code":-32000,"message":"failed"}}\n\n'
    ),
}


@pytest.mark.parametrize("failure", list(_TOOLS_FAILURES))
def test_tools_call_failures_stop_after_three_posts(
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG)
    third = _TOOLS_FAILURES[failure]
    with patch(
        "poseidon.mcp_client.httpx.post",
        side_effect=[_init_ok(), _notif_ok(), third],
    ) as post:
        result = fetch_graph_context("q")

    assert post.call_count == 3
    _assert_failure_is_clean(caplog, result)
