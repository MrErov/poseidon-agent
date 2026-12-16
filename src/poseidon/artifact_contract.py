"""US-019: pure contract validation for phase artifacts produced by API models."""

from __future__ import annotations

import json
from typing import Any

import yaml

from poseidon.exceptions import ArtifactValidationError
from poseidon.types import _split_frontmatter

_SPEC = "spec"
_GOLDFISH = "goldfish"
_DRIFT = "drift"
_VALIDATED_KINDS = frozenset({_SPEC, _GOLDFISH, _DRIFT})
_VERDICTS = {
    _GOLDFISH: frozenset({"audited", "rejected"}),
    _DRIFT: frozenset({"no-drift", "drifted", "drifted-accepted"}),
}


def _is_tool_envelope(value: Any) -> bool:
    return isinstance(value, dict) and "tool" in value


def _has_tool_envelope(content: str) -> bool:
    candidates = [content]
    candidates.extend(line.strip() for line in content.splitlines() if line.strip())
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if _is_tool_envelope(parsed):
            return True
    return False


def _effective_verdict(frontmatter: dict[str, Any]) -> str | None:
    for key in ("effective_verdict", "verdict"):
        value = frontmatter.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def validate_api_artifact(phase_kind: str, content: str) -> None:
    """Reject responses that are not valid artifacts for the resolved phase kind.

    The function is pure: it only inspects ``content``. Phase kinds other than
    ``spec``, ``goldfish`` and ``drift`` are a deliberate no-op.
    """
    if phase_kind not in _VALIDATED_KINDS:
        return

    trimmed = content.strip()
    if not trimmed:
        raise ArtifactValidationError("empty response")

    parts = _split_frontmatter(trimmed)
    if parts is None:
        if _has_tool_envelope(trimmed):
            raise ArtifactValidationError("tool-call envelope")
        raise ArtifactValidationError("missing frontmatter")

    _, frontmatter_body, _ = parts
    try:
        data = yaml.safe_load(frontmatter_body)
    except yaml.YAMLError as exc:
        raise ArtifactValidationError("invalid frontmatter") from exc
    if not isinstance(data, dict):
        raise ArtifactValidationError("invalid frontmatter")

    if phase_kind == _SPEC:
        status = data.get("status")
        if not isinstance(status, str):
            raise ArtifactValidationError("missing status")
        if status != "draft":
            raise ArtifactValidationError("spec status must be draft")
        if (
            data.get("goldfish_audit") != "pending"
            or data.get("drift_report") != "pending"
        ):
            raise ArtifactValidationError("invalid reset metadata")
        return

    verdict = _effective_verdict(data)
    if verdict is None:
        raise ArtifactValidationError("missing verdict")
    if verdict.lower() not in _VERDICTS[phase_kind]:
        raise ArtifactValidationError(f"invalid verdict: {verdict}")
