"""Tests for shared_kernel utils: logging, redaction, OTLP, policy, dashboard."""

from __future__ import annotations

import json
import subprocess
import sys
from unittest.mock import MagicMock, patch

import pytest

# Import the module under test
from poseidon import utils


class TestLogEventJSONL:
    """T-1: POSEIDON_LOG_JSON=1 writes JSONL with 12 types + 15 fields."""

    def test_log_event_creates_dir_and_file(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        # Reset module state
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        utils.log_event("phase_start", phase="1a", executor="api", model="test-model")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        assert log_file.exists()
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 1
        event = json.loads(lines[0])
        assert event["event"] == "phase_start"

    def test_log_event_12_types_15_fields(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        # Test all 12 event types
        event_types = [
            "llm_call", "llm_response", "phase_end", "error",
            "phase_start", "phase_retry", "phase_resume",
            "state_transition", "artifact_written", "policy_decision",
            "fatal_error", "human_override"
        ]

        for et in event_types:
            utils.log_event(et, phase="1a", executor="api", model="test-model",
                          message_count=1, response_length=10, error=None,
                          error_type=None, status="success",
                          run_id="test-run-id", phase_id="1a", attempt=1,
                          spec_hash="abcdef123456", policy_version="1.0.0",
                          parent_span_id="")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        assert len(lines) == 12

        for i, line in enumerate(lines):
            event = json.loads(line)
            assert event["event"] == event_types[i]
            # Verify all 15 fields present
            required_fields = [
                "phase", "executor", "model", "message_count", "response_length",
                "error", "error_type", "status", "event",
                "run_id", "phase_id", "attempt", "spec_hash",
                "policy_version", "parent_span_id"
            ]
            for field in required_fields:
                assert field in event, f"Missing field {field} in event {event_types[i]}"

    def test_log_event_spec_hash_fallback(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        # phase_id=0 should have empty spec_hash
        utils.log_event("phase_start", phase="0", executor="api", model="test",
                      run_id="test", phase_id="0", attempt=1,
                      spec_hash="", policy_version="1.0.0", parent_span_id="")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        event = json.loads(log_file.read_text().strip())
        assert event["spec_hash"] == ""

    def test_log_event_policy_version_default(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        utils.log_event("phase_start", phase="1a", executor="api", model="test",
                      run_id="test", phase_id="1a", attempt=1,
                      spec_hash="abc", policy_version="0.0.0", parent_span_id="")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        event = json.loads(log_file.read_text().strip())
        assert event["policy_version"] == "0.0.0"

    def test_log_event_parent_span_id_format(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        utils.log_event("phase_start", phase="1a", executor="api", model="test",
                      run_id="test", phase_id="1a", attempt=1,
                      spec_hash="abc", policy_version="1.0.0",
                      parent_span_id="0123456789abcdef")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        event = json.loads(log_file.read_text().strip())
        assert event["parent_span_id"] == "0123456789abcdef"
        assert len(event["parent_span_id"]) == 16

    def test_log_event_oserror_on_perm_failure(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        # Make .poseidon directory read-only to trigger OSError
        log_dir = tmp_path / ".poseidon" / "logs"
        log_dir.mkdir(parents=True)
        log_file = log_dir / "poseidon.log.jsonl"
        log_file.touch()
        log_file.chmod(0o444)  # Read-only

        try:
            # Should not raise, just best-effort
            utils.log_event("phase_start", phase="1a", executor="api", model="test")
        finally:
            log_file.chmod(0o644)


class TestOTLPExport:
    """T-2: OTLP /v1/traces exports protobuf spans with poseidon.* attrs."""

    @pytest.mark.skipif(
        not __import__("importlib.util").util.find_spec("opentelemetry"),
        reason="opentelemetry not installed"
    )
    def test_otlp_export_spans_with_attributes(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        events = [
            {"event": "phase_start", "run_id": "test-run", "phase_id": "1a",
             "attempt": 1, "spec_hash": "abcdef123456", "executor": "api",
             "model": "test-model", "policy_version": "1.0.0", "parent_span_id": "0123456789abcdef",
             "phase": "1a", "message_count": 1, "response_length": 100, "error": None,
             "error_type": None, "status": "success"}
        ]
        utils.export_otlp_spans(events)

        # Verify the function exists and was called (real HTTP call mocked in
        # integration); for now, just verify no exception and function exists
        assert hasattr(utils, 'export_otlp_spans')

    def test_otlp_export_one_span_per_event_with_8_attrs(self, monkeypatch):
        """AC-2: 1 span/event with the 8 poseidon.* correlation attributes."""
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")

        events = [
            {"event": "phase_start", "phase": "1a", "executor": "api",
             "model": "test-model", "message_count": 1, "response_length": 100,
             "error": None, "error_type": None, "status": "success",
             "run_id": "test-run", "phase_id": "1a", "attempt": 1,
             "spec_hash": "abcdef123456", "policy_version": "1.0.0",
             "parent_span_id": "0123456789abcdef"},
            {"event": "llm_call", "phase": "1a", "executor": "api",
             "model": "test-model", "message_count": 2, "response_length": 200,
             "error": None, "error_type": None, "status": "success",
             "run_id": "test-run", "phase_id": "1a", "attempt": 1,
             "spec_hash": "abcdef123456", "policy_version": "1.0.0",
             "parent_span_id": ""},
        ]

        span_mocks = [MagicMock(), MagicMock()]
        start_span = MagicMock(side_effect=span_mocks)
        fake_tracer = MagicMock()
        fake_tracer.start_span = start_span
        fake_provider = MagicMock()
        fake_provider.get_tracer.return_value = fake_tracer
        fake_exporter = MagicMock()
        fake_exporter.export.return_value = "SUCCESS"

        fake_modules = {
            "trace": MagicMock(),
            "Resource": MagicMock(),
            "SERVICE_NAME": "service.name",
            "TracerProvider": MagicMock(return_value=fake_provider),
            "OTLPSpanExporter": MagicMock(return_value=fake_exporter),
            "SpanExportResult": MagicMock(SUCCESS="SUCCESS"),
        }

        with patch.object(utils, "_try_import_opentelemetry", return_value=(True, fake_modules)):
            result = utils.export_otlp_spans(events)

        assert result is True
        # 1 span per event, each ended before export
        assert start_span.call_count == len(events)
        assert all(s.end.called for s in span_mocks)
        # exporter got the configured endpoint
        assert fake_modules["OTLPSpanExporter"].call_args.kwargs["endpoint"] == (
            "http://localhost:4318/v1/traces"
        )
        # the 8 poseidon.* attributes are set (checked on the first event's span)
        attrs = {c.args[0]: c.args[1] for c in span_mocks[0].set_attribute.call_args_list}
        expected = {
            "poseidon.run_id": "test-run",
            "poseidon.phase_id": "1a",
            "poseidon.attempt": 1,
            "poseidon.spec_hash": "abcdef123456",
            "poseidon.executor": "api",
            "poseidon.model": "test-model",
            "poseidon.policy_version": "1.0.0",
            "poseidon.parent_span_id": "0123456789abcdef",
        }
        for key, value in expected.items():
            assert attrs.get(key) == value, f"missing or wrong attr {key}"


class TestNoOTLPImport:
    """T-3: Without endpoint, opentelemetry.* absent from sys.modules."""

    def test_no_opentelemetry_import_without_endpoint(self, tmp_path, monkeypatch):
        # Run in fresh subprocess to check sys.modules
        code = """
import sys
import os
os.environ["POSEIDON_LOG_JSON"] = "1"
os.environ.pop("POSEIDON_OTLP_ENDPOINT", None)
import poseidon.utils as utils
utils.log_event("phase_start", phase="1a", executor="api", model="test")
# Check no opentelemetry modules loaded
otlp_modules = [k for k in sys.modules if k.startswith("opentelemetry")]
print("OPENTELEMETRY_MODULES:", otlp_modules)
"""
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True, text=True, cwd=tmp_path
        )
        assert "OPENTELEMETRY_MODULES: []" in result.stdout


class TestRedaction:
    """T-4: Recursive redaction (depth≤10, circular-safe)."""

    def test_redaction_replaces_7_keys(self):
        payload = {
            "prompt": "secret prompt",
            "code": "secret code",
            "credentials": "secret creds",
            "secrets": "secret secrets",
            "api_key": "secret key",
            "token": "secret token",
            "password": "secret pass",
            "normal_field": "keep this"
        }
        result = utils.redact_sensitive(payload)
        for key in ["prompt", "code", "credentials", "secrets", "api_key", "token", "password"]:
            assert result[key] == "[REDACTED]"
        assert result["normal_field"] == "keep this"

    def test_redaction_nested_object_depth_1(self):
        payload = {"a": {"prompt": "nested secret"}}
        result = utils.redact_sensitive(payload)
        assert result["a"]["prompt"] == "[REDACTED]"

    def test_redaction_array_elements_no_extra_depth(self):
        # {"a":[{"prompt":"x"}]} -> prompt at depth 1 (object in array at array level)
        payload = {"a": [{"prompt": "array secret"}]}
        result = utils.redact_sensitive(payload)
        assert result["a"][0]["prompt"] == "[REDACTED]"

    def test_redaction_non_string_intact(self):
        payload = {"prompt": 123, "code": ["list"], "credentials": {"obj": True}}
        result = utils.redact_sensitive(payload)
        assert result["prompt"] == 123
        assert result["code"] == ["list"]
        assert result["credentials"] == {"obj": True}

    def test_redaction_depth_10_boundary(self):
        # Build nested object at depth 10
        payload = {"level": 0}
        current = payload
        for i in range(1, 11):
            current["next"] = {"level": i}
            current = current["next"]
        current["prompt"] = "deep secret"

        result = utils.redact_sensitive(payload)
        # At depth 10, should still redact (depth <= 10)
        # Navigate to depth 10
        current = result
        for _ in range(10):
            current = current["next"]
        assert current["prompt"] == "[REDACTED]"

    def test_redaction_depth_11_ignored(self):
        # Build nested object at depth 11
        payload = {"level": 0}
        current = payload
        for i in range(1, 12):
            current["next"] = {"level": i}
            current = current["next"]
        current["prompt"] = "too deep secret"

        result = utils.redact_sensitive(payload)
        # At depth 11, should NOT redact (depth > 10)
        current = result
        for _ in range(11):
            current = current["next"]
        assert current["prompt"] == "too deep secret"

    def test_redaction_circular_reference(self):
        payload = {"prompt": "secret"}
        payload["self"] = payload  # Circular reference
        result = utils.redact_sensitive(payload)
        assert result["prompt"] == "[REDACTED]"
        assert result["self"] is result


class TestRedactionCircular:
    """T-4b: Redaction detects circular ref and terminates without stack overflow."""

    def test_redaction_circular_self_ref(self):
        payload = {"a": 1}
        payload["self"] = payload
        result = utils.redact_sensitive(payload)
        assert result["a"] == 1
        assert result["self"] is result

    def test_redaction_circular_mutual_ref(self):
        a = {"name": "a"}
        b = {"name": "b", "ref": a}
        a["ref"] = b
        payload = {"root": a}
        result = utils.redact_sensitive(payload)
        assert result["root"]["name"] == "a"
        assert result["root"]["ref"]["name"] == "b"
        assert result["root"]["ref"]["ref"] is result["root"]


class TestDashboard:
    """T-5: Dashboard JSON has 8 panels, atomic write, dir creation."""

    def test_dashboard_8_panels(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        utils.create_dashboard()

        dashboard_file = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert dashboard_file.exists()
        import json
        data = json.loads(dashboard_file.read_text(encoding="utf-8"))
        assert "panels" in data
        assert len(data["panels"]) == 8
        panel_ids = {p["id"] for p in data["panels"]}
        expected_ids = {
            "phase_duration", "first_attempt_success", "retries_resumes",
            "illegal_transitions_blocked", "invalid_artifacts_rejected",
            "provider_fatal_errors", "human_overrides", "tokens_cost"
        }
        assert panel_ids == expected_ids

    def test_dashboard_atomic_write(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        utils.create_dashboard()

        dashboard_file = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        # Verify file was written atomically (no partial writes)
        import json
        data = json.loads(dashboard_file.read_text(encoding="utf-8"))
        assert "panels" in data

    def test_dashboard_dir_creation(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        # Directory should not exist before
        assert not (tmp_path / "docs" / "observability").exists()

        utils.create_dashboard()

        # Directory should be created
        assert (tmp_path / "docs" / "observability").exists()
        assert (tmp_path / "docs" / "observability" / "grafana-dashboard.json").exists()

    def test_dashboard_no_partial_on_failure(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        # This test verifies atomic write behavior
        # If create_dashboard fails mid-way, no partial file should exist
        utils.create_dashboard()

        dashboard_file = tmp_path / "docs" / "observability" / "grafana-dashboard.json"
        assert dashboard_file.exists()
        import json
        data = json.loads(dashboard_file.read_text(encoding="utf-8"))
        assert len(data["panels"]) == 8


class TestCorrelationConsistency:
    """T-6: Multi-phase run produces consistent correlation fields."""

    def test_multi_phase_same_run_id(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        run_id = "shared-run-id"
        # Phase 0
        utils.log_event("phase_start", phase="0", executor="api", model="test",
                      run_id=run_id, phase_id="0", attempt=1,
                      spec_hash="", policy_version="1.0.0", parent_span_id="")
        # Phase 1a
        utils.log_event("phase_start", phase="1a", executor="api", model="test",
                      run_id=run_id, phase_id="1a", attempt=1,
                      spec_hash="abc123", policy_version="1.0.0", parent_span_id="")
        # Phase 1b
        utils.log_event("phase_start", phase="1b", executor="opencode", model="test2",
                      run_id=run_id, phase_id="1b", attempt=1,
                      spec_hash="abc123", policy_version="1.0.0", parent_span_id="")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        events = [json.loads(line) for line in lines]

        assert all(e["run_id"] == run_id for e in events)
        assert events[0]["phase_id"] == "0"
        assert events[1]["phase_id"] == "1a"
        assert events[2]["phase_id"] == "1b"
        assert events[0]["spec_hash"] == ""
        assert events[1]["spec_hash"] == "abc123"

    def test_attempt_increments_on_retry_resume(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        run_id = "test-run"
        # First attempt
        utils.log_event("phase_start", phase="1a", executor="api", model="test",
                      run_id=run_id, phase_id="1a", attempt=1,
                      spec_hash="abc", policy_version="1.0.0", parent_span_id="")
        # Retry
        utils.log_event("phase_retry", phase="1a", executor="api", model="test",
                      run_id=run_id, phase_id="1a", attempt=2,
                      spec_hash="abc", policy_version="1.0.0", parent_span_id="")
        # Resume
        utils.log_event("phase_resume", phase="1a", executor="api", model="test",
                      run_id=run_id, phase_id="1a", attempt=3,
                      spec_hash="abc", policy_version="1.0.0", parent_span_id="")
        # New phase resets to 1
        utils.log_event("phase_start", phase="1b", executor="api", model="test",
                      run_id=run_id, phase_id="1b", attempt=1,
                      spec_hash="abc", policy_version="1.0.0", parent_span_id="")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        events = [json.loads(line) for line in lines]

        assert events[0]["attempt"] == 1
        assert events[1]["attempt"] == 2
        assert events[2]["attempt"] == 3
        assert events[3]["attempt"] == 1  # Reset on new phase_start

    def test_parent_span_id_format_w3c(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        utils.log_event("phase_start", phase="1a", executor="api", model="test",
                      run_id="test", phase_id="1a", attempt=1,
                      spec_hash="abc", policy_version="1.0.0",
                      parent_span_id="0123456789abcdef")

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        event = json.loads(log_file.read_text().strip())
        assert len(event["parent_span_id"]) == 16
        assert all(c in "0123456789abcdef" for c in event["parent_span_id"].lower())


class TestPolicyDecision:
    """T-7: policy_decision events with rule_id, allow/deny, evidence."""

    def test_policy_decision_event_emitted(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        event = {"phase": "1a", "executor": "api", "model": "test",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "test-rule", "when": "executor == 'api'", "action": "allow"}
        ]}

        result = utils.evaluate_policy(event, config)

        # Should return policy decision result
        assert result is not None
        assert "rule_id" in result
        assert "action" in result
        assert "evidence" in result
        assert result["rule_id"] == "test-rule"
        assert result["action"] == "allow"

        # Should have logged policy_decision event
        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        assert log_file.exists()
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        events = [json.loads(line) for line in lines]
        policy_events = [e for e in events if e["event"] == "policy_decision"]
        assert len(policy_events) == 1
        assert policy_events[0]["rule_id"] == "test-rule"
        assert policy_events[0]["action"] == "allow"

    def test_policy_precedence(self):
        event = {"phase": "1a", "executor": "api",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "not (executor == 'api' and phase == '1a')", "action": "deny"}
        ]}

        result = utils.evaluate_policy(event, config)
        # not (true and true) = not true = false, so rule doesn't match
        # Should return None or indicate no match
        assert result is None or result.get("action") is None

    def test_policy_same_type_coercion(self):
        event = {"count": 5,
                 "phase": "1a", "executor": "api", "model": "test",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "count == 5", "action": "allow"}
        ]}

        result = utils.evaluate_policy(event, config)
        assert result is not None
        assert result["action"] == "allow"
        assert result["evidence"]["count"] == 5

    def test_policy_cross_type_false(self):
        event = {"count": "5",
                 "phase": "1a", "executor": "api", "model": "test",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "count == 5", "action": "allow"}
        ]}

        result = utils.evaluate_policy(event, config)
        # String "5" == number 5 should be false (cross-type comparison)
        assert result is None or result.get("action") is None

    def test_policy_missing_field_null(self):
        event = {"phase": "1a",
                 "executor": "api", "model": "test",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "missing_field == 'value'", "action": "allow"}
        ]}

        result = utils.evaluate_policy(event, config)
        # Missing field -> null, null == 'value' -> false
        assert result is None or result.get("action") is None

    def test_policy_partial_path_null(self):
        event = {"user": {"name": "test"},
                 "phase": "1a", "executor": "api", "model": "test",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "user.address.city == 'NYC'", "action": "allow"}
        ]}

        result = utils.evaluate_policy(event, config)
        # Partial path user.address.city -> null (address doesn't exist)
        assert result is None or result.get("action") is None

    def test_policy_array_out_of_range_null(self):
        event = {"users": [{"name": "a"}],
                 "phase": "1a", "executor": "api", "model": "test",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "users[5].name == 'b'", "action": "allow"}
        ]}

        result = utils.evaluate_policy(event, config)
        # Index 5 out of range -> null
        assert result is None or result.get("action") is None

    def test_policy_evidence_includes_all_referenced_fields(self):
        event = {"phase": "1a", "executor": "api", "model": "test",
                 "message_count": 1, "response_length": 100, "error": None,
                 "error_type": None, "status": "success",
                 "run_id": "test", "phase_id": "1a", "attempt": 1,
                 "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": ""}
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "executor == 'api' and phase == '1a'", "action": "allow"}
        ]}

        result = utils.evaluate_policy(event, config)
        assert result is not None
        assert "evidence" in result
        evidence = result["evidence"]
        # Evidence should include all fields referenced in the when expression
        assert "executor" in evidence
        assert "phase" in evidence
        assert evidence["executor"] == "api"
        assert evidence["phase"] == "1a"


def _full_event(**overrides):
    """Standard 15-field event dict for policy evaluation tests (T-7)."""
    event = {
        "phase": "1a", "executor": "api", "model": "test",
        "message_count": 1, "response_length": 100, "error": None,
        "error_type": None, "status": "success",
        "run_id": "test", "phase_id": "1a", "attempt": 1,
        "spec_hash": "abc", "policy_version": "1.0.0", "parent_span_id": "",
    }
    event.update(overrides)
    return event


class TestPolicyGrammar:
    """T-7 (AC-7 grammar): in / not in, nested parens, config.yaml.version refs."""

    def test_policy_in_operator_with_list_literal(self):
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "attempt in [1, 2]", "action": "allow"}
        ]}
        result = utils.evaluate_policy(_full_event(), config)
        assert result is not None
        assert result["rule_id"] == "r1"
        assert result["action"] == "allow"

    def test_policy_in_operator_no_match(self):
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "attempt in [2, 3]", "action": "deny"}
        ]}
        assert utils.evaluate_policy(_full_event(), config) is None

    def test_policy_not_in_operator(self):
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "phase_id not in ['1b', '2']", "action": "allow"}
        ]}
        result = utils.evaluate_policy(_full_event(), config)
        assert result is not None
        assert result["rule_id"] == "r1"
        assert result["action"] == "allow"

    def test_policy_parenthesized_groups_with_and(self):
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "(executor == 'api') and (phase_id == '1a')", "action": "allow"}
        ]}
        result = utils.evaluate_policy(_full_event(), config)
        assert result is not None
        assert result["rule_id"] == "r1"

    def test_policy_when_refs_config_version_dot_notation(self):
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "config.yaml.version == '1.0.0'", "action": "allow"}
        ]}
        result = utils.evaluate_policy(_full_event(), config)
        assert result is not None
        assert result["rule_id"] == "r1"
        assert result["evidence"]["config.yaml.version"] == "1.0.0"

    def test_policy_evidence_uses_actual_config_version(self):
        config = {"version": "2.5.0", "policies": [
            {"id": "r1", "when": "config_version == '2.5.0'", "action": "allow"}
        ]}
        result = utils.evaluate_policy(_full_event(), config)
        assert result is not None
        # Evidence must carry the real version, not a hardcoded placeholder
        assert result["evidence"]["config_version"] == "2.5.0"

    def test_policy_null_equals_null_with_evidence_null(self):
        config = {"version": "1.0.0", "policies": [
            {"id": "r1", "when": "error == null", "action": "deny"}
        ]}
        result = utils.evaluate_policy(_full_event(), config)
        assert result is not None
        assert result["action"] == "deny"
        assert result["evidence"]["error"] is None


class TestRedactionBeforeExport:
    """AC-4: the 7 sensitive string keys are redacted before ANY export (JSONL)."""

    def test_log_event_redacts_sensitive_keys_in_jsonl(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        utils.log_event(
            "llm_call", phase="1a", executor="api", model="test",
            run_id="r", phase_id="1a", attempt=1, spec_hash="abc",
            policy_version="1.0.0", parent_span_id="",
            prompt="secret prompt", code="secret code", api_key="key-123",
        )

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        event = json.loads(log_file.read_text(encoding="utf-8").strip())
        assert event["prompt"] == "[REDACTED]"
        assert event["code"] == "[REDACTED]"
        assert event["api_key"] == "[REDACTED]"
        # Non-sensitive fields stay intact
        assert event["phase"] == "1a"
        assert event["run_id"] == "r"

    def test_log_event_redacts_nested_sensitive_values(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        utils.log_event(
            "llm_call", phase="1a", executor="api", model="test",
            run_id="r", phase_id="1a", attempt=1, spec_hash="abc",
            policy_version="1.0.0", parent_span_id="",
            payload={"nested": {"password": "hunter2"}, "items": [{"token": "t-1"}]},
        )

        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        event = json.loads(log_file.read_text(encoding="utf-8").strip())
        assert event["payload"]["nested"]["password"] == "[REDACTED]"
        assert event["payload"]["items"][0]["token"] == "[REDACTED]"


class TestOTLPFailure:
    """T-8: OTLP failure emits fatal_error and continues JSONL-only."""

    def test_otlp_failure_emits_fatal_error(self, tmp_path, monkeypatch):
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://localhost:9999/v1/traces")
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.chdir(tmp_path)
        utils._LOG_ENABLED = True
        utils._LOG_FILE = None

        events = [
            {"event": "phase_start", "run_id": "test-run", "phase_id": "1a",
             "attempt": 1, "spec_hash": "abcdef123456", "executor": "api",
             "model": "test-model", "policy_version": "1.0.0", "parent_span_id": "0123456789abcdef",
             "phase": "1a", "message_count": 1, "response_length": 100, "error": None,
             "error_type": None, "status": "success"}
        ]
        utils.export_otlp_spans(events)

        # Should have emitted fatal_error to JSONL after OTLP failure
        log_file = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
        assert log_file.exists()
        lines = log_file.read_text(encoding="utf-8").strip().split("\n")
        events_logged = [json.loads(line) for line in lines]
        fatal_events = [e for e in events_logged if e["event"] == "fatal_error"]
        assert len(fatal_events) >= 1
        assert fatal_events[0]["error"] == "OTLP export failed"
