"""Best-effort terminal run notifications (US-009)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from poseidon.utils import log_event

_TIMEOUT = 5.0

_PS_SCRIPT = (
    "$ErrorActionPreference = 'Stop'\n"
    "[Windows.UI.Notifications.ToastNotificationManager, "
    "Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null\n"
    "$template = "
    "[Windows.UI.Notifications.ToastNotificationManager]::"
    "GetTemplateContent([Windows.UI.Notifications."
    "ToastTemplateType]::ToastText02)\n"
    "$texts = $template.GetElementsByTagName('text')\n"
    "$texts.Item(0).AppendChild("
    "$template.CreateTextNode($env:POSEIDON_NOTIFY_TITLE)) | Out-Null\n"
    "$texts.Item(1).AppendChild("
    "$template.CreateTextNode($env:POSEIDON_NOTIFY_BODY)) | Out-Null\n"
    "$toast = "
    "[Windows.UI.Notifications.ToastNotification]::new($template)\n"
    "[Windows.UI.Notifications.ToastNotificationManager]::"
    "CreateToastNotifier('Poseidon').Show($toast)\n"
)

_MAC_SCRIPT = (
    "on run argv\n"
    "display notification (item 2 of argv) with title (item 1 of argv)\n"
    "end run"
)


@dataclass(frozen=True)
class NotificationResult:
    """Sanitized per-channel outcome; ``None`` means success or not attempted."""

    desktop_error: str | None = None
    webhook_error: str | None = None


def notify_run_end(
    *,
    phase: str,
    status: str,
    error_type: str | None,
    run_context: Mapping[str, Any],
    environ: Mapping[str, str] | None = None,
    platform: str | None = None,
    runner: Any = subprocess.run,
    opener: Any = urllib.request.urlopen,
) -> NotificationResult:
    """Send one best-effort notification for a terminal phase run."""
    env = os.environ if environ is None else environ
    current_platform = sys.platform if platform is None else platform
    desktop_error: str | None = None
    webhook_error: str | None = None

    if env.get("POSEIDON_NOTIFY_DESKTOP") == "1":
        try:
            _send_desktop(
                phase=phase,
                status=status,
                error_type=error_type,
                run_context=run_context,
                platform=current_platform,
                runner=runner,
            )
        except Exception as exc:
            desktop_error = type(exc).__name__
            _log_failure(phase, "desktop", desktop_error)

    url = (env.get("POSEIDON_NOTIFY_WEBHOOK_URL") or "").strip()
    if url:
        try:
            _send_webhook(
                url=url,
                phase=phase,
                status=status,
                error_type=error_type,
                run_context=run_context,
                opener=opener,
            )
        except Exception as exc:
            webhook_error = type(exc).__name__
            _log_failure(phase, "webhook", webhook_error)

    return NotificationResult(desktop_error=desktop_error, webhook_error=webhook_error)


def _send_desktop(
    *,
    phase: str,
    status: str,
    error_type: str | None,
    run_context: Mapping[str, Any],
    platform: str,
    runner: Any,
) -> None:
    title = f"Poseidón · {phase} · {status}"
    body = _desktop_body(run_context, error_type)
    kwargs = {
        "shell": False,
        "timeout": _TIMEOUT,
        "check": False,
        "capture_output": True,
    }

    if platform == "win32":
        env = os.environ.copy()
        env["POSEIDON_NOTIFY_TITLE"] = title
        env["POSEIDON_NOTIFY_BODY"] = body
        runner(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-Command",
                _PS_SCRIPT,
            ],
            env=env,
            **kwargs,
        )
    elif platform == "darwin":
        runner(["osascript", "-e", _MAC_SCRIPT, title, body], **kwargs)
    elif platform == "linux":
        runner(["notify-send", title, body], **kwargs)


def _send_webhook(
    *,
    url: str,
    phase: str,
    status: str,
    error_type: str | None,
    run_context: Mapping[str, Any],
    opener: Any,
) -> None:
    payload = {
        "event": "run_end",
        "status": status,
        "phase": phase,
        "phase_id": run_context.get("phase_id", ""),
        "run_id": run_context.get("run_id", ""),
        "attempt": run_context.get("attempt"),
        "executor": run_context.get("executor", ""),
        "model": run_context.get("model", ""),
        "error_type": error_type,
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    response = opener(request, timeout=_TIMEOUT)
    try:
        status_code = getattr(response, "status", None)
        if status_code is None:
            status_code = response.getcode()
        if not 200 <= int(status_code) < 300:
            raise RuntimeError(f"webhook returned {status_code}")
    finally:
        close = getattr(response, "close", None)
        if close is not None:
            close()


def _desktop_body(
    run_context: Mapping[str, Any], error_type: str | None
) -> str:
    parts = [
        f"phase_id={run_context.get('phase_id', '')}",
        f"attempt={run_context.get('attempt', '')}",
        f"executor={run_context.get('executor', '')}",
        f"model={run_context.get('model', '')}",
        f"run_id={run_context.get('run_id', '')}",
    ]
    if error_type:
        parts.append(f"error_type={error_type}")
    return " · ".join(parts)


def _log_failure(phase: str, channel: str, error_type: str) -> None:
    try:
        log_event(
            "error",
            phase=phase,
            channel=channel,
            error_type=error_type,
        )
    except Exception:
        pass
