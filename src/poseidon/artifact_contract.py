"""US-019: pure contract validation for phase artifacts produced by API models."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any

import yaml

from poseidon.exceptions import ArtifactValidationError
from poseidon.goldfish_contract import validate_goldfish_report
from poseidon.types import _split_frontmatter

_SPEC = "spec"
_GOLDFISH = "goldfish"
_DRIFT = "drift"
_TDD = "tdd"
_VALIDATED_KINDS = frozenset({_SPEC, _GOLDFISH, _DRIFT, _TDD})
_TIMESTAMP_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_VERDICTS = {
    _GOLDFISH: frozenset({"audited", "rejected"}),
    _DRIFT: frozenset(
        {"no-drift", "drifted", "drifted-accepted", "observation-blocked"}
    ),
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


def _validate_tdd(frontmatter: dict[str, Any]) -> None:
    phase = frontmatter.get("phase")
    if not isinstance(phase, str):
        raise ArtifactValidationError("missing phase")
    if phase != _TDD:
        raise ArtifactValidationError("phase must be tdd")

    test_plan = frontmatter.get("test_plan")
    if not isinstance(test_plan, str):
        raise ArtifactValidationError("missing test_plan")
    if not test_plan.strip():
        raise ArtifactValidationError("empty test_plan")

    tests = frontmatter.get("tests")
    if not isinstance(tests, list):
        raise ArtifactValidationError("missing tests")
    if not tests:
        raise ArtifactValidationError("empty tests")
    for entry in tests:
        if not isinstance(entry, dict):
            raise ArtifactValidationError("invalid test entry")
        name = entry.get("name")
        path = entry.get("path")
        if (
            not isinstance(name, str)
            or not name.strip()
            or not isinstance(path, str)
            or not path.strip()
        ):
            raise ArtifactValidationError("invalid test entry")

    if frontmatter.get("passed") is not True:
        raise ArtifactValidationError("tests not passed")

    timestamp = frontmatter.get("timestamp")
    if not isinstance(timestamp, str):
        raise ArtifactValidationError("missing timestamp")
    if not _TIMESTAMP_PATTERN.fullmatch(timestamp):
        raise ArtifactValidationError("invalid timestamp")
    try:
        datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise ArtifactValidationError("invalid timestamp") from exc


def validate_artifact(phase_kind: str, content: str) -> None:
    """Reject responses that are not valid artifacts for the resolved phase kind.

    The function is pure: it only inspects ``content``. Phase kinds other than
    ``spec``, ``goldfish``, ``drift`` and ``tdd`` are a deliberate no-op.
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

    if phase_kind == _TDD:
        _validate_tdd(data)
        return

    verdict = _effective_verdict(data)
    if verdict is None:
        raise ArtifactValidationError("missing verdict")
    if verdict.lower() not in _VERDICTS[phase_kind]:
        raise ArtifactValidationError(f"invalid verdict: {verdict}")


validate_api_artifact = validate_artifact


def validate_phase_artifact(
    phase_kind: str,
    content: str,
    *,
    spec_id: str = "",
    spec_version: str = "",
    audit_round: int = -1,
    today: date | None = None,
) -> None:
    """Validate a phase artifact with its base contract and kind-specific rules."""
    validate_artifact(phase_kind, content)
    if phase_kind == _GOLDFISH:
        validate_goldfish_report(
            content,
            spec_id=spec_id,
            spec_version=spec_version,
            audit_round=audit_round,
            today=today or date.today(),
        )
