"""US-002: run correlation and OTLP export integration tests (TDD seed)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import uuid
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec

from poseidon import utils
from poseidon.core import PhaseRunner
from poseidon.exceptions import CompletionError

_REPORT = make_report(
    spec_id="US-002", spec_version="0.3.0", audit_round=1, verdict="audited"
)
_PHASE_FILES = {
    "0": "00-context-bootstrap.md",
    "1a": "01-sdd-spec-writer.md",
    "1b": "02-egm-goldfish-audit.md",
}


@pytest.fixture(autouse=True)
def _reset_observability(monkeypatch: pytest.MonkeyPatch):
    for name in ("POSEIDON_LOG_JSON", "POSEIDON_OTLP_ENDPOINT", "TRACEPARENT"):
        monkeypatch.delenv(name, raising=False)
    utils._LOG_FILE = None
    clear = getattr(utils, "clear_run_context", None)
    if clear is not None:
        clear()
    yield
    if clear is not None:
        clear()
    utils._LOG_FILE = None


def _response(content: str = _REPORT) -> SimpleNamespace:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def _phase_inputs(
    tmp_path: Path,
    phase: str = "1b",
    spec_name: str = "specs/US-002.spec.md",
    create_spec: bool = True,
) -> Path:
    skills = tmp_path / ".meta-skills"
    skills.mkdir(exist_ok=True)
    (skills / _PHASE_FILES[phase]).write_text("Immutable phase instructions.", encoding="utf-8")
    spec_file = tmp_path / spec_name
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    if create_spec:
        spec_file.write_text(
            make_spec(us_id="US-002", status="draft", goldfish_audit="pending"),
            encoding="utf-8",
        )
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


def _set_context() -> None:
    utils.set_run_context(
        run_id="run-1",
        phase_id="1b",
        attempt=1,
        spec_hash="abcdef123456",
        executor="api",
        model="modelo",
        policy_version="1.0.0",
        parent_span_id="",
    )


class _Span:
    def __init__(self, name: str) -> None:
        self.name = name
        self.attributes: dict[str, object] = {}
        self.ended = False

    def set_attribute(self, key: str, value: object) -> None:
        self.attributes[key] = value

    def end(self) -> None:
        self.ended = True


def _fake_otel(outcomes: list[object], on_export=None):
    batches: list[list[_Span]] = []
    exporters: list[object] = []

    class SpanExportResult:
        SUCCESS = "success"
        FAILURE = "failure"

    class OTLPSpanExporter:
        def __init__(self, endpoint: str, timeout: float) -> None:
            self.endpoint = endpoint
            self.timeout = timeout
            exporters.append(self)

        def export(self, spans: list[_Span]) -> str:
            index = len(batches)
            batches.append(list(spans))
            if on_export is not None:
                on_export(index)
            outcome = outcomes[index] if index < len(outcomes) else True
            if isinstance(outcome, BaseException):
                raise outcome
            return SpanExportResult.SUCCESS if outcome else SpanExportResult.FAILURE

    class Resource:
        @staticmethod
        def create(attributes: dict) -> dict:
            return attributes

    class Tracer:
        def start_span(self, name: str) -> _Span:
            return _Span(name)

    class TracerProvider:
        def __init__(self, resource: dict) -> None:
            self.resource = resource

        def get_tracer(self, name: str) -> Tracer:
            return Tracer()

    modules = {
        "OTLPSpanExporter": OTLPSpanExporter,
        "TracerProvider": TracerProvider,
        "Resource": Resource,
        "SERVICE_NAME": "service.name",
        "SpanExportResult": SpanExportResult,
    }
    return modules, batches, exporters


def _enable_fake_otel(monkeypatch: pytest.MonkeyPatch, outcomes: list[object], on_export=None):
    modules, batches, exporters = _fake_otel(outcomes, on_export)
    monkeypatch.setattr(utils, "_try_import_opentelemetry", lambda: (True, modules))
    return batches, exporters


class TestCorrelationContext:
    """T-2: correlation field values and defaults."""

    def test_build_run_context_values(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = tmp_path / "spec.md"
        spec.write_bytes(b"spec bytes")
        (tmp_path / "config.yaml").write_text("version: 2\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("TRACEPARENT", f"00-{'a' * 32}-{'b' * 16}-01")
        runner = PhaseRunner()

        context = runner._build_run_context("spec", str(spec), "modelo", "api", None)

        assert uuid.UUID(context["run_id"]).version == 4
        assert context["phase_id"] == "1a"
        assert context["attempt"] == 1
        assert context["spec_hash"] == hashlib.sha256(b"spec bytes").hexdigest()[:12]
        assert context["policy_version"] == "2"
        assert context["parent_span_id"] == "b" * 16
        assert context["executor"] == "api"
        assert context["model"] == "modelo"

    def test_build_run_context_defaults_and_resume(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = tmp_path / "spec.md"
        spec.write_text("spec", encoding="utf-8")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("TRACEPARENT", "malformed")
        runner = PhaseRunner()

        context = runner._build_run_context("goldfish", str(spec), None, "opencode", "session.json")

        assert context["phase_id"] == "1b"
        assert context["attempt"] == 2
        assert context["model"] == ""
        assert context["policy_version"] == "0.0.0"
        assert context["parent_span_id"] == ""
        assert context["spec_hash"] == hashlib.sha256(b"spec").hexdigest()[:12]
        assert context["spec_hash"].islower()

    def test_spec_hash_missing_unreadable_and_bad_config(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        runner = PhaseRunner()
        missing = runner._build_run_context("1a", str(tmp_path / "missing.md"), "m", "api", None)
        unreadable = runner._build_run_context("1a", str(tmp_path), "m", "api", None)
        phase_zero = runner._build_run_context("0", None, "m", "api", None)
        assert missing["spec_hash"] == ""
        assert unreadable["spec_hash"] == ""
        assert phase_zero["spec_hash"] == ""

        (tmp_path / "config.yaml").write_text("version: [not scalar]\n", encoding="utf-8")
        non_scalar = runner._build_run_context("1a", None, "m", "api", None)
        assert non_scalar["policy_version"] == "0.0.0"
        (tmp_path / "config.yaml").write_text("roles: [broken\n", encoding="utf-8")
        invalid = runner._build_run_context("1a", None, "m", "api", None)
        assert invalid["policy_version"] == "0.0.0"
        (tmp_path / "config.yaml").write_text("version: true\n", encoding="utf-8")
        boolean = runner._build_run_context("1a", None, "m", "api", None)
        assert boolean["policy_version"] == "True"


class TestRunCorrelationIntegration:
    """T-1 and T-3: every run event is correlated."""

    def test_all_events_have_context_and_context_wins(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        output = StringIO()
        runner = _runner(tmp_path, monkeypatch, output)

        def completion(*args, **kwargs):
            utils.log_event("error", run_id="conflict", phase_id="9", error="conflicting")
            return _response()

        with patch("poseidon.core.litellm.completion", side_effect=completion):
            runner.run("1b", str(spec), "modelo")

        events = _events(tmp_path)
        names = [event["event"] for event in events]
        assert names == ["phase_start", "llm_call", "error", "llm_response", "phase_end"]
        for event in events:
            for key in (
                "run_id",
                "phase_id",
                "attempt",
                "spec_hash",
                "executor",
                "model",
                "policy_version",
                "parent_span_id",
            ):
                assert key in event
        assert events[2]["run_id"] != "conflict"
        assert events[2]["phase_id"] != "9"

    def test_flush_fatal_error_has_all_fields_and_empty_values(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        utils.set_run_context(
            run_id="run-empty",
            phase_id="1b",
            attempt=1,
            spec_hash="",
            executor="api",
            model="",
            policy_version="0.0.0",
            parent_span_id="",
        )
        utils.log_event("phase_start")
        monkeypatch.setattr(utils, "_try_import_opentelemetry", lambda: (False, {}))

        utils.flush_otlp_events()

        fatal = [event for event in _events(tmp_path) if event["event"] == "fatal_error"]
        assert len(fatal) == 1
        for key in (
            "run_id",
            "phase_id",
            "attempt",
            "spec_hash",
            "executor",
            "model",
            "policy_version",
            "parent_span_id",
        ):
            assert key in fatal[0]
        assert fatal[0]["spec_hash"] == ""
        assert fatal[0]["model"] == ""
        assert fatal[0]["parent_span_id"] == ""

    def test_run_ids_attempts_and_missing_spec_hash(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        _phase_inputs(tmp_path, phase="1a", create_spec=False)
        original = spec.read_bytes()
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        runner = _runner(tmp_path, monkeypatch, StringIO())
        reports = [
            _response(
                make_report(
                    spec_id="US-002",
                    spec_version="0.3.0",
                    audit_round=round_number,
                    verdict="audited",
                )
            )
            for round_number in (1, 2)
        ] + [
            _response(
                "---\nstatus: draft\ngoldfish_audit: pending\n"
                "drift_report: pending\n---\n# Resumed spec"
            )
        ]
        with patch(
            "poseidon.core.litellm.completion", side_effect=reports
        ):
            runner.run("1b", str(spec), "modelo")
            first_events = _events(tmp_path)
            first_run = first_events[0]["run_id"]
            assert all(event["run_id"] == first_run for event in first_events)
            assert all(event["attempt"] == 1 for event in first_events)
            expected_hash = hashlib.sha256(original).hexdigest()[:12]
            assert all(event["spec_hash"] == expected_hash for event in first_events)
            runner.run("1b", str(spec), "modelo")
            events = _events(tmp_path)
            second_run = events[-1]["run_id"]
            runner.run("1a", str(spec), "modelo", resume_session="missing.json")
        assert first_run != second_run
        assert _events(tmp_path)[-1]["attempt"] == 2

        other = tmp_path / "other"
        other.mkdir()
        _phase_inputs(other, phase="0", create_spec=False)
        zero_runner = _runner(other, monkeypatch, StringIO())
        with patch("poseidon.core.litellm.completion", return_value=_response("context")):
            zero_runner.run("0", None, "modelo")
        assert all(event["spec_hash"] == "" for event in _events(other))

        missing = tmp_path / "missing"
        missing.mkdir()
        spec_out = _phase_inputs(missing, phase="1a", create_spec=False)
        spec_runner = _runner(missing, monkeypatch, StringIO())
        with patch(
            "poseidon.core.litellm.completion",
            return_value=_response(
                "---\nstatus: draft\ngoldfish_audit: pending\n"
                "drift_report: pending\n---\n# New spec"
            ),
        ):
            spec_runner.run("1a", str(spec_out), "modelo")
        assert all(event["spec_hash"] == "" for event in _events(missing))


class TestOTLPBuffer:
    """T-4 and T-5: buffering is run-scoped and independent of JSONL."""

    def test_spans_exported_with_jsonl_off(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        top_level_calls = 0
        original = utils.redact_sensitive

        def spy(payload, depth=0, visited=None, max_depth=10, memo=None):
            nonlocal top_level_calls
            if depth == 0 and memo is None:
                top_level_calls += 1
            return original(payload, depth, visited, max_depth, memo)

        monkeypatch.setattr(utils, "redact_sensitive", spy)
        batches, _ = _enable_fake_otel(monkeypatch, [True])
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            runner.run("1b", str(spec), "modelo")

        assert _events(tmp_path) == []
        assert len(batches) == 1
        spans = batches[0]
        assert [span.name for span in spans] == [
            "phase_start",
            "llm_call",
            "llm_response",
            "phase_end",
        ]
        for span in spans:
            assert span.ended
            for key in (
                "run_id",
                "phase_id",
                "attempt",
                "spec_hash",
                "executor",
                "model",
                "policy_version",
                "parent_span_id",
            ):
                assert f"poseidon.{key}" in span.attributes
            assert span.attributes["poseidon.phase_id"] == "1b"
            assert span.attributes["poseidon.executor"] == "api"
            assert span.attributes["poseidon.model"] == "modelo"
        assert top_level_calls == len(spans)

    def test_jsonl_write_failure_does_not_block_otlp(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        monkeypatch.setattr(utils, "_get_log_file", Mock(side_effect=OSError("denied")))
        batches, _ = _enable_fake_otel(monkeypatch, [True])
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            result = runner.run("1b", str(spec), "modelo")

        assert result == _REPORT
        assert _events(tmp_path) == []
        assert len(batches) == 1
        assert [span.name for span in batches[0]] == [
            "phase_start",
            "llm_call",
            "llm_response",
            "phase_end",
        ]

    def test_flush_clears_and_no_endpoint_is_noop(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        _set_context()
        utils.log_event("phase_start")
        export = Mock(return_value=True)
        monkeypatch.setattr(utils, "export_otlp_spans", export)

        assert utils.flush_otlp_events() is True
        assert utils.flush_otlp_events() is False
        assert export.call_count == 1
        events = export.call_args.args[0]
        assert len(events) == 1
        assert events[0]["run_id"] == "run-1"
        assert export.call_args.kwargs == {
            "timeout": 5.0,
            "attempts": 2,
            "backoff_seconds": 1.0,
            "budget_seconds": 5.0,
        }

        monkeypatch.delenv("POSEIDON_OTLP_ENDPOINT")
        _set_context()
        utils.log_event("phase_start")
        assert utils._STATE.buffer is None
        assert utils.flush_otlp_events() is False
        assert utils._STATE.buffer is None
        assert export.call_count == 1

class TestOTLPRetryAndFailure:
    """T-6 and T-7: bounded retry, one fatal_error, no phase impact."""

    def test_fast_failure_retries_once_with_backoff(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        _set_context()
        utils.log_event("phase_start")
        batches, exporters = _enable_fake_otel(
            monkeypatch, [RuntimeError("down"), RuntimeError("down")]
        )
        clock = SimpleNamespace(now=0.0, sleeps=[])
        monkeypatch.setattr(utils.time, "monotonic", lambda: clock.now)

        def sleep(seconds: float) -> None:
            clock.sleeps.append(seconds)
            clock.now += seconds

        monkeypatch.setattr(utils.time, "sleep", sleep)

        assert utils.flush_otlp_events() is False

        assert len(batches) == 2
        assert clock.sleeps == [1.0]
        assert [exporter.timeout for exporter in exporters] == [5.0, 4.0]
        fatal = [event for event in _events(tmp_path) if event["event"] == "fatal_error"]
        assert len(fatal) == 1
        assert fatal[0]["error"] == "OTLP export failed"
        assert all(span.name != "fatal_error" for batch in batches for span in batch)

    def test_budget_consumed_means_single_attempt(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        _set_context()
        utils.log_event("phase_start")
        clock = SimpleNamespace(now=0.0, sleeps=[])

        def consume_budget(_index: int) -> None:
            clock.now = 5.0

        batches, exporters = _enable_fake_otel(monkeypatch, [RuntimeError("slow")], consume_budget)
        monkeypatch.setattr(utils.time, "monotonic", lambda: clock.now)
        monkeypatch.setattr(utils.time, "sleep", lambda seconds: clock.sleeps.append(seconds))

        assert utils.flush_otlp_events() is False
        assert len(batches) == 1
        assert exporters[0].timeout == 5.0
        assert clock.sleeps == []

    def test_retry_success_has_no_fatal_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        _set_context()
        utils.log_event("phase_start")
        batches, _ = _enable_fake_otel(monkeypatch, [RuntimeError("down"), True])
        monkeypatch.setattr(utils.time, "sleep", lambda _seconds: None)

        assert utils.flush_otlp_events() is True
        assert len(batches) == 2
        assert not [event for event in _events(tmp_path) if event["event"] == "fatal_error"]

    def test_failed_flush_does_not_change_phase_result(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        output = StringIO()
        stdout_at_export: list[str] = []
        batches, _ = _enable_fake_otel(
            monkeypatch,
            [RuntimeError("down"), RuntimeError("down")],
            lambda _index: stdout_at_export.append(output.getvalue()),
        )
        monkeypatch.setattr(utils.time, "sleep", lambda _seconds: None)
        runner = _runner(tmp_path, monkeypatch, output)

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            result = runner.run("1b", str(spec), "modelo")

        assert result == _REPORT
        assert output.getvalue() == stdout_at_export[-1]
        assert len(batches) == 2
        artifacts = list((tmp_path / "specs").glob("US-002.audit.*.md"))
        assert len(artifacts) == 1
        assert artifacts[0].read_text(encoding="utf-8") == _REPORT
        fatal = [event for event in _events(tmp_path) if event["event"] == "fatal_error"]
        assert len(fatal) == 1
        assert fatal[0]["error"] == "OTLP export failed"


class TestOTLPDisabledAndUnavailable:
    """T-8 and T-9: zero imports disabled; unavailable OTel never crashes a run."""

    def test_no_endpoint_fresh_subprocess(self, tmp_path: Path) -> None:
        _phase_inputs(tmp_path)
        report = make_report(
            spec_id="US-002",
            spec_version="0.3.0",
            audit_round=1,
            verdict="rejected",
            note="ok",
        )
        script = r'''
import runpy
import socket
import sys
from types import SimpleNamespace
import litellm

def completion(**kwargs):
    report = REPORT_LITERAL
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=report))]
    )

def blocked(*args, **kwargs):
    raise AssertionError("unexpected network call")

litellm.completion = completion
socket.create_connection = blocked
sys.argv = [
    "poseidon", "run", "--phase", "1b", "--spec", "specs/US-002.spec.md",
    "--executor", "api", "--model", "fake",
]
runpy.run_module("poseidon", run_name="__main__")
assert not [
    name for name in sys.modules
    if name == "opentelemetry" or name.startswith("opentelemetry.")
]
print("ok")
'''.replace("REPORT_LITERAL", repr(report))
        env = os.environ.copy()
        env.pop("POSEIDON_OTLP_ENDPOINT", None)
        env["POSEIDON_LOG_JSON"] = "1"
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        env["PYTHONIOENCODING"] = "utf-8"
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        assert result.returncode == 0, result.stderr
        assert "ok" in result.stdout
        events = _events(tmp_path)
        assert events
        for key in (
            "run_id",
            "phase_id",
            "attempt",
            "spec_hash",
            "executor",
            "model",
            "policy_version",
            "parent_span_id",
        ):
            assert key in events[0]

    def test_otel_unavailable_phase_completes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        monkeypatch.setattr(utils, "_try_import_opentelemetry", lambda: (False, {}))
        flush_results: list[bool] = []
        original_flush = utils.flush_otlp_events

        def recording_flush() -> bool:
            result = original_flush()
            flush_results.append(result)
            return result

        monkeypatch.setattr("poseidon.core.flush_otlp_events", recording_flush)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", return_value=_response()):
            result = runner.run("1b", str(spec), "modelo")

        assert result == _REPORT
        assert flush_results == [False]
        fatal = [event for event in _events(tmp_path) if event["event"] == "fatal_error"]
        assert len(fatal) == 1
        assert fatal[0]["error"] == "OTLP export failed"


class TestFlushOnRaisingRun:
    """T-10: finally flushes and preserves the original exception."""

    def test_raising_run_flushes_once(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _phase_inputs(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://collector:4318/v1/traces")
        export = Mock(return_value=True)
        monkeypatch.setattr(utils, "export_otlp_spans", export)
        runner = _runner(tmp_path, monkeypatch, StringIO())

        with patch("poseidon.core.litellm.completion", side_effect=RuntimeError("boom")):
            with pytest.raises(CompletionError, match="boom"):
                runner.run("1b", str(spec), "modelo")

        assert export.call_count == 1
        events = export.call_args.args[0]
        assert [event["event"] for event in events] == ["phase_start", "llm_call", "error"]
        assert all(event["run_id"] == events[0]["run_id"] for event in events)
        assert utils.flush_otlp_events() is False
