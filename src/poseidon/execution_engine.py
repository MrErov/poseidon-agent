"""Execution engine: calls LiteLLM or delegates to local CLIs/Herdr."""

from __future__ import annotations

import contextlib
import sys
import threading
from typing import Any

from poseidon._litellm import litellm
from poseidon.delegator import DelegationError, LocalCLIDelegator
from poseidon.exceptions import CompletionError, InputValidationError
from poseidon.herdr_delegator import HerdrDelegator
from poseidon.metrics import extract_usage
from poseidon.prompt_builder import PromptBuilder

_LOCAL_EXECUTORS = {"antigravity", "claude-code", "codex", "opencode"}


def _import_litellm() -> Any:
    """Return the lazy litellm proxy, raising a helpful error if missing."""
    try:
        # Attribute access triggers the real import only on the first API call;
        # tests can patch ``poseidon.execution_engine.litellm.completion`` first.
        if not hasattr(litellm, "completion"):
            raise AttributeError("litellm has no completion attribute")
    except (ImportError, AttributeError) as exc:
        raise InputValidationError(
            "The 'api' executor requires the 'litellm' package. "
            "Install it with: pip install 'poseidon-agent[api]'"
        ) from exc
    return litellm


class ExecutionEngine:
    """Run inference through the API (LiteLLM) or local delegation."""

    def __init__(
        self,
        console=None,
        delegator: LocalCLIDelegator | None = None,
        herdr_delegator: HerdrDelegator | None = None,
    ):
        self.console = console
        self.delegator = delegator or LocalCLIDelegator()
        self.herdr_delegator = herdr_delegator or HerdrDelegator()
        # Best-effort LiteLLM usage for the current call (US-005). Local
        # executors leave this as ``None``; it is reset on every execute().
        self.last_usage: dict[str, Any] | None = None
        self.last_step_count: int | None = None

    def execute(
        self,
        messages: list[dict[str, str]],
        executor: str,
        model_name: str | None = None,
        herdr_agent: str | None = None,
        phase_kind: str | None = None,
        artifact_path: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        """Execute the prompt and return the response content.

        Args:
            cancel_event: Optional threading.Event to signal cooperative cancellation.
        """
        self.last_usage = None
        self.last_step_count = None
        executor = executor.strip().lower()
        if executor != "api" and executor not in _LOCAL_EXECUTORS | {"herdr"}:
            raise InputValidationError(f"Unsupported executor: '{executor}'.")
        if executor == "api" and not (model_name and model_name.strip()):
            raise InputValidationError(
                "The --model parameter is required when executor='api'."
            )
        if cancel_event is not None and cancel_event.is_set():
            raise InputValidationError("Execution cancelled.")

        if executor == "api":
            return self._execute_api(messages, model_name, cancel_event)
        else:
            prompt = PromptBuilder.format_for_cli(messages)
            return self._execute_delegator(
                prompt,
                executor,
                herdr_agent,
                model_name,
                phase_kind=phase_kind,
                artifact_path=artifact_path,
                cancel_event=cancel_event,
            )

    def _execute_api(
        self,
        messages: list[dict[str, str]],
        model_name: str,
        cancel_event: threading.Event | None = None,
    ) -> str:
        if cancel_event is not None and cancel_event.is_set():
            raise InputValidationError("Execution cancelled before API call.")
        with contextlib.redirect_stdout(sys.stderr):
            litellm = _import_litellm()
            try:
                litellm.suppress_debug_info = True
            except AttributeError:
                pass
            try:
                response = litellm.completion(
                    model=model_name,
                    messages=messages,
                    temperature=0.0,
                    timeout=300,
                )
            except Exception as exc:
                raise CompletionError(
                    f"Could not run with model '{model_name}': {exc}"
                ) from exc
        try:
            # Capture usage before content validation: a malformed/empty response
            # can still carry billable token usage. Extraction is best-effort.
            self.last_usage = extract_usage(response)
        except Exception:
            self.last_usage = None
        return self._extract_content(response)

    def _execute_delegator(
        self,
        prompt: str,
        executor: str,
        herdr_agent: str | None,
        model_name: str | None = None,
        phase_kind: str | None = None,
        artifact_path: Any = None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        try:
            if executor == "herdr":
                return self.herdr_delegator.execute(
                    prompt,
                    herdr_agent or "claude-code",
                    phase_kind=phase_kind,
                    artifact_path=artifact_path,
                    cancel_event=cancel_event,
                )
            else:
                try:
                    return self.delegator.execute(
                        prompt,
                        executor,
                        model=model_name,
                        artifact_path=artifact_path,
                        phase_kind=phase_kind,
                    )
                finally:
                    self.last_step_count = getattr(
                        self.delegator, "last_step_count", None
                    )
        except DelegationError as exc:
            raise CompletionError(f"Could not execute with '{executor}': {exc}") from exc

    @staticmethod
    def _extract_content(response: Any) -> str:
        try:
            message = response.choices[0].message
        except (AttributeError, IndexError, TypeError) as exc:
            raise CompletionError("Unexpected response format.") from exc

        content = getattr(message, "content", None)
        reasoning = getattr(message, "reasoning_content", None)

        # Some providers (e.g., NVIDIA NIM Nemotron) return the actual response
        # in reasoning_content instead of content.
        candidate = reasoning if content is None or not content.strip() else content

        if not isinstance(candidate, str) or not candidate.strip():
            raise CompletionError("Empty response or no text content.")
        return candidate