"""Poseidon workspace snapshots — local, content-addressed, offline (US-016)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from poseidon.exceptions import PoseidonError

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MANIFEST_VERSION = 1
SNAPSHOT_DIR_NAME = "snapshots"
MANIFEST_FILE = "manifest.json"
FILES_DIR = "files"

# Excluded directory components (at any depth, case-sensitive)
EXCLUDED_DIRS = {
    ".git",
    ".poseidon",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
}

# Excluded file names (at any depth, exact match or prefix)
EXCLUDED_FILE_PREFIXES = (".env",)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SnapshotRef:
    """Immutable reference to a stored snapshot."""

    snapshot_id: str
    sources: tuple[str, ...]
    file_count: int
    total_bytes: int


@dataclass(frozen=True)
class FileChange:
    """Single file difference between snapshot and current state."""

    path: str
    status: str  # "added" | "deleted" | "modified"
    old_sha256: str | None
    new_sha256: str | None


@dataclass(frozen=True)
class RollbackOperation:
    """One explicitly selected rollback action (US-017)."""

    path: str
    action: Literal["restore", "recreate", "delete"]
    current_sha256: str | None
    target_sha256: str | None


@dataclass(frozen=True)
class RollbackPlan:
    """A fully validated, selectively applicable rollback plan."""

    snapshot_id: str
    operations: tuple[RollbackOperation, ...]
    applied: bool


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_excluded_dir(name: str) -> bool:
    return name in EXCLUDED_DIRS


def _is_excluded_file(name: str) -> bool:
    return name == ".env" or name.startswith(".env.")


def _normalize_posix(path: Path) -> str:
    return path.as_posix()


def _symlink_component(root: Path, source: str) -> str | None:
    """Return the first symlink component of source under root, if any."""
    current = root
    parts: list[str] = []
    for part in Path(source).parts:
        current = current / part
        parts.append(part)
        if current.is_symlink():
            return _normalize_posix(Path(*parts))
    return None


def _validate_source(root: Path, source: str) -> Path:
    """Validate and resolve a source string to an absolute Path inside root."""
    if not source or source == "." or ".." in Path(source).parts or "\\" in source:
        raise PoseidonError(f"invalid source: {source}")
    root_resolved = root.resolve()
    if _symlink_component(root_resolved, source) is not None:
        raise PoseidonError(f"symlink: {source}")
    src_path = (root_resolved / source).resolve()
    if not src_path.is_relative_to(root_resolved):
        raise PoseidonError(f"invalid source: {source}")
    if not src_path.exists():
        raise PoseidonError(f"invalid source: {source}")
    # Explicitly requested excluded source is an error
    if src_path.is_dir() and _is_excluded_dir(src_path.name):
        raise PoseidonError(f"excluded source: {source}")
    if src_path.is_file() and _is_excluded_file(src_path.name):
        raise PoseidonError(f"excluded source: {source}")
    return src_path


def _scan_sources(
    root: Path, sources: Sequence[str], *, is_create: bool
) -> dict[str, dict[str, Any]]:
    """
    Scan validated sources and return mapping of relative POSIX path ->
    dict with keys 'path' (absolute Path), 'size' (int), 'sha256' (str).
    Applies exclusions and symlink checks.
    """
    root_resolved = root.resolve()
    results: dict[str, dict[str, Any]] = {}

    for source in sources:
        # Explicit invalid source patterns
        if not source or source == "." or ".." in Path(source).parts or "\\" in source:
            if is_create:
                raise PoseidonError(f"invalid source: {source}")
            continue
        if _symlink_component(root_resolved, source) is not None:
            raise PoseidonError(f"symlink: {source}")
        src_path = (root_resolved / source).resolve()
        if not src_path.is_relative_to(root_resolved):
            if is_create:
                raise PoseidonError(f"invalid source: {source}")
            continue
        if not src_path.exists():
            if is_create:
                raise PoseidonError(f"invalid source: {source}")
            # In diff mode, missing saved source is valid (treated as deleted)
            continue
        # Explicitly requested excluded source is an error
        if src_path.is_dir() and _is_excluded_dir(src_path.name):
            if is_create:
                raise PoseidonError(f"excluded source: {source}")
            # In diff, excluded directories in saved sources are skipped
            continue
        if src_path.is_file() and _is_excluded_file(src_path.name):
            if is_create:
                raise PoseidonError(f"excluded source: {source}")
            continue
        rel_base = src_path.relative_to(root_resolved)
        base_posix = _normalize_posix(rel_base)

        if src_path.is_file():
            if _is_excluded_file(src_path.name):
                raise PoseidonError(f"excluded source: {source}")
            data = src_path.read_bytes()
            results[base_posix] = {
                "path": src_path,
                "size": len(data),
                "sha256": _sha256_bytes(data),
            }
        else:
            # Directory: walk with exclusions
            for dirpath, dirnames, filenames in os.walk(src_path):
                # Prune excluded directories in-place
                dirnames[:] = [d for d in dirnames if not _is_excluded_dir(d)]

                # Check for symlinks in current directory
                for name in list(dirnames) + filenames:
                    full = Path(dirpath) / name
                    if full.is_symlink():
                        rel = _normalize_posix(full.relative_to(root_resolved))
                        raise PoseidonError(f"symlink: {rel}")

                for name in filenames:
                    if _is_excluded_file(name):
                        continue
                    full = Path(dirpath) / name
                    if full.is_symlink():
                        rel = _normalize_posix(full.relative_to(root_resolved))
                        raise PoseidonError(f"symlink: {rel}")
                    data = full.read_bytes()
                    rel = _normalize_posix(full.relative_to(root_resolved))
                    results[rel] = {"path": full, "size": len(data), "sha256": _sha256_bytes(data)}

    return results


def _build_manifest(sources: list[str], files: dict[str, dict[str, Any]]) -> bytes:
    """Return canonical manifest bytes (UTF-8, NFC, sorted keys)."""
    manifest = {
        "version": MANIFEST_VERSION,
        "sources": sorted(sources),
        "files": {k: {"sha256": v["sha256"], "size": v["size"]} for k, v in sorted(files.items())},
    }
    # Normalize strings to NFC before encoding
    def normalize(obj):
        if isinstance(obj, str):
            return unicodedata.normalize("NFC", obj)
        if isinstance(obj, dict):
            return {normalize(k): normalize(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [normalize(v) for v in obj]
        return obj

    manifest = normalize(manifest)
    return json.dumps(
        manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _read_manifest(snap_dir: Path) -> dict[str, Any]:
    """Read and validate manifest, raising PoseidonError on any problem."""
    try:
        data = json.loads((snap_dir / MANIFEST_FILE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PoseidonError("manifest: invalid schema") from e

    if not isinstance(data, dict):
        raise PoseidonError("manifest: invalid schema")
    if data.get("version") != MANIFEST_VERSION:
        raise PoseidonError("manifest: invalid schema")
    if not isinstance(data.get("sources"), list) or not all(
        isinstance(s, str) for s in data["sources"]
    ):
        raise PoseidonError("manifest: invalid schema")
    files = data.get("files")
    if not isinstance(files, dict):
        raise PoseidonError("manifest: invalid schema")
    for _path, info in files.items():
        if not isinstance(info, dict) or set(info.keys()) != {"sha256", "size"}:
            raise PoseidonError("manifest: invalid schema")
        if not isinstance(info["sha256"], str) or len(info["sha256"]) != 64:
            raise PoseidonError("manifest: invalid schema")
        if not isinstance(info["size"], int) or info["size"] < 0:
            raise PoseidonError("manifest: invalid schema")
    return data


def _validate_snapshot_id(snapshot_id: str) -> None:
    if len(snapshot_id) != 64 or not all(c in "0123456789abcdef" for c in snapshot_id):
        raise PoseidonError("invalid snapshot id")


def _snapshot_dir(root: Path, snapshot_id: str) -> Path:
    _validate_snapshot_id(snapshot_id)
    return root / ".poseidon" / SNAPSHOT_DIR_NAME / snapshot_id


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_snapshot(root: Path, sources: Sequence[str]) -> SnapshotRef:
    """Create or reuse a content-addressed snapshot of the given sources."""
    root = root.resolve()
    snap_root = root / ".poseidon" / SNAPSHOT_DIR_NAME
    snap_root.mkdir(parents=True, exist_ok=True)

    # Validate and scan sources
    validated = []
    for src in sources:
        validated.append(src)
    validated = sorted(set(validated))

    file_map = _scan_sources(root, validated, is_create=True)

    # Build manifest and compute ID
    manifest_bytes = _build_manifest(validated, file_map)
    snapshot_id = _sha256_bytes(manifest_bytes)

    snap_dir = snap_root / snapshot_id
    files_dir = snap_dir / FILES_DIR

    # If ID exists, validate and reuse; otherwise create atomically
    if snap_dir.exists():
        # Validate existing storage
        try:
            existing_manifest = _read_manifest(snap_dir)
            # Verify every stored file
            for rel, info in existing_manifest["files"].items():
                stored = files_dir / rel
                if not stored.exists():
                    raise PoseidonError(f"snapshot corrupt: {rel}")
                if stored.stat().st_size != info["size"]:
                    raise PoseidonError(f"snapshot corrupt: {rel}")
                if _sha256_file(stored) != info["sha256"]:
                    raise PoseidonError(f"snapshot corrupt: {rel}")
            # Valid — reuse
            return SnapshotRef(
                snapshot_id=snapshot_id,
                sources=tuple(existing_manifest["sources"]),
                file_count=len(existing_manifest["files"]),
                total_bytes=sum(v["size"] for v in existing_manifest["files"].values()),
            )
        except PoseidonError:
            # Corrupt — do not overwrite; propagate error
            raise

    # Atomic creation via temp sibling directory
    with tempfile.TemporaryDirectory(dir=snap_root, prefix=f".tmp-{snapshot_id}-") as tmp:
        tmp_path = Path(tmp)
        tmp_files = tmp_path / FILES_DIR
        tmp_files.mkdir(parents=True)

        # Copy files
        for rel, info in file_map.items():
            src_path = info["path"]
            dest = tmp_files / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dest)

        # Write manifest
        (tmp_path / MANIFEST_FILE).write_bytes(manifest_bytes)

        # Atomic rename
        try:
            tmp_path.rename(snap_dir)
        except OSError as e:
            raise PoseidonError(f"failed to create snapshot: {e}") from e

    return SnapshotRef(
        snapshot_id=snapshot_id,
        sources=tuple(validated),
        file_count=len(file_map),
        total_bytes=sum(v["size"] for v in file_map.values()),
    )


def list_snapshots(root: Path) -> list[SnapshotRef]:
    """List all valid snapshots, sorted by full ID."""
    root = root.resolve()
    snap_root = root / ".poseidon" / SNAPSHOT_DIR_NAME
    if not snap_root.exists():
        return []

    refs: list[SnapshotRef] = []
    for entry in sorted(snap_root.iterdir()):
        if not entry.is_dir():
            continue
        if len(entry.name) != 64 or not all(c in "0123456789abcdef" for c in entry.name):
            continue
        try:
            manifest = _read_manifest(entry)
            refs.append(
                SnapshotRef(
                    snapshot_id=entry.name,
                    sources=tuple(manifest["sources"]),
                    file_count=len(manifest["files"]),
                    total_bytes=sum(v["size"] for v in manifest["files"].values()),
                )
            )
        except PoseidonError as e:
            if str(e) == "manifest: invalid schema":
                raise
            # Other errors shouldn't happen from _read_manifest
            raise
    return refs


def diff_snapshot(root: Path, snapshot_id: str) -> list[FileChange]:
    """Compare current workspace state against a stored snapshot."""
    root = root.resolve()
    snap_dir = _snapshot_dir(root, snapshot_id)

    if not snap_dir.exists():
        raise PoseidonError(f"snapshot not found: {snapshot_id}")

    manifest = _read_manifest(snap_dir)
    files_dir = snap_dir / FILES_DIR

    # Verify stored files integrity
    for rel, info in manifest["files"].items():
        stored = files_dir / rel
        if not stored.exists():
            raise PoseidonError(f"snapshot corrupt: {rel}")
        if stored.stat().st_size != info["size"]:
            raise PoseidonError(f"snapshot corrupt: {rel}")
        if _sha256_file(stored) != info["sha256"]:
            raise PoseidonError(f"snapshot corrupt: {rel}")

    # Scan current sources with same exclusions
    current_map = _scan_sources(root, manifest["sources"], is_create=False)

    changes: list[FileChange] = []
    snapshot_paths = set(manifest["files"].keys())
    current_paths = set(current_map.keys())
    all_paths = sorted(snapshot_paths | current_paths)

    for rel in all_paths:
        in_snap = rel in snapshot_paths
        in_curr = rel in current_paths

        if in_snap and not in_curr:
            # Deleted
            changes.append(
                FileChange(
                    path=rel,
                    status="deleted",
                    old_sha256=manifest["files"][rel]["sha256"],
                    new_sha256=None,
                )
            )
        elif not in_snap and in_curr:
            # Added
            changes.append(
                FileChange(
                    path=rel,
                    status="added",
                    old_sha256=None,
                    new_sha256=current_map[rel]["sha256"],
                )
            )
        elif in_snap and in_curr:
            # Possibly modified
            old_sha = manifest["files"][rel]["sha256"]
            new_sha = current_map[rel]["sha256"]
            if old_sha != new_sha:
                changes.append(
                    FileChange(
                        path=rel,
                        status="modified",
                        old_sha256=old_sha,
                        new_sha256=new_sha,
                    )
                )
            # else: unchanged, omitted
    return changes


def _is_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def render_snapshot_diff(
    root: Path, snapshot_id: str, *, content: bool = False
) -> str:
    """Render a deterministic text diff report."""
    root = root.resolve()
    changes = diff_snapshot(root, snapshot_id)

    lines: list[str] = []

    if not changes:
        lines.append("no changes")
        lines.append("added=0 deleted=0 modified=0")
        return "\n".join(lines) + "\n"

    # Status lines
    for c in changes:
        lines.append(f"{c.status.upper()} {c.path}")

    counts = {"added": 0, "deleted": 0, "modified": 0}
    for c in changes:
        counts[c.status] += 1
    lines.append(
        f"added={counts['added']} deleted={counts['deleted']} modified={counts['modified']}"
    )

    if content:
        import difflib

        snap_dir = _snapshot_dir(root, snapshot_id)
        files_dir = snap_dir / FILES_DIR
        _read_manifest(snap_dir)

        for c in changes:
            rel = c.path
            if c.status == "added":
                old_content = b""
                new_content = (root / rel).read_bytes()
            elif c.status == "deleted":
                old_content = (files_dir / rel).read_bytes()
                new_content = b""
            else:  # modified
                old_content = (files_dir / rel).read_bytes()
                new_content = (root / rel).read_bytes()

            # Determine if both sides decode as UTF-8 (for modified) or the
            # relevant side (for added/deleted)
            if c.status == "added":
                text_ok = _is_utf8(new_content)
            elif c.status == "deleted":
                text_ok = _is_utf8(old_content)
            else:
                text_ok = _is_utf8(old_content) and _is_utf8(new_content)

            if not text_ok:
                lines.append(f"BINARY {rel}")
                continue

            old_lines = old_content.decode("utf-8").splitlines(keepends=True)
            new_lines = new_content.decode("utf-8").splitlines(keepends=True)
            diff = difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
            )
            lines.extend(diff)

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Selective rollback (US-017)
# ---------------------------------------------------------------------------


def _rollback_root(root: Path) -> Path:
    """Resolve and validate the rollback workspace root."""
    try:
        resolved = root.resolve()
    except OSError as exc:
        raise PoseidonError("invalid root") from exc
    if not resolved.is_dir():
        raise PoseidonError("invalid root")
    return resolved


def _validate_rollback_path(root: Path, path: str) -> None:
    """Validate one raw selection before any diff or deduplication."""
    parts = Path(path).parts if path else ()
    invalid = (
        not path
        or path == "."
        or "\\" in path
        or Path(path).is_absolute()
        or path.startswith("/")
        or any(part in {".", ".."} for part in parts)
        or any(char in path for char in "*?[]")
        or any(part in EXCLUDED_DIRS for part in parts)
        or _is_excluded_file(Path(path).name)
    )
    if invalid:
        raise PoseidonError(f"invalid path: {path}")
    candidate = root / path
    if candidate.exists() and candidate.is_dir():
        raise PoseidonError(f"invalid path: {path}")


def _validate_rollback_parent(root: Path, destination: Path, action: str) -> None:
    """Reject unsafe/mismatched destination ancestors before any write."""
    parent = destination.parent
    while True:
        if parent != root and root not in parent.parents:
            raise PoseidonError(f"stale rollback: {destination.relative_to(root).as_posix()}")
        if parent.exists() or parent.is_symlink():
            if parent.is_symlink() or not parent.is_dir():
                raise PoseidonError(
                    f"stale rollback: {destination.relative_to(root).as_posix()}"
                )
        elif action != "recreate":
            raise PoseidonError(f"stale rollback: {destination.relative_to(root).as_posix()}")
        if parent == root:
            return
        parent = parent.parent


def plan_rollback(
    root: Path, snapshot_id: str, paths: Sequence[str]
) -> RollbackPlan:
    """Build a deterministic plan for exactly selected changed files."""
    root = _rollback_root(root)
    if not paths:
        raise PoseidonError("invalid rollback paths")
    for path in paths:
        _validate_rollback_path(root, path)

    changes = {change.path: change for change in diff_snapshot(root, snapshot_id)}
    operations: list[RollbackOperation] = []
    for path in sorted(set(paths)):
        change = changes.get(path)
        if change is None:
            raise PoseidonError(f"not changed: {path}")
        if change.status == "modified":
            action = "restore"
        elif change.status == "deleted":
            action = "recreate"
        else:
            action = "delete"
        operations.append(
            RollbackOperation(
                path=path,
                action=action,
                current_sha256=change.new_sha256,
                target_sha256=(
                    change.old_sha256 if action != "delete" else None
                ),
            )
        )
    return RollbackPlan(snapshot_id, tuple(operations), False)


def apply_rollback(root: Path, plan: RollbackPlan) -> RollbackPlan:
    """Apply a plan after revalidating every operation before the first write."""
    root = _rollback_root(root)
    if plan.applied:
        raise PoseidonError("already applied")
    if not plan.operations:
        raise PoseidonError("invalid rollback paths")

    # This revalidates the manifest, all stored bytes and current source state.
    current = {
        change.path: change
        for change in diff_snapshot(root, plan.snapshot_id)
    }
    expected_actions = {
        "modified": "restore",
        "deleted": "recreate",
        "added": "delete",
    }
    for operation in plan.operations:
        path = operation.path
        _validate_rollback_path(root, path)
        change = current.get(path)
        expected_action = expected_actions.get(change.status) if change else None
        expected_target = (
            change.old_sha256
            if change is not None and expected_action != "delete"
            else None
        )
        if (
            change is None
            or operation.action != expected_action
            or operation.current_sha256 != change.new_sha256
            or operation.target_sha256 != expected_target
        ):
            raise PoseidonError(f"stale rollback: {path}")
        _validate_rollback_parent(root, root / path, operation.action)

    files_dir = _snapshot_dir(root, plan.snapshot_id) / FILES_DIR
    for operation in plan.operations:
        destination = root / operation.path
        temporary: str | None = None
        try:
            if operation.action == "recreate":
                destination.parent.mkdir(parents=True, exist_ok=True)
            if operation.action in {"restore", "recreate"}:
                data = (files_dir / operation.path).read_bytes()
                fd, temporary = tempfile.mkstemp(
                    dir=destination.parent,
                    prefix=f".{destination.name}.rollback-",
                )
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                os.replace(temporary, destination)
                temporary = None
            else:
                os.unlink(destination)
        except OSError as exc:
            raise PoseidonError(f"rollback failed: {operation.path}") from exc
        finally:
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass

    return RollbackPlan(plan.snapshot_id, plan.operations, True)


# ---------------------------------------------------------------------------
# CLI command registration (imported by main.py)
# ---------------------------------------------------------------------------

__all__ = [
    "SnapshotRef",
    "FileChange",
    "RollbackOperation",
    "RollbackPlan",
    "create_snapshot",
    "list_snapshots",
    "diff_snapshot",
    "render_snapshot_diff",
    "plan_rollback",
    "apply_rollback",
]