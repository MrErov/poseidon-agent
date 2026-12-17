"""US-009: terminal run notifications (TDD seed)."""

from __future__ import annotations

import ast
import json
import sys
import urllib.error
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec

from poseidon import utils
from poseidon.core import PhaseRunner
from poseidon.exceptions import CompletionError, InputValidationError
from poseidon.notifications import NotificationResult, notify_run_end

_REPORT = make_report(
    spec_id="US-009", spec_version="0.3.0", audit_round=1, verdict="audited"
)


@pytest.fixture(autouse=True)
def _reset_observability(monkeypatch: pytest.MonkeyPatch):
    for name in (
        "POSEIDON_NOTIFY_DESKTOP",
        "POSEIDON_NOTIFY_WEBHOOK_URL",
        "POSEIDON_LOG_JSON",
        "POSEIDON_OTLP_ENDPOINT",
        "POSEIDON_OTLP_METRICS_ENDPOINT",
        "TRACEPARENT",
    ):
        monkeypatch.delenv(name, raising=False)
    utils._LOG_FILE = None
    utils.clear_run_context()
    yield
    utils.clear_run_context()
    utils._LOG_FILE = None


def _context(**extra: object) -> dict[str, object]:
    context: dict[str, object] = {
        "run_id": "run-123",
        "phase_id": "1b",
        "attempt": 1,
        "spec_hash": "abcdef123456",
        "executor": "api",
        "model": "modelo",
        "policy_version": "1.0.0",
        "parent_span_id": "",
    }
    context.update(extra)
    return context


class _Runner:
    def __init__(self, exc: BaseException | None = None) -> None:
        self.calls: list[tuple[list[str], dict[str, object]]] = []
        self.exc = exc

    def __call__(self, argv: list[str], **kwargs: object) -> SimpleNamespace:
        self.calls.append((argv, kwargs))
        if self.exc is not None:
            raise self.exc
        return SimpleNamespace(returncode=0)


class _Response:
    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _Opener:
    def __init__(self, status: int = 200, exc: BaseException | None = None) -> None:
        self.requests: list[object] = []
        self.kwargs: list[dict[str, object]] = []
        self.status = status
        self.exc = exc

    def __call__(self, request: object, **kwargs: object) -> _Response:
        self.requests.append(request)
        self.kwargs.append(kwargs)
        if self.exc is not None:
            raise self.exc
        return _Response(self.status)


def _notify(**overrides: object):
    kwargs: dict[str, object] = {
        "phase": "1b",
        "status": "success",
        "error_type": None,
        "run_context": _context(),
        "environ": {},
        "platform": "linux",
        "runner": _Runner(),
        "opener": _Opener(),
    }
    kwargs.update(overrides)
    return notify_run_end(**kwargs)


class TestNotificationGating:
    def test_disabled_channels_do_nothing(self) -> None:
        runner = _Runner()
        opener = _Opener()

        result = _notify(runner=runner, opener=opener)

        assert result == NotificationResult()
        assert runner.calls == []
        assert opener.requests == []

    def test_desktop_enabled_only(self) -> None:
        runner = _Runner()
        opener = _Opener()

        result = _notify(
            environ={"POSEIDON_NOTIFY_DESKTOP": "1"},
            runner=runner,
            opener=opener,
        )

        assert result == NotificationResult()
        assert len(runner.calls) == 1
        assert opener.requests == []

    def test_webhook_enabled_only(self) -> None:
        runner = _Runner()
        opener = _Opener()

        result = _notify(
            environ={"POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run"},
            runner=runner,
            opener=opener,
        )

        assert result == NotificationResult()
        assert runner.calls == []
        assert len(opener.requests) == 1

    @pytest.mark.parametrize("value", ["true", "0", ""])
    def test_desktop_requires_exact_one(self, value: str) -> None:
        runner = _Runner()

        _notify(environ={"POSEIDON_NOTIFY_DESKTOP": value}, runner=runner)

        assert runner.calls == []

    def test_blank_webhook_disables(self) -> None:
        opener = _Opener()

        _notify(environ={"POSEIDON_NOTIFY_WEBHOOK_URL": "   "}, opener=opener)

        assert opener.requests == []

    def test_each_enabled_channel_called_once(self) -> None:
        runner = _Runner()
        opener = _Opener()

        result = _notify(
            environ={
                "POSEIDON_NOTIFY_DESKTOP": "1",
                "POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run",
            },
            runner=runner,
            opener=opener,
        )

        assert result == NotificationResult()
        assert len(runner.calls) == 1
        assert len(opener.requests) == 1


class TestWebhookContract:
    def test_payload_contract(self) -> None:
        opener = _Opener()

        result = _notify(
            environ={"POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run"},
            opener=opener,
        )

        assert result == NotificationResult()
        request = opener.requests[0]
        assert request.full_url == "https://hooks.test/run"
        assert request.method == "POST"
        assert request.get_header("Content-type") == "application/json"
        assert request.get_header("Authorization") is None
        assert opener.kwargs == [{"timeout": 5.0}]
        payload = json.loads(request.data.decode("utf-8"))
        assert payload == {
            "event": "run_end",
            "status": "success",
            "phase": "1b",
            "phase_id": "1b",
            "run_id": "run-123",
            "attempt": 1,
            "executor": "api",
            "model": "modelo",
            "error_type": None,
        }

    def test_non_2xx_is_failure(self) -> None:
        opener = _Opener(status=500)
        logged = Mock()

        with patch("poseidon.notifications.log_event", logged):
            result = _notify(
                environ={"POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run"},
                opener=opener,
            )

        assert result.webhook_error is not None
        assert logged.call_count == 1
        assert logged.call_args.kwargs["channel"] == "webhook"
        assert logged.call_args.kwargs["phase"] == "1b"
        assert set(logged.call_args.kwargs) == {"phase", "channel", "error_type"}
        assert "hooks.test" not in str(logged.call_args.kwargs)

    def test_http_error_is_failure(self) -> None:
        exc = urllib.error.HTTPError(
            "https://hooks.test/run", 500, "boom", hdrs=None, fp=None
        )
        opener = _Opener(exc=exc)

        result = _notify(
            environ={"POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run"},
            opener=opener,
        )

        assert result.webhook_error == "HTTPError"

    def test_invalid_url_is_failure(self) -> None:
        opener = _Opener(exc=ValueError("unknown url type"))

        result = _notify(
            environ={"POSEIDON_NOTIFY_WEBHOOK_URL": "not-a-url"},
            opener=opener,
        )

        assert result.webhook_error == "ValueError"

    def test_payload_omits_spec_path_and_secrets(self) -> None:
        opener = _Opener()
        context = _context(
            spec_path="specs/US-009-notification-hooks.spec.md",
            token="super-secret-token",
        )

        _notify(
            status="error",
            error_type="CompletionError",
            run_context=context,
            environ={"POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run"},
            opener=opener,
        )

        payload = json.loads(opener.requests[0].data.decode("utf-8"))
        rendered = json.dumps(payload)
        assert "specs/" not in rendered
        assert ".md" not in rendered
        assert "super-secret-token" not in rendered
        assert "hooks.test" not in rendered
        assert payload["error_type"] == "CompletionError"


class TestDesktopContract:
    def test_windows_command(self) -> None:
        runner = _Runner()

        result = _notify(
            environ={"POSEIDON_NOTIFY_DESKTOP": "1"},
            platform="win32",
            run_context=_context(
                spec_path="specs/US-009-notification-hooks.spec.md"
            ),
            runner=runner,
        )

        assert result == NotificationResult()
        argv, kwargs = runner.calls[0]
        assert argv[:2] == ["powershell", "-NoProfile"]
        assert "-NonInteractive" in argv
        assert "-WindowStyle" in argv
        assert kwargs["shell"] is False
        assert kwargs["timeout"] == 5.0
        assert kwargs["env"]["POSEIDON_NOTIFY_TITLE"].startswith("Poseidón")
        body = kwargs["env"]["POSEIDON_NOTIFY_BODY"]
        assert "run-123" in body
        assert "api" in body
        assert "modelo" in body
        assert "None" not in body
        assert "specs/" not in body
        assert ".md" not in body

    def test_macos_command(self) -> None:
        runner = _Runner()

        result = _notify(
            environ={"POSEIDON_NOTIFY_DESKTOP": "1"},
            platform="darwin",
            runner=runner,
        )

        assert result == NotificationResult()
        argv, kwargs = runner.calls[0]
        assert argv[0] == "osascript"
        assert "display notification" in " ".join(argv)
        assert kwargs["shell"] is False
        assert kwargs["timeout"] == 5.0

    def test_linux_command(self) -> None:
        runner = _Runner()

        result = _notify(
            environ={"POSEIDON_NOTIFY_DESKTOP": "1"},
            platform="linux",
            runner=runner,
        )

        assert result == NotificationResult()
        argv, kwargs = runner.calls[0]
        assert argv[0] == "notify-send"
        assert "run-123" in argv[-1]
        assert kwargs["shell"] is False
        assert kwargs["timeout"] == 5.0

    @pytest.mark.parametrize("platform", ["freebsd", "cygwin", "aix"])
    def test_unsupported_platform_is_noop(self, platform: str) -> None:
        runner = _Runner()

        result = _notify(
            environ={"POSEIDON_NOTIFY_DESKTOP": "1"},
            platform=platform,
            runner=runner,
        )

        assert result == NotificationResult()
        assert runner.calls == []

    def test_missing_command_is_channel_failure(self) -> None:
        runner = _Runner(exc=FileNotFoundError("missing"))
        logged = Mock()

        with patch("poseidon.notifications.log_event", logged):
            result = _notify(
                environ={"POSEIDON_NOTIFY_DESKTOP": "1"},
                runner=runner,
            )

        assert result.desktop_error == "FileNotFoundError"
        assert logged.call_args.kwargs["channel"] == "desktop"


class TestChannelIsolation:
    def test_desktop_failure_does_not_block_webhook(self) -> None:
        opener = _Opener()
        logged = Mock()

        with patch("poseidon.notifications.log_event", logged):
            result = _notify(
                environ={
                    "POSEIDON_NOTIFY_DESKTOP": "1",
                    "POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run",
                },
                runner=_Runner(exc=RuntimeError("desktop boom")),
                opener=opener,
            )

        assert result.desktop_error == "RuntimeError"
        assert result.webhook_error is None
        assert len(opener.requests) == 1

    def test_webhook_failure_does_not_block_desktop(self) -> None:
        runner = _Runner()
        logged = Mock()

        with patch("poseidon.notifications.log_event", logged):
            result = _notify(
                environ={
                    "POSEIDON_NOTIFY_DESKTOP": "1",
                    "POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run",
                },
                runner=runner,
                opener=_Opener(exc=RuntimeError("webhook boom")),
            )

        assert result.desktop_error is None
        assert result.webhook_error == "RuntimeError"
        assert len(runner.calls) == 1

    def test_both_failures_are_reported(self) -> None:
        logged = Mock()

        with patch("poseidon.notifications.log_event", logged):
            result = _notify(
                environ={
                    "POSEIDON_NOTIFY_DESKTOP": "1",
                    "POSEIDON_NOTIFY_WEBHOOK_URL": "https://hooks.test/run",
                },
                runner=_Runner(exc=RuntimeError("desktop boom")),
                opener=_Opener(exc=RuntimeError("webhook boom")),
            )

        assert result.desktop_error == "RuntimeError"
        assert result.webhook_error == "RuntimeError"
        assert logged.call_count == 2


def _response() -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=_REPORT))]
    )


def _phase_inputs(tmp_path: Path) -> Path:
    skills = tmp_path / ".meta-skills"
    skills.mkdir(exist_ok=True)
    (skills / "02-egm-goldfish-audit.md").write_text(
        "Immutable phase instructions.", encoding="utf-8"
    )
    spec_file = tmp_path / "specs" / "US-009.spec.md"
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    spec_file.write_text(
        make_spec(us_id="US-009", status="draft", goldfish_audit="pending"),
        encoding="utf-8",
    )
    return spec_file


def _runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    console = Console(
        file=StringIO(),
        force_terminal=False,
        color_system=None,
        width=120,
    )
    return PhaseRunner(console=console)


def _write_config(tmp_path: Path, body: str) -> None:
    (tmp_path / "config.yaml").write_text(body, encoding="utf-8")


class TestPhaseRunnerIntegration:
    def test_success_order_and_single_call(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        workspace = tmp_path.parent / f"{tmp_path.name}-workspace"
        workspace.mkdir()
        _write_config(
            tmp_path,
            "version: '1.0.0'\n"
            "workspace:\n"
            "  export: icm\n"
            f"  root: '{workspace.as_posix()}'\n"
            "  auto: true\n",
        )
        runner = _runner(tmp_path, monkeypatch)
        order: list[str] = []
        calls: list[dict[str, object]] = []

        monkeypatch.setattr(
            runner, "_evaluate_run_policies", lambda *args: order.append("policy")
        )
        monkeypatch.setattr(
            "poseidon.core.export_otlp_metrics",
            lambda metrics: order.append("metrics") or True,
        )
        monkeypatch.setattr(
            "poseidon.core.flush_otlp_events",
            lambda: order.append("flush") or True,
        )
        monkeypatch.setattr(
            "poseidon.core.clear_run_context", lambda: order.append("cleanup")
        )
        monkeypatch.setattr(
            "poseidon.workspace.auto_export_if_enabled",
            lambda config, phase: order.append("auto_export"),
        )

        def fake_notify(**kwargs: object) -> NotificationResult:
            order.append("notify")
            calls.append(kwargs)
            return NotificationResult()

        monkeypatch.setattr("poseidon.core.notify_run_end", fake_notify)

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            result = runner.run("1b", str(spec_file), "modelo")

        assert result == _REPORT
        assert order == [
            "auto_export",
            "policy",
            "metrics",
            "flush",
            "cleanup",
            "notify",
        ]
        assert len(calls) == 1
        assert calls[0]["phase"] == "1b"
        assert calls[0]["status"] == "success"
        assert calls[0]["error_type"] is None
        assert calls[0]["run_context"]["run_id"]

    def test_failure_order_and_error_status(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        runner = _runner(tmp_path, monkeypatch)
        order: list[str] = []
        calls: list[dict[str, object]] = []

        monkeypatch.setattr(
            runner, "_evaluate_run_policies", lambda *args: order.append("policy")
        )
        monkeypatch.setattr(
            "poseidon.core.export_otlp_metrics",
            lambda metrics: order.append("metrics") or True,
        )
        monkeypatch.setattr(
            "poseidon.core.flush_otlp_events",
            lambda: order.append("flush") or True,
        )
        monkeypatch.setattr(
            "poseidon.core.clear_run_context", lambda: order.append("cleanup")
        )

        def fake_notify(**kwargs: object) -> NotificationResult:
            order.append("notify")
            calls.append(kwargs)
            return NotificationResult()

        monkeypatch.setattr("poseidon.core.notify_run_end", fake_notify)

        with patch(
            "poseidon.core.litellm.completion", side_effect=RuntimeError("boom")
        ):
            with pytest.raises(CompletionError, match="boom"):
                runner.run("1b", str(spec_file), "modelo")

        assert order == ["policy", "metrics", "flush", "cleanup", "notify"]
        assert len(calls) == 1
        assert calls[0]["status"] == "error"
        assert calls[0]["error_type"] == "CompletionError"

    def test_pre_start_validation_sends_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        runner = _runner(tmp_path, monkeypatch)
        notify = Mock()
        monkeypatch.setattr("poseidon.core.notify_run_end", notify)

        with pytest.raises(InputValidationError):
            runner.run("1b", str(spec_file), "", executor="api")

        notify.assert_not_called()

    def test_invalid_executor_sends_nothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        runner = _runner(tmp_path, monkeypatch)
        notify = Mock()
        monkeypatch.setattr("poseidon.core.notify_run_end", notify)

        with pytest.raises(InputValidationError):
            runner.run("1b", str(spec_file), "modelo", executor="nope")

        notify.assert_not_called()


class TestStaticScope:
    def test_notifications_imports_are_allowed(self) -> None:
        source = _source("notifications.py")
        tree = ast.parse(source)
        stdlib = set(sys.stdlib_module_names)
        modules: list[str] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module)

        for module in modules:
            root = module.split(".")[0]
            assert root in stdlib or module == "poseidon.utils", module

    def test_no_dynamic_import_in_notifications(self) -> None:
        source = _source("notifications.py")

        assert "importlib" not in source
        assert "__import__" not in source

    def test_single_notify_call_site_in_core(self) -> None:
        tree = ast.parse(_source("core.py"))
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "notify_run_end"
        ]

        assert len(calls) == 1

    def test_no_config_key_or_cli_argument(self) -> None:
        notifications = _source("notifications.py")
        main = _source("main.py")
        config = _source("config_manager.py")

        assert "config.yaml" not in notifications
        assert "config_manager" not in notifications
        assert "notify" not in main.lower()
        assert "notify" not in config.lower()


def _source(name: str) -> str:
    return (
        Path(__file__).resolve().parents[1] / "src" / "poseidon" / name
    ).read_text(encoding="utf-8")
