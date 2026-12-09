"""Offline preflight checks for ``poseidon doctor`` (US-007).

Only filesystem metadata, distribution metadata and URL syntax are inspected.
No integration is imported or executed and no network/write probe is performed.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, distribution
from importlib.util import find_spec
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

LOCAL_EXECUTORS = {"claude-code", "codex", "opencode"}
EXECUTOR_LABELS = {
    "api": "LiteLLM API",
    "claude-code": "Claude Code",
    "codex": "Codex",
    "opencode": "OpenCode",
    "herdr": "Herdr",
}
LOCAL_EXECUTOR_BINARIES = {
    "claude-code": "claude",
    "codex": "codex",
    "opencode": "opencode",
}
LOCAL_EXECUTOR_ENV_VARS = {
    "claude-code": "POSEIDON_CLAUDE_CODE_BIN",
    "codex": "POSEIDON_CODEX_BIN",
    "opencode": "POSEIDON_OPENCODE_BIN",
}

_ENDPOINTS = (
    ("POSEIDON_OTLP_ENDPOINT", "traces", "/v1/traces"),
    ("POSEIDON_OTLP_METRICS_ENDPOINT", "metrics", "/v1/metrics"),
)
_OTEL_DISTRIBUTIONS = (
    "opentelemetry-sdk",
    "opentelemetry-exporter-otlp-proto-http",
)


@dataclass(frozen=True)
class DoctorCheck:
    """One rendered preflight result; ``fail`` is fatal to Doctor readiness."""

    name: str
    status: Literal["pass", "info", "fail"]
    detail: str


def _executor_checks(
    executors: Collection[str],
    environ: Mapping[str, str],
    which: Callable[[str], str | None],
) -> list[DoctorCheck]:
    checks: list[DoctorCheck] = []
    for executor in sorted(executors & LOCAL_EXECUTORS):
        label = EXECUTOR_LABELS[executor]
        binary = LOCAL_EXECUTOR_BINARIES[executor]
        env_var = LOCAL_EXECUTOR_ENV_VARS[executor]
        override = environ.get(env_var, "").strip()
        if override:
            path = Path(override).expanduser()
            if not path.is_file():
                checks.append(
                    DoctorCheck(
                        f"{label} CLI",
                        "fail",
                        f"{env_var}: override not found; install it or fix the path.",
                    )
                )
            elif not os.access(path, os.X_OK):
                checks.append(
                    DoctorCheck(
                        f"{label} CLI",
                        "fail",
                        f"{env_var}: override is not executable.",
                    )
                )
            else:
                checks.append(
                    DoctorCheck(
                        f"{label} CLI",
                        "pass",
                        f"{env_var}: executable override found (not executed).",
                    )
                )
            continue

        executable = which(binary)
        if executable:
            checks.append(
                DoctorCheck(f"{label} CLI", "pass", f"Found at {executable}")
            )
        else:
            checks.append(
                DoctorCheck(
                    f"{label} CLI",
                    "fail",
                    f"'{binary}' not found in PATH. Install it or set {env_var}.",
                )
            )
    return checks


def _api_check(executors: Collection[str]) -> list[DoctorCheck]:
    if "api" not in executors:
        return []
    try:
        available = find_spec("litellm") is not None
    except ImportError:
        available = False
    if not available:
        return [
            DoctorCheck(
                "LiteLLM",
                "fail",
                "litellm not found; install 'poseidon-agent[api]' (not imported).",
            )
        ]
    return [DoctorCheck("LiteLLM", "pass", "Available (metadata only; not imported).")]


def _url_problem(value: str, expected_path: str) -> str | None:
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return "invalid URL or port"
    if parsed.scheme not in {"http", "https"}:
        return "scheme must be http or https"
    if not hostname:
        return "hostname is required"
    if port is not None and not 1 <= port <= 65535:
        return "port must be between 1 and 65535"
    if parsed.path != expected_path:
        return f"path must be exactly {expected_path}"
    if parsed.query or parsed.fragment:
        return "query and fragment are not allowed"
    return None


def _otel_checks(
    environ: Mapping[str, str],
) -> list[DoctorCheck]:
    checks: list[DoctorCheck] = []
    for variable, integration, expected_path in _ENDPOINTS:
        endpoint = environ.get(variable)
        if endpoint is None or endpoint == "":
            continue
        row = f"OTLP {integration} endpoint"
        problem = _url_problem(endpoint, expected_path)
        if problem:
            checks.append(DoctorCheck(row, "fail", f"{variable}: {problem}."))
        else:
            checks.append(
                DoctorCheck(
                    row,
                    "pass",
                    f"{variable}: URL syntax valid (not contacted or rendered).",
                )
            )

        package_row = f"OTLP {integration} packages"
        try:
            for package in _OTEL_DISTRIBUTIONS:
                distribution(package)
        except PackageNotFoundError as exc:
            missing = exc.name or "required distribution"
            checks.append(
                DoctorCheck(
                    package_row,
                    "fail",
                    f"{missing} not installed; install 'poseidon-agent[otlp]'.",
                )
            )
        else:
            checks.append(
                DoctorCheck(
                    package_row,
                    "pass",
                    "Required distributions available (metadata only; not imported).",
                )
            )
    return checks


def _permission_checks(root: Path) -> list[DoctorCheck]:
    if not root.is_dir() or not os.access(root, os.R_OK):
        root_check = DoctorCheck(
            "Workspace permissions", "fail", f"Root is missing or unreadable: {root}"
        )
    elif not os.access(root, os.W_OK):
        root_check = DoctorCheck(
            "Workspace permissions",
            "fail",
            f"Root is not writable (metadata check only): {root}",
        )
    else:
        root_check = DoctorCheck(
            "Workspace permissions",
            "pass",
            "Root is readable and writable (metadata check only).",
        )

    checks = [root_check]
    skills = root / ".meta-skills"
    if skills.exists():
        if skills.is_dir() and os.access(skills, os.R_OK):
            checks.append(
                DoctorCheck(
                    ".meta-skills permissions",
                    "pass",
                    "Skill directory is readable.",
                )
            )
        else:
            checks.append(
                DoctorCheck(
                    ".meta-skills permissions",
                    "fail",
                    f"Skill directory is not readable: {skills}",
                )
            )
    return checks


def extended_checks(
    root: Path,
    executors: Collection[str],
    environ: Mapping[str, str],
    *,
    which: Callable[[str], str | None],
) -> list[DoctorCheck]:
    """Return additive offline checks; no integration code is imported/run."""
    return [
        *_executor_checks(executors, environ, which),
        *_api_check(executors),
        *_otel_checks(environ),
        *_permission_checks(root),
    ]


__all__ = [
    "EXECUTOR_LABELS",
    "LOCAL_EXECUTORS",
    "LOCAL_EXECUTOR_BINARIES",
    "LOCAL_EXECUTOR_ENV_VARS",
    "DoctorCheck",
    "extended_checks",
]
