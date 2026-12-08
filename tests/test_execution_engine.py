"""Tests for response extraction in the execution engine."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from poseidon.exceptions import CompletionError
from poseidon.execution_engine import ExecutionEngine


def _response(content: str | None, reasoning: str | None = None) -> SimpleNamespace:
    message = SimpleNamespace(content=content)
    if reasoning is not None:
        message.reasoning_content = reasoning
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_extract_content_prefers_content_over_reasoning() -> None:
    assert ExecutionEngine._extract_content(_response("final", "thinking")) == "final"


def test_extract_content_falls_back_when_content_is_none() -> None:
    response = _response(None, "reasoned answer")

    assert ExecutionEngine._extract_content(response) == "reasoned answer"


def test_extract_content_falls_back_when_content_is_blank() -> None:
    response = _response("  \n", "reasoned answer")

    assert ExecutionEngine._extract_content(response) == "reasoned answer"


def test_extract_content_rejects_empty_content_and_reasoning() -> None:
    with pytest.raises(CompletionError, match="Empty response"):
        ExecutionEngine._extract_content(_response("", "  "))


def test_extract_content_rejects_unexpected_response_shape() -> None:
    with pytest.raises(CompletionError, match="Unexpected response format"):
        ExecutionEngine._extract_content(SimpleNamespace(choices=[]))


def test_execute_api_captures_usage_and_cost() -> None:
    response = _response("final")
    response.usage = SimpleNamespace(prompt_tokens=11, completion_tokens=7)
    response._hidden_params = {"response_cost": 0.025}
    engine = ExecutionEngine()

    with patch("poseidon.execution_engine.litellm.completion", return_value=response):
        assert engine.execute([{"role": "user", "content": "hi"}], "api", "model") == "final"

    assert engine.last_usage == {
        "prompt_tokens": 11,
        "completion_tokens": 7,
        "cost_usd": 0.025,
    }


def test_execute_resets_usage_between_calls() -> None:
    with_usage = _response("first")
    with_usage.usage = {"prompt_tokens": 3, "completion_tokens": 2}
    without_usage = _response("second")
    engine = ExecutionEngine()

    with patch(
        "poseidon.execution_engine.litellm.completion",
        side_effect=[with_usage, without_usage],
    ):
        engine.execute([{"role": "user", "content": "hi"}], "api", "model")
        assert engine.last_usage == {"prompt_tokens": 3, "completion_tokens": 2}
        engine.execute([{"role": "user", "content": "hi"}], "api", "model")

    assert engine.last_usage is None


@pytest.mark.parametrize("executor", ["claude-code", "codex", "opencode", "herdr"])
def test_execute_local_clears_previous_api_usage(executor: str) -> None:
    response = _response("api")
    response.usage = {"prompt_tokens": 3, "completion_tokens": 2}
    delegator = Mock()
    delegator.execute.return_value = "local"
    herdr_delegator = Mock()
    herdr_delegator.execute.return_value = "local"
    engine = ExecutionEngine(
        delegator=delegator,
        herdr_delegator=herdr_delegator,
    )
    messages = [{"role": "user", "content": "hi"}]

    with patch("poseidon.execution_engine.litellm.completion", return_value=response):
        engine.execute(messages, "api", "model")
    assert engine.last_usage is not None

    assert engine.execute(messages, executor, "model") == "local"
    assert engine.last_usage is None


def test_execute_api_retains_usage_when_content_is_invalid() -> None:
    response = _response("")
    response.usage = {"prompt_tokens": 2, "completion_tokens": 1}
    engine = ExecutionEngine()

    with (
        patch("poseidon.execution_engine.litellm.completion", return_value=response),
        pytest.raises(CompletionError, match="Empty response"),
    ):
        engine.execute([{"role": "user", "content": "hi"}], "api", "model")

    assert engine.last_usage == {"prompt_tokens": 2, "completion_tokens": 1}
