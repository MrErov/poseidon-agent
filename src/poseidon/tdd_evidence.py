"""US-030: verifiable TDD evidence helpers."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from poseidon.exceptions import InputValidationError
from poseidon.types import _split_frontmatter

DEFAULT_TEST_TIMEOUT_SECONDS = 300.0
MAX_OUTPUT_CHARS = 8000
DEFAULT_OVERRIDE_REASON = "unverified TDD evidence"

_RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


@dataclass(frozen=True)
class TestCommandResult:
    __test__ = False

    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool


def _invalid_test_command(message: str) -> InputValidationError:
    return InputValidationError(f"invalid test_command: {message}")


def parse_test_command(
    spec_path: Path | None, override: str | None = None
) -> str | None:
    """Resolve the test command from CLI override or spec frontmatter."""
    if override is not None:
        if not isinstance(override, str) or not override.strip():
            raise _invalid_test_command(f"invalid override: {override!r}")
        return override.strip()

    if spec_path is None:
        return None
    path = Path(spec_path)
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise _invalid_test_command(f"could not read spec {path}: {exc}") from exc

    parts = _split_frontmatter(text)
    if parts is None:
        raise _invalid_test_command("missing frontmatter")
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        raise _invalid_test_command("invalid frontmatter") from exc
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise _invalid_test_command("invalid frontmatter")
    if "test_command" not in data or data["test_command"] is None:
        return None
    value = data["test_command"]
    if not isinstance(value, str):
        raise _invalid_test_command(f"expected a string, got {value!r}")
    command = value.strip()
    return command or None


def evidence_path_for_artifact(artifact_path: Path) -> Path:
    """Return the sibling JSON evidence path for a TDD artifact path."""
    path = Path(artifact_path)
    if path.suffix:
        return path.with_suffix(".evidence.json")
    return path.with_name(path.name + ".evidence.json")


def extract_test_paths(content: str) -> list[str]:
    """Return declared ``tests[].path`` values in response order."""
    parts = _split_frontmatter(content)
    if parts is None:
        return []
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return []
    if not isinstance(data, dict):
        return []
    tests = data.get("tests")
    if not isinstance(tests, list):
        return []
    paths: list[str] = []
    for entry in tests:
        if isinstance(entry, dict) and isinstance(entry.get("path"), str):
            paths.append(entry["path"])
    return paths


def _is_safe_relative(raw: str) -> bool:
    if not isinstance(raw, str) or not raw:
        return False
    if "\\" in raw or "\x00" in raw:
        return False
    if raw.startswith("/") or _DRIVE_RE.match(raw):
        return False
    parts = raw.split("/")
    return all(part not in {"", ".", ".."} for part in parts)


def validate_test_paths(
    root: Path, paths: Iterable[str]
) -> tuple[list[str], list[str]]:
    """Split declared paths into sorted unique ``(valid, invalid)`` lists."""
    root_resolved = Path(root).resolve()
    valid: set[str] = set()
    invalid: set[str] = set()
    for raw in paths:
        if not _is_safe_relative(raw):
            invalid.add(raw if isinstance(raw, str) else str(raw))
            continue
        candidate = root_resolved.joinpath(*raw.split("/"))
        try:
            if not candidate.is_file():
                invalid.add(raw)
                continue
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root_resolved):
                invalid.add(raw)
                continue
        except (OSError, ValueError):
            invalid.add(raw)
            continue
        valid.add(raw)
    return sorted(valid), sorted(invalid)


def _truncate(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    elif not isinstance(value, str):
        value = str(value)
    return value[:MAX_OUTPUT_CHARS]


def run_test_command(
    command: str, *, cwd: Path, timeout: float = DEFAULT_TEST_TIMEOUT_SECONDS
) -> TestCommandResult:
    """Run a test command in the workspace root and capture bounded output."""
    try:
        completed = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        return TestCommandResult(
            exit_code=None,
            stdout=_truncate(exc.output),
            stderr=_truncate(exc.stderr),
            timed_out=True,
        )
    return TestCommandResult(
        exit_code=completed.returncode,
        stdout=_truncate(completed.stdout),
        stderr=_truncate(completed.stderr),
        timed_out=False,
    )


def write_tdd_evidence(
    root: Path, evidence_path: Path, payload: dict[str, Any]
) -> Path:
    """Atomically write a TDD evidence JSON document."""
    run_id = payload.get("run_id")
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
        raise InputValidationError(f"invalid run_id: {run_id!r}")

    target = (
        evidence_path if evidence_path.is_absolute() else Path(root) / evidence_path
    )
    target.parent.mkdir(parents=True, exist_ok=True)

    descriptor, temp_name = tempfile.mkstemp(
        dir=target.parent, prefix=f".{target.name}.", suffix=".tmp"
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_path, target)
    except BaseException:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise
    return target


def utc_timestamp() -> str:
    """Return the evidence timestamp in UTC ``YYYY-MM-DDTHH:MM:SSZ`` form."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


__all__ = [
    "DEFAULT_OVERRIDE_REASON",
    "DEFAULT_TEST_TIMEOUT_SECONDS",
    "MAX_OUTPUT_CHARS",
    "TestCommandResult",
    "evidence_path_for_artifact",
    "extract_test_paths",
    "parse_test_command",
    "run_test_command",
    "utc_timestamp",
    "validate_test_paths",
    "write_tdd_evidence",
]
