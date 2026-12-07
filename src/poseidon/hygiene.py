"""Local artifact hygiene: audit retention and scratch-file cleanup.

Poseidón keeps only the latest Goldfish audit for a spec in ``specs/``.
Older rounds are local history and live under ``.poseidon/archive/`` so they
never accumulate as untracked files in the repository.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

AUDIT_GLOB = "*.audit.*.md"
SCRATCH_GLOBS = ("test_*.py", ".audit-context-*.md")


@dataclass(frozen=True)
class Move:
    """A file that should move from a repository path to the local archive."""

    source: Path
    destination: Path
    reason: str


def archive_root(working_dir: Path) -> Path:
    """Return the gitignored archive root for local-only artifacts."""
    return working_dir / ".poseidon" / "archive"


def audit_round(path: Path) -> int:
    """Return the numeric round encoded in ``<stem>.audit.<round>.md``."""
    try:
        return int(path.name.rsplit(".audit.", 1)[1].removesuffix(".md"))
    except (IndexError, ValueError):
        return -1


def audit_groups(specs_dir: Path) -> dict[str, list[Path]]:
    """Group audit files by their spec stem."""
    groups: dict[str, list[Path]] = {}
    if not specs_dir.is_dir():
        return groups
    for path in sorted(specs_dir.glob(AUDIT_GLOB)):
        if not path.is_file():
            continue
        stem = path.name.split(".audit.", 1)[0]
        groups.setdefault(stem, []).append(path)
    for files in groups.values():
        files.sort(key=lambda path: (audit_round(path), path.name))
    return groups


def latest_audit(files: list[Path]) -> Path:
    """Return the highest-round audit, breaking ties by filename."""
    return max(files, key=lambda path: (audit_round(path), path.name))


def plan_audit_archive(specs_dir: Path) -> list[Move]:
    """Plan moving every audit except the latest one for each spec."""
    archive = archive_root(specs_dir.parent) / "specs"
    moves: list[Move] = []
    for files in audit_groups(specs_dir).values():
        if len(files) <= 1:
            continue
        keep = latest_audit(files)
        for path in files:
            if path != keep:
                moves.append(
                    Move(
                        source=path,
                        destination=archive / path.name,
                        reason=f"superseded by {keep.name}",
                    )
                )
    return moves


def plan_retention(specs_dir: Path, spec_name: str, keep: Path) -> list[Move]:
    """Plan moving older rounds of one spec after a new audit is written."""
    archive = archive_root(specs_dir.parent) / "specs"
    moves: list[Move] = []
    if not specs_dir.is_dir():
        return moves
    for path in sorted(specs_dir.glob(f"{spec_name}.audit.*.md")):
        if path == keep or not path.is_file():
            continue
        moves.append(
            Move(
                source=path,
                destination=archive / path.name,
                reason=f"superseded by {keep.name}",
            )
        )
    return moves


def scratch_files(working_dir: Path) -> list[Path]:
    """Return known agent scratch files that must not live in the repo root."""
    found: list[Path] = []
    for pattern in SCRATCH_GLOBS:
        found.extend(
            path for path in sorted(working_dir.glob(pattern)) if path.is_file()
        )
    return sorted(set(found))


def plan_scratch_archive(working_dir: Path) -> list[Move]:
    """Plan moving root scratch files into the local archive."""
    archive = archive_root(working_dir) / "scratch"
    return [
        Move(source=path, destination=archive / path.name, reason="scratch file")
        for path in scratch_files(working_dir)
    ]


def _unique_destination(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(1, 1000):
        candidate = path.with_name(f"{path.stem}.{index}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise OSError(f"Could not find a free archive name for {path}")


def apply_moves(moves: list[Move]) -> list[Move]:
    """Move files to their archive destinations, returning what was moved."""
    applied: list[Move] = []
    for move in moves:
        move.destination.parent.mkdir(parents=True, exist_ok=True)
        destination = _unique_destination(move.destination)
        shutil.move(str(move.source), str(destination))
        applied.append(
            Move(source=move.source, destination=destination, reason=move.reason)
        )
    return applied
