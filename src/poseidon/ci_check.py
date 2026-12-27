"""Offline deterministic CI/PR governance gate (`poseidon ci check`)."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any

from poseidon.checks import (
    ChecksError,
    checks_path_for_spec,
    load_checks,
    verify_checks,
)
from poseidon.status import (
    build_status_error_payload,
    collect_spec_info,
    resolve_confined_spec,
)

CI_EXIT_PASS: int = 0
CI_EXIT_FAIL: int = 1
CI_EXIT_ERROR: int = 2

__all__ = [
    "CI_EXIT_PASS",
    "CI_EXIT_FAIL",
    "CI_EXIT_ERROR",
    "evaluate_ci_check",
    "render_ci_check_json",
]

_STATIC_DISCOVERY_ERRORS: dict[str, str] = {
    "invalid-specs-dir": "specs directory is a symlink or invalid",
    "no-specs-found": "no specs found in workspace",
}


def _error_payload(
    error: str,
    detail: str,
    *,
    allow_drifted_accepted: bool,
) -> tuple[dict[str, Any], int]:
    return (
        {
            "schema_version": 1,
            "ok": False,
            "exit_code": CI_EXIT_ERROR,
            "error": error,
            "detail": detail,
            "allow_drifted_accepted": allow_drifted_accepted,
            "specs": [],
        },
        CI_EXIT_ERROR,
    )


def _evaluate_sidecar(
    entry: Path,
    root: Path,
) -> tuple[str, str | None]:
    checks_path = checks_path_for_spec(entry)
    try:
        mode = os.lstat(checks_path).st_mode
    except FileNotFoundError:
        return "skipped", None
    except OSError:
        return "unavailable", "checks-unavailable"
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        return "unavailable", "checks-unavailable"
    try:
        checks_doc = load_checks(checks_path)
    except ChecksError:
        return "invalid", "checks-invalid"
    results = verify_checks(
        checks_doc,
        root=root,
        spec_path=entry,
        manifest=None,
        include_manifest_check=False,
    )
    if all(item.ok for item in results):
        return "pass", None
    return "fail", "checks-failed"


def _evaluate_entry(
    entry: Path,
    root: Path,
    *,
    allow_drifted_accepted: bool,
) -> dict[str, Any]:
    rel_posix = entry.relative_to(root).as_posix()
    try:
        mode = os.lstat(entry).st_mode
    except OSError:
        return {
            "path": rel_posix,
            "ok": False,
            "status": "unknown",
            "audit_evidence": "missing",
            "drift": "unknown",
            "checks": "skipped",
            "violations": ["symlinked-spec"],
        }
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        return {
            "path": rel_posix,
            "ok": False,
            "status": "unknown",
            "audit_evidence": "missing",
            "drift": "unknown",
            "checks": "skipped",
            "violations": ["symlinked-spec"],
        }

    info = collect_spec_info(entry, root)
    violations: list[str] = []
    if info.status != "certified":
        violations.append("status-not-certified")
    if info.audit_evidence != "ok":
        if info.audit_evidence == "missing":
            violations.append("audit-evidence-missing")
        else:
            violations.append("audit-evidence-invalid")
    allowed_drifts = (
        ("no-drift", "drifted-accepted")
        if allow_drifted_accepted
        else ("no-drift",)
    )
    if info.drift not in allowed_drifts:
        violations.append("drift-not-clean")

    checks_status, checks_violation = _evaluate_sidecar(entry, root)
    if checks_violation is not None:
        violations.append(checks_violation)

    return {
        "path": info.path,
        "ok": len(violations) == 0,
        "status": info.status,
        "audit_evidence": info.audit_evidence,
        "drift": info.drift,
        "checks": checks_status,
        "violations": violations,
    }


def evaluate_ci_check(
    root: Path,
    *,
    spec: str | None = None,
    allow_drifted_accepted: bool = False,
) -> tuple[dict[str, Any], int]:
    """Evaluate Keel Nav governance rules offline across specs in ``root``."""
    resolved_root = root.resolve()

    if spec is not None:
        resolved_spec, error_code = resolve_confined_spec(spec, resolved_root)
        if error_code is not None or resolved_spec is None:
            status_code = error_code or "spec-not-found"
            detail = build_status_error_payload(status_code)["detail"]
            ci_code = (
                "invalid-spec-path"
                if status_code == "spec-outside-workspace"
                else status_code
            )
            return _error_payload(
                ci_code, detail, allow_drifted_accepted=allow_drifted_accepted
            )
        if not resolved_spec.name.endswith(".spec.md"):
            return _error_payload(
                "spec-invalid",
                "spec file must end with .spec.md",
                allow_drifted_accepted=allow_drifted_accepted,
            )
        entries = [resolved_spec]
    else:
        specs_dir = resolved_root / "specs"
        try:
            mode = os.lstat(specs_dir).st_mode
        except FileNotFoundError:
            return _error_payload(
                "no-specs-found",
                _STATIC_DISCOVERY_ERRORS["no-specs-found"],
                allow_drifted_accepted=allow_drifted_accepted,
            )
        except OSError:
            return _error_payload(
                "invalid-specs-dir",
                _STATIC_DISCOVERY_ERRORS["invalid-specs-dir"],
                allow_drifted_accepted=allow_drifted_accepted,
            )
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            return _error_payload(
                "invalid-specs-dir",
                _STATIC_DISCOVERY_ERRORS["invalid-specs-dir"],
                allow_drifted_accepted=allow_drifted_accepted,
            )
        try:
            entries = sorted(
                specs_dir.glob("*.spec.md"),
                key=lambda path: path.name.lower(),
            )
        except OSError:
            return _error_payload(
                "invalid-specs-dir",
                _STATIC_DISCOVERY_ERRORS["invalid-specs-dir"],
                allow_drifted_accepted=allow_drifted_accepted,
            )
        if not entries:
            return _error_payload(
                "no-specs-found",
                _STATIC_DISCOVERY_ERRORS["no-specs-found"],
                allow_drifted_accepted=allow_drifted_accepted,
            )

    spec_results = [
        _evaluate_entry(
            entry,
            resolved_root,
            allow_drifted_accepted=allow_drifted_accepted,
        )
        for entry in entries
    ]
    overall_ok = all(item["ok"] for item in spec_results)
    exit_code = CI_EXIT_PASS if overall_ok else CI_EXIT_FAIL
    payload: dict[str, Any] = {
        "schema_version": 1,
        "ok": overall_ok,
        "exit_code": exit_code,
        "error": None,
        "detail": None,
        "allow_drifted_accepted": allow_drifted_accepted,
        "specs": spec_results,
    }
    return payload, exit_code


def render_ci_check_json(payload: dict[str, Any]) -> str:
    """Render a CI check payload as deterministic JSON plus one trailing newline."""
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
