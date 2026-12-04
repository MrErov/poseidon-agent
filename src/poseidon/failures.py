"""Detection of fatal provider failures in delegated CLI output."""

from __future__ import annotations

import re
from collections.abc import Iterable

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")

#: Unrecoverable provider failures. A run that prints one of these will never
#: produce a report, so the executor is killed instead of being waited on.
DEFAULT_FATAL_MARKERS: tuple[str, ...] = (
    "AI_APICallError",
    "Free usage limit",
    "Usage limit reached",
    "insufficient_quota",
    "billing_hard_limit",
    "invalid_api_key",
    "401 Unauthorized",
    "402 Payment Required",
    "model_not_found",
    "No such model",
    "unknown model",
)

_MAX_SNIPPET = 240


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences from terminal output."""
    return _ANSI_ESCAPE.sub("", text)


def find_fatal_error(
    text: str, markers: Iterable[str] | None = None
) -> str | None:
    """Return the first line reporting a fatal failure, or ``None``.

    The comparison is case-insensitive because providers change the casing of
    their error messages between releases.
    """
    if not text:
        return None
    selected = tuple(markers) if markers is not None else DEFAULT_FATAL_MARKERS
    if not selected:
        return None
    needles = [marker.lower() for marker in selected if marker]
    for line in strip_ansi(text).splitlines():
        lowered = line.lower()
        if any(needle in lowered for needle in needles):
            snippet = line.strip()
            if len(snippet) > _MAX_SNIPPET:
                return snippet[:_MAX_SNIPPET] + "…"
            return snippet
    return None
