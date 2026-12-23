"""Declarative checks sidecar for spec integrity (US-013)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

import yaml

from poseidon.evidence import hash_file, verify_run_manifest
from poseidon.types import SpecStatus, _split_frontmatter

_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_RESERVED_IDS = {"manifest", "checks"}
_MAX_CHECKS = 50
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")
_STATUS_VALUES = {status.value for status in SpecStatus}
_ALLOWED_FIELDS = {
    "phase",
    "phase_id",
    "attempt",
    "executor",
    "model",
    "policy_version",
    "status",
    "error_type",
    "spec_path",
    "config_path",
    "artifact_path",
    "tdd_evidence_path",
    "event_count",
}
_TYPE_KEYS = {
    "file_exists": {"path"},
    "file_hash": {"path", "sha256"},
    "spec_status": {"equals"},
    "manifest_field": {"field", "equals"},
    "manifest_artifact": {"glob"},
}


class ChecksError(ValueError):
    """Raised when a checks sidecar is invalid or unreadable."""


@dataclass(frozen=True)
class CheckResult:
    id: str
    ok: bool
    detail: str


def checks_path_for_spec(spec_path: str | Path) -> Path:
    """Return the sidecar path that is a sibling of a .spec.md file."""
    path = Path(spec_path)
    suffix = ".spec.md"
    if not path.name.endswith(suffix):
        raise ChecksError(f"spec path must end with {suffix}: {spec_path}")
    return path.with_name(path.name[: -len(suffix)] + ".checks.yaml")


def _is_relative_posix(value: Any) -> bool:
    if not isinstance(value, str) or not value or "\x00" in value:
        return False
    if "\\" in value or value.startswith("/") or _DRIVE_PATTERN.match(value):
        return False
    return all(part not in {"", ".", ".."} for part in value.split("/"))


def _check_error(check_id: str, detail: str) -> ChecksError:
    return ChecksError(f"check {check_id}: {detail}")


def _validate_check(check: dict[str, Any], seen: set[str]) -> None:
    check_id = check.get("id")
    if not isinstance(check_id, str) or not _ID_PATTERN.match(check_id):
        raise ChecksError(f"invalid check id: {check_id!r}")
    if check_id in _RESERVED_IDS:
        raise ChecksError(f"reserved check id: {check_id}")
    if check_id in seen:
        raise ChecksError(f"duplicate check id: {check_id}")
    seen.add(check_id)

    check_type = check.get("type")
    if check_type not in _TYPE_KEYS:
        raise ChecksError(f"unknown check type for {check_id}: {check_type!r}")
    allowed = {"id", "type"} | _TYPE_KEYS[check_type]
    unknown = set(check) - allowed
    if unknown:
        raise ChecksError(f"unknown key in check {check_id}: {sorted(unknown)[0]}")
    missing = _TYPE_KEYS[check_type] - set(check)
    if missing:
        raise _check_error(check_id, f"missing key: {sorted(missing)[0]}")

    if check_type in {"file_exists", "file_hash"}:
        if not _is_relative_posix(check["path"]):
            raise _check_error(check_id, f"invalid path: {check['path']!r}")
        if check_type == "file_hash":
            value = check["sha256"]
            if not isinstance(value, str) or not _SHA256_PATTERN.match(value):
                raise _check_error(check_id, "sha256 must be 64 lowercase hex chars")
    elif check_type == "spec_status":
        if check["equals"] not in _STATUS_VALUES:
            raise _check_error(check_id, f"invalid equals: {check['equals']!r}")
    elif check_type == "manifest_field":
        if check["field"] not in _ALLOWED_FIELDS:
            raise _check_error(check_id, f"invalid field: {check['field']!r}")
        equals = check["equals"]
        if not (equals is None or isinstance(equals, (str, int, bool))):
            raise _check_error(check_id, f"invalid equals type: {type(equals).__name__}")
    elif check_type == "manifest_artifact":
        glob = check["glob"]
        if not isinstance(glob, str) or not glob:
            raise _check_error(check_id, "glob must be a non-empty string")


def load_checks(path: str | Path) -> dict[str, Any]:
    """Read and validate a schema-v1 checks document."""
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ChecksError(f"cannot read checks file {path}: {exc}") from exc
    try:
        document = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ChecksError(f"invalid YAML in {path}: {exc}") from exc
    if not isinstance(document, dict):
        raise ChecksError("checks document must be a mapping")
    unknown = set(document) - {"schema_version", "checks"}
    if unknown:
        raise ChecksError(f"unknown top-level key: {sorted(unknown)[0]}")
    if document.get("schema_version") != 1:
        raise ChecksError(f"schema_version must be 1: {document.get('schema_version')!r}")
    checks = document.get("checks")
    if not isinstance(checks, list):
        raise ChecksError("checks must be a list")
    if not 1 <= len(checks) <= _MAX_CHECKS:
        raise ChecksError(f"checks must contain 1..{_MAX_CHECKS} entries")
    seen: set[str] = set()
    for check in checks:
        if not isinstance(check, dict):
            raise ChecksError("each check must be a mapping")
        _validate_check(check, seen)
    return document


def _confine(root: Path, value: str) -> tuple[Path, bool]:
    target = root.joinpath(*value.split("/")).resolve(strict=False)
    return target, target.is_relative_to(root)


def _confine_spec(root: Path, spec_path: Path) -> tuple[Path, bool]:
    target = spec_path if spec_path.is_absolute() else root / spec_path
    target = target.resolve(strict=False)
    return target, target.is_relative_to(root)


def _display(value: Any) -> str:
    return "<missing>" if value is _MISSING else str(value)


_MISSING = object()


def _evaluate_file(check: dict[str, Any], root: Path) -> CheckResult:
    check_id = check["id"]
    value = check["path"]
    if not _is_relative_posix(value):
        return CheckResult(check_id, False, f"unsafe path: {check_id}")
    target, inside = _confine(root, value)
    if not inside:
        return CheckResult(check_id, False, f"unsafe path: {check_id}")
    if not target.is_file():
        return CheckResult(check_id, False, f"missing file: {value}")
    if check["type"] == "file_exists":
        return CheckResult(check_id, True, "ok")
    digest = hash_file(target)
    if digest is None:
        return CheckResult(check_id, False, f"missing file: {value}")
    if digest != check["sha256"]:
        return CheckResult(check_id, False, f"hash mismatch: {value}")
    return CheckResult(check_id, True, "ok")


def _evaluate_spec_status(check: dict[str, Any], root: Path, spec_path: Path) -> CheckResult:
    check_id = check["id"]
    target, inside = _confine_spec(root, spec_path)
    if not inside:
        return CheckResult(check_id, False, f"unsafe path: {check_id}")
    try:
        content = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return CheckResult(check_id, False, "invalid spec frontmatter")
    parts = _split_frontmatter(content)
    if parts is None:
        return CheckResult(check_id, False, "invalid spec frontmatter")
    try:
        data = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError:
        return CheckResult(check_id, False, "invalid spec frontmatter")
    if not isinstance(data, dict):
        return CheckResult(check_id, False, "invalid spec frontmatter")
    status = data.get("status")
    if not isinstance(status, str):
        return CheckResult(check_id, False, "invalid spec frontmatter")
    expected = check["equals"]
    if status == expected:
        return CheckResult(check_id, True, "ok")
    return CheckResult(check_id, False, f"expected {expected}, got {status}")


def _evaluate_manifest_field(check: dict[str, Any], manifest: dict[str, Any] | None) -> CheckResult:
    check_id = check["id"]
    if manifest is None:
        return CheckResult(check_id, False, "manifest not provided")
    expected = check["equals"]
    actual = manifest.get(check["field"], _MISSING)
    if actual is not _MISSING and type(actual) is type(expected) and actual == expected:
        return CheckResult(check_id, True, "ok")
    return CheckResult(check_id, False, f"expected {_display(expected)}, got {_display(actual)}")


def _evaluate_manifest_artifact(
    check: dict[str, Any], manifest: dict[str, Any] | None
) -> CheckResult:
    check_id = check["id"]
    if manifest is None:
        return CheckResult(check_id, False, "manifest not provided")
    artifact = manifest.get("artifact_path")
    if not isinstance(artifact, str) or not fnmatchcase(artifact, check["glob"]):
        return CheckResult(check_id, False, f"artifact does not match {check['glob']}")
    return CheckResult(check_id, True, "ok")


def _evaluate(
    check: dict[str, Any],
    root: Path,
    spec_path: Path,
    manifest: dict[str, Any] | None,
) -> CheckResult:
    check_type = check["type"]
    if check_type in {"file_exists", "file_hash"}:
        return _evaluate_file(check, root)
    if check_type == "spec_status":
        return _evaluate_spec_status(check, root, spec_path)
    if check_type == "manifest_field":
        return _evaluate_manifest_field(check, manifest)
    return _evaluate_manifest_artifact(check, manifest)


def _unsafe_manifest_field(manifest: dict[str, Any]) -> str | None:
    for field in ("spec_path", "config_path", "artifact_path", "tdd_evidence_path"):
        value = manifest.get(field)
        if isinstance(value, str) and not _is_relative_posix(value):
            return field
    return None


def _verify(
    checks: dict[str, Any],
    *,
    root: Path,
    spec_path: Path,
    manifest: dict[str, Any] | None,
    events: Iterable[dict[str, Any]] | None,
    include_manifest_check: bool = True,
) -> list[CheckResult]:
    root = root.resolve()
    results = [
        _evaluate(check, root, spec_path, manifest) for check in checks["checks"]
    ]
    if manifest is not None and include_manifest_check:
        unsafe = _unsafe_manifest_field(manifest)
        if unsafe is not None:
            problems = [f"unsafe manifest path: {unsafe}"]
        else:
            problems = verify_run_manifest(manifest, root=root, events=events)
        if problems:
            results.append(CheckResult("manifest", False, "; ".join(problems)))
    return results


def verify_checks(
    checks: dict[str, Any],
    *,
    root: Path,
    spec_path: Path,
    manifest: dict[str, Any] | None = None,
    events: Iterable[dict[str, Any]] | None = None,
    include_manifest_check: bool = True,
) -> list[CheckResult]:
    """Evaluate every check in sidecar order; never raises."""
    try:
        return _verify(
            checks,
            root=Path(root),
            spec_path=Path(spec_path),
            manifest=manifest,
            events=events,
            include_manifest_check=include_manifest_check,
        )
    except Exception as exc:  # noqa: BLE001 - the contract is "never raises"
        return [CheckResult("checks", False, str(exc))]
