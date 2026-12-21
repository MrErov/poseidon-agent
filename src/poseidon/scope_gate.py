"""US-029: opt-in write scope gate with post-hoc workspace snapshot detection."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from poseidon.exceptions import InputValidationError
from poseidon.snapshots import EXCLUDED_DIRS, create_snapshot, diff_snapshot
from poseidon.types import _split_frontmatter

_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
_DRIVE_PREFIX_PATTERN = re.compile(r"^[A-Za-z]:")


@dataclass(frozen=True)
class ScopeChange:
    """One workspace path changed between the pre-phase snapshot and now."""

    path: str
    status: str
    allowed: bool
    ignored: bool


@dataclass(frozen=True)
class ScopeEvaluation:
    """Result of comparing the workspace against a pre-phase snapshot."""

    snapshot_id: str
    allowed: tuple[str, ...]
    ignored: tuple[str, ...]
    changes: tuple[ScopeChange, ...]
    violations: tuple[str, ...]


def is_valid_scope_pattern(pattern: Any) -> bool:
    """Return whether ``pattern`` is a safe relative POSIX glob pattern."""
    if not isinstance(pattern, str) or not pattern:
        return False
    if "\\" in pattern:
        return False
    if pattern.startswith("/") or _DRIVE_PREFIX_PATTERN.match(pattern):
        return False
    parts = pattern.split("/")
    return all(part not in {"", ".", ".."} for part in parts)


def parse_write_scope(spec_path: Path) -> list[str]:
    """Read and validate the optional ``write_scope`` list from a spec."""
    path = Path(spec_path)
    if not path.is_file():
        return []
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise InputValidationError(
            f"invalid write_scope: could not read {path}: {exc}"
        ) from exc

    parts = _split_frontmatter(content)
    if parts is None:
        raise InputValidationError("invalid write_scope: missing frontmatter")
    try:
        data = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        raise InputValidationError(
            f"invalid write_scope: invalid frontmatter: {exc}"
        ) from exc
    if not isinstance(data, dict):
        raise InputValidationError(
            "invalid write_scope: frontmatter must be a mapping"
        )
    if "write_scope" not in data or data["write_scope"] is None:
        return []

    raw = data["write_scope"]
    if not isinstance(raw, list):
        raise InputValidationError(
            "invalid write_scope: expected a list of relative POSIX glob patterns"
        )
    patterns: list[str] = []
    for item in raw:
        if not is_valid_scope_pattern(item):
            raise InputValidationError(
                "invalid write_scope: pattern "
                f"{item!r} must be a relative POSIX glob without empty, "
                "'.' or '..' segments"
            )
        patterns.append(item)
    return patterns


def _relative_artifact(artifact_path: Path | None, root: Path) -> str | None:
    if artifact_path is None:
        return None
    root_resolved = root.resolve()
    candidate = (
        artifact_path
        if artifact_path.is_absolute()
        else root_resolved / artifact_path
    )
    try:
        resolved = candidate.resolve()
        relative = resolved.relative_to(root_resolved).as_posix()
    except (OSError, ValueError):
        return None
    return relative or None


def builtin_scope(
    phase_kind: str, artifact_path: Path | None, root: Path
) -> set[str]:
    """Return the built-in allowed patterns for one phase kind."""
    patterns: set[str] = set()
    if phase_kind == "context":
        patterns.add("docs/context/**")
    elif phase_kind in {"tdd", "odd"}:
        patterns.update({"tests/**", "src/**"})
    elif phase_kind not in {"spec", "goldfish", "drift"}:
        return set()

    if phase_kind in {"spec", "goldfish", "tdd", "odd", "drift"}:
        relative = _relative_artifact(artifact_path, root)
        if relative is not None:
            patterns.add(relative)
    return patterns


def _top_level_entries(root: Path) -> list[Path]:
    entries: list[Path] = []
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        name = entry.name
        if name in EXCLUDED_DIRS or name.startswith(".env"):
            continue
        if entry.is_symlink():
            continue
        entries.append(entry)
    return entries


def snapshot_workspace(root: Path) -> str:
    """Create a US-016 snapshot of the workspace and return its id."""
    root = Path(root).resolve()
    top_level = _top_level_entries(root)
    has_top_level_symlink = any(
        entry.is_symlink() for entry in root.iterdir()
    )
    if has_top_level_symlink:
        # Exclude symlinks from the snapshot sources. US-016 rejects any
        # symlink encountered during a directory scan.
        sources = [entry.name for entry in top_level]
    else:
        # Scanning the workspace root keeps future top-level entries visible
        # to diff_snapshot, which US-017 rollback needs for added violations.
        sources = ["./"]
    return create_snapshot(root, sources).snapshot_id


def evaluate_scope(
    root: Path,
    snapshot_id: str,
    *,
    allowed: Iterable[str],
    ignored: Iterable[str],
) -> ScopeEvaluation:
    """Compare the workspace against ``snapshot_id`` and flag violations."""
    allowed_patterns = tuple(sorted(set(allowed)))
    ignored_patterns = tuple(sorted(set(ignored)))
    changes = sorted(
        diff_snapshot(Path(root).resolve(), snapshot_id),
        key=lambda change: change.path,
    )
    scope_changes = tuple(
        ScopeChange(
            path=change.path,
            status=change.status,
            allowed=any(
                fnmatch.fnmatchcase(change.path, pattern)
                for pattern in allowed_patterns
            ),
            ignored=any(
                fnmatch.fnmatchcase(change.path, pattern)
                for pattern in ignored_patterns
            ),
        )
        for change in changes
    )
    violations = tuple(
        sorted(
            change.path
            for change in scope_changes
            if not change.allowed and not change.ignored
        )
    )
    return ScopeEvaluation(
        snapshot_id=snapshot_id,
        allowed=allowed_patterns,
        ignored=ignored_patterns,
        changes=scope_changes,
        violations=violations,
    )


def write_scope_report(
    root: Path,
    *,
    run_id: str,
    phase: str,
    phase_kind: str,
    mode: str,
    evaluation: ScopeEvaluation,
) -> str:
    """Write the scope-gate JSON report atomically and return its relative path."""
    if not isinstance(run_id, str) or not _RUN_ID_PATTERN.fullmatch(run_id):
        raise InputValidationError(f"invalid run_id: {run_id!r}")

    report_dir = Path(root) / ".poseidon" / "scope-gate"
    report_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "kind": "scope-gate",
        "run_id": run_id,
        "phase": phase,
        "phase_kind": phase_kind,
        "mode": mode,
        "snapshot_id": evaluation.snapshot_id,
        "allowed": list(evaluation.allowed),
        "ignored": list(evaluation.ignored),
        "changes": [
            {
                "path": change.path,
                "status": change.status,
                "allowed": change.allowed,
                "ignored": change.ignored,
            }
            for change in evaluation.changes
        ],
        "violations": list(evaluation.violations),
    }

    filename = f"{run_id}.json"
    fd = -1
    temp_path: Path | None = None
    try:
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{run_id}.", suffix=".tmp", dir=report_dir
        )
        temp_path = Path(temp_name)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            fd = -1
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_path, report_dir / filename)
        temp_path = None
    except Exception:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
    return f".poseidon/scope-gate/{filename}"
