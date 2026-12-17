"""Cliente HTTP tolerante a fallos para Graphify MCP."""

from __future__ import annotations

import json
import os
from typing import Any

import httpx

from poseidon.version import get_version

DEFAULT_GRAPHIFY_MCP_URL = "https://api.graphify.com/mcp"
_REQUEST_TIMEOUT_SECONDS = 10.0
_PROTOCOL_VERSION = "2025-03-26"


def fetch_graph_context(query: str) -> str:
    """Obtiene contexto de Graphify sin interrumpir la ejecución de Poseidón.

    La integración es opt-in: sin GRAPHIFY_MCP_URL y GRAPHIFY_MCP_TOKEN no se
    realiza ninguna petición. El valor predeterminado documentado para la URL
    es DEFAULT_GRAPHIFY_MCP_URL.
    """
    url = os.getenv("GRAPHIFY_MCP_URL", "").strip()
    token = os.getenv("GRAPHIFY_MCP_TOKEN", "").strip()
    if not url or not token:
        return ""

    try:
        return _fetch_graph_context(url, token, query)
    except Exception:
        return ""


def _fetch_graph_context(url: str, token: str, query: str) -> str:
    base_headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    init_response = httpx.post(
        url,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": _PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "poseidon", "version": get_version()},
            },
        },
        headers=base_headers,
        timeout=_REQUEST_TIMEOUT_SECONDS,
    )
    init_message = _parse_rpc_response(init_response, expected_id=1)
    if init_message is None or "error" in init_message:
        return ""

    session_id = _get_header(init_response, "Mcp-Session-Id").strip()
    post_init_headers = {
        **base_headers,
        "MCP-Protocol-Version": _PROTOCOL_VERSION,
    }
    if session_id:
        post_init_headers["Mcp-Session-Id"] = session_id

    notification_response = httpx.post(
        url,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers=post_init_headers,
        timeout=_REQUEST_TIMEOUT_SECONDS,
    )
    if not _is_success(notification_response):
        return ""

    tools_response = httpx.post(
        url,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "query_graph", "arguments": {"question": query}},
        },
        headers=post_init_headers,
        timeout=_REQUEST_TIMEOUT_SECONDS,
    )
    tools_message = _parse_rpc_response(tools_response, expected_id=2)
    if tools_message is None or "error" in tools_message:
        return ""

    result = tools_message.get("result")
    if not isinstance(result, dict) or result.get("isError") is True:
        return ""

    return _extract_content_text(result.get("content"))


def _is_success(response: httpx.Response) -> bool:
    return 200 <= response.status_code < 300


def _get_header(response: httpx.Response, name: str) -> str:
    headers = response.headers
    value = headers.get(name)
    if value is None:
        lowered = name.lower()
        for key, candidate in headers.items():
            if str(key).lower() == lowered:
                value = candidate
                break
    return value if isinstance(value, str) else ""


def _is_sse_response(response: httpx.Response) -> bool:
    content_type = _get_header(response, "Content-Type")
    media_type = content_type.split(";", 1)[0].strip().lower()
    return media_type == "text/event-stream"


def _matches_id(message: dict[str, Any], expected_id: int) -> bool:
    actual = message.get("id")
    return (
        isinstance(actual, int)
        and not isinstance(actual, bool)
        and actual == expected_id
    )


def _parse_rpc_response(
    response: httpx.Response, expected_id: int
) -> dict[str, Any] | None:
    if not _is_success(response):
        return None

    if _is_sse_response(response):
        candidates = _parse_sse_messages(response.text)
    else:
        try:
            candidates = [response.json()]
        except ValueError:
            return None

    for candidate in candidates:
        if isinstance(candidate, dict) and _matches_id(candidate, expected_id):
            return candidate
    return None


def _parse_sse_messages(body: str) -> list[Any]:
    messages: list[Any] = []
    data_lines: list[str] = []

    def flush() -> None:
        if not data_lines:
            return
        raw = "\n".join(data_lines)
        data_lines.clear()
        try:
            messages.append(json.loads(raw))
        except ValueError:
            return

    for line in body.splitlines():
        if line == "":
            flush()
            continue
        if line.startswith(":"):
            continue
        field, separator, value = line.partition(":")
        if field != "data":
            continue
        if separator and value.startswith(" "):
            value = value[1:]
        data_lines.append(value)
    flush()
    return messages


def _extract_content_text(content: Any) -> str:
    if not isinstance(content, list):
        return ""

    texts: list[str] = []
    for item in content:
        if not isinstance(item, dict) or item.get("type") != "text":
            continue
        text = item.get("text")
        if isinstance(text, str) and text.strip():
            texts.append(text)
    return "\n".join(texts)
