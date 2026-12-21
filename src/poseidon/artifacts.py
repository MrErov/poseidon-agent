"""Helpers for artifacts owned by the executor that produced them."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from poseidon.artifact_contract import validate_artifact
from poseidon.exceptions import ArtifactValidationError, DelegationError
from poseidon.types import _split_frontmatter

_ARTIFACT_KINDS = ("audit", "drift", "observation", "spec")
_FINDING_KEYS = ("findings_blocking", "findings_warning", "findings_info")
# File timestamps and the wall clock do not agree to the millisecond, so a
# file written right after the run started can look slightly older.
_MTIME_TOLERANCE_SECONDS = 2.0


def artifact_prefix(name: str) -> str:
    """Return the file-name prefix shared by every round of an artifact."""
    for kind in _ARTIFACT_KINDS:
        marker = f".{kind}."
        if marker in name:
            return name.split(marker, 1)[0] + marker
    return name


def round_for_path(path: Path) -> int:
    """Return the round number encoded in an artifact file name."""
    match = re.search(r"\.(?:audit|drift)\.(\d+)\.md$", path.name)
    return int(match.group(1)) if match else -1


def find_artifact_candidates(expected: Path) -> list[Path]:
    """Return sibling artifacts of the same kind, newest round first."""
    prefix = artifact_prefix(expected.name)
    try:
        entries = list(expected.parent.glob(f"{prefix}*.md"))
    except OSError:
        return []
    candidates = [path for path in entries if path.is_file() and path != expected]
    return sorted(
        candidates,
        key=lambda path: (round_for_path(path), path.stat().st_mtime),
        reverse=True,
    )


def validate_artifact_content(
    path: Path, content: str, phase_kind: str | None
) -> dict[str, Any]:
    """Validate the frontmatter of an owned artifact.

    Returns the metadata Poseidon needs (audit round and findings). Raises
    ``DelegationError`` when the artifact cannot be trusted.
    """
    if phase_kind in {"spec", "goldfish", "drift", "tdd"}:
        try:
            validate_artifact(phase_kind, content)
        except ArtifactValidationError as exc:
            raise DelegationError(f"Artifact {path} is invalid: {exc}") from exc

    parts = _split_frontmatter(content)
    if parts is None:
        raise DelegationError(f"Artifact {path} has no frontmatter.")
    try:
        metadata = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        raise DelegationError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(metadata, dict):
        raise DelegationError(f"Artifact {path} has invalid metadata.")

    info: dict[str, Any] = {}
    if phase_kind in {"goldfish", "drift"}:
        verdict = metadata.get("effective_verdict")
        if not isinstance(verdict, str) or not verdict.strip():
            verdict = metadata.get("verdict")
        if not isinstance(verdict, str) or not verdict.strip():
            raise DelegationError(
                f"Artifact {path} is missing frontmatter effective_verdict."
            )
        if phase_kind == "goldfish":
            expected_round = round_for_path(path)
            if metadata.get("audit_round") != expected_round:
                raise DelegationError(f"Artifact {path} has incoherent audit_round.")
            info["audit_round"] = expected_round
        info["findings"] = {key: metadata.get(key) for key in _FINDING_KEYS}
    return info


def was_written_since(path: Path, since: float) -> bool:
    """Return whether ``path`` exists and was modified at or after ``since``."""
    try:
        return path.stat().st_mtime >= since - _MTIME_TOLERANCE_SECONDS
    except OSError:
        return False


def read_owned_artifact(
    expected: Path,
    phase_kind: str | None,
    *,
    modified_since: float | None = None,
) -> tuple[Path, str, dict[str, Any]] | None:
    """Read the artifact the executor wrote, if there is a trustworthy one.

    ``modified_since`` (a POSIX timestamp) discards files that were already on
    disk before the run started, so a stale report is never adopted as the
    result of the current run.
    """
    candidates = [expected, *find_artifact_candidates(expected)]
    for path in candidates:
        try:
            stats = path.stat()
            content = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if (
            modified_since is not None
            and stats.st_mtime < modified_since - _MTIME_TOLERANCE_SECONDS
        ):
            continue
        try:
            info = validate_artifact_content(path, content, phase_kind)
        except DelegationError:
            continue
        return path, content, info
    return None
