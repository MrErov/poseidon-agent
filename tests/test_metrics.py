"""US-005: OTLP metrics, dashboard contract and example stack (TDD seed)."""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from poseidon import metrics, utils

_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = _ROOT / "examples" / "observability"


def _run_context(**overrides):
    data = {
        "run_id": "run-secret",
        "phase_id": "1a",
        "attempt": 1,
        "spec_hash": "hash-secret",
        "executor": "api",
        "model": "test-model",
        "policy_version": "1.0.0",
        "parent_span_id": "span-secret",
    }
    data.update(overrides)
    return data


def _outcome(**overrides):
    data = {
        "status": "success",
        "error_type": None,
        "message_count": 2,
        "response_length": 10,
    }
    data.update(overrides)
    return data


def _flatten(data):
    found = {}
    for resource in data.resource_metrics:
        for scope in resource.scope_metrics:
            for metric in scope.metrics:
                found[metric.name] = metric
    return found


def _counter_value(metric):
    return sum(point.value for point in metric.data.data_points)


class TestExtractUsage:
    def test_object_usage_and_hidden_cost(self):
        response = SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
            _hidden_params={"response_cost": 0.02},
        )

        assert metrics.extract_usage(response) == {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "cost_usd": 0.02,
        }

    def test_mapping_usage_and_cost(self):
        response = {
            "usage": {"prompt_tokens": 7, "completion_tokens": 3},
            "response_cost": 0.01,
        }

        assert metrics.extract_usage(response) == {
            "prompt_tokens": 7,
            "completion_tokens": 3,
            "cost_usd": 0.01,
        }

    def test_invalid_values_are_ignored(self):
        response = SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=-1, completion_tokens="many"),
            _hidden_params={"response_cost": math.nan},
        )

        assert metrics.extract_usage(response) is None

    def test_missing_usage_returns_none(self):
        assert metrics.extract_usage(SimpleNamespace()) is None


class TestBuildRunMetrics:
    def test_success_first_attempt(self):
        result = metrics.build_run_metrics(
            _outcome(),
            _run_context(),
            usage={"prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.02},
            duration_seconds=2.5,
        )

        assert result.duration_seconds == 2.5
        assert result.attributes == {
            "phase_id": "1a",
            "executor": "api",
            "model": "test-model",
            "status": "success",
            "policy_version": "1.0.0",
        }
        assert result.counters == {
            metrics.PHASE_RUNS: 1,
            metrics.FIRST_ATTEMPT_RUNS: 1,
            metrics.FIRST_ATTEMPT_SUCCESSES: 1,
        }
        assert result.token_counts == {"prompt": 10, "completion": 5}
        assert result.cost_usd == 0.02

    def test_first_attempt_error_has_no_success_counter(self):
        result = metrics.build_run_metrics(
            _outcome(status="error", error_type="CompletionError"),
            _run_context(),
            duration_seconds=-5,
        )

        assert result.duration_seconds == 0.0
        assert result.counters[metrics.PHASE_RUNS] == 1
        assert result.counters[metrics.FIRST_ATTEMPT_RUNS] == 1
        assert metrics.FIRST_ATTEMPT_SUCCESSES not in result.counters
        assert result.counters[metrics.PROVIDER_FATAL_ERRORS] == 1
        assert result.token_counts == {}

    def test_resume_does_not_count_as_first_attempt(self):
        result = metrics.build_run_metrics(
            _outcome(),
            _run_context(attempt=2),
            duration_seconds=1.0,
        )

        assert result.counters[metrics.PHASE_RUNS] == 1
        assert result.counters[metrics.RETRIES_RESUMES] == 1
        assert metrics.FIRST_ATTEMPT_RUNS not in result.counters
        assert metrics.FIRST_ATTEMPT_SUCCESSES not in result.counters

    @pytest.mark.parametrize(
        ("error_type", "counter"),
        [
            ("IllegalTransitionError", metrics.ILLEGAL_TRANSITIONS),
            ("ArtifactSaveError", metrics.INVALID_ARTIFACTS),
            ("ArtifactValidationError", metrics.INVALID_ARTIFACTS),
            ("CompletionError", metrics.PROVIDER_FATAL_ERRORS),
            ("DelegationError", metrics.PROVIDER_FATAL_ERRORS),
        ],
    )
    def test_error_classification(self, error_type, counter):
        result = metrics.build_run_metrics(
            _outcome(status="error", error_type=error_type),
            _run_context(),
            duration_seconds=1.0,
        )

        assert result.counters[counter] == 1
        assert metrics.FIRST_ATTEMPT_SUCCESSES not in result.counters

    def test_artifact_validation_error_records_counter_without_forbidden_attrs(self):
        reader = InMemoryMetricReader()
        provider = MeterProvider(metric_readers=[reader])
        result = metrics.build_run_metrics(
            _outcome(
                status="error",
                error="secret failure",
                error_type="ArtifactValidationError",
            ),
            _run_context(),
            duration_seconds=1.0,
        )
        forbidden = ("run_id", "spec_hash", "parent_span_id", "error", "error_type")
        for key in forbidden:
            assert key not in result.attributes
        metrics.record_run_metrics(provider.get_meter("test"), result)
        found = _flatten(reader.get_metrics_data())
        point = found[metrics.INVALID_ARTIFACTS].data.data_points[0]
        assert point.value == 1
        for key in forbidden:
            assert key not in point.attributes
        provider.shutdown()

    def test_shared_kernel_doc_documents_invalid_artifact_errors(self):
        doc = (
            Path(__file__).resolve().parents[1]
            / "docs"
            / "context"
            / "shared_kernel.md"
        ).read_text(encoding="utf-8")
        metrics_lines = [
            line for line in doc.splitlines() if line.startswith("- **metrics.py**:")
        ]
        assert len(metrics_lines) == 1
        line = metrics_lines[0]
        assert "US-038" in line
        assert "ArtifactSaveError" in line
        assert "ArtifactValidationError" in line
        assert "INVALID_ARTIFACTS" in line

    def test_human_override_only_when_reason_is_present(self):
        without = metrics.build_run_metrics(
            _outcome(), _run_context(), duration_seconds=1.0
        )
        with_reason = metrics.build_run_metrics(
            _outcome(),
            _run_context(),
            duration_seconds=1.0,
            human_override_reason="audit_limit",
        )

        assert metrics.HUMAN_OVERRIDES not in without.counters
        assert with_reason.counters[metrics.HUMAN_OVERRIDES] == 1

    def test_forbidden_high_cardinality_fields_are_absent(self):
        result = metrics.build_run_metrics(
            _outcome(error="secret failure"),
            _run_context(),
            duration_seconds=1.0,
        )

        for forbidden in (
            "run_id",
            "spec_hash",
            "parent_span_id",
            "error",
            "error_type",
        ):
            assert forbidden not in result.attributes


class TestRecordRunMetrics:
    def test_histogram_and_counters_with_inmemory_reader(self):
        reader = InMemoryMetricReader()
        provider = MeterProvider(metric_readers=[reader])
        result = metrics.build_run_metrics(
            _outcome(),
            _run_context(),
            usage={"prompt_tokens": 4, "completion_tokens": 2, "cost_usd": 0.01},
            duration_seconds=2.5,
        )

        metrics.record_run_metrics(provider.get_meter("test"), result)
        found = _flatten(reader.get_metrics_data())

        histogram = found[metrics.PHASE_DURATION]
        point = histogram.data.data_points[0]
        assert point.count == 1
        assert point.sum == 2.5
        assert point.attributes["phase_id"] == "1a"
        assert found[metrics.PHASE_RUNS].data.data_points[0].value == 1
        assert found[metrics.FIRST_ATTEMPT_SUCCESSES].data.data_points[0].value == 1

        token_points = {
            point.attributes["kind"]: point.value
            for point in found[metrics.TOKENS].data.data_points
        }
        assert token_points == {"prompt": 4, "completion": 2}
        assert found[metrics.COST_USD].data.data_points[0].value == 0.01

        provider.shutdown()

    def test_counters_are_skipped_when_absent(self):
        reader = InMemoryMetricReader()
        provider = MeterProvider(metric_readers=[reader])
        result = metrics.build_run_metrics(
            _outcome(status="error", error_type="CompletionError"),
            _run_context(),
            duration_seconds=1.0,
        )

        metrics.record_run_metrics(provider.get_meter("test"), result)
        found = _flatten(reader.get_metrics_data())

        assert metrics.PROVIDER_FATAL_ERRORS in found
        assert metrics.FIRST_ATTEMPT_SUCCESSES not in found
        assert metrics.TOKENS not in found
        assert metrics.COST_USD not in found

        provider.shutdown()


class TestExport:
    def _empty_metrics(self):
        return metrics.RunMetrics(
            duration_seconds=1.0,
            attributes={},
            counters={},
            token_counts={},
            cost_usd=None,
        )

    def _fake_modules(self, export_impl):
        collected = object()
        exporters = []
        providers = []

        class FakeExporter:
            def __init__(self, endpoint, timeout):
                self.endpoint = endpoint
                self.timeout = timeout
                self.exports = []
                self.shutdown_called = False
                exporters.append(self)

            def export(self, metrics_data, timeout_millis):
                self.exports.append((metrics_data, timeout_millis))
                return export_impl(self, metrics_data, timeout_millis)

            def shutdown(self, timeout_millis):
                self.shutdown_called = True

        class FakeReader:
            def get_metrics_data(self):
                return collected

        class FakeProvider:
            def __init__(self, resource=None, metric_readers=None):
                self.shutdown_called = False
                providers.append(self)

            def get_meter(self, name):
                return object()

            def shutdown(self, timeout_millis):
                self.shutdown_called = True

        modules = {
            "OTLPMetricExporter": FakeExporter,
            "InMemoryMetricReader": FakeReader,
            "MeterProvider": FakeProvider,
            "MetricExportResult": SimpleNamespace(SUCCESS="success", FAILURE="failure"),
            "Resource": SimpleNamespace(create=lambda attributes: attributes),
            "SERVICE_NAME": "service.name",
        }
        return modules, exporters, providers, collected

    def _enable(self, monkeypatch):
        monkeypatch.setenv(
            "POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics"
        )

    def test_disabled_does_not_import_or_export(self, monkeypatch):
        monkeypatch.delenv("POSEIDON_OTLP_METRICS_ENDPOINT", raising=False)
        spy = Mock()
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", spy)

        assert metrics.export_otlp_metrics(self._empty_metrics()) is False
        spy.assert_not_called()

    def test_missing_exporter_returns_false(self, monkeypatch):
        self._enable(monkeypatch)
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", lambda: (False, {}))
        logged = Mock()
        monkeypatch.setattr("poseidon.utils.log_event", logged)

        assert metrics.export_otlp_metrics(self._empty_metrics()) is False
        assert logged.call_count == 1
        assert logged.call_args.args[0] == "error"

    def test_import_probe_failure_is_swallowed(self, monkeypatch):
        self._enable(monkeypatch)
        monkeypatch.setattr(
            metrics,
            "_try_import_otel_metrics",
            Mock(side_effect=RuntimeError("broken installation")),
        )
        logged = Mock()
        monkeypatch.setattr("poseidon.utils.log_event", logged)

        assert metrics.export_otlp_metrics(self._empty_metrics()) is False
        logged.assert_called_once()

    def test_successful_export_observes_result_and_cleans_up(self, monkeypatch):
        self._enable(monkeypatch)
        modules, exporters, providers, collected = self._fake_modules(
            lambda exporter, data, timeout: "success"
        )
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", lambda: (True, modules))
        recorded = Mock()
        monkeypatch.setattr(metrics, "record_run_metrics", recorded)

        assert metrics.export_otlp_metrics(self._empty_metrics()) is True
        assert recorded.call_count == 1
        assert len(exporters) == 1
        assert exporters[0].endpoint == "http://collector:4318/v1/metrics"
        assert 0 < exporters[0].timeout <= 5.0
        assert len(exporters[0].exports) == 1
        assert exporters[0].exports[0][0] is collected
        assert 0 < exporters[0].exports[0][1] <= 5000
        assert exporters[0].shutdown_called is True
        assert providers[0].shutdown_called is True

    def test_exporter_returned_failure_logs_once_and_cleans_up(self, monkeypatch):
        self._enable(monkeypatch)
        modules, exporters, providers, _ = self._fake_modules(
            lambda exporter, data, timeout: "failure"
        )
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", lambda: (True, modules))
        monkeypatch.setattr(metrics, "record_run_metrics", Mock())
        logged = Mock()
        monkeypatch.setattr("poseidon.utils.log_event", logged)

        assert metrics.export_otlp_metrics(self._empty_metrics()) is False
        assert len(exporters[0].exports) == 1
        assert exporters[0].shutdown_called is True
        assert providers[0].shutdown_called is True
        logged.assert_called_once()
        assert "failure" in logged.call_args.kwargs["error"].lower()

    def test_exporter_exception_logs_once_and_cleans_up(self, monkeypatch):
        self._enable(monkeypatch)

        def fail_export(exporter, data, timeout):
            raise RuntimeError("connection refused")

        modules, exporters, providers, _ = self._fake_modules(fail_export)
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", lambda: (True, modules))
        monkeypatch.setattr(metrics, "record_run_metrics", Mock())
        logged = Mock()
        monkeypatch.setattr("poseidon.utils.log_event", logged)

        assert metrics.export_otlp_metrics(self._empty_metrics()) is False
        assert len(exporters[0].exports) == 1
        assert exporters[0].shutdown_called is True
        assert providers[0].shutdown_called is True
        logged.assert_called_once()
        assert "connection refused" in logged.call_args.kwargs["error"]

    def test_export_after_deadline_is_failure_not_success(self, monkeypatch):
        self._enable(monkeypatch)
        now = [0.0]

        def slow_export(exporter, data, timeout):
            now[0] = 6.0
            return "success"

        modules, exporters, _, _ = self._fake_modules(slow_export)
        monkeypatch.setattr(metrics, "_try_import_otel_metrics", lambda: (True, modules))
        monkeypatch.setattr(metrics, "record_run_metrics", Mock())
        monkeypatch.setattr(metrics.time, "monotonic", lambda: now[0])
        logged = Mock()
        monkeypatch.setattr("poseidon.utils.log_event", logged)

        assert metrics.export_otlp_metrics(self._empty_metrics()) is False
        assert len(exporters[0].exports) == 1
        logged.assert_called_once()
        assert "5" in logged.call_args.kwargs["error"]


class TestDashboardContract:
    def test_eight_panels_keep_ids_titles_and_datasource(self, tmp_path):
        path = tmp_path / "grafana-dashboard.json"
        utils.create_dashboard(path)
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)

        assert len(data["panels"]) == 8
        assert {panel["id"]: panel["title"] for panel in data["panels"]} == {
            "phase_duration": "Phase Duration",
            "first_attempt_success": "First Attempt Success Rate",
            "retries_resumes": "Retries & Resumes",
            "illegal_transitions_blocked": "Illegal Transitions Blocked",
            "invalid_artifacts_rejected": "Invalid Artifacts Rejected",
            "provider_fatal_errors": "Provider Fatal Errors & Detection Time",
            "human_overrides": "Human Overrides",
            "tokens_cost": "Tokens & Cost",
        }
        assert data["__inputs"] == [
            {
                "name": "DS_PROMETHEUS",
                "label": "Prometheus",
                "type": "datasource",
                "pluginId": "prometheus",
                "pluginName": "Prometheus",
            }
        ]

        for panel in data["panels"]:
            assert panel["datasource"] == {
                "type": "prometheus",
                "uid": "${DS_PROMETHEUS}",
            }
            for target in panel["targets"]:
                assert target["refId"]

        assert "poseidon_first_attempt_success_rate" not in raw
        assert "poseidon_tokens_cost_total" not in raw

    def test_every_expression_resolves_to_a_registered_metric(self, tmp_path):
        path = tmp_path / "grafana-dashboard.json"
        utils.create_dashboard(path)
        data = json.loads(path.read_text(encoding="utf-8"))

        for panel in data["panels"]:
            for target in panel["targets"]:
                names = re.findall(r"poseidon_[a-z_]+", target["expr"])
                assert names, target["expr"]
                for name in names:
                    base = name
                    for suffix in ("_total", "_bucket", "_sum", "_count", "_seconds"):
                        if base.endswith(suffix):
                            base = base[: -len(suffix)]
                    assert base in metrics.METRIC_NAMES, (name, base)

    def test_first_attempt_rate_uses_first_attempt_runs(self, tmp_path):
        path = tmp_path / "grafana-dashboard.json"
        utils.create_dashboard(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        expr = next(
            panel
            for panel in data["panels"]
            if panel["id"] == "first_attempt_success"
        )["targets"][0]["expr"]

        assert "poseidon_first_attempt_successes_total" in expr
        assert "poseidon_first_attempt_runs_total" in expr
        assert "poseidon_phase_runs_total" not in expr


class TestMetricRegistry:
    def test_names_are_unique_and_prefixed(self):
        names = list(metrics.METRIC_NAMES)
        assert len(names) == len(set(names))
        assert all(name.startswith("poseidon_") for name in names)
        assert metrics.PHASE_DURATION not in metrics.COUNTER_NAMES

    def test_metrics_module_does_not_import_otel(self):
        code = (
            "import sys; import poseidon.metrics; "
            "print('opentelemetry.sdk.metrics' in sys.modules)"
        )
        env = {**os.environ, "PYTHONPATH": str(_ROOT / "src")}
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            cwd=_ROOT,
            env=env,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "False"


class TestExampleStack:
    def test_compose_collector_prometheus_and_grafana(self):
        compose = yaml.safe_load((_EXAMPLES / "docker-compose.yml").read_text("utf-8"))
        services = compose["services"]

        assert {"otel-collector", "prometheus", "grafana"} <= set(services)
        assert services["otel-collector"]["image"] == (
            "otel/opentelemetry-collector-contrib:0.115.1"
        )
        assert any("4318" in str(port) for port in services["otel-collector"]["ports"])
        assert any("9090" in str(port) for port in services["prometheus"]["ports"])
        assert any("3000" in str(port) for port in services["grafana"]["ports"])

        collector = yaml.safe_load(
            (_EXAMPLES / "otel-collector-config.yaml").read_text("utf-8")
        )
        assert collector["receivers"]["otlp"]["protocols"]["http"]["endpoint"].endswith(
            ":4318"
        )
        assert "prometheus" in collector["exporters"]
        assert collector["exporters"]["prometheus"]["add_metric_suffixes"] is True

        prometheus = yaml.safe_load((_EXAMPLES / "prometheus.yml").read_text("utf-8"))
        assert "otel-collector:8889" in str(prometheus)

        datasource = yaml.safe_load(
            (
                _EXAMPLES
                / "grafana"
                / "provisioning"
                / "datasources"
                / "prometheus.yml"
            ).read_text("utf-8")
        )
        assert "prometheus:9090" in str(datasource)

    def test_readme_documents_metrics_and_dashboard(self):
        readme = (_EXAMPLES / "README.md").read_text("utf-8")

        assert "POSEIDON_OTLP_ENDPOINT" in readme
        assert "POSEIDON_OTLP_METRICS_ENDPOINT" in readme
        assert "grafana-dashboard.json" in readme
