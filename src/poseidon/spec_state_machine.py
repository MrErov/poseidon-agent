"""Specification state machine: frontmatter and transitions."""

from __future__ import annotations

import os
import re
import stat
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, NoReturn

import yaml

from poseidon.artifacts import round_for_path
from poseidon.exceptions import (
    ArtifactSaveError,
    ArtifactValidationError,
    GateError,
    IllegalTransitionError,
    InputValidationError,
)
from poseidon.goldfish_contract import validate_goldfish_report
from poseidon.types import (
    _STATUS_PATTERN,
    SpecStatus,
    _split_frontmatter,
)
from poseidon.types import (
    VALID_TRANSITIONS as _VALID_TRANSITIONS,
)
from poseidon.utils import get_working_dir

_EVIDENCE_REQUIRED_STATUSES = frozenset(
    {"audited", "approved", "implemented", "observed"}
)
_DRIVE_PREFIX_PATTERN = re.compile(r"^[A-Za-z]:")
_EVIDENCE_AUDIT_FILENAME_PATTERN = re.compile(r"^.+\.audit\.\d+\.md$")


def _evidence_fail(detail: str) -> NoReturn:
    raise GateError(
        f"GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: {detail}"
    )


def _load_spec_frontmatter(spec_path: Path) -> dict[str, Any]:
    try:
        content = spec_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        _evidence_fail("invalid spec metadata")
    parts = _split_frontmatter(content)
    if parts is None:
        _evidence_fail("invalid spec metadata")
    _, body, _ = parts
    try:
        data = yaml.safe_load(body)
    except yaml.YAMLError:
        _evidence_fail("invalid spec metadata")
    if not isinstance(data, dict):
        _evidence_fail("invalid spec metadata")
    return data


def _safe_relative_audit_path(value: str) -> Path:
    if (
        "\\" in value
        or value.startswith("/")
        or _DRIVE_PREFIX_PATTERN.match(value) is not None
    ):
        _evidence_fail("invalid goldfish_audit path")
    segments = value.split("/")
    if any(segment in {"", ".", ".."} for segment in segments):
        _evidence_fail("invalid goldfish_audit path")
    return Path(*segments)


def verify_audit_evidence(
    spec_path: Path | str,
    *,
    root: Path | None = None,
    today: date | None = None,
) -> None:
    """Verify that the spec has a valid historical Goldfish audit report."""
    data = _load_spec_frontmatter(Path(spec_path))
    metadata: dict[str, str] = {}
    for field in ("us_id", "spec_version", "goldfish_audit"):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            _evidence_fail("invalid spec metadata")
        metadata[field] = value

    relative_path = _safe_relative_audit_path(metadata["goldfish_audit"])
    root_path = Path(root) if root is not None else Path.cwd()
    root_resolved = root_path.resolve()
    cursor = root_resolved
    for part in relative_path.parts:
        cursor = cursor / part
        try:
            part_mode = os.lstat(cursor).st_mode
        except FileNotFoundError:
            _evidence_fail("goldfish audit report not found")
        except OSError:
            _evidence_fail("invalid goldfish_audit path")
        if stat.S_ISLNK(part_mode):
            _evidence_fail("invalid goldfish_audit path")
    if not stat.S_ISREG(part_mode):
        _evidence_fail("goldfish audit report not found")
    try:
        resolved = cursor.resolve()
        inside_root = resolved.is_relative_to(root_resolved)
    except (OSError, RuntimeError):
        _evidence_fail("invalid goldfish_audit path")
    if not inside_root:
        _evidence_fail("invalid goldfish_audit path")
    try:
        report_text = resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        _evidence_fail("goldfish audit report not found")

    basename = relative_path.name
    if _EVIDENCE_AUDIT_FILENAME_PATTERN.fullmatch(basename) is None:
        _evidence_fail("invalid audit_round")
    audit_round = round_for_path(Path(basename))
    if audit_round <= 0:
        _evidence_fail("invalid audit_round")

    check_date = today if today is not None else date.today()
    try:
        validate_goldfish_report(
            report_text,
            spec_id=metadata["us_id"],
            spec_version=metadata["spec_version"],
            audit_round=audit_round,
            today=check_date,
            historical=True,
        )
    except ArtifactValidationError as exc:
        _evidence_fail(str(exc))

    parts = _split_frontmatter(report_text)
    if parts is None:
        _evidence_fail("invalid frontmatter")
    try:
        report_data = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        _evidence_fail("invalid frontmatter")
    if not isinstance(report_data, dict):
        _evidence_fail("invalid frontmatter")
    if report_data.get("effective_verdict") != "audited":
        _evidence_fail("effective_verdict is not audited")


class SpecStateMachine:
    """Manage spec state: reads, writes, and valid transitions."""

    def __init__(self, console=None):
        self.console = console

    def read_status(self, spec_path: Path) -> SpecStatus:
        """Read the spec's current status from its frontmatter."""
        specification = self._read_file(spec_path, "the spec to read its status")
        frontmatter = self._extract_frontmatter(specification)
        status_str = self._extract_status_from_frontmatter(frontmatter)
        try:
            return SpecStatus(status_str)
        except ValueError:
            return SpecStatus.DRAFT

    def read_frontmatter_fields(self, spec_path: Path) -> dict[str, str]:
        """Read every field in the spec frontmatter."""
        specification = self._read_file(spec_path, "the spec to read frontmatter")
        parts = _split_frontmatter(specification)
        if parts is None:
            return {}
        _, body, _ = parts
        try:
            data = yaml.safe_load(body) or {}
            return {k: str(v) for k, v in data.items()}
        except yaml.YAMLError:
            return {}

    def validate_gate(self, spec_path: str | None, allowed_statuses: set[str]) -> SpecStatus:
        """Validate that the spec has a status allowed by the gate."""
        if not spec_path or not Path(spec_path).is_file():
            raise GateError("Spec not found for gate validation")

        current = self.read_status(Path(spec_path))
        if current.value not in allowed_statuses:
            raise GateError(
                f"GATEKEEPER BLOCKED THE PHASE: the spec has not passed the "
                f"Goldfish audit (current status: {current.value}). Run Phase 1b first."
            )
        if current.value in _EVIDENCE_REQUIRED_STATUSES:
            verify_audit_evidence(
                Path(spec_path), root=get_working_dir(), today=date.today()
            )
        return current

    def transition(
        self,
        spec_path: Path,
        target_status: SpecStatus,
        report_path: Path | None = None,
        report_field: str | None = None,
    ) -> None:
        """Perform an atomic state transition."""
        current = self.read_status(spec_path)

        allowed = _VALID_TRANSITIONS.get(current, set())
        if (
            target_status != SpecStatus.AUDITED
            and target_status not in allowed
            and target_status != current
        ):
            allowed_str = ", ".join(s.value for s in allowed)
            raise IllegalTransitionError(
                f"Illegal state transition: {current.value} -> {target_status.value}. "
                f"Valid transitions from {current.value}: {allowed_str}"
            )

        specification = self._read_file(spec_path, "the spec to update")
        if _split_frontmatter(specification) is None:
            raise InputValidationError("The spec does not have valid frontmatter")

        if target_status == SpecStatus.AUDITED:
            updated = self._set_frontmatter_field(
                specification, "status", SpecStatus.AUDITED.value
            )
            if current != SpecStatus.DRAFT and report_field != "drift_report":
                existing_drift = self._get_top_level_field(updated, "drift_report")
                if existing_drift is not None and existing_drift.lower() != "pending":
                    updated = self._set_frontmatter_field(
                        updated, "drift_report", "pending"
                    )
        else:
            updated = self._set_frontmatter_field(
                specification, "status", target_status.value, only_if=current.value
            )

        if report_field is not None and report_path is not None:
            updated = self._set_frontmatter_field(
                updated, report_field, self._display_path(report_path)
            )

        self._atomic_write(spec_path, updated)

    def _atomic_write(self, path: Path, content: str) -> None:
        """Write atomically: unique temp file in destination dir + os.replace."""
        temp_path: Path | None = None
        try:
            fd, temp_name = tempfile.mkstemp(
                dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
            )
            temp_path = Path(temp_name)
            try:
                handle = os.fdopen(fd, "w", encoding="utf-8")
            except BaseException:
                os.close(fd)
                raise
            with handle:
                handle.write(content)
            os.replace(temp_path, path)
        except OSError as exc:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise ArtifactSaveError(
                f"Could not write atomically to {path}: {exc}"
            ) from exc
        except BaseException:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise

    @staticmethod
    def _read_file(path: Path, description: str) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise InputValidationError(f"Could not read {description} at {path}: {exc}") from exc

    @staticmethod
    def _extract_frontmatter(content: str) -> str:
        parts = _split_frontmatter(content)
        return parts[1] if parts is not None else ""

    @staticmethod
    def _extract_status_from_frontmatter(frontmatter: str) -> str:
        match = _STATUS_PATTERN.search(frontmatter)
        if match:
            return match.group("value").strip().strip("\"'").lower() or "draft"
        return "draft"

    @staticmethod
    def _split_value_and_comment(raw: str) -> tuple[str, str]:
        """Split a YAML scalar value from an unquoted trailing inline comment."""
        if raw.startswith('"'):
            index = 1
            while index < len(raw):
                char = raw[index]
                if char == "\\":
                    index += 2
                    continue
                if char == '"':
                    end = index + 1
                    rest = raw[end:]
                    comment_match = re.match(r"^[ \t]+#[^\r\n]*$", rest)
                    if comment_match is not None:
                        return raw[:end], rest
                    return raw, ""
                index += 1
            return raw, ""
        if raw.startswith("'"):
            index = 1
            while index < len(raw):
                if raw[index] == "'":
                    if index + 1 < len(raw) and raw[index + 1] == "'":
                        index += 2
                        continue
                    end = index + 1
                    rest = raw[end:]
                    comment_match = re.match(r"^[ \t]+#[^\r\n]*$", rest)
                    if comment_match is not None:
                        return raw[:end], rest
                    return raw, ""
                index += 1
            return raw, ""
        comment_match = re.search(r"[ \t]+#[^\r\n]*$", raw)
        if comment_match is not None:
            return raw[: comment_match.start()], comment_match.group(0)
        return raw, ""

    @staticmethod
    def _unquote_scalar(raw_value: str) -> str:
        stripped = raw_value.strip()
        if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in {"'", '"'}:
            return stripped[1:-1]
        return stripped

    @classmethod
    def _get_top_level_field(cls, content: str, field: str) -> str | None:
        parts = _split_frontmatter(content)
        if parts is None:
            return None
        _, body, _ = parts
        field_pattern = re.compile(
            rf"^(?P<prefix>{re.escape(field)}[ \t]*:[ \t]*)(?P<rest>[^\r\n]*?)(?P<ending>\r?)$",
            re.IGNORECASE | re.MULTILINE,
        )
        match = field_pattern.search(body)
        if match is None:
            return None
        raw_value, _ = cls._split_value_and_comment(match.group("rest"))
        return cls._unquote_scalar(raw_value)

    @classmethod
    def _set_frontmatter_field(
        cls,
        content: str,
        field: str,
        value: str,
        *,
        only_if: str | None = None,
    ) -> str:
        parts = _split_frontmatter(content)
        if parts is None:
            return content

        opening, body, closing = parts
        field_pattern = re.compile(
            rf"^(?P<prefix>{re.escape(field)}[ \t]*:[ \t]*)"
            r"(?P<rest>[^\r\n]*?)"
            r"(?P<ending>\r?)$",
            re.IGNORECASE | re.MULTILINE,
        )
        match = field_pattern.search(body)

        if match is not None:
            raw_value, comment = cls._split_value_and_comment(match.group("rest"))
            current_value = cls._unquote_scalar(raw_value)
            if only_if is not None and current_value.lower() != only_if.lower():
                return content
            replacement = f"{match.group('prefix')}{value}{comment}{match.group('ending')}"
            new_body = body[: match.start()] + replacement + body[match.end():]
        elif body.endswith(("\n", "\r")):
            new_body = f"{body}{field}: {value}\n"
        elif body:
            new_body = f"{body}\n{field}: {value}\n"
        else:
            new_body = f"{field}: {value}\n"

        return f"{opening}{new_body}{closing}"

    @staticmethod
    def _display_path(path: Path) -> str:
        try:
            return path.relative_to(get_working_dir()).as_posix()
        except ValueError:
            return path.as_posix()