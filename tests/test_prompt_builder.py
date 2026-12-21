"""Tests for prompt artifact contracts and Graphify context injection."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from poseidon.prompt_builder import PromptBuilder

_GRAPHIFY_START = "--- CODE GRAPH START (Graphify MCP) ---"
_GRAPHIFY_END = "--- CODE GRAPH END (Graphify MCP) ---"


def _build_user_content(
    *,
    artifact_path: Path | None = None,
    phase_kind: str | None = None,
    preserve_spec_state: bool = False,
    graph_context: str | None = None,
) -> str:
    messages = PromptBuilder().build_messages(
        phase="4",
        spec_path=Path("specs/US-002.spec.md"),
        cold_memory="cold memory",
        graph_context=graph_context,
        artifact_path=artifact_path,
        preserve_spec_state=preserve_spec_state,
        phase_kind=phase_kind,
    )
    return messages[-1]["content"]


def test_drift_prompt_declares_effective_verdict_contract() -> None:
    content = _build_user_content(
        artifact_path=Path("specs/US-002.drift.1.md"), phase_kind="drift"
    )

    assert "effective_verdict" in content
    assert "no-drift | drifted | drifted-accepted" in content


def test_goldfish_prompt_declares_effective_verdict_contract() -> None:
    content = _build_user_content(
        artifact_path=Path("specs/US-002.audit.1.md"), phase_kind="goldfish"
    )

    assert "effective_verdict: audited | rejected" in content
    assert "no-drift" not in content


def test_tdd_prompt_keeps_spec_state_ownership() -> None:
    content = _build_user_content(preserve_spec_state=True, phase_kind="tdd")

    assert "POSEIDON SPEC OWNERSHIP" in content
    assert "Do not change 'status'" in content


@pytest.mark.parametrize("phase_kind", ["spec", "goldfish"])
def test_fetch_graph_context_if_needed_returns_client_text_for_target_phases(
    phase_kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GRAPHIFY_MCP_URL", "https://graphify.test/mcp")
    spec_file = Path("specs/US-024-graphify-mcp-client.spec.md")
    with patch(
        "poseidon.prompt_builder.fetch_graph_context", return_value="core -> cli"
    ) as fetch:
        result = PromptBuilder.fetch_graph_context_if_needed(
            phase_kind, spec_file, None
        )

    fetch.assert_called_once_with(str(spec_file))
    assert result == "core -> cli"
    content = _build_user_content(graph_context=result, phase_kind=phase_kind)
    assert f"{_GRAPHIFY_START}\ncore -> cli\n{_GRAPHIFY_END}" in content


@pytest.mark.parametrize("phase_kind", ["spec", "goldfish"])
def test_authenticated_handshake_text_is_injected_via_prompt_builder(
    phase_kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GRAPHIFY_MCP_URL", "https://graphify.test/mcp")
    monkeypatch.setenv("GRAPHIFY_MCP_TOKEN", "secret-token")
    spec_file = Path("specs/US-024-graphify-mcp-client.spec.md")
    responses = [
        httpx.Response(
            200,
            json={"jsonrpc": "2.0", "id": 1, "result": {}},
            headers={"Mcp-Session-Id": "s1"},
        ),
        httpx.Response(202),
        httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "result": {"content": [{"type": "text", "text": "core -> cli"}]},
            },
        ),
    ]
    with patch("poseidon.mcp_client.httpx.post", side_effect=responses) as post:
        graph_context = PromptBuilder.fetch_graph_context_if_needed(
            phase_kind, spec_file, None
        )

    assert graph_context == "core -> cli"
    assert post.call_count == 3
    content = _build_user_content(graph_context=graph_context, phase_kind=phase_kind)
    assert f"{_GRAPHIFY_START}\ncore -> cli\n{_GRAPHIFY_END}" in content


@pytest.mark.parametrize(
    ("phase_kind", "url"),
    [
        ("tdd", "https://graphify.test/mcp"),
        ("drift", "https://graphify.test/mcp"),
        ("odd", "https://graphify.test/mcp"),
        ("context", "https://graphify.test/mcp"),
        ("spec", None),
        ("spec", ""),
        ("goldfish", "   "),
    ],
)
def test_fetch_graph_context_if_needed_skips_other_phases_and_blank_url(
    phase_kind: str,
    url: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if url is None:
        monkeypatch.delenv("GRAPHIFY_MCP_URL", raising=False)
    else:
        monkeypatch.setenv("GRAPHIFY_MCP_URL", url)

    with patch("poseidon.prompt_builder.fetch_graph_context") as fetch:
        result = PromptBuilder.fetch_graph_context_if_needed(
            phase_kind, Path("specs/US-024-graphify-mcp-client.spec.md"), None
        )

    fetch.assert_not_called()
    assert result == ""
    content = _build_user_content(graph_context=result, phase_kind=phase_kind)
    assert _GRAPHIFY_START not in content
    assert _GRAPHIFY_END not in content


def test_missing_token_skips_http_and_omits_graph_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GRAPHIFY_MCP_URL", "https://graphify.test/mcp")
    with patch("poseidon.mcp_client.httpx.post") as post:
        result = PromptBuilder.fetch_graph_context_if_needed(
            "spec", Path("specs/US-024-graphify-mcp-client.spec.md"), None
        )

    post.assert_not_called()
    assert result == ""
    content = _build_user_content(graph_context=result, phase_kind="spec")
    assert _GRAPHIFY_START not in content
    assert _GRAPHIFY_END not in content


def test_failed_client_result_omits_graph_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GRAPHIFY_MCP_URL", "https://graphify.test/mcp")
    monkeypatch.setenv("GRAPHIFY_MCP_TOKEN", "secret-token")
    with patch(
        "poseidon.mcp_client.httpx.post",
        side_effect=httpx.ConnectError("graphify unavailable"),
    ):
        result = PromptBuilder.fetch_graph_context_if_needed(
            "goldfish", Path("specs/US-024-graphify-mcp-client.spec.md"), None
        )

    assert result == ""
    content = _build_user_content(graph_context=result, phase_kind="goldfish")
    assert _GRAPHIFY_START not in content
    assert _GRAPHIFY_END not in content
