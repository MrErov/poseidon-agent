"""Local, read-only data collection for ``poseidon status`` (US-006).

This module intentionally has no core, model or OpenTelemetry imports. All
metadata is read as recorded on disk; no audit, drift or phase is recomputed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from poseidon.exceptions import PoseidonError
from poseidon.spec_state_machine import SpecStateMachine


@dataclass(frozen=True)
class SpecInfo:
    """Recorded status metadata for one spec."""

    path: str
    status: str
    audit_rounds: int
    drift: str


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
    try:
        candidate = (root / relative).resolve()
        if not candidate.is_relative_to(root):
            return "invalid-path"
    except (OSError, RuntimeError):
        return "invalid-path"
    if not candidate.is_file():
        return "missing-report"

    report_fields = _read_fields(state_machine, candidate)
    if report_fields is None:
        return "unknown"
    return (
        report_fields.get("effective_verdict")
        or report_fields.get("verdict")
        or "unknown"
    )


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

    spec_name = spec_path.name[: -len(".spec.md")]
    audit_rounds = _audit_round_count(root, spec_name)
    if unreadable:
        drift = "unknown"
    else:
        fields = _read_fields(state_machine, spec_path)
        drift = (
            _drift_verdict(fields, root, state_machine)
            if fields is not None
            else "pending"
        )

    try:
        display_path = spec_path.relative_to(root).as_posix()
    except ValueError:
        display_path = spec_path.as_posix()
    return SpecInfo(
        path=display_path,
        status=status,
        audit_rounds=audit_rounds,
        drift=drift,
    )


__all__ = [
    "ObservabilityStatus",
    "SpecInfo",
    "collect_spec_info",
    "observability_status",
]
