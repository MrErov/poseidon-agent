"""US-011: policy stage separation and real enforcement (TDD seed)."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec

from poseidon import utils
from poseidon.config_manager import ConfigManager
from poseidon.core import PhaseRunner
from poseidon.exceptions import CompletionError, ConfigValidationError

_REPORT = make_report(
    spec_id="US-011", spec_version="0.3.0", audit_round=1, verdict="audited"
)
_SPEC_CONTENT = make_spec(
    us_id="US-011", status="draft", goldfish_audit="pending", drift_report="pending"
)
_RUN_CONTEXT_KEYS = {
    "run_id",
    "phase_id",
    "attempt",
    "spec_hash",
    "executor",
    "model",
    "policy_version",
    "parent_span_id",
}
_FINAL_EVENT_KEYS = {
    "phase",
    "message_count",
    "response_length",
    "error",
    "error_type",
    "status",
    "event",
} | _RUN_CONTEXT_KEYS


@pytest.fixture(autouse=True)
def _reset_observability(monkeypatch: pytest.MonkeyPatch):
    for name in ("POSEIDON_LOG_JSON", "POSEIDON_OTLP_ENDPOINT", "TRACEPARENT"):
        monkeypatch.delenv(name, raising=False)
    utils._LOG_FILE = None
    utils.clear_run_context()
    yield
    utils.clear_run_context()
    utils._LOG_FILE = None


def _response(content: str = _REPORT) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def _write_config(root: Path, data: dict) -> Path:
    config = root / "config.yaml"
    config.write_text(yaml.dump(data), encoding="utf-8")
    return config


def _phase_inputs(root: Path, phase: str = "1b") -> Path:
    skills = root / ".meta-skills"
    skills.mkdir(exist_ok=True)
    filenames = {"1a": "01-sdd-spec-writer.md", "1b": "02-egm-goldfish-audit.md"}
    (skills / filenames[phase]).write_text("Immutable phase instructions.", encoding="utf-8")
    spec_file = root / "specs" / "US-011.spec.md"
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    spec_file.write_text(_SPEC_CONTENT, encoding="utf-8")
    return spec_file


def _runner(root: Path, monkeypatch: pytest.MonkeyPatch) -> PhaseRunner:
    monkeypatch.chdir(root)
    utils._LOG_FILE = None
    console = Console(file=StringIO(), force_terminal=False, color_system=None, width=120)
    return PhaseRunner(console=console)


def _events(root: Path) -> list[dict]:
    log_file = root / ".poseidon" / "logs" / "poseidon.log.jsonl"
    if not log_file.exists():
        return []
    return [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]


def _decisions(root: Path) -> list[dict]:
    return [event for event in _events(root) if event["event"] == "policy_decision"]


def _preflight_config(action: str = "deny", mode: str = "observe") -> dict:
    return {
        "version": "1.0.0",
        "policy_mode": mode,
        "policies": [
            {
                "id": "preflight-api",
                "when": "executor == 'api'",
                "action": action,
                "stage": "preflight",
            }
        ],
    }


def _terminal_config(action: str = "deny", mode: str = "enforce") -> dict:
    return {
        "version": "1.0.0",
        "policy_mode": mode,
        "policies": [{"id": "terminal-api", "when": "executor == 'api'", "action": action}],
    }


def test_t1_stage_filtering_order_and_two_arg_equivalence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from poseidon.utils import evaluate_policy, evaluate_policy_stage

    logged: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        utils, "log_event", lambda event_type, **data: logged.append((event_type, data))
    )
    event = {
        "event": "phase_start",
        "phase": "1a",
        "executor": "api",
        "model": "modelo",
        "run_id": "run-1",
        "phase_id": "1a",
        "attempt": 1,
        "spec_hash": "abc",
        "policy_version": "1.0.0",
        "parent_span_id": "",
    }
    config = {
        "version": "1.0.0",
        "policies": [
            {
                "id": "first-allow",
                "when": "executor == 'api'",
                "action": "allow",
                "stage": "preflight",
            },
            {
                "id": "second-deny",
                "when": "executor == 'api'",
                "action": "deny",
                "stage": "preflight",
            },
        ],
    }

    result = evaluate_policy_stage(event, config, stage="preflight")

    assert result == {
        "rule_id": "first-allow",
        "action": "allow",
        "evidence": {"executor": "api"},
        "stage": "preflight",
        "mode": "observe",
        "enforced": False,
    }
    assert logged == [
        (
            "policy_decision",
            {
                **event,
                "rule_id": "first-allow",
                "action": "allow",
                "evidence": {"executor": "api"},
                "stage": "preflight",
                "mode": "observe",
                "enforced": False,
            },
        )
    ]

    terminal_only = {
        "version": "1.0.0",
        "policies": [{"id": "terminal", "when": "executor == 'api'", "action": "deny"}],
    }
    before = len(logged)
    assert evaluate_policy_stage(event, terminal_only, stage="preflight") is None
    assert len(logged) == before

    two_arg = evaluate_policy(event, terminal_only)
    assert two_arg is not None
    assert two_arg["stage"] == "terminal"
    assert two_arg["mode"] == "observe"
    assert two_arg["enforced"] is False

    with pytest.raises(ValueError):
        evaluate_policy_stage(event, terminal_only, stage="bogus")


def test_t2_preflight_observe_logs_decision_before_phase_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _phase_inputs(tmp_path)
    _write_config(tmp_path, _preflight_config(action="deny", mode="observe"))
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        result = runner.run("1b", str(spec), "modelo")

    assert result == _REPORT
    events = _events(tmp_path)
    decisions = [event for event in events if event["event"] == "policy_decision"]
    assert len(decisions) == 1
    decision = decisions[0]
    assert decision["rule_id"] == "preflight-api"
    assert decision["stage"] == "preflight"
    assert decision["mode"] == "observe"
    assert decision["enforced"] is False
    assert events.index(decision) < next(
        index for index, event in enumerate(events) if event["event"] == "phase_start"
    )


def test_t3_preflight_enforce_blocks_before_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.exceptions import PolicyViolationError

    spec = _phase_inputs(tmp_path)
    _write_config(tmp_path, _preflight_config(action="deny", mode="enforce"))
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    order: list[str] = []
    terminal_eval = Mock(return_value=None)
    completion = Mock(return_value=_response())

    monkeypatch.setattr(
        "poseidon.core.export_otlp_metrics",
        lambda metrics: order.append("metrics") or True,
    )
    monkeypatch.setattr(
        "poseidon.core.flush_otlp_events", lambda: order.append("flush") or False
    )
    monkeypatch.setattr(
        "poseidon.core.clear_run_context", lambda: order.append("cleanup")
    )

    def fake_notify(**kwargs: object) -> None:
        order.append("notify")
        assert kwargs["status"] == "error"
        assert kwargs["error_type"] == "PolicyViolationError"

    monkeypatch.setattr("poseidon.core.notify_run_end", fake_notify)
    monkeypatch.setattr("poseidon.core.evaluate_policy", terminal_eval)

    with patch("poseidon.core.litellm.completion", completion):
        with pytest.raises(PolicyViolationError, match="preflight-api"):
            runner.run("1b", str(spec), "modelo")

    completion.assert_not_called()
    terminal_eval.assert_not_called()
    assert order == ["metrics", "flush", "cleanup", "notify"]
    assert not (tmp_path / "specs" / "US-011.audit.1.md").exists()
    decisions = _decisions(tmp_path)
    assert len(decisions) == 1
    assert decisions[0]["stage"] == "preflight"
    assert decisions[0]["mode"] == "enforce"
    assert decisions[0]["enforced"] is True


def test_t4_terminal_enforce_fails_after_terminal_steps_and_keeps_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.exceptions import PolicyViolationError

    spec = _phase_inputs(tmp_path)
    _write_config(tmp_path, _terminal_config(action="deny", mode="enforce"))
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        "poseidon.core.export_otlp_metrics",
        lambda metrics: captured.update(
            status=metrics.attributes["status"],
            counters=metrics.counters,
        )
        or True,
    )

    def fake_notify(**kwargs: object) -> None:
        captured["notify_status"] = kwargs["status"]
        captured["notify_error_type"] = kwargs["error_type"]

    monkeypatch.setattr("poseidon.core.notify_run_end", fake_notify)

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        with pytest.raises(PolicyViolationError, match="terminal-api"):
            runner.run("1b", str(spec), "modelo")

    artifact = tmp_path / "specs" / "US-011.audit.1.md"
    assert artifact.is_file()
    assert artifact.read_text(encoding="utf-8") == _REPORT
    decisions = _decisions(tmp_path)
    assert len(decisions) == 1
    assert decisions[0]["stage"] == "terminal"
    assert decisions[0]["mode"] == "enforce"
    assert decisions[0]["enforced"] is True
    assert captured["status"] == "error"
    assert captured["notify_status"] == "error"
    assert captured["notify_error_type"] == "PolicyViolationError"


def test_t5_terminal_enforce_on_failed_run_preserves_original_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _phase_inputs(tmp_path)
    _write_config(tmp_path, _terminal_config(action="deny", mode="enforce"))
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    captured: dict[str, object] = {}

    def fake_notify(**kwargs: object) -> None:
        captured["status"] = kwargs["status"]
        captured["error_type"] = kwargs["error_type"]

    monkeypatch.setattr("poseidon.core.notify_run_end", fake_notify)

    with patch("poseidon.core.litellm.completion", side_effect=RuntimeError("boom")):
        with pytest.raises(CompletionError, match="boom"):
            runner.run("1b", str(spec), "modelo")

    decisions = _decisions(tmp_path)
    assert len(decisions) == 1
    assert decisions[0]["stage"] == "terminal"
    assert decisions[0]["enforced"] is False
    assert captured["status"] == "error"
    assert captured["error_type"] == "CompletionError"


def test_t6_legacy_config_keeps_terminal_observe_behavior(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _phase_inputs(tmp_path)
    _write_config(
        tmp_path,
        {
            "version": "1.0.0",
            "policies": [
                {"id": "allow-api", "when": "executor == 'api'", "action": "allow"}
            ],
        },
    )
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    calls: list[dict] = []
    original = utils.evaluate_policy

    def capture(event: dict, config: dict) -> dict | None:
        calls.append(event)
        return original(event, config)

    monkeypatch.setattr("poseidon.core.evaluate_policy", capture)

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        result = runner.run("1b", str(spec), "modelo")

    assert result == _REPORT
    assert len(calls) == 1
    assert set(calls[0]) == _FINAL_EVENT_KEYS
    decisions = _decisions(tmp_path)
    assert len(decisions) == 1
    assert decisions[0]["stage"] == "terminal"
    assert decisions[0]["mode"] == "observe"
    assert decisions[0]["enforced"] is False


def test_t7_invalid_policy_config_values_raise(tmp_path: Path) -> None:
    config = _write_config(
        tmp_path,
        {"version": "1.0.0", "policy_mode": "audit", "policies": []},
    )
    with pytest.raises(ConfigValidationError, match="policy_mode"):
        ConfigManager(config).load()

    config = _write_config(
        tmp_path,
        {
            "version": "1.0.0",
            "policies": [
                {"id": "r1", "when": "x == 1", "action": "deny", "stage": "later"}
            ],
        },
    )
    with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.stage"):
        ConfigManager(config).load()


def test_t8_empty_policies_and_evaluator_errors_do_not_change_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_root = tmp_path / "empty"
    empty_root.mkdir()
    empty_spec = _phase_inputs(empty_root)
    _write_config(empty_root, {"version": "1.0.0", "policies": []})
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    empty_runner = _runner(empty_root, monkeypatch)
    terminal_eval = Mock(return_value=None)
    preflight_eval = Mock(return_value=None)
    monkeypatch.setattr("poseidon.core.evaluate_policy", terminal_eval)
    monkeypatch.setattr(
        "poseidon.core.evaluate_policy_stage", preflight_eval, raising=False
    )

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        assert empty_runner.run("1b", str(empty_spec), "modelo") == _REPORT

    terminal_eval.assert_not_called()
    preflight_eval.assert_not_called()

    error_root = tmp_path / "error"
    error_root.mkdir()
    error_spec = _phase_inputs(error_root)
    _write_config(error_root, _preflight_config(action="deny", mode="enforce"))
    error_runner = _runner(error_root, monkeypatch)
    order: list[str] = []
    monkeypatch.setattr(
        "poseidon.core.evaluate_policy_stage",
        Mock(side_effect=RuntimeError("eval boom")),
    )
    monkeypatch.setattr(
        "poseidon.core.export_otlp_metrics",
        lambda metrics: order.append("metrics") or True,
    )
    monkeypatch.setattr(
        "poseidon.core.flush_otlp_events", lambda: order.append("flush") or False
    )
    monkeypatch.setattr(
        "poseidon.core.clear_run_context", lambda: order.append("cleanup")
    )
    monkeypatch.setattr(
        "poseidon.core.notify_run_end", lambda **kwargs: order.append("notify")
    )

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        assert error_runner.run("1b", str(error_spec), "modelo") == _REPORT

    assert order == ["metrics", "flush", "cleanup", "notify"]
    errors = [
        event
        for event in _events(error_root)
        if event["event"] == "error" and "eval boom" in str(event.get("error", ""))
    ]
    assert len(errors) == 1
    assert _decisions(error_root) == []
