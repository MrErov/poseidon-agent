"""Canonical schema-v1 JSON output helpers for ``poseidon run --json`` (US-047).

Intentionally isolated from ``poseidon.core``, ``litellm``, and OpenTelemetry.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from poseidon.exceptions import (
    ArtifactSaveError,
    ArtifactValidationError,
    CompletionError,
    ConfigError,
    DelegationError,
    GateError,
    IllegalTransitionError,
    InputValidationError,
    PolicyViolationError,
    ScopeViolationError,
    TestEvidenceError,
)
from poseidon.status import resolve_confined_spec
from poseidon.utils import scrub_text_secrets

SCHEMA_VERSION = 1
MAX_DETAIL_CHARS = 500
VALID_EXECUTORS: frozenset[str] = frozenset(
    {"api", "antigravity", "claude-code", "codex", "opencode", "herdr"}
)

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]")
_HTTP_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_BASIC_AUTH_URL_RE = re.compile(
    r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s/@]+@[^\s\"'<>]+", re.IGNORECASE
)
_SENSITIVE_URL_ENV_VARS = (
    "POSEIDON_OTLP_ENDPOINT",
    "POSEIDON_OTLP_METRICS_ENDPOINT",
    "POSEIDON_NOTIFY_WEBHOOK_URL",
)

__all__ = [
    "MAX_DETAIL_CHARS",
    "SCHEMA_VERSION",
    "VALID_EXECUTORS",
    "build_run_payload",
    "canonical_phase_for_output",
    "classify_run_error",
    "confined_relative_posix",
    "render_run_json",
    "sanitize_run_detail",
    "sanitize_usage",
]


def canonical_phase_for_output(phase: str | None) -> str | None:
    """Mirror ``PhaseRunner._canonical_phase_id`` without importing ``poseidon.core``."""
    if phase is None:
        return None
    normalized = phase.strip().lower()
    if not normalized:
        return None
    if normalized in {"0", "00", "context"} or normalized.startswith("00-"):
        return "0"
    if normalized in {"1a", "spec"} or normalized.startswith("01-"):
        return "1a"
    if "1b" in normalized or "goldfish" in normalized or normalized.startswith("02-"):
        return "1b"
    if normalized == "2" or "tdd" in normalized or normalized.startswith("03-"):
        return "2"
    if normalized in {"3", "odd"} or normalized.startswith("04-"):
        return "3"
    if normalized in {"4", "drift"} or normalized.startswith("05-"):
        return "4"
    return normalized


def sanitize_run_detail(
    text: str, *, environ: Mapping[str, str] | None = None
) -> str:
    """Scrub ANSI, env endpoints, URLs, and secret patterns; cap at 500 chars."""
    env = os.environ if environ is None else environ
    cleaned = _ANSI_RE.sub("", text or "")
    for var_name in _SENSITIVE_URL_ENV_VARS:
        raw_value = (env.get(var_name) or "").strip()
        if raw_value:
            cleaned = cleaned.replace(raw_value, "[REDACTED]")
    cleaned = _HTTP_URL_RE.sub("[REDACTED]", cleaned)
    cleaned = _BASIC_AUTH_URL_RE.sub("[REDACTED]", cleaned)
    cleaned = scrub_text_secrets(cleaned)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > MAX_DETAIL_CHARS:
        cleaned = cleaned[:MAX_DETAIL_CHARS]
    return cleaned


def _non_negative_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float):
        if math.isfinite(value) and value >= 0 and value.is_integer():
            return int(value)
    return None


def _non_negative_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isfinite(number) and number >= 0:
            return number
    return None


def sanitize_usage(
    usage: Mapping[str, Any] | None,
) -> dict[str, int | float] | None:
    """Keep finite non-negative token ints and cost float; collapse empty to None."""
    if not isinstance(usage, Mapping):
        return None
    cleaned: dict[str, int | float] = {}
    for key in ("prompt_tokens", "completion_tokens"):
        val = _non_negative_int(usage.get(key))
        if val is not None:
            cleaned[key] = val
    cost = _non_negative_float(usage.get("cost_usd"))
    if cost is not None:
        cleaned["cost_usd"] = cost
    return cleaned or None


def classify_run_error(
    exc: BaseException, *, environ: Mapping[str, str] | None = None
) -> tuple[str, int, str]:
    """Map an exception to deterministic ``(error_code, exit_code, detail)``."""
    if isinstance(exc, ConfigError):
        return ("config-invalid", 2, "invalid config.yaml")
    if isinstance(exc, (CompletionError, DelegationError)):
        return ("executor-failed", 1, "executor execution failed")
    if isinstance(exc, GateError):
        return ("gate-blocked", 1, sanitize_run_detail(str(exc), environ=environ))
    if isinstance(exc, ScopeViolationError):
        return ("scope-violation", 1, sanitize_run_detail(str(exc), environ=environ))
    if isinstance(exc, TestEvidenceError):
        return ("tdd-evidence-failed", 1, sanitize_run_detail(str(exc), environ=environ))
    if isinstance(exc, PolicyViolationError):
        return ("policy-violation", 1, sanitize_run_detail(str(exc), environ=environ))
    if isinstance(exc, (ArtifactValidationError, ArtifactSaveError)):
        return ("artifact-invalid", 1, sanitize_run_detail(str(exc), environ=environ))
    if isinstance(exc, IllegalTransitionError):
        return ("illegal-transition", 1, sanitize_run_detail(str(exc), environ=environ))
    if isinstance(exc, InputValidationError):
        return ("invalid-input", 1, sanitize_run_detail(str(exc), environ=environ))
    return ("internal-error", 1, "unexpected run failure")


def confined_relative_posix(
    candidate: Path | str | None, root: Path
) -> str | None:
    """Return workspace-relative POSIX path iff candidate is a confined regular non-symlink."""
    if candidate is None:
        return None
    raw = str(candidate).strip()
    if not raw:
        return None
    resolved_root = root.resolve()
    resolved, error = resolve_confined_spec(raw, resolved_root)
    if error is not None or resolved is None:
        return None
    return resolved.relative_to(resolved_root).as_posix()


def build_run_payload(
    *,
    ok: bool,
    exit_code: int,
    phase: str | None,
    executor: str | None,
    model: str | None,
    spec: str | None,
    spec_status: str | None,
    verdict: str | None,
    gate: str,
    next_action: str,
    blockers: list[str],
    requires_navigator_approval: bool,
    artifacts: list[str],
    run_id: str | None,
    duration_seconds: float,
    usage: Mapping[str, Any] | None,
    error: str | None,
    detail: str | None,
) -> dict[str, Any]:
    """Assemble the exact 19-key schema-v1 payload for ``poseidon run --json``."""
    normalized_model = (
        model.strip() or None if isinstance(model, str) else None
    )
    normalized_duration = _non_negative_float(duration_seconds)
    duration_value = (
        round(normalized_duration, 3) if normalized_duration is not None else 0.0
    )
    return {
        "artifacts": sorted(set(artifacts)),
        "blockers": sorted(blockers),
        "detail": detail,
        "duration_seconds": duration_value,
        "error": error,
        "executor": executor,
        "exit_code": exit_code,
        "gate": gate,
        "model": normalized_model,
        "next_action": next_action,
        "ok": ok,
        "phase": phase,
        "requires_navigator_approval": requires_navigator_approval,
        "run_id": run_id,
        "schema_version": SCHEMA_VERSION,
        "spec": spec,
        "spec_status": spec_status,
        "usage": sanitize_usage(usage),
        "verdict": verdict,
    }


def render_run_json(payload: Mapping[str, Any]) -> str:
    """Render canonical JSON (sort_keys=True, indent=2, ensure_ascii=False, trailing newline)."""
    return json.dumps(dict(payload), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
