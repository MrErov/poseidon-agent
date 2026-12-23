"""Deterministic SHA-256 evidence manifests for Poseidón runs (US-012)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from poseidon.utils import get_working_dir

_ZERO_HEAD = "0" * 64
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_CHUNK_SIZE = 1024 * 1024

_REQUIRED_CONTEXT = (
    ("run_id", str),
    ("phase_id", str),
    ("attempt", int),
    ("executor", str),
    ("model", str),
    ("policy_version", str),
)

_OPTIONAL_PATHS = ("spec_path", "config_path", "artifact_path", "tdd_evidence_path")
_OPTIONAL_HASHES = (
    "spec_input_hash",
    "spec_hash",
    "config_hash",
    "artifact_hash",
    "tdd_evidence_hash",
)
_OVERRIDE_KEYS = (
    "decision",
    "actor",
    "reason",
    "spec_path",
    "spec_hash",
    "audit_rounds",
    "limit",
    "created_at",
)
_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def hash_file(path: str | Path | None) -> str | None:
    """Return the SHA-256 of a regular file, or ``None`` for anything else.

    Symlinks to regular files are followed; directories, broken links,
    non-regular files and any ``OSError`` yield ``None``. Never raises.
    """
    if path is None:
        return None
    try:
        file_path = Path(path)
        if not file_path.is_file():
            return None
        digest = hashlib.sha256()
        with file_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except (OSError, TypeError, ValueError):
        return None


def hash_event_chain(events: Iterable[dict[str, Any]]) -> tuple[int, str]:
    """Return ``(count, head)`` for an ordered list of journal events."""
    count = 0
    head = _ZERO_HEAD
    for entry in events:
        canonical = json.dumps(
            entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        head = hashlib.sha256((head + canonical).encode("utf-8")).hexdigest()
        count += 1
    return count, head


def _require_context(run_context: Any) -> None:
    if not isinstance(run_context, dict):
        raise ValueError("run_context must be a mapping")
    for key, expected in _REQUIRED_CONTEXT:
        if key not in run_context:
            raise ValueError(f"missing run-context key: {key}")
        value = run_context[key]
        if expected is int:
            if type(value) is not int:
                raise ValueError(f"invalid type for run-context key: {key}")
        elif not isinstance(value, expected):
            raise ValueError(f"invalid type for run-context key: {key}")


def _require_str(name: str, value: Any) -> None:
    if not isinstance(value, str):
        raise ValueError(f"invalid type for {name}")


def _optional(value: Any, name: str, expected: type) -> None:
    if value is not None and not isinstance(value, expected):
        raise ValueError(f"invalid type for {name}")


def _override_field_problem(values: dict[str, Any]) -> str | None:
    """Return the first invalid override field in contractual order."""
    if values.get("decision") != "override_audit_limit":
        return "decision"
    for name in ("actor", "reason"):
        value = values.get(name)
        if not isinstance(value, str) or not value.strip():
            return name

    spec_path = values.get("spec_path")
    if (
        not isinstance(spec_path, str)
        or not spec_path
        or spec_path.startswith("/")
        or "\\" in spec_path
        or _DRIVE_RE.match(spec_path)
        or ".." in spec_path.split("/")
    ):
        return "spec_path"
    spec_hash = values.get("spec_hash")
    if not isinstance(spec_hash, str) or not _HEX64_RE.fullmatch(spec_hash):
        return "spec_hash"

    audit_rounds = values.get("audit_rounds")
    if type(audit_rounds) is not int or audit_rounds < 0:
        return "audit_rounds"
    limit = values.get("limit")
    if type(limit) is not int or limit <= 0:
        return "limit"
    if audit_rounds < limit:
        return "audit_rounds"

    created_at = values.get("created_at")
    if not isinstance(created_at, str) or not _TIMESTAMP_RE.fullmatch(created_at):
        return "created_at"
    try:
        datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return "created_at"
    return None


def build_human_override(
    *,
    actor: str,
    reason: str,
    spec_path: str,
    spec_hash: str,
    audit_rounds: int,
    limit: int,
    created_at: str | None = None,
) -> dict[str, Any]:
    """Build a validated provenance record for one audit-limit bypass."""
    if created_at is None:
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    values = {
        "decision": "override_audit_limit",
        "actor": actor.strip() if isinstance(actor, str) else actor,
        "reason": reason.strip() if isinstance(reason, str) else reason,
        "spec_path": spec_path,
        "spec_hash": spec_hash,
        "audit_rounds": audit_rounds,
        "limit": limit,
        "created_at": created_at,
    }
    field = _override_field_problem(values)
    if field is not None:
        raise ValueError(f"invalid human_override field: {field}")
    return values


def _human_override_problem(manifest: dict[str, Any]) -> str | None:
    """Return one deterministic provenance problem, or ``None`` when valid."""
    if "human_override" not in manifest or manifest["human_override"] is None:
        return None
    override = manifest["human_override"]
    if not isinstance(override, dict):
        return "human_override: must be an object or null"
    if set(override) - set(_OVERRIDE_KEYS):
        return "human_override: unexpected fields"
    for key in _OVERRIDE_KEYS:
        if key not in override:
            return f"human_override: invalid {key}"
    field = _override_field_problem(override)
    if field is not None:
        return f"human_override: invalid {field}"
    if manifest.get("phase_id") != "1b":
        return "human_override: requires phase_id 1b"
    spec_input_hash = manifest.get("spec_input_hash")
    if not isinstance(spec_input_hash, str) or not _HEX64_RE.fullmatch(spec_input_hash):
        return "human_override: requires spec_input_hash"
    if override["spec_path"] != manifest.get("spec_path"):
        return "human_override: spec_path mismatch"
    if override["spec_hash"] != spec_input_hash:
        return "human_override: spec_hash mismatch"
    return None


def build_run_manifest(
    *,
    phase: str,
    run_context: dict[str, Any],
    outcome: dict[str, Any],
    spec_path: str | None,
    spec_input_hash: str | None,
    spec_hash: str | None,
    config_path: str | None,
    config_hash: str | None,
    artifact_path: str | None,
    artifact_hash: str | None,
    event_count: int,
    events_hash: str,
    created_at: str | None = None,
    human_override: dict[str, Any] | None = None,
    tdd_evidence_path: str | None = None,
    tdd_evidence_hash: str | None = None,
) -> dict[str, Any]:
    """Build a pure schema-v1 manifest from explicit, already-hashed inputs."""
    _require_context(run_context)
    _require_str("phase", phase)

    if not isinstance(outcome, dict):
        raise ValueError("outcome must be a mapping")
    if "status" not in outcome or "error_type" not in outcome:
        raise ValueError("outcome requires status and error_type")
    _require_str("outcome.status", outcome["status"])
    _optional(outcome["error_type"], "outcome.error_type", str)

    for name, value in (
        ("spec_path", spec_path),
        ("spec_input_hash", spec_input_hash),
        ("spec_hash", spec_hash),
        ("config_path", config_path),
        ("config_hash", config_hash),
        ("artifact_path", artifact_path),
        ("artifact_hash", artifact_hash),
        ("tdd_evidence_path", tdd_evidence_path),
        ("tdd_evidence_hash", tdd_evidence_hash),
    ):
        _optional(value, name, str)
    if type(event_count) is not int or event_count < 0:
        raise ValueError("invalid type for event_count")
    _require_str("events_hash", events_hash)
    _optional(created_at, "created_at", str)
    _optional(human_override, "human_override", dict)

    if created_at is None:
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "schema_version": 1,
        "kind": "run_evidence",
        "hash_algorithm": "sha256",
        "run_id": run_context["run_id"],
        "phase": phase,
        "phase_id": run_context["phase_id"],
        "attempt": run_context["attempt"],
        "executor": run_context["executor"],
        "model": run_context["model"],
        "policy_version": run_context["policy_version"],
        "status": outcome["status"],
        "error_type": outcome["error_type"],
        "spec_path": spec_path,
        "spec_input_hash": spec_input_hash,
        "spec_hash": spec_hash,
        "config_path": config_path,
        "config_hash": config_hash,
        "artifact_path": artifact_path,
        "artifact_hash": artifact_hash,
        "event_count": event_count,
        "events_hash": events_hash,
        "created_at": created_at,
        "human_override": human_override,
        "tdd_evidence_path": tdd_evidence_path,
        "tdd_evidence_hash": tdd_evidence_hash,
    }


def write_run_manifest(
    manifest: dict[str, Any], evidence_dir: Path | None = None
) -> Path:
    """Atomically write ``<run_id>.json`` under the evidence directory."""
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a mapping")
    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
        raise ValueError("invalid run_id for evidence manifest")

    directory = (
        Path(evidence_dir)
        if evidence_dir is not None
        else get_working_dir() / ".poseidon" / "evidence"
    )
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{run_id}.json"

    file_descriptor, temp_name = tempfile.mkstemp(
        dir=directory, prefix=f".{run_id}.", suffix=".tmp"
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(
                manifest, handle, ensure_ascii=False, sort_keys=True, indent=2
            )
            handle.write("\n")
        os.replace(temp_path, target)
    except BaseException:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise
    return target


def _invalid(reason: str) -> list[str]:
    return [f"invalid manifest: {reason}"]


def _structural_problem(manifest: Any) -> str | None:
    if not isinstance(manifest, dict):
        return "manifest must be a mapping"
    version = manifest.get("schema_version")
    if type(version) is not int or version != 1:
        return "unsupported schema_version"
    if manifest.get("kind") != "run_evidence":
        return "unexpected kind"
    if manifest.get("hash_algorithm") != "sha256":
        return "unsupported hash_algorithm"

    required_strings = (
        "run_id",
        "phase",
        "phase_id",
        "executor",
        "model",
        "policy_version",
        "status",
    )
    for field in required_strings:
        value = manifest.get(field)
        if not isinstance(value, str):
            return f"missing or invalid field: {field}"
    if type(manifest.get("attempt")) is not int:
        return "missing or invalid field: attempt"
    if manifest.get("error_type") is not None and not isinstance(
        manifest.get("error_type"), str
    ):
        return "missing or invalid field: error_type"
    if type(manifest.get("event_count")) is not int or manifest["event_count"] < 0:
        return "missing or invalid field: event_count"
    for field in _OPTIONAL_PATHS:
        if manifest.get(field) is not None and not isinstance(manifest.get(field), str):
            return f"missing or invalid field: {field}"
    for field in (*_OPTIONAL_HASHES, "events_hash"):
        value = manifest.get(field)
        if value is None and field != "events_hash":
            continue
        if not isinstance(value, str) or not _HEX64_RE.fullmatch(value):
            return f"missing or invalid field: {field}"
    if not isinstance(manifest.get("created_at"), str):
        return "missing or invalid field: created_at"
    for name in ("spec", "config", "artifact", "tdd_evidence"):
        if (
            manifest.get(f"{name}_path") is None
            and manifest.get(f"{name}_hash") is not None
        ):
            return f"{name} hash without path"
    return None


def _safe_relative_posix(value: str) -> Path | None:
    if (
        not value
        or "\x00" in value
        or "\\" in value
        or value.startswith("/")
        or _DRIVE_RE.match(value) is not None
    ):
        return None
    segments = value.split("/")
    if any(segment in {"", ".", ".."} for segment in segments):
        return None
    return Path(*segments)


def _resolve_confined(base_resolved: Path, value: str) -> Path | None:
    rel = _safe_relative_posix(value)
    if rel is None:
        return None
    try:
        resolved = (base_resolved / rel).resolve()
        if not resolved.is_relative_to(base_resolved):
            return None
    except (OSError, RuntimeError, ValueError):
        return None
    return resolved


def verify_run_manifest(
    manifest: dict[str, Any],
    *,
    root: Path = Path("."),
    events: Iterable[dict[str, Any]] | None = None,
    historical: bool = False,
) -> list[str]:
    """Return content problems for a manifest; never raises.

    ``historical=True`` omits only the four content ``hash mismatch``
    results for spec/config/artifact/tdd_evidence; every other problem is
    unchanged.
    """
    try:
        problem = _structural_problem(manifest)
        if problem is not None:
            return _invalid(problem)
        override_problem = _human_override_problem(manifest)
        if override_problem is not None:
            return [override_problem]

        problems: list[str] = []
        base_resolved = Path(root).resolve()
        for name in ("spec", "config", "artifact", "tdd_evidence"):
            path = manifest.get(f"{name}_path")
            expected = manifest.get(f"{name}_hash")
            if path is None:
                continue
            file_path = _resolve_confined(base_resolved, path)
            if file_path is None:
                problems.append(f"invalid manifest: unsafe path: {name}")
                continue
            if not file_path.is_file():
                problems.append(f"missing file: {path}")
                continue
            if expected is None:
                problems.append(f"missing hash: {name}")
                continue
            if hash_file(file_path) != expected and not historical:
                problems.append(f"hash mismatch: {name}")

        if events is not None:
            try:
                count, head = hash_event_chain(events)
            except Exception:
                return problems + ["invalid events: could not hash event chain"]
            if count != manifest["event_count"]:
                problems.append(
                    f"event count mismatch: expected {manifest['event_count']}, "
                    f"got {count}"
                )
            if head != manifest["events_hash"]:
                problems.append("event chain head mismatch")
        return problems
    except Exception as exc:  # Contract: verification never raises.
        return _invalid(f"unexpected error: {exc}")


def historical_changes(
    manifest: dict[str, Any], *, root: Path = Path(".")
) -> list[str]:
    """Return mutable inputs whose content differs, in fixed order; never raises."""
    try:
        if not isinstance(manifest, dict):
            return []
        base_resolved = Path(root).resolve()
        changed: list[str] = []
        for name in ("spec", "config", "artifact", "tdd_evidence"):
            path = manifest.get(f"{name}_path")
            expected = manifest.get(f"{name}_hash")
            if not isinstance(path, str):
                continue
            if not isinstance(expected, str) or not _HEX64_RE.fullmatch(expected):
                continue
            file_path = _resolve_confined(base_resolved, path)
            if file_path is None or not file_path.is_file():
                continue
            if hash_file(file_path) != expected:
                changed.append(name)
        return changed
    except Exception:  # Contract: listing never raises.
        return []


__all__ = [
    "build_human_override",
    "build_run_manifest",
    "hash_event_chain",
    "hash_file",
    "historical_changes",
    "verify_run_manifest",
    "write_run_manifest",
]
