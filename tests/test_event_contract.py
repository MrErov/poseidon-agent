"""US-010: versioned event contract v1 and public validation."""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

import pytest

from poseidon import utils

VALID_EVENT_ID = "123e4567-e89b-42d3-a456-426614174000"


@pytest.fixture(autouse=True)
def _reset_log_state(monkeypatch):
    for name in ("POSEIDON_LOG_JSON", "POSEIDON_OTLP_ENDPOINT"):
        monkeypatch.delenv(name, raising=False)
    utils._LOG_FILE = None
    utils.clear_run_context()
    yield
    utils.clear_run_context()
    utils._LOG_FILE = None


def _set_context() -> None:
    utils.set_run_context(
        run_id="r1",
        phase_id="1a",
        attempt=1,
        spec_hash="abc123",
        executor="api",
        model="m1",
        policy_version="v1",
        parent_span_id="p1",
    )


def _events(tmp_path) -> list[dict]:
    path = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    assert path.exists()
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _is_uuid4(value: str) -> bool:
    try:
        parsed = uuid.UUID(value)
    except (AttributeError, TypeError, ValueError):
        return False
    return parsed.version == 4 and str(parsed) == value


def _v1(**overrides) -> dict:
    event = {
        "event": "phase_start",
        "timestamp": 1.5,
        "schema_version": 1,
        "event_id": VALID_EVENT_ID,
    }
    event.update(overrides)
    return event


def test_t1_active_context_emits_versioned_flat_event(tmp_path, monkeypatch):
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    _set_context()

    utils.log_event("llm_call", message_count=2, executor="spoof", timestamp="spoof")

    event = _events(tmp_path)[0]
    assert event["event"] == "llm_call"
    assert event["schema_version"] == 1
    assert _is_uuid4(event["event_id"])
    assert isinstance(event["timestamp"], (int, float))
    assert not isinstance(event["timestamp"], bool)
    assert event["timestamp"] != "spoof"
    assert event["message_count"] == 2
    assert event["executor"] == "api"
    assert event["model"] == "m1"
    assert event["run_id"] == "r1"
    assert event["phase_id"] == "1a"
    assert event["attempt"] == 1
    assert event["spec_hash"] == "abc123"
    assert event["policy_version"] == "v1"
    assert event["parent_span_id"] == "p1"
    assert "payload" not in event


def test_t2_no_context_emits_versioned_event(tmp_path, monkeypatch):
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    utils.clear_run_context()

    utils.log_event("phase_start", phase="0")

    event = _events(tmp_path)[0]
    assert event["event"] == "phase_start"
    assert event["phase"] == "0"
    assert event["schema_version"] == 1
    assert _is_uuid4(event["event_id"])
    assert isinstance(event["timestamp"], (int, float))
    for field in (
        "run_id",
        "phase_id",
        "attempt",
        "spec_hash",
        "policy_version",
        "parent_span_id",
    ):
        assert field not in event
    assert utils.validate_event(json.dumps(event)) is True


def test_t3_validate_event_accepts_v1_legacy_and_unknown_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    utils.clear_run_context()

    utils.log_event("phase_start", phase="0")
    valid = _events(tmp_path)[0]
    legacy = {"event": "phase_start", "timestamp": 123.0}
    unknown = {**valid, "event": "future_event", "new_field": "x"}

    assert utils.validate_event(json.dumps(valid)) is True
    assert utils.validate_event(json.dumps(legacy)) is True
    assert utils.validate_event(json.dumps(unknown)) is True

    utils.log_event("llm_call", new_field="x")
    assert _events(tmp_path)[-1]["new_field"] == "x"


@pytest.mark.parametrize(
    "line",
    [
        "{",
        "[]",
        json.dumps({"timestamp": 1.5, "schema_version": 1, "event_id": VALID_EVENT_ID}),
        json.dumps(_v1(event=3)),
        json.dumps({"event": "phase_start", "schema_version": 1, "event_id": VALID_EVENT_ID}),
        json.dumps(_v1(timestamp="1")),
        json.dumps(_v1(schema_version=0)),
        json.dumps(_v1(schema_version=2)),
        json.dumps(_v1(schema_version="1")),
        json.dumps(_v1(schema_version=1.0)),
        json.dumps(_v1(schema_version=None)),
        json.dumps(_v1(schema_version=True)),
        json.dumps({k: v for k, v in _v1().items() if k != "event_id"}),
        json.dumps(_v1(event_id="not-a-uuid")),
        json.dumps(_v1(event_id=VALID_EVENT_ID.upper())),
        json.dumps(_v1(event_id="6ba7b810-9dad-11d1-80b4-00c04fd430c8")),
    ],
)
def test_t4_validate_event_rejects_malformed_input(line):
    assert utils.validate_event(line) is False
    assert utils.validate_event(json.dumps(_v1())) is True


def test_t5_jsonl_disabled_and_otlp_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    utils.clear_run_context()

    utils.log_event("phase_start", phase="0")
    log_path = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    assert not log_path.exists()

    monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")
    _set_context()
    utils.log_event("phase_start", phase="0")

    buffered = utils._STATE.buffer
    assert buffered
    assert buffered[-1]["event"] == "phase_start"
    assert buffered[-1]["schema_version"] == 1
    assert _is_uuid4(buffered[-1]["event_id"])
    assert not log_path.exists()


def test_t6_reserved_fields_and_recursive_redaction(tmp_path, monkeypatch):
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    utils.clear_run_context()

    utils.log_event(
        "llm_call",
        schema_version=99,
        event_id="spoof",
        api_key="a",
        token="t",
        password="p",
        prompt="hi",
        code="c",
        credentials="cr",
        secrets="s",
        meta={"token": "nested"},
    )

    event = _events(tmp_path)[0]
    assert event["schema_version"] == 1
    assert _is_uuid4(event["event_id"])
    assert event["event_id"] != "spoof"
    for key in (
        "prompt",
        "code",
        "credentials",
        "secrets",
        "api_key",
        "token",
        "password",
    ):
        assert event[key] == "[REDACTED]"
    assert event["meta"]["token"] == "[REDACTED]"


def test_t7_sink_failures_are_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    _set_context()

    with patch("pathlib.Path.open", side_effect=OSError("boom")):
        utils.log_event("error", error="boom", error_type="RuntimeError", phase="1a")
    assert utils._STATE.buffer[-1]["event"] == "error"
    assert utils._STATE.buffer[-1]["schema_version"] == 1
    assert _is_uuid4(utils._STATE.buffer[-1]["event_id"])

    class ExplodingBuffer(list):
        def append(self, item):
            raise RuntimeError("buffer boom")

    utils._STATE.buffer = ExplodingBuffer()
    utils.log_event("phase_end", status="success", phase="1a")

    event = _events(tmp_path)[-1]
    assert event["event"] == "phase_end"
    assert event["schema_version"] == 1
    assert _is_uuid4(event["event_id"])


def test_t8_round_trip_unique_ids(tmp_path, monkeypatch):
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    _set_context()

    utils.log_event("phase_start", phase="1a")
    utils.log_event("phase_end", phase="1a", status="success")

    events = _events(tmp_path)
    assert len(events) == 2
    ids = [event["event_id"] for event in events]
    assert len(set(ids)) == 2
    assert all(_is_uuid4(event_id) for event_id in ids)
    for event in events:
        assert utils.validate_event(json.dumps(event)) is True
