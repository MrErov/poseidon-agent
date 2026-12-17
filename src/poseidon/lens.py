"""Read-only run journal replay and live tail for Poseidon (US-018)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poseidon.checks import (
    ChecksError,
    checks_path_for_spec,
    load_checks,
    verify_checks,
)
from poseidon.evidence import historical_changes, verify_run_manifest
from poseidon.exceptions import PoseidonError
from poseidon.utils import validate_event

JOURNAL_RELATIVE = Path(".poseidon") / "logs" / "poseidon.log.jsonl"
EVIDENCE_RELATIVE = Path(".poseidon") / "evidence"
_SPEC_PATH_PATTERN = re.compile(r"^[A-Za-z0-9._/-]+$")
_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


def journal_path(root: str | Path) -> Path:
    """Return the journal path for a workspace root without creating it."""
    return Path(root) / JOURNAL_RELATIVE


def _parse_line(line: str, run_id: str | None) -> dict[str, Any] | None:
    if not validate_event(line):
        return None
    try:
        event = json.loads(line)
    except (TypeError, ValueError):
        return None
    if not isinstance(event, dict):
        return None
    if run_id is not None and event.get("run_id") != run_id:
        return None
    return event


def read_run_events(root: str | Path, run_id: str) -> tuple[list[dict[str, Any]], int]:
    """Stream one run's displayed events and count every skipped line."""
    path = journal_path(root)
    events: list[dict[str, Any]] = []
    skipped = 0
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                event = _parse_line(line, run_id)
                if event is None:
                    skipped += 1
                else:
                    events.append(event)
    except (OSError, UnicodeDecodeError):
        raise PoseidonError("journal missing") from None
    if not events:
        raise PoseidonError(f"run not found: {run_id}")
    return events, skipped


def _display_phase(event: dict[str, Any]) -> str:
    for key in ("phase_id", "phase"):
        value = event.get(key)
        if isinstance(value, str) and value:
            return value
    return "-"


def _display_attempt(event: dict[str, Any]) -> str:
    attempt = event.get("attempt")
    return str(attempt) if type(attempt) is int else "-"


def _display_status(event: dict[str, Any]) -> str:
    status = event.get("status")
    return status if isinstance(status, str) and status else "-"


def format_event(number: int, event: dict[str, Any]) -> str:
    """Render one displayed event with the contracted line format."""
    return (
        f"#{number} {event['event']} "
        f"phase={_display_phase(event)} "
        f"attempt={_display_attempt(event)} "
        f"status={_display_status(event)}"
    )


def read_manifest(
    root: str | Path,
    run_id: str,
    events: list[dict[str, Any]],
    *,
    historical: bool = False,
) -> tuple[dict[str, Any] | None, str]:
    """Return the parsed manifest (if any) and the EVIDENCE output line."""
    path = Path(root) / EVIDENCE_RELATIVE / f"{run_id}.json"
    if not path.is_file():
        return None, "EVIDENCE missing"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None, "EVIDENCE invalid: manifest unreadable"
    if not isinstance(data, dict):
        return None, "EVIDENCE invalid: manifest unreadable"
    problems = verify_run_manifest(
        data, root=Path(root), events=events, historical=historical
    )
    if problems:
        return data, "EVIDENCE invalid: " + "; ".join(problems)
    if historical:
        changed = historical_changes(data, root=Path(root))
        if changed:
            return data, "EVIDENCE ok historical: " + ", ".join(changed)
    return data, "EVIDENCE ok"


def _usable_spec_path(value: Any) -> bool:
    if not isinstance(value, str) or not value:
        return False
    if not _SPEC_PATH_PATTERN.match(value):
        return False
    if value.startswith("/") or _DRIVE_PATTERN.match(value):
        return False
    return all(part not in (".", "..") for part in value.split("/"))


def checks_lines(
    root: str | Path,
    manifest: dict[str, Any] | None,
    events: list[dict[str, Any]],
) -> list[str]:
    """Return CHECKS lines for a replay without changing the exit code."""
    if manifest is None:
        return ["CHECKS skipped"]
    spec_path = manifest.get("spec_path")
    if not _usable_spec_path(spec_path):
        return ["CHECKS skipped"]
    try:
        sidecar = checks_path_for_spec(Path(root) / spec_path)
        if not sidecar.is_file():
            return ["CHECKS missing"]
        checks = load_checks(sidecar)
    except ChecksError as exc:
        return [f"CHECKS invalid: {exc}"]
    results = verify_checks(
        checks,
        root=Path(root),
        spec_path=Path(root) / spec_path,
        manifest=manifest,
        events=events,
        include_manifest_check=False,
    )
    lines: list[str] = []
    passed = failed = 0
    for result in results:
        if result.ok:
            passed += 1
            continue
        failed += 1
        lines.append(f"FAIL {result.id}: {result.detail}" if result.detail else f"FAIL {result.id}")
    if failed:
        lines.append(f"CHECKS failed passed={passed} failed={failed}")
    else:
        lines.append(f"CHECKS ok passed={passed} failed=0")
    return lines


@dataclass(frozen=True)
class ReplayReport:
    """Machine signal for one replay: output lines and contracted exit code."""

    lines: list[str]
    exit_code: int


def replay_report(root: str | Path, run_id: str) -> ReplayReport:
    """Build the full replay output and exit code for one run."""
    events, skipped = read_run_events(root, run_id)
    manifest, evidence = read_manifest(root, run_id, events, historical=True)
    checks = checks_lines(root, manifest, events)
    lines = [
        f"RUN {run_id}",
        *(format_event(number, event) for number, event in enumerate(events, 1)),
        evidence,
        *checks,
        f"events={len(events)} skipped={skipped}",
    ]
    evidence_ok = evidence == "EVIDENCE ok" or evidence.startswith(
        "EVIDENCE ok historical: "
    )
    checks_failed = any(
        line.startswith("CHECKS failed") or line.startswith("CHECKS invalid:")
        for line in checks
    )
    exit_code = 0 if evidence_ok and not checks_failed else 1
    return ReplayReport(lines=lines, exit_code=exit_code)


def replay_lines(root: str | Path, run_id: str) -> list[str]:
    """Build the full replay output for one run."""
    return replay_report(root, run_id).lines


def _tail_once(
    path: str | Path, offset: int, run_id: str | None
) -> tuple[list[dict[str, Any]], int]:
    """Read complete journal lines after a byte offset without blocking."""
    journal = Path(path)
    try:
        size = journal.stat().st_size
    except OSError:
        raise PoseidonError("journal missing") from None
    if offset >= size:
        return [], offset
    try:
        with journal.open("rb") as handle:
            handle.seek(offset)
            data = handle.read()
    except OSError:
        raise PoseidonError("journal missing") from None
    end = data.rfind(b"\n")
    if end < 0:
        return [], offset
    events: list[dict[str, Any]] = []
    for raw in data[:end].split(b"\n"):
        try:
            line = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        event = _parse_line(line, run_id)
        if event is not None:
            events.append(event)
    return events, offset + end + 1
