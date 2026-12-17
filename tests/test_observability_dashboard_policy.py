"""US-003: dashboard hook and policy evaluation integration tests (TDD seed)."""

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
from poseidon.exceptions import CompletionError, ConfigValidationError, InputValidationError

_REPORT = make_report(
    spec_id="US-003", spec_version="0.3.0", audit_round=1, verdict="audited"
)
_NEW_SPEC = (
    "---\nstatus: draft\ngoldfish_audit: pending\n"
    "drift_report: pending\n---\n# New spec"
)
_SPEC_CONTENT = make_spec(
    us_id="US-003", status="draft", goldfish_audit="pending", drift_report="pending"
)
_FINAL_EVENT_KEYS = {
    "phase",
    "executor",
    "model",
    "message_count",
    "response_length",
    "error",
    "error_type",
    "status",
    "event",
    "run_id",
    "phase_id",
    "attempt",
    "spec_hash",
    "policy_version",
    "parent_span_id",
}
_CORRELATION_KEYS = (
    "run_id",
    "phase_id",
    "attempt",
    "spec_hash",
    "executor",
    "model",
    "policy_version",
    "parent_span_id",
)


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


def _write_config(tmp_path: Path, data: dict | None = None, raw: str | None = None) -> Path:
    config = tmp_path / "config.yaml"
    if raw is not None:
        config.write_text(raw, encoding="utf-8")
    elif data is not None:
        config.write_text(yaml.dump(data), encoding="utf-8")
    return config


def _phase_inputs(
    tmp_path: Path,
    phase: str = "1a",
    spec_name: str = "specs/US-003.spec.md",
    create_spec: bool = True,
) -> Path:
    skills = tmp_path / ".meta-skills"
    skills.mkdir(exist_ok=True)
    filenames = {
        "1a": "01-sdd-spec-writer.md",
        "1b": "02-egm-goldfish-audit.md",
        "0": "00-context-bootstrap.md",
    }
    (skills / filenames[phase]).write_text("Immutable phase instructions.", encoding="utf-8")
    spec_file = tmp_path / spec_name
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    if create_spec:
        spec_file.write_text(_SPEC_CONTENT, encoding="utf-8")
    return spec_file


def _runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: StringIO) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    console = Console(file=output, force_terminal=False, color_system=None, width=120)
    return PhaseRunner(console=console)


def _events(tmp_path: Path) -> list[dict]:
    log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    if not log_file.exists():
        return []
    return [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]


def _policy_events(tmp_path: Path) -> list[dict]:
    return [e for e in _events(tmp_path) if e["event"] == "policy_decision"]


def _matching_policy() -> list[dict]:
    return [{"id": "allow-api", "when": "executor == 'api'", "action": "allow"}]


class TestDashboardHook:
    """T-1: dashboard is created only on phase 1a success with an artifact."""

    def test_dashboard_created_on_spec_success(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        runner = _runner(tmp_path, monkeypatch, StringIO())
        call_order: list[str] = []
        original_save = PhaseRunner._save_artifact

        def track_save(self, *args, **kwargs):
            result = original_save(self, *args, **kwargs)
            call_order.append("save_artifact")
            return result

        def track_dashboard(*args, **kwargs):
            call_order.append("create_dashboard")
            return original_dashboard(*args, **kwargs)

        original_dashboard = utils.create_dashboard
        monkeypatch.setattr("poseidon.core.create_dashboard", track_dashboard)
        monkeypatch.setattr(PhaseRunner, "_save_artifact", track_save)

        with patch("poseidon.core.litellm.completion", return_value=_response(_NEW_SPEC)):
            runner.run("1a", str(spec), "modelo")

        dashboard_path = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert dashboard_path.is_file()
        data = json.loads(dashboard_path.read_text(encoding="utf-8"))
        assert len(data["panels"]) == 8
        assert call_order == ["save_artifact", "create_dashboard"]

    def test_dashboard_created_on_spec_alias(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        runner = _runner(tmp_path, monkeypatch, StringIO())
        dashboard_mock = Mock(wraps=utils.create_dashboard)
        monkeypatch.setattr("poseidon.core.create_dashboard", dashboard_mock)

        with patch("poseidon.core.litellm.completion", return_value=_response(_NEW_SPEC)):
            runner.run("spec", str(spec), "modelo")

        dashboard_mock.assert_called_once()

    def test_dashboard_not_called_on_other_phase(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        dashboard = Mock()
        monkeypatch.setattr("poseidon.core.create_dashboard", dashboard)
        runner = _runner(tmp_path, monkeypatch, StringIO())
        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        dashboard.assert_not_called()
        dashboard_path = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert not dashboard_path.exists()

    def test_dashboard_not_called_on_failed_spec(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        dashboard = Mock()
        monkeypatch.setattr("poseidon.core.create_dashboard", dashboard)
        runner = _runner(tmp_path, monkeypatch, StringIO())
        with patch("poseidon.core.litellm.completion", side_effect=RuntimeError("boom")):
            with pytest.raises(CompletionError):
                runner.run("1a", str(spec), "modelo")

        dashboard.assert_not_called()
        dashboard_path = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert not dashboard_path.exists()

    def test_dashboard_not_called_when_no_artifact(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, spec_name="specs/.spec.md")
        dashboard = Mock()
        monkeypatch.setattr("poseidon.core.create_dashboard", dashboard)
        runner = _runner(tmp_path, monkeypatch, StringIO())
        with patch("poseidon.core.litellm.completion", return_value=_response(_NEW_SPEC)):
            runner.run("1a", str(spec), "modelo")

        dashboard.assert_not_called()
        dashboard_path = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert not dashboard_path.exists()

    def test_dashboard_failure_does_not_fail_phase(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        output = StringIO()
        runner = _runner(tmp_path, monkeypatch, output)
        stdout_before: list[str] = []

        def failing_dashboard():
            stdout_before.append(output.getvalue())
            raise OSError("disk full")

        with patch("poseidon.core.litellm.completion", return_value=_response(_NEW_SPEC)):
            with patch("poseidon.core.create_dashboard", side_effect=failing_dashboard):
                result = runner.run("1a", str(spec), "modelo")

        assert result == _NEW_SPEC
        fatal = [e for e in _events(tmp_path) if e["event"] == "fatal_error"]
        assert len(fatal) == 1
        assert fatal[0]["error"] == "dashboard generation failed"
        # Artifact is preserved
        assert spec.is_file()
        assert spec.read_text(encoding="utf-8") == _NEW_SPEC
        # Stdout unchanged after the dashboard failure
        assert output.getvalue() == stdout_before[-1]
        # Neither a partial target nor its atomic temporary file remains
        dashboard_path = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert not dashboard_path.exists()
        assert not dashboard_path.with_suffix(".json.tmp").exists()

    def test_dashboard_generation_survives_policy_evaluation_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-1: dashboard output is independent of terminal policy errors."""
        spec = _phase_inputs(tmp_path)
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        dashboard = Mock(wraps=utils.create_dashboard)
        monkeypatch.setattr("poseidon.core.create_dashboard", dashboard)
        monkeypatch.setattr(
            "poseidon.core.evaluate_policy", Mock(side_effect=RuntimeError("eval boom"))
        )
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response(_NEW_SPEC)):
            result = runner.run("1a", str(spec), "modelo")

        assert result == _NEW_SPEC
        dashboard.assert_called_once_with()
        dashboard_path = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert len(json.loads(dashboard_path.read_text(encoding="utf-8"))["panels"]) == 8

    def test_dashboard_generation_survives_policy_config_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-1: dashboard output is independent of terminal config errors."""
        spec = _phase_inputs(tmp_path)
        _write_config(tmp_path, raw="invalid: [yaml\n")
        dashboard = Mock(wraps=utils.create_dashboard)
        monkeypatch.setattr("poseidon.core.create_dashboard", dashboard)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response(_NEW_SPEC)):
            result = runner.run("1a", str(spec), "modelo")

        assert result == _NEW_SPEC
        dashboard.assert_called_once_with()
        dashboard_path = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert dashboard_path.is_file()


class TestPolicyConfigValidation:
    """T-2: ConfigManager validates policies structurally."""

    def test_valid_policies_load(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        data = ConfigManager(config).load()
        assert data["policies"] == _matching_policy()

    def test_absent_policies_load(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, {"version": "1.0.0"})
        data = ConfigManager(config).load()
        assert "policies" not in data

    def test_empty_policies_list_load(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, {"policies": []})
        data = ConfigManager(config).load()
        assert data["policies"] == []

    def test_null_policies_raises(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, raw="policies: null\n")
        with pytest.raises(ConfigValidationError, match="policies"):
            ConfigManager(config).load()

    def test_non_list_policies_raises(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, raw="policies: notalist\n")
        with pytest.raises(ConfigValidationError, match="policies"):
            ConfigManager(config).load()

    def test_non_mapping_rule_raises(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, raw="policies:\n  - notarule\n")
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]"):
            ConfigManager(config).load()

    def test_missing_id_raises(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, {"policies": [{"when": "x == 1", "action": "allow"}]})
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.id"):
            ConfigManager(config).load()

    def test_blank_id_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path, {"policies": [{"id": "", "when": "x == 1", "action": "allow"}]}
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.id"):
            ConfigManager(config).load()

    def test_non_string_id_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path, {"policies": [{"id": 123, "when": "x == 1", "action": "allow"}]}
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.id"):
            ConfigManager(config).load()

    def test_non_string_when_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path, {"policies": [{"id": "r1", "when": True, "action": "allow"}]}
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.when"):
            ConfigManager(config).load()

    def test_unknown_rule_key_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path,
            {"policies": [{"id": "r1", "when": "x == 1", "action": "allow", "extra": "bad"}]},
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[0\].*extra"):
            ConfigManager(config).load()

    def test_duplicate_id_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path,
            {
                "policies": [
                    {"id": "r1", "when": "x == 1", "action": "allow"},
                    {"id": "r1", "when": "y == 2", "action": "deny"},
                ]
            },
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[1\].*duplicate id.*r1"):
            ConfigManager(config).load()

    def test_invalid_action_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path, {"policies": [{"id": "r1", "when": "x == 1", "action": "block"}]}
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.action"):
            ConfigManager(config).load()

    def test_missing_when_raises(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, {"policies": [{"id": "r1", "action": "allow"}]})
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.when"):
            ConfigManager(config).load()

    def test_blank_when_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path, {"policies": [{"id": "r1", "when": "  ", "action": "allow"}]}
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.when"):
            ConfigManager(config).load()

    def test_missing_action_raises(self, tmp_path: Path) -> None:
        config = _write_config(tmp_path, {"policies": [{"id": "r1", "when": "x == 1"}]})
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.action"):
            ConfigManager(config).load()

    def test_blank_action_raises(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path, {"policies": [{"id": "r1", "when": "x == 1", "action": ""}]}
        )
        with pytest.raises(ConfigValidationError, match=r"policies\[0\]\.action"):
            ConfigManager(config).load()

    def test_malformed_when_accepted(self, tmp_path: Path) -> None:
        config = _write_config(
            tmp_path, {"policies": [{"id": "r1", "when": "(((", "action": "allow"}]}
        )
        data = ConfigManager(config).load()
        assert data["policies"][0]["when"] == "((("


class TestPolicyEvaluation:
    """T-3: policy evaluation at run end with correlated final event."""

    def test_policy_decision_emitted_on_success(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        captured_events: list[dict] = []
        original_eval = utils.evaluate_policy

        def capture_eval(event, config):
            captured_events.append(event)
            return original_eval(event, config)

        monkeypatch.setattr("poseidon.core.evaluate_policy", capture_eval)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        # Exact evaluator input: 15 fields
        assert len(captured_events) == 1
        final_event = captured_events[0]
        assert set(final_event) == _FINAL_EVENT_KEYS
        assert final_event["event"] == "phase_end"

        # Emitted decision has correct type and correlation equality
        decisions = _policy_events(tmp_path)
        assert len(decisions) == 1
        decision = decisions[0]
        assert decision["rule_id"] == "allow-api"
        assert decision["action"] == "allow"
        assert "evidence" in decision
        assert decision["event"] == "policy_decision"
        for key in _CORRELATION_KEYS:
            assert decision[key] == final_event[key]

    def test_policy_decision_emitted_on_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        captured_events: list[dict] = []
        original_eval = utils.evaluate_policy

        def capture_eval(event, config):
            captured_events.append(event)
            return original_eval(event, config)

        monkeypatch.setattr("poseidon.core.evaluate_policy", capture_eval)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", side_effect=RuntimeError("boom")):
            with pytest.raises(CompletionError):
                runner.run("1b", str(spec), "modelo")

        assert len(captured_events) == 1
        final_event = captured_events[0]
        assert set(final_event) == _FINAL_EVENT_KEYS
        assert final_event["event"] == "error"
        decisions = _policy_events(tmp_path)
        assert len(decisions) == 1
        decision = decisions[0]
        assert decision["event"] == "policy_decision"
        for key in _CORRELATION_KEYS:
            assert decision[key] == final_event[key]

    def test_policy_decision_exported_to_otlp(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        export = Mock(return_value=True)
        monkeypatch.setattr(utils, "export_otlp_spans", export)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        export.assert_called_once()
        exported = [e for e in export.call_args.args[0] if e["event"] == "policy_decision"]
        assert len(exported) == 1
        decision = exported[0]
        assert decision["rule_id"] == "allow-api"
        assert decision["action"] == "allow"
        assert decision["evidence"] == {"executor": "api"}
        jsonl_decision = _policy_events(tmp_path)[0]
        for key in _CORRELATION_KEYS:
            assert decision[key] == jsonl_decision[key]

    def test_no_match_emits_nothing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(
            tmp_path,
            {
                "version": "1.0.0",
                "policies": [{"id": "deny-herdr", "when": "executor == 'herdr'", "action": "deny"}],
            },
        )
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        assert _policy_events(tmp_path) == []

    def test_empty_policies_no_evaluation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": []})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        runner = _runner(tmp_path, monkeypatch, StringIO())
        eval_mock = Mock(return_value=None)
        monkeypatch.setattr("poseidon.core.evaluate_policy", eval_mock)

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        eval_mock.assert_not_called()
        assert _policy_events(tmp_path) == []

    def test_first_match_wins(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(
            tmp_path,
            {
                "version": "1.0.0",
                "policies": [
                    {"id": "first", "when": "executor == 'api'", "action": "allow"},
                    {"id": "second", "when": "executor == 'api'", "action": "deny"},
                ],
            },
        )
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        decisions = _policy_events(tmp_path)
        assert len(decisions) == 1
        assert decisions[0]["rule_id"] == "first"

    def test_evaluate_called_once_before_flush(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        call_order: list[str] = []

        def track_eval(event, config):
            call_order.append("evaluate")
            return None

        def track_flush():
            call_order.append("flush")
            return False

        monkeypatch.setattr("poseidon.core.evaluate_policy", track_eval)
        monkeypatch.setattr("poseidon.core.flush_otlp_events", track_flush)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        assert call_order == ["evaluate", "flush"]

    def test_evaluation_error_does_not_change_result(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setattr(
            "poseidon.core.evaluate_policy", Mock(side_effect=RuntimeError("eval boom"))
        )
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            result = runner.run("1b", str(spec), "modelo")

        assert result == _REPORT
        errors = [
            e
            for e in _events(tmp_path)
            if e["event"] == "error" and "eval boom" in str(e.get("error", ""))
        ]
        assert len(errors) == 1

    def test_policy_evaluation_survives_dashboard_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """AC-3: terminal policy evaluation is independent of dashboard errors."""
        spec = _phase_inputs(tmp_path)
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        runner = _runner(tmp_path, monkeypatch, StringIO())
        with patch("poseidon.core.litellm.completion", return_value=_response(_NEW_SPEC)):
            with patch("poseidon.core.create_dashboard", side_effect=OSError("disk full")):
                runner.run("1a", str(spec), "modelo")

        assert len(_policy_events(tmp_path)) == 1

    def test_config_load_error_does_not_change_result(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, raw="invalid: [yaml\n")
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            result = runner.run("1b", str(spec), "modelo")

        assert result == _REPORT
        errors = [
            e
            for e in _events(tmp_path)
            if e["event"] == "error" and "policy" in str(e.get("error", "")).lower()
        ]
        assert len(errors) == 1


class TestFinalEventFields:
    """T-4: final event field values on success and exception paths."""

    def test_final_event_success_fields(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        captured_events: list[dict] = []
        original_eval = utils.evaluate_policy

        def capture_eval(event, config):
            captured_events.append(event)
            return original_eval(event, config)

        monkeypatch.setattr("poseidon.core.evaluate_policy", capture_eval)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        assert len(captured_events) == 1
        final_event = captured_events[0]
        assert set(final_event) == _FINAL_EVENT_KEYS
        assert final_event["message_count"] >= 1
        assert final_event["response_length"] == len(_REPORT)
        assert final_event["error"] is None
        assert final_event["error_type"] is None
        assert final_event["status"] == "success"
        assert final_event["event"] == "phase_end"
        decision = _policy_events(tmp_path)[0]
        for key in _FINAL_EVENT_KEYS - {"event"}:
            assert decision[key] == final_event[key]

    def test_final_event_error_fields(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b")
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        captured_events: list[dict] = []
        original_eval = utils.evaluate_policy

        def capture_eval(event, config):
            captured_events.append(event)
            return original_eval(event, config)

        monkeypatch.setattr("poseidon.core.evaluate_policy", capture_eval)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", side_effect=RuntimeError("boom")):
            with pytest.raises(CompletionError):
                runner.run("1b", str(spec), "modelo")

        assert len(captured_events) == 1
        final_event = captured_events[0]
        assert set(final_event) == _FINAL_EVENT_KEYS
        assert final_event["message_count"] >= 1
        assert final_event["response_length"] == 0
        assert "boom" in final_event["error"]
        assert final_event["error_type"] == "CompletionError"
        assert final_event["status"] == "error"
        assert final_event["event"] == "error"
        decision = _policy_events(tmp_path)[0]
        for key in _FINAL_EVENT_KEYS - {"event"}:
            assert decision[key] == final_event[key]

    def test_final_event_zero_defaults_before_llm(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path, phase="1b", create_spec=False)
        _write_config(tmp_path, {"version": "1.0.0", "policies": _matching_policy()})
        captured_events: list[dict] = []
        original_eval = utils.evaluate_policy

        def capture_eval(event, config):
            captured_events.append(event)
            return original_eval(event, config)

        monkeypatch.setattr("poseidon.core.evaluate_policy", capture_eval)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with pytest.raises(InputValidationError):
            runner.run("1b", str(spec), "modelo")

        assert len(captured_events) == 1
        final_event = captured_events[0]
        assert set(final_event) == _FINAL_EVENT_KEYS
        assert final_event["message_count"] == 0
        assert final_event["response_length"] == 0
        assert final_event["error_type"] == "InputValidationError"
        assert final_event["status"] == "error"
        assert final_event["event"] == "error"
