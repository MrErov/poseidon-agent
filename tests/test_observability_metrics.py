"""US-005: PhaseRunner integration for OTLP metrics (TDD seed)."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console

from poseidon import metrics, utils
from poseidon.core import PhaseRunner
from poseidon.exceptions import (
    ArtifactSaveError,
    CompletionError,
    IllegalTransitionError,
)

_REPORT = "---\neffective_verdict: audited\n---\n# Audit report\n"


@pytest.fixture(autouse=True)
def _reset_observability(monkeypatch: pytest.MonkeyPatch):
    for name in (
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


def _response(content: str = _REPORT) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def _phase_inputs(tmp_path: Path) -> Path:
    skills = tmp_path / ".meta-skills"
    skills.mkdir(exist_ok=True)
    (skills / "02-egm-goldfish-audit.md").write_text(
        "Immutable phase instructions.", encoding="utf-8"
    )
    spec_file = tmp_path / "specs" / "US-005.spec.md"
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    spec_file.write_text(
        "---\nus_id: US-005\nstatus: draft\ngoldfish_audit: pending\n---\n# Spec\n",
        encoding="utf-8",
    )
    return spec_file


def _runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    console = Console(file=StringIO(), force_terminal=False, color_system=None, width=120)
    return PhaseRunner(console=console)


def _events(tmp_path: Path) -> list[dict]:
    log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    if not log_file.exists():
        return []
    return [json.loads(line) for line in log_file.read_text("utf-8").splitlines()]


def _run_success(runner: PhaseRunner, spec_file: Path, **kwargs):
    with patch("poseidon.core.litellm.completion", return_value=_response()):
        return runner.run("1b", str(spec_file), "modelo", **kwargs)


class TestPhaseRunnerMetrics:
    def test_success_exports_once_before_traces(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        order: list[str] = []
        exported = Mock(side_effect=lambda run_metrics: order.append("metrics") or True)
        flushed = Mock(side_effect=lambda: order.append("traces") or True)

        with (
            patch("poseidon.core.export_otlp_metrics", exported),
            patch("poseidon.core.flush_otlp_events", flushed),
        ):
            _run_success(runner, spec_file)

        assert order == ["metrics", "traces"]
        exported.assert_called_once()
        run_metrics = exported.call_args.args[0]
        assert run_metrics.duration_seconds >= 0
        assert run_metrics.attributes == {
            "phase_id": "1b",
            "executor": "api",
            "model": "modelo",
            "status": "success",
            "policy_version": "0.0.0",
        }
        assert run_metrics.counters == {
            metrics.PHASE_RUNS: 1,
            metrics.FIRST_ATTEMPT_RUNS: 1,
            metrics.FIRST_ATTEMPT_SUCCESSES: 1,
        }
        assert run_metrics.token_counts == {}

    def test_resume_counts_retries_resumes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with patch("poseidon.core.export_otlp_metrics", exported):
            _run_success(runner, spec_file, resume_session="missing.json")

        run_metrics = exported.call_args.args[0]
        assert run_metrics.counters[metrics.RETRIES_RESUMES] == 1
        assert metrics.FIRST_ATTEMPT_RUNS not in run_metrics.counters
        assert metrics.FIRST_ATTEMPT_SUCCESSES not in run_metrics.counters

    def test_provider_error_classifies(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with (
            patch("poseidon.core.export_otlp_metrics", exported),
            patch("poseidon.core.litellm.completion", side_effect=RuntimeError("down")),
            pytest.raises(CompletionError),
        ):
            runner.run("1b", str(spec_file), "modelo")

        run_metrics = exported.call_args.args[0]
        assert run_metrics.attributes["status"] == "error"
        assert run_metrics.counters[metrics.PROVIDER_FATAL_ERRORS] == 1
        assert run_metrics.counters[metrics.FIRST_ATTEMPT_RUNS] == 1
        assert metrics.FIRST_ATTEMPT_SUCCESSES not in run_metrics.counters

    def test_artifact_error_classifies(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with (
            patch("poseidon.core.export_otlp_metrics", exported),
            patch.object(
                runner, "_save_artifact", side_effect=ArtifactSaveError("cannot save")
            ),
            pytest.raises(ArtifactSaveError),
        ):
            _run_success(runner, spec_file)

        run_metrics = exported.call_args.args[0]
        assert run_metrics.counters[metrics.INVALID_ARTIFACTS] == 1

    def test_illegal_transition_classifies(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with (
            patch("poseidon.core.export_otlp_metrics", exported),
            patch.object(
                runner.state_machine,
                "transition",
                side_effect=IllegalTransitionError("illegal"),
            ),
            pytest.raises(IllegalTransitionError),
        ):
            _run_success(runner, spec_file)

        run_metrics = exported.call_args.args[0]
        assert run_metrics.counters[metrics.ILLEGAL_TRANSITIONS] == 1

    def test_audit_limit_force_sets_human_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        for number in (1, 2, 3):
            (spec_file.parent / f"US-005.audit.{number}.md").write_text("old", encoding="utf-8")
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with patch("poseidon.core.export_otlp_metrics", exported):
            _run_success(runner, spec_file, force=True)

        run_metrics = exported.call_args.args[0]
        assert run_metrics.counters[metrics.HUMAN_OVERRIDES] == 1

    def test_disabled_metrics_do_not_import_sdk(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        runner = _runner(tmp_path, monkeypatch)
        imported = Mock()

        monkeypatch.setattr(metrics, "_try_import_otel_metrics", imported)
        _run_success(runner, spec_file)

        imported.assert_not_called()

    def test_missing_exporter_logs_error_and_preserves_run(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", lambda: (False, {}))
        flushed = Mock()

        with patch("poseidon.core.flush_otlp_events", flushed):
            content = _run_success(runner, spec_file)

        assert content == _REPORT
        flushed.assert_called_once()
        errors = [
            event
            for event in _events(tmp_path)
            if event["event"] == "error" and "OTLP metrics export failed" in event.get("error", "")
        ]
        assert len(errors) == 1

    def test_traces_without_metrics_endpoint_are_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        runner = _runner(tmp_path, monkeypatch)
        imported = Mock()
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", imported)
        flushed = Mock(return_value=True)

        with patch("poseidon.core.flush_otlp_events", flushed):
            _run_success(runner, spec_file)

        imported.assert_not_called()
        flushed.assert_called_once()

    def test_metrics_without_trace_endpoint_work_alone(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with patch("poseidon.core.export_otlp_metrics", exported):
            content = _run_success(runner, spec_file)

        assert content == _REPORT
        exported.assert_called_once()
