"""Local, read-only data collection for ``poseidon status`` (US-006/US-032).

This module intentionally has no core, model or OpenTelemetry imports. All
metadata is read as recorded on disk; only audit evidence validity is checked
via the existing read-only validator (US-032).
"""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Mapping
from dataclasses import InitVar, dataclass
from pathlib import Path
from typing import Any, Literal

from poseidon.exceptions import GateError, PoseidonError
from poseidon.goldfish_contract import has_observation_section
from poseidon.spec_state_machine import SpecStateMachine, verify_audit_evidence

SCHEMA_VERSION = 1
MAX_AUDIT_ROUNDS = 3
_EVIDENCE_REQUIRED_STATUSES = frozenset(
    {"audited", "approved", "implemented", "observed", "certified"}
)
_STATIC_ERROR_DETAILS: dict[str, str] = {
    "config-invalid": "invalid config.yaml",
    "spec-not-found": "spec not found or not a regular file",
    "spec-outside-workspace": "spec path is outside workspace",
}
_AUDIT_REPORT_NOT_FOUND = (
    "GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: "
    "goldfish audit report not found"
)


@dataclass(frozen=True)
class SpecInfo:
    """Recorded status metadata for one spec."""

    path: str
    status: str
    audit_rounds: int
    drift: str
    audit_evidence: Literal["ok", "missing", "invalid"]
    has_observation: InitVar[bool] = True

    def __post_init__(self, has_observation: bool = True) -> None:
        if self.audit_evidence not in {"ok", "missing", "invalid"}:
            raise ValueError("invalid audit_evidence")
        object.__setattr__(self, "has_observation", bool(has_observation))


@dataclass(frozen=True)
class ObservabilityStatus:
    """Enabled/disabled observability flags; endpoint values are excluded."""

    jsonl: bool
    traces: bool
    metrics: bool


def observability_status(environ: Mapping[str, str]) -> ObservabilityStatus:
    """Return flags using the exact semantics of the runtime exporters."""
    return ObservabilityStatus(
        jsonl=environ.get("POSEIDON_LOG_JSON") == "1",
        traces=bool(environ.get("POSEIDON_OTLP_ENDPOINT")),
        metrics=bool(environ.get("POSEIDON_OTLP_METRICS_ENDPOINT")),
    )


def _read_fields(
    state_machine: SpecStateMachine, path: Path
) -> dict[str, str] | None:
    try:
        return state_machine.read_frontmatter_fields(path)
    except (PoseidonError, OSError, AttributeError):
        return None


def _audit_round_count(root: Path, spec_name: str) -> int:
    locations = (
        root / "specs",
        root / ".poseidon" / "archive" / "specs",
    )
    return sum(
        len(list(location.glob(f"{spec_name}.audit.*.md")))
        for location in locations
    )


def _drift_verdict(
    fields: dict[str, str],
    root: Path,
    state_machine: SpecStateMachine,
) -> str:
    recorded = fields.get("drift_report", "").strip()
    if not recorded or recorded.lower() in {"pending", "none"}:
        return "pending"

    relative = Path(recorded)
    if relative.is_absolute() or ".." in relative.parts:
        return "invalid-path"
    cursor = root
    for part in relative.parts:
        if part in {"", "."}:
            continue
        cursor = cursor / part
        try:
            mode = os.lstat(cursor).st_mode
        except FileNotFoundError:
            return "missing-report"
        except OSError:
            return "invalid-path"
        if stat.S_ISLNK(mode):
            return "invalid-path"
    try:
        final_mode = os.lstat(cursor).st_mode
    except FileNotFoundError:
        return "missing-report"
    except OSError:
        return "invalid-path"
    if stat.S_ISLNK(final_mode) or not stat.S_ISREG(final_mode):
        return "missing-report"
    try:
        candidate = cursor.resolve()
        if not candidate.is_relative_to(root):
            return "invalid-path"
    except (OSError, RuntimeError):
        return "invalid-path"

    report_fields = _read_fields(state_machine, candidate)
    if report_fields is None:
        return "unknown"
    return (
        report_fields.get("effective_verdict")
        or report_fields.get("verdict")
        or "unknown"
    )


def _audit_evidence(
    spec_path: Path, root: Path
) -> Literal["ok", "missing", "invalid"]:
    try:
        verify_audit_evidence(spec_path, root=root)
    except Exception as exc:
        if isinstance(exc, GateError) and str(exc) == _AUDIT_REPORT_NOT_FOUND:
            return "missing"
        return "invalid"
    return "ok"


def collect_spec_info(spec_path: Path, root: Path) -> SpecInfo:
    """Collect one spec's recorded metadata without any side effects."""
    root = root.resolve()
    state_machine = SpecStateMachine()
    try:
        status = state_machine.read_status(spec_path).value
        unreadable = False
    except (PoseidonError, OSError):
        status = "unknown"
        unreadable = True

    spec_name = (
        spec_path.name[: -len(".spec.md")]
        if spec_path.name.endswith(".spec.md")
        else spec_path.stem
    )
    audit_rounds = _audit_round_count(root, spec_name)
    if unreadable:
        drift = "unknown"
        has_observation = True
    else:
        fields = _read_fields(state_machine, spec_path)
        drift = (
            _drift_verdict(fields, root, state_machine)
            if fields is not None
            else "pending"
        )
        try:
            has_observation = has_observation_section(
                spec_path.read_text(encoding="utf-8")
            )
        except (OSError, UnicodeError):
            has_observation = True
    audit_evidence = _audit_evidence(spec_path, root)

    try:
        display_path = spec_path.relative_to(root).as_posix()
    except ValueError:
        display_path = spec_path.as_posix()
    return SpecInfo(
        path=display_path,
        status=status,
        audit_rounds=audit_rounds,
        drift=drift,
        audit_evidence=audit_evidence,
        has_observation=has_observation,
    )


def resolve_confined_spec(
    spec_arg: str, root: Path
) -> tuple[Path | None, str | None]:
    """Resolve an explicit ``--spec`` inside ``root`` without following symlinks."""
    if not spec_arg or not spec_arg.strip():
        return None, "spec-not-found"

    root_resolved = root.resolve()
    raw = Path(spec_arg)
    candidate = raw if raw.is_absolute() else root_resolved / raw
    try:
        resolved = candidate.resolve()
    except (OSError, RuntimeError):
        return None, "spec-outside-workspace"
    if not resolved.is_relative_to(root_resolved):
        return None, "spec-outside-workspace"

    if raw.is_absolute():
        try:
            rel_parts = raw.relative_to(root_resolved).parts
        except ValueError:
            try:
                rel_parts = raw.relative_to(root).parts
            except ValueError:
                rel_parts = resolved.relative_to(root_resolved).parts
    else:
        rel_parts = raw.parts

    cursor = root_resolved
    for part in rel_parts:
        if part in {"", "."}:
            continue
        if part == "..":
            cursor = cursor.parent
            if not cursor.is_relative_to(root_resolved):
                return None, "spec-outside-workspace"
            continue
        cursor = cursor / part
        if cursor.is_symlink():
            return None, "spec-not-found"

    try:
        mode = os.lstat(cursor).st_mode
    except OSError:
        return None, "spec-not-found"
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        return None, "spec-not-found"
    return cursor, None


def spec_status_entry(info: SpecInfo) -> dict[str, Any]:
    """Derive deterministic harness status fields from one ``SpecInfo``."""
    status = info.status
    evidence = info.audit_evidence
    rounds = info.audit_rounds

    if status in {"unknown", "certified"}:
        next_action = "none"
    elif status == "draft":
        next_action = "run:1b"
    elif status in {"audited", "approved", "implemented", "observed"} and evidence != "ok":
        next_action = "run:1b"
    elif status in {"audited", "approved"}:
        next_action = "run:2"
    elif status == "implemented":
        next_action = "run:3" if info.has_observation else "run:4"
    elif status == "observed":
        next_action = "run:4"
    else:
        next_action = "none"

    blockers: list[str] = []
    if status == "unknown":
        blockers.append("spec-unreadable")
    elif status in _EVIDENCE_REQUIRED_STATUSES and evidence != "ok":
        blockers.append(
            "audit-evidence-missing"
            if evidence == "missing"
            else "audit-evidence-invalid"
        )
    if next_action == "run:1b" and rounds >= MAX_AUDIT_ROUNDS:
        blockers.append("audit-limit-reached")
    blockers.sort()

    gate = "blocked" if blockers else "pass"
    requires_navigator_approval = (
        (status == "audited" and evidence == "ok")
        or (next_action == "run:1b" and rounds >= MAX_AUDIT_ROUNDS)
    )
    return {
        "audit_evidence": evidence,
        "audit_rounds": rounds,
        "blockers": blockers,
        "drift": info.drift,
        "gate": gate,
        "max_audit_rounds": MAX_AUDIT_ROUNDS,
        "next_action": next_action,
        "path": info.path,
        "requires_navigator_approval": requires_navigator_approval,
        "status": status,
    }


def build_status_payload(
    *,
    default_role: str,
    observability: ObservabilityStatus,
    phases: list[dict[str, Any]],
    specs: list[SpecInfo],
) -> dict[str, Any]:
    """Build the schema-v1 ``poseidon status --json`` payload."""
    entries = sorted(
        (spec_status_entry(info) for info in specs),
        key=lambda item: item["path"],
    )
    return {
        "default_role": default_role,
        "observability": {
            "jsonl": observability.jsonl,
            "metrics": observability.metrics,
            "traces": observability.traces,
        },
        "ok": True,
        "phases": list(phases),
        "schema_version": SCHEMA_VERSION,
        "specs": entries,
    }


def build_status_error_payload(error: str) -> dict[str, Any]:
    """Build a schema-v1 ``poseidon status --json`` error payload."""
    detail = _STATIC_ERROR_DETAILS[error]
    return {
        "detail": detail,
        "error": error,
        "ok": False,
        "schema_version": SCHEMA_VERSION,
    }


def render_status_json(payload: dict[str, Any]) -> str:
    """Render a status payload as deterministic JSON plus one trailing newline."""
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


__all__ = [
    "MAX_AUDIT_ROUNDS",
    "ObservabilityStatus",
    "SCHEMA_VERSION",
    "SpecInfo",
    "build_status_error_payload",
    "build_status_payload",
    "collect_spec_info",
    "observability_status",
    "render_status_json",
    "resolve_confined_spec",
    "spec_status_entry",
]
