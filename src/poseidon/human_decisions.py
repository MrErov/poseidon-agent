"""Offline human-decision commands (approve & observe) backed by SpecStateMachine."""

from __future__ import annotations

import json
import os
import stat
import tempfile
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from poseidon.exceptions import (
    ArtifactSaveError,
    IllegalTransitionError,
    InputValidationError,
)
from poseidon.spec_state_machine import SpecStateMachine, verify_audit_evidence
from poseidon.status import collect_spec_info, spec_status_entry
from poseidon.types import SpecStatus
from poseidon.utils import get_working_dir, log_event

SCHEMA_VERSION = 1
OBSERVE_VERDICTS = frozenset({"approved", "failed", "blocked"})
OBSERVE_ALLOWED_STATUSES = frozenset({"approved", "implemented"})
_FORBIDDEN_ACTOR_CHARS = ("\r", "\n", "\x00")

__all__ = [
    "OBSERVE_ALLOWED_STATUSES",
    "OBSERVE_VERDICTS",
    "SCHEMA_VERSION",
    "approve_spec",
    "build_decision_payload",
    "observe_spec",
    "render_decision_json",
]


def _validate_actor(raw: str, flag_name: str) -> str:
    if any(ch in raw for ch in _FORBIDDEN_ACTOR_CHARS):
        raise InputValidationError(f"{flag_name} contains invalid characters")
    cleaned = raw.strip()
    if not cleaned:
        raise InputValidationError(f"{flag_name} must not be blank")
    return cleaned


def _validate_optional_text(raw: str | None, flag_name: str) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        raise InputValidationError(f"{flag_name} must not be blank")
    return cleaned


def _validate_verdict(raw: str) -> str:
    if any(ch in raw for ch in _FORBIDDEN_ACTOR_CHARS):
        raise InputValidationError("--verdict must be one of: approved, failed, blocked")
    cleaned = raw.strip().lower()
    if cleaned not in OBSERVE_VERDICTS:
        raise InputValidationError("--verdict must be one of: approved, failed, blocked")
    return cleaned


def build_decision_payload(
    *,
    command: str,
    ok: bool,
    exit_code: int,
    spec: str | None,
    spec_status: str | None,
    verdict: str | None,
    gate: str,
    next_action: str,
    blockers: list[str],
    requires_navigator_approval: bool,
    actor: str | None,
    reason: str | None,
    artifact: str | None,
    error: str | None,
    detail: str | None,
) -> dict[str, Any]:
    return {
        "actor": actor,
        "artifact": artifact,
        "blockers": list(blockers),
        "command": command,
        "detail": detail,
        "error": error,
        "exit_code": exit_code,
        "gate": gate,
        "next_action": next_action,
        "ok": ok,
        "reason": reason,
        "requires_navigator_approval": requires_navigator_approval,
        "schema_version": SCHEMA_VERSION,
        "spec": spec,
        "spec_status": spec_status,
        "verdict": verdict,
    }


def render_decision_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    tmp_path: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(dir=target.parent)
        tmp_path = Path(tmp_name)
        try:
            handle = os.fdopen(fd, "wb")
        except BaseException:
            os.close(fd)
            raise
        with handle:
            handle.write(data)
        os.replace(tmp_path, target)
    except OSError as exc:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise ArtifactSaveError(f"failed to save observation report: {exc}") from exc


def approve_spec(
    spec_path: Path,
    *,
    approved_by: str,
    reason: str | None = None,
    root: Path | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    actor = _validate_actor(approved_by, "--approved-by")
    clean_reason = _validate_optional_text(reason, "--reason")
    workspace_root = (root if root is not None else get_working_dir()).resolve()

    state_machine = SpecStateMachine()
    current = state_machine.read_status(spec_path)
    if current != SpecStatus.AUDITED:
        raise IllegalTransitionError(
            f"Cannot approve spec in status '{current.value}'; expected 'audited'."
        )
    verify_audit_evidence(spec_path, root=workspace_root, today=today)
    state_machine.transition(spec_path, SpecStatus.APPROVED)

    entry = spec_status_entry(collect_spec_info(spec_path, workspace_root))
    try:
        log_event(
            "human_approval",
            spec=entry["path"],
            approved_by=actor,
            reason=clean_reason,
            spec_status="approved",
        )
    except Exception:
        pass
    return {
        **entry,
        "actor": actor,
        "reason": clean_reason,
        "artifact": None,
        "verdict": None,
    }


def observe_spec(
    spec_path: Path,
    *,
    verdict: str,
    observed_by: str,
    notes: str | None = None,
    root: Path | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    clean_verdict = _validate_verdict(verdict)
    actor = _validate_actor(observed_by, "--observed-by")
    clean_notes = _validate_optional_text(notes, "--notes")
    workspace_root = (root if root is not None else get_working_dir()).resolve()
    check_date = today if today is not None else date.today()

    state_machine = SpecStateMachine()
    current = state_machine.read_status(spec_path)
    if current.value not in OBSERVE_ALLOWED_STATUSES:
        raise IllegalTransitionError(
            f"Cannot observe spec in status '{current.value}'; "
            "expected 'approved' or 'implemented'."
        )
    verify_audit_evidence(spec_path, root=workspace_root, today=check_date)

    specs_dir = workspace_root / "specs"
    try:
        dir_mode = os.lstat(specs_dir).st_mode
    except FileNotFoundError:
        try:
            specs_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ArtifactSaveError(f"failed to create specs directory: {exc}") from exc
    except OSError as exc:
        raise ArtifactSaveError(f"failed to inspect specs directory: {exc}") from exc
    else:
        if stat.S_ISLNK(dir_mode) or not stat.S_ISDIR(dir_mode):
            raise ArtifactSaveError("specs directory is a symlink or not a directory")

    spec_name = (
        spec_path.name[:-8]
        if spec_path.name.endswith(".spec.md")
        else spec_path.stem
    )
    target = specs_dir / f"{spec_name}.observation.md"
    previous_bytes: bytes | None = None
    try:
        target_mode = os.lstat(target).st_mode
    except FileNotFoundError:
        previous_bytes = None
    except OSError as exc:
        raise ArtifactSaveError(f"failed to inspect observation target: {exc}") from exc
    else:
        if stat.S_ISLNK(target_mode) or not stat.S_ISREG(target_mode):
            raise ArtifactSaveError(
                "observation target is a symlink or not a regular file"
            )
        try:
            previous_bytes = target.read_bytes()
        except OSError as exc:
            raise ArtifactSaveError(
                f"failed to read existing observation report: {exc}"
            ) from exc

    fields = state_machine.read_frontmatter_fields(spec_path)
    spec_id = fields.get("us_id") or spec_name
    spec_version = fields.get("spec_version") or "0.1.0"
    artifact_rel = target.relative_to(workspace_root).as_posix()

    frontmatter = {
        "phase": "odd",
        "spec_id": spec_id,
        "spec_version": spec_version,
        "verdict": clean_verdict,
        "effective_verdict": clean_verdict,
        "observed_by": actor,
        "observed_at": check_date.isoformat(),
    }
    rendered_fm = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True)
    notes_body = clean_notes if clean_notes is not None else "None."
    content = (
        f"---\n{rendered_fm}---\n\n"
        f"# ODD Observation: {spec_id}\n\n"
        "## Verdict\n\n"
        f"**{clean_verdict}**\n\n"
        "## Notes\n\n"
        f"{notes_body}\n"
    )
    _atomic_write_bytes(target, content.encode("utf-8"))

    if clean_verdict == "approved":
        try:
            state_machine.transition(spec_path, SpecStatus.OBSERVED)
        except Exception as exc:
            try:
                if previous_bytes is not None:
                    _atomic_write_bytes(target, previous_bytes)
                else:
                    target.unlink(missing_ok=True)
            except (OSError, ArtifactSaveError):
                pass
            if isinstance(exc, ArtifactSaveError):
                raise
            raise ArtifactSaveError(str(exc)) from exc

    entry = spec_status_entry(collect_spec_info(spec_path, workspace_root))
    try:
        log_event(
            "human_observation",
            spec=entry["path"],
            observed_by=actor,
            verdict=clean_verdict,
            artifact=artifact_rel,
            notes=clean_notes,
            spec_status=entry["status"],
        )
    except Exception:
        pass
    return {
        **entry,
        "actor": actor,
        "reason": clean_notes,
        "artifact": artifact_rel,
        "verdict": clean_verdict,
    }
