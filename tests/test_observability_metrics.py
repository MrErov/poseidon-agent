"""US-005: PhaseRunner integration for OTLP metrics (TDD seed)."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec

from poseidon import metrics, utils
from poseidon.core import PhaseRunner
from poseidon.exceptions import (
    ArtifactSaveError,
    CompletionError,
    IllegalTransitionError,
    InputValidationError,
)


def _report(audit_round: int) -> str:
    return make_report(
        spec_id="US-005",
        spec_version="0.3.0",
        audit_round=audit_round,
        verdict="audited",
    )


_REPORT = _report(1)


def _next_round(spec_file: Path) -> int:
    rounds = []
    for path in spec_file.parent.glob("US-005.audit.*.md"):
        try:
            rounds.append(int(path.name.split(".audit.", 1)[1].split(".md", 1)[0]))
        except ValueError:
            continue
    return max(rounds, default=0) + 1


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
        make_spec(us_id="US-005", status="draft", goldfish_audit="pending"),
        encoding="utf-8",
    )
    return spec_file


def _runner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    output: StringIO | None = None,
) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    console = Console(
        file=output if output is not None else StringIO(),
        force_terminal=False,
        color_system=None,
        width=120,
    )
    return PhaseRunner(console=console)


def _events(tmp_path: Path) -> list[dict]:
    log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    if not log_file.exists():
        return []
    return [json.loads(line) for line in log_file.read_text("utf-8").splitlines()]


def _run_success(runner: PhaseRunner, spec_file: Path, **kwargs):
    report = _report(_next_round(spec_file))
    with patch("poseidon.core.litellm.completion", return_value=_response(report)):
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

    def test_duration_includes_run_context_setup(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)
        now = [100.0]
        build_context = runner._build_run_context

        def slow_build_context(*args, **kwargs):
            now[0] += 3.0
            return build_context(*args, **kwargs)

        monkeypatch.setattr(runner, "_build_run_context", slow_build_context)
        monkeypatch.setattr("poseidon.core.time.monotonic", lambda: now[0])

        with patch("poseidon.core.export_otlp_metrics", exported):
            _run_success(runner, spec_file)

        assert exported.call_args.args[0].duration_seconds == 3.0

    def test_resume_counts_retries_resumes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        (tmp_path / ".meta-skills" / "01-sdd-spec-writer.md").write_text(
            "Immutable phase instructions.", encoding="utf-8"
        )
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)
        resumed_spec = _response(
            "---\nstatus: draft\ngoldfish_audit: pending\n"
            "drift_report: pending\n---\n# Resumed spec"
        )

        with (
            patch("poseidon.core.export_otlp_metrics", exported),
            patch("poseidon.core.litellm.completion", return_value=resumed_spec),
        ):
            runner.run("1a", str(spec_file), "modelo", resume_session="missing.json")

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
            _run_success(runner, spec_file, force=True, approved_by="Navigator")

        run_metrics = exported.call_args.args[0]
        assert run_metrics.counters[metrics.HUMAN_OVERRIDES] == 1

    def test_force_below_audit_limit_is_not_human_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with patch("poseidon.core.export_otlp_metrics", exported):
            _run_success(runner, spec_file, force=True)

        assert metrics.HUMAN_OVERRIDES not in exported.call_args.args[0].counters

    def test_audit_limit_without_force_is_not_human_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        for number in (1, 2, 3):
            (spec_file.parent / f"US-005.audit.{number}.md").write_text("old", encoding="utf-8")
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        exported = Mock(return_value=True)

        with (
            patch("poseidon.core.export_otlp_metrics", exported),
            pytest.raises(InputValidationError, match="Goldfish audit limit"),
        ):
            _run_success(runner, spec_file)

        assert metrics.HUMAN_OVERRIDES not in exported.call_args.args[0].counters

    def test_local_executor_clears_usage_and_emits_no_token_metrics(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        runner.execution_engine.last_usage = {
            "prompt_tokens": 99,
            "completion_tokens": 88,
            "cost_usd": 1.0,
        }
        runner.execution_engine.delegator.execute = Mock(return_value=_REPORT)
        exported = Mock(return_value=True)

        with patch("poseidon.core.export_otlp_metrics", exported):
            content = runner.run(
                "1b", str(spec_file), "modelo", executor="claude-code"
            )

        run_metrics = exported.call_args.args[0]
        assert content == _REPORT
        assert run_metrics.token_counts == {}
        assert run_metrics.cost_usd is None

    def test_invalid_usage_does_not_fail_or_emit_token_metrics(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
        runner = _runner(tmp_path, monkeypatch)
        response = _response()
        response.usage = SimpleNamespace(prompt_tokens=-1, completion_tokens="many")
        response._hidden_params = {"response_cost": float("nan")}
        exported = Mock(return_value=True)

        with (
            patch("poseidon.core.export_otlp_metrics", exported),
            patch("poseidon.core.litellm.completion", return_value=response),
        ):
            content = runner.run("1b", str(spec_file), "modelo")

        run_metrics = exported.call_args.args[0]
        assert content == _REPORT
        assert run_metrics.token_counts == {}
        assert run_metrics.cost_usd is None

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
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", lambda: (False, {}))

        def invoke(root: Path, metrics_enabled: bool):
            root.mkdir()
            spec_file = _phase_inputs(root)
            output = StringIO()
            runner = _runner(root, monkeypatch, output)
            utils._LOG_FILE = None
            if metrics_enabled:
                monkeypatch.setenv(
                    "POSEIDON_OTLP_METRICS_ENDPOINT",
                    "http://collector:4318/v1/metrics",
                )
            else:
                monkeypatch.delenv("POSEIDON_OTLP_METRICS_ENDPOINT", raising=False)
            flushed = Mock()
            with patch("poseidon.core.flush_otlp_events", flushed):
                content = _run_success(runner, spec_file)
            flushed.assert_called_once()
            artifact = spec_file.parent / "US-005.audit.1.md"
            return content, artifact.read_bytes(), output.getvalue()

        baseline = invoke(tmp_path / "baseline", metrics_enabled=False)
        failed_export = invoke(tmp_path / "failed-export", metrics_enabled=True)

        assert failed_export == baseline
        errors = [
            event
            for event in _events(tmp_path / "failed-export")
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
