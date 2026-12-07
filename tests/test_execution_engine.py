"""Tests for response extraction in the execution engine."""

from __future__ import annotations

from types import SimpleNamespace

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
