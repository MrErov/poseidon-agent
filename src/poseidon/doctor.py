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
from typing import Any, Literal
from urllib.parse import urlsplit

LOCAL_EXECUTORS = {"antigravity", "claude-code", "codex", "opencode"}
EXECUTOR_LABELS = {
    "api": "LiteLLM API",
    "antigravity": "Antigravity",
    "claude-code": "Claude Code",
    "codex": "Codex",
    "opencode": "OpenCode",
    "herdr": "Herdr",
}
LOCAL_EXECUTOR_BINARIES = {
    "antigravity": "agy",
    "claude-code": "claude",
    "codex": "codex",
    "opencode": "opencode",
}
LOCAL_EXECUTOR_ENV_VARS = {
    "antigravity": "POSEIDON_ANTIGRAVITY_BIN",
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
            fallback = _antigravity_home_binary() if binary == "agy" else None
            if fallback is not None:
                checks.append(
                    DoctorCheck(f"{label} CLI", "pass", f"Found at {fallback}")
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


def _antigravity_home_binary() -> Path | None:
    bin_dir = Path.home() / ".gemini" / "bin"
    names = ("agy.exe", "agy") if os.name == "nt" else ("agy", "agy.exe")
    for name in names:
        candidate = bin_dir / name
        if candidate.is_file():
            return candidate
    return None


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


_CREDENTIAL_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET", "_PASSWORD")


def _approval_check(
    role: str,
    settings: Mapping[str, Any],
    global_herdr: Mapping[str, Any],
) -> DoctorCheck:
    """Report one role's approval posture without changing executor behavior."""
    name = f"Executor approval: {role}"
    prefix = f"Role '{role}': "
    runtime = settings.get("runtime")
    executor = runtime or settings.get("executor") or "api"

    if executor == "herdr":
        agent = settings.get("agent")
        if agent is None:
            agent = settings.get("executor") if runtime == "herdr" else "claude-code"
        herdr = dict(global_herdr)
        herdr.update(settings.get("herdr") or {})
        auto_approve = herdr.get("auto_approve", True)
        if agent == "opencode":
            if auto_approve:
                return DoctorCheck(
                    name,
                    "info",
                    f"{prefix}Herdr/OpenCode auto_approve=true adds --auto; "
                    "permissions not explicitly denied are auto-approved.",
                )
            return DoctorCheck(
                name,
                "pass",
                f"{prefix}Herdr/OpenCode auto_approve=false; "
                "manual permission prompts remain.",
            )
        return DoctorCheck(
            name,
            "info",
            f"{prefix}Herdr/{agent} uses executor-native approvals; "
            "auto_approve only affects OpenCode.",
        )

    if executor == "api":
        return DoctorCheck(
            name, "info", f"{prefix}API executor; no local tool approval mode."
        )
    return DoctorCheck(
        name,
        "info",
        f"{prefix}{executor} uses executor-native approvals; "
        "Poseidon adds no approval flags.",
    )


def security_checks(
    config: Mapping[str, Any] | None,
    environ: Mapping[str, str],
    *,
    root: Path,
) -> list[DoctorCheck]:
    """Return deterministic, offline security-posture rows (US-015)."""
    if config is None:
        return [
            DoctorCheck(
                "Security configuration",
                "info",
                "Not evaluated: invalid config.yaml; see config.yaml row.",
            )
        ]

    checks: list[DoctorCheck] = []
    roles = config.get("roles") or {}
    global_herdr = config.get("herdr") or {}
    for role in sorted(roles):
        checks.append(_approval_check(role, roles[role] or {}, global_herdr))
    if not roles:
        checks.append(
            DoctorCheck(
                "Executor approval",
                "info",
                "No configured roles; API default has no local tool approvals.",
            )
        )

    if config.get("policy_mode", "observe") == "enforce":
        checks.append(
            DoctorCheck(
                "Policy enforcement",
                "pass",
                "policy_mode=enforce; binding deny rules can block "
                "preflight/terminal runs.",
            )
        )
    else:
        checks.append(
            DoctorCheck(
                "Policy enforcement",
                "info",
                "policy_mode=observe; policy denies are advisory and do not "
                "block runs.",
            )
        )

    workspace = config.get("workspace") or {}
    export_root = (
        workspace.get("root", "none")
        if workspace.get("export", "none") != "none"
        else "none"
    )
    checks.append(
        DoctorCheck(
            "Declared write scope",
            "info",
            f"Executors inherit user write permissions; workspace root: {root}; "
            f"extra export root: {export_root}.",
        )
    )
    checks.append(
        DoctorCheck(
            "Sandbox boundary",
            "info",
            "Poseidon is not a sandbox; executors inherit user permissions. "
            "External sandboxing is neither provided nor probed.",
        )
    )

    credential_names = sorted(
        name
        for name, value in environ.items()
        if value and name.upper().endswith(_CREDENTIAL_SUFFIXES)
    )
    if credential_names:
        checks.append(
            DoctorCheck(
                "Credentials in environment",
                "info",
                f"{len(credential_names)} credential-like environment variable(s) "
                f"present: {', '.join(credential_names)}; values are not rendered.",
            )
        )
    else:
        checks.append(
            DoctorCheck(
                "Credentials in environment",
                "pass",
                "No credential-like environment variables found.",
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
    "security_checks",
]
