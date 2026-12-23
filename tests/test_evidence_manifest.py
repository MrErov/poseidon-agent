"""US-012: run evidence manifest (SHA-256) — TDD seed."""

from __future__ import annotations

import hashlib
import json
import re
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec

from poseidon import utils
from poseidon.core import PhaseRunner
from poseidon.evidence import (
    build_run_manifest,
    hash_event_chain,
    hash_file,
    historical_changes,
    verify_run_manifest,
    write_run_manifest,
)
from poseidon.exceptions import CompletionError, PolicyViolationError

_REPORT = make_report(
    spec_id="US-012", spec_version="0.3.0", audit_round=1, verdict="audited"
)
_RUN_ID = "12345678-1234-4234-8234-123456789abc"
_ZEROS = "0" * 64
_FIELDS = {
    "schema_version",
    "kind",
    "hash_algorithm",
    "run_id",
    "phase",
    "phase_id",
    "attempt",
    "executor",
    "model",
    "policy_version",
    "status",
    "error_type",
    "spec_path",
    "spec_input_hash",
    "spec_hash",
    "config_path",
    "config_hash",
    "artifact_path",
    "artifact_hash",
    "event_count",
    "events_hash",
    "created_at",
    "human_override",
    "tdd_evidence_path",
    "tdd_evidence_hash",
}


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


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ctx(**overrides: object) -> dict[str, object]:
    context: dict[str, object] = {
        "run_id": _RUN_ID,
        "phase_id": "1b",
        "attempt": 1,
        "spec_hash": "abcdef123456",
        "executor": "api",
        "model": "modelo",
        "policy_version": "1.0.0",
        "parent_span_id": "",
    }
    context.update(overrides)
    return context


def _outcome(status: str = "success", error_type: str | None = None) -> dict[str, object]:
    return {"status": status, "error_type": error_type}


def _manifest(**overrides: object) -> dict:
    params: dict[str, object] = {
        "phase": "1b",
        "run_context": _ctx(),
        "outcome": _outcome(),
        "spec_path": "specs/US-012.spec.md",
        "spec_input_hash": _sha(b"spec-input"),
        "spec_hash": _sha(b"spec"),
        "config_path": "config.yaml",
        "config_hash": _sha(b"config"),
        "artifact_path": "specs/US-012.audit.1.md",
        "artifact_hash": _sha(b"artifact"),
        "event_count": 2,
        "events_hash": _sha(b"events"),
        "created_at": "2026-12-12T00:00:00Z",
    }
    params.update(overrides)
    return build_run_manifest(**params)


def _write_spec_root(root: Path) -> tuple[Path, Path]:
    skills = root / ".meta-skills"
    skills.mkdir(parents=True, exist_ok=True)
    (skills / "02-egm-goldfish-audit.md").write_text(
        "Immutable phase instructions.", encoding="utf-8"
    )
    spec = root / "specs" / "US-012-evidence-manifest.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        make_spec(us_id="US-012", status="audited", goldfish_audit="pending"),
        encoding="utf-8",
    )
    config = root / "config.yaml"
    config.write_text("version: '1.0.0'\n", encoding="utf-8")
    return spec, config


def _runner(root: Path, monkeypatch: pytest.MonkeyPatch) -> PhaseRunner:
    monkeypatch.chdir(root)
    utils._LOG_FILE = None
    console = Console(
        file=StringIO(), force_terminal=False, color_system=None, width=120
    )
    return PhaseRunner(console=console)


def _response() -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=_REPORT))]
    )


def _journal_events(root: Path) -> list[dict]:
    log_file = root / ".poseidon" / "logs" / "poseidon.log.jsonl"
    if not log_file.exists():
        return []
    return [
        json.loads(line)
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _manifest_files(root: Path) -> list[Path]:
    return sorted((root / ".poseidon" / "evidence").glob("*.json"))


def _read_manifest(root: Path) -> tuple[dict, Path]:
    files = _manifest_files(root)
    assert len(files) == 1
    return json.loads(files[0].read_text(encoding="utf-8")), files[0]


# T-1
def test_t1_builder_is_pure_and_exact() -> None:
    manifest = _manifest()
    assert set(manifest) == _FIELDS
    assert manifest["schema_version"] == 1
    assert manifest["kind"] == "run_evidence"
    assert manifest["hash_algorithm"] == "sha256"
    assert manifest["run_id"] == _RUN_ID
    assert manifest["phase"] == "1b"
    assert manifest["phase_id"] == "1b"
    assert manifest["attempt"] == 1
    assert manifest["executor"] == "api"
    assert manifest["model"] == "modelo"
    assert manifest["policy_version"] == "1.0.0"
    assert manifest["status"] == "success"
    assert manifest["error_type"] is None
    assert manifest["created_at"] == "2026-12-12T00:00:00Z"
    assert manifest["human_override"] is None
    assert "parent_span_id" not in manifest
    assert "spec_hash" not in manifest or manifest["spec_hash"] != "abcdef123456"

    absent = _manifest(artifact_path=None, artifact_hash=None)
    assert absent["artifact_path"] is None
    assert absent["artifact_hash"] is None

    no_io = _manifest(spec_path="does/not/exist.spec.md")
    assert no_io["spec_path"] == "does/not/exist.spec.md"

    missing = _ctx()
    del missing["run_id"]
    with pytest.raises(ValueError):
        _manifest(run_context=missing)
    with pytest.raises(ValueError):
        _manifest(run_context=_ctx(attempt="1"))
    with pytest.raises(ValueError):
        _manifest(outcome={"status": "success"})
    with pytest.raises(ValueError):
        _manifest(phase=None)

    defaulted = _manifest(created_at=None)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", defaulted["created_at"])


# T-2
def test_t2_hash_file_regular_and_edge_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "artifact.bin"
    target.write_bytes(b"hello evidence")
    assert hash_file(target) == _sha(b"hello evidence")
    assert hash_file(None) is None
    assert hash_file(tmp_path / "missing.bin") is None
    assert hash_file(tmp_path) is None

    link = tmp_path / "link.bin"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        link = None
    if link is not None:
        assert hash_file(link) == _sha(b"hello evidence")

        dir_link = tmp_path / "dir-link"
        dir_link.symlink_to(tmp_path, target_is_directory=True)
        assert hash_file(dir_link) is None

        broken = tmp_path / "broken-link"
        broken.symlink_to(tmp_path / "no-such-target")
        assert hash_file(broken) is None

    original_open = Path.open

    def denied(self: Path, *args: object, **kwargs: object):
        if self == target:
            raise OSError("denied")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", denied)
    assert hash_file(target) is None


# T-3
def test_t3_hash_event_chain_is_deterministic_and_tamper_sensitive() -> None:
    events = [
        {"event": "phase_start", "phase": "1b", "n": 1, "text": "ñ"},
        {"event": "phase_end", "phase": "1b", "n": 2},
    ]
    first = hash_event_chain(events)
    assert first[0] == 2
    assert re.fullmatch(r"[0-9a-f]{64}", first[1])
    assert hash_event_chain(events) == first

    changed = [dict(events[0]), dict(events[1])]
    changed[0]["n"] = 99
    assert hash_event_chain(changed)[1] != first[1]
    assert hash_event_chain(list(reversed(events)))[1] != first[1]
    assert hash_event_chain([]) == (0, _ZEROS)


# T-4
def test_t4_success_manifest_timing_hashes_and_chain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, config = _write_spec_root(tmp_path)
    spec_input = spec.read_bytes()
    config_input = config.read_bytes()
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    order: list[str] = []
    captured: dict[str, object] = {}

    from poseidon import core

    real_write = core.write_run_manifest
    real_clear = utils.clear_run_context

    def fake_write(manifest: dict, evidence_dir: Path | None = None) -> Path:
        path = real_write(manifest, evidence_dir=evidence_dir)
        captured["manifest"] = manifest
        captured["path"] = path
        captured["snapshot"] = utils.event_chain_snapshot()
        return path

    def fake_metrics(metrics: object) -> bool:
        order.append("metrics")
        assert "path" not in captured
        return True

    def fake_flush() -> bool:
        order.append("flush")
        assert "path" not in captured
        return True

    def fake_cleanup() -> None:
        order.append("cleanup")
        path = captured.get("path")
        assert isinstance(path, Path) and path.is_file()
        real_clear()

    def fake_notify(**kwargs: object) -> None:
        order.append("notify")
        path = captured.get("path")
        assert isinstance(path, Path) and path.is_file()

    monkeypatch.setattr("poseidon.core.write_run_manifest", fake_write)
    monkeypatch.setattr("poseidon.core.export_otlp_metrics", fake_metrics)
    monkeypatch.setattr("poseidon.core.flush_otlp_events", fake_flush)
    monkeypatch.setattr("poseidon.core.clear_run_context", fake_cleanup)
    monkeypatch.setattr("poseidon.core.notify_run_end", fake_notify)

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        assert runner.run("1b", str(spec), "modelo") == _REPORT

    manifest = captured["manifest"]
    path = captured["path"]
    assert isinstance(manifest, dict) and isinstance(path, Path)
    assert path == tmp_path / ".poseidon" / "evidence" / f"{manifest['run_id']}.json"
    assert order == ["metrics", "flush", "cleanup", "notify"]
    assert manifest["status"] == "success"
    assert manifest["phase"] == "1b"
    assert manifest["phase_id"] == "1b"
    assert manifest["attempt"] == 1
    assert manifest["executor"] == "api"
    assert manifest["model"] == "modelo"
    assert manifest["spec_input_hash"] == _sha(spec_input)
    assert manifest["spec_hash"] == _sha(spec.read_bytes())
    assert manifest["config_hash"] == _sha(config_input)
    assert manifest["artifact_path"] and "\\" not in manifest["artifact_path"]
    assert not Path(manifest["artifact_path"]).is_absolute()
    artifact = tmp_path / manifest["artifact_path"]
    assert manifest["artifact_hash"] == _sha(artifact.read_bytes())

    events = [
        event
        for event in _journal_events(tmp_path)
        if event.get("run_id") == manifest["run_id"]
    ]
    assert events
    count, head = hash_event_chain(events)
    assert manifest["event_count"] == count
    assert manifest["events_hash"] == head
    assert captured["snapshot"] == (count, head)


# T-5
def test_t5_phase_failure_writes_error_manifest_and_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, _ = _write_spec_root(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)

    with patch(
        "poseidon.core.litellm.completion", side_effect=RuntimeError("boom")
    ):
        with pytest.raises(CompletionError, match="boom"):
            runner.run("1b", str(spec), "modelo")

    manifest, _ = _read_manifest(tmp_path)
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "CompletionError"
    assert manifest["artifact_path"] is None
    assert manifest["artifact_hash"] is None
    assert manifest["spec_hash"] == _sha(spec.read_bytes())

    events = [
        event
        for event in _journal_events(tmp_path)
        if event.get("run_id") == manifest["run_id"]
    ]
    count, head = hash_event_chain(events)
    assert manifest["event_count"] == count
    assert manifest["events_hash"] == head


# T-6
def test_t6_preflight_block_writes_manifest_without_execution_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, config = _write_spec_root(tmp_path)
    config.write_text(
        "version: '1.0.0'\n"
        "policy_mode: enforce\n"
        "policies:\n"
        "  - id: preflight-api\n"
        "    when: \"executor == 'api'\"\n"
        "    action: deny\n"
        "    stage: preflight\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    completion = Mock(return_value=_response())

    with patch("poseidon.core.litellm.completion", completion):
        with pytest.raises(PolicyViolationError, match="preflight-api"):
            runner.run("1b", str(spec), "modelo")

    completion.assert_not_called()
    manifest, _ = _read_manifest(tmp_path)
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "PolicyViolationError"
    assert manifest["artifact_path"] is None
    assert manifest["artifact_hash"] is None
    assert manifest["phase_id"] == "1b"

    events = [
        event
        for event in _journal_events(tmp_path)
        if event.get("run_id") == manifest["run_id"]
    ]
    event_types = [event["event"] for event in events]
    assert "policy_decision" in event_types
    assert not {
        "phase_start",
        "llm_call",
        "llm_response",
        "phase_end",
        "phase_retry",
        "phase_resume",
        "artifact_written",
    } & set(event_types)


# T-7
def test_t7_verifier_clean_tampered_and_malformed(tmp_path: Path) -> None:
    spec = tmp_path / "specs" / "US-012.spec.md"
    config = tmp_path / "config.yaml"
    artifact = tmp_path / "specs" / "US-012.audit.1.md"
    spec.parent.mkdir(parents=True)
    spec.write_bytes(b"spec bytes")
    config.write_bytes(b"config bytes")
    artifact.write_bytes(b"artifact bytes")
    events = [
        {"event": "phase_start", "phase": "1b"},
        {"event": "phase_end", "phase": "1b"},
    ]
    count, head = hash_event_chain(events)
    manifest = _manifest(
        spec_path="specs/US-012.spec.md",
        spec_input_hash=hash_file(spec),
        spec_hash=hash_file(spec),
        config_path="config.yaml",
        config_hash=hash_file(config),
        artifact_path="specs/US-012.audit.1.md",
        artifact_hash=hash_file(artifact),
        event_count=count,
        events_hash=head,
    )
    assert verify_run_manifest(manifest, root=tmp_path, events=events) == []
    assert verify_run_manifest(manifest, root=tmp_path) == []

    original = spec.read_bytes()
    spec.write_bytes(original + b"x")
    assert verify_run_manifest(manifest, root=tmp_path) == ["hash mismatch: spec"]
    spec.write_bytes(original)

    original = config.read_bytes()
    config.write_bytes(original + b"x")
    assert verify_run_manifest(manifest, root=tmp_path) == ["hash mismatch: config"]
    config.write_bytes(original)

    original = artifact.read_bytes()
    artifact.write_bytes(original + b"x")
    assert verify_run_manifest(manifest, root=tmp_path) == ["hash mismatch: artifact"]
    artifact.write_bytes(original)

    altered = [dict(events[0]), dict(events[1])]
    altered[0]["phase"] = "2"
    assert verify_run_manifest(manifest, root=tmp_path, events=altered) == [
        "event chain head mismatch"
    ]
    wrong_count = dict(manifest)
    wrong_count["event_count"] = 99
    assert verify_run_manifest(wrong_count, root=tmp_path, events=events) == [
        "event count mismatch: expected 99, got 2"
    ]
    wrong_head = dict(manifest)
    wrong_head["events_hash"] = "f" * 64
    assert verify_run_manifest(wrong_head, root=tmp_path, events=events) == [
        "event chain head mismatch"
    ]

    missing_hash = dict(manifest)
    missing_hash["artifact_hash"] = None
    assert verify_run_manifest(missing_hash, root=tmp_path) == ["missing hash: artifact"]

    artifact.rename(artifact.with_suffix(".gone"))
    assert verify_run_manifest(manifest, root=tmp_path) == [
        "missing file: specs/US-012.audit.1.md"
    ]
    artifact.with_suffix(".gone").rename(artifact)

    for bad in (
        {"schema_version": 2},
        {"schema_version": 1, "kind": "other"},
        {"schema_version": 1, "kind": "run_evidence", "hash_algorithm": "md5"},
        None,
    ):
        problems = verify_run_manifest(bad, root=tmp_path)
        assert len(problems) == 1
        assert problems[0].startswith("invalid manifest")

    bad_input = dict(manifest)
    bad_input["spec_input_hash"] = "xyz"
    problems = verify_run_manifest(bad_input, root=tmp_path)
    assert len(problems) == 1
    assert problems[0].startswith("invalid manifest")


# T-8
def test_t8_writer_failure_is_isolated_and_temp_files_are_cleaned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec, _ = _write_spec_root(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    order: list[str] = []

    def fake_metrics(metrics: object) -> bool:
        order.append("metrics")
        return True

    def fake_flush() -> bool:
        order.append("flush")
        return True

    def fake_cleanup() -> None:
        order.append("cleanup")
        utils.clear_run_context()

    def fake_notify(**kwargs: object) -> None:
        order.append("notify")

    monkeypatch.setattr("poseidon.core.export_otlp_metrics", fake_metrics)
    monkeypatch.setattr("poseidon.core.flush_otlp_events", fake_flush)
    monkeypatch.setattr("poseidon.core.clear_run_context", fake_cleanup)
    monkeypatch.setattr("poseidon.core.notify_run_end", fake_notify)
    monkeypatch.setattr(
        "poseidon.core.write_run_manifest",
        Mock(side_effect=OSError("disk full")),
    )

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        assert runner.run("1b", str(spec), "modelo") == _REPORT

    assert order == ["metrics", "flush", "cleanup", "notify"]
    artifact = tmp_path / "specs" / "US-012-evidence-manifest.audit.1.md"
    assert artifact.is_file()
    errors = [
        event
        for event in _journal_events(tmp_path)
        if event.get("event") == "error"
        and "evidence manifest" in str(event.get("error", ""))
    ]
    assert len(errors) == 1
    assert errors[0]["error_type"] == "OSError"
    assert errors[0]["phase"] == "1b"
    assert _manifest_files(tmp_path) == []

    for invalid in ("", "../evil", "a/b", "a\\b"):
        with pytest.raises(ValueError):
            write_run_manifest(
                {"run_id": invalid, "schema_version": 1},
                evidence_dir=tmp_path / "evidence-unit",
            )

    real_replace = __import__("os").replace
    monkeypatch.setattr(
        "poseidon.evidence.os.replace",
        Mock(side_effect=OSError("replace failed")),
    )
    with pytest.raises(OSError):
        write_run_manifest(_manifest(), evidence_dir=tmp_path / "evidence-unit")
    assert list((tmp_path / "evidence-unit").glob("*.tmp")) == []
    monkeypatch.setattr("poseidon.evidence.os.replace", real_replace)

    write_run_manifest(_manifest(), evidence_dir=tmp_path / "evidence-unit")
    assert (tmp_path / "evidence-unit" / f"{_RUN_ID}.json").is_file()
    assert list((tmp_path / "evidence-unit").glob("*.tmp")) == []


# T-9
@pytest.mark.parametrize("otlp", [False, True])
def test_t9_jsonl_disabled_manifest_has_empty_chain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, otlp: bool
) -> None:
    spec, config = _write_spec_root(tmp_path)
    if otlp:
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://example.invalid")
    runner = _runner(tmp_path, monkeypatch)
    monkeypatch.setattr("poseidon.core.export_otlp_metrics", lambda metrics: True)
    monkeypatch.setattr("poseidon.core.flush_otlp_events", lambda: True)
    monkeypatch.setattr("poseidon.core.notify_run_end", lambda **kwargs: None)

    with patch("poseidon.core.litellm.completion", return_value=_response()):
        assert runner.run("1b", str(spec), "modelo") == _REPORT

    manifest, _ = _read_manifest(tmp_path)
    assert manifest["status"] == "success"
    assert manifest["event_count"] == 0
    assert manifest["events_hash"] == _ZEROS
    assert manifest["spec_hash"] == _sha(spec.read_bytes())
    assert manifest["config_hash"] == _sha(config.read_bytes())
    artifact = tmp_path / manifest["artifact_path"]
    assert manifest["artifact_hash"] == _sha(artifact.read_bytes())


# T-10
def test_t10_event_chain_snapshot_matches_journal_and_resets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    utils._LOG_FILE = None
    utils.clear_run_context()
    assert utils.event_chain_snapshot() == (0, _ZEROS)

    utils.set_run_context(
        run_id=_RUN_ID,
        phase_id="1b",
        attempt=1,
        spec_hash="abcdef123456",
        executor="api",
        model="modelo",
        policy_version="1.0.0",
        parent_span_id="",
    )
    utils.log_event("phase_start", phase="1b")
    utils.log_event("phase_end", phase="1b")
    events = _journal_events(tmp_path)
    assert hash_event_chain(events) == utils.event_chain_snapshot()
    assert utils.event_chain_snapshot()[0] == 2

    utils.clear_run_context()
    assert utils.event_chain_snapshot() == (0, _ZEROS)

    utils.set_run_context(
        run_id=_RUN_ID,
        phase_id="1b",
        attempt=1,
        spec_hash="abcdef123456",
        executor="api",
        model="modelo",
        policy_version="1.0.0",
        parent_span_id="",
    )
    monkeypatch.delenv("POSEIDON_LOG_JSON")
    utils.log_event("phase_start", phase="1b")
    assert utils.event_chain_snapshot() == (0, _ZEROS)


# US-036: manifest path confinement in verify_run_manifest and historical_changes
@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("spec", "spec_path"),
        ("config", "config_path"),
        ("artifact", "artifact_path"),
        ("tdd_evidence", "tdd_evidence_path"),
    ],
)
@pytest.mark.parametrize(
    "unsafe_path",
    [
        "/etc/passwd",
        "C:/Windows/win.ini",
        "specs\\bad.md",
        "specs//bad.md",
        "specs/./bad.md",
        "../outside.md",
        "specs/../outside.md",
        "specs/bad\x00.md",
        "",
    ],
)
@pytest.mark.parametrize("historical", [False, True])
def test_us036_verify_run_manifest_rejects_unsafe_paths(
    tmp_path: Path,
    name: str,
    field: str,
    unsafe_path: str,
    historical: bool,
) -> None:
    manifest = _manifest(
        spec_path=None,
        spec_input_hash=None,
        spec_hash=None,
        config_path=None,
        config_hash=None,
        artifact_path=None,
        artifact_hash=None,
        tdd_evidence_path=None,
        tdd_evidence_hash=None,
    )
    manifest[field] = unsafe_path
    manifest[f"{name}_hash"] = "a" * 64
    with (
        patch("poseidon.evidence.hash_file", side_effect=AssertionError("must not hash")),
        patch.object(Path, "is_file", side_effect=AssertionError("must not stat target")),
    ):
        problems = verify_run_manifest(manifest, root=tmp_path, historical=historical)
    assert f"invalid manifest: unsafe path: {name}" in problems


@pytest.mark.parametrize("name", ["spec", "config", "artifact", "tdd_evidence"])
@pytest.mark.parametrize("historical", [False, True])
def test_us036_verify_run_manifest_rejects_symlink_escape(
    tmp_path: Path, name: str, historical: bool
) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    secret = outside / "target.md"
    secret.write_text("outside\n", encoding="utf-8")
    link = root / "specs" / f"{name}.md"
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(secret)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available on this platform")

    manifest = _manifest(
        spec_path=None,
        spec_input_hash=None,
        spec_hash=None,
        config_path=None,
        config_hash=None,
        artifact_path=None,
        artifact_hash=None,
        tdd_evidence_path=None,
        tdd_evidence_hash=None,
    )
    manifest[f"{name}_path"] = f"specs/{name}.md"
    manifest[f"{name}_hash"] = _sha(b"outside\n")
    with (
        patch("poseidon.evidence.hash_file", side_effect=AssertionError("must not hash")),
        patch.object(Path, "is_file", side_effect=AssertionError("must not stat target")),
    ):
        problems = verify_run_manifest(manifest, root=root, historical=historical)
    assert f"invalid manifest: unsafe path: {name}" in problems


def test_us036_historical_changes_skips_unsafe_and_keeps_valid_order(
    tmp_path: Path,
) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    spec = root / "specs" / "s.md"
    artifact = root / "specs" / "a.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text("new spec\n", encoding="utf-8")
    artifact.write_text("new artifact\n", encoding="utf-8")

    # Multi-field valid order preserved while unsafe paths are skipped without is_file/hash_file
    manifest = {
        "spec_path": "specs/s.md",
        "spec_hash": "0" * 64,
        "config_path": "../escape.yaml",
        "config_hash": "0" * 64,
        "artifact_path": "specs/a.md",
        "artifact_hash": "0" * 64,
        "tdd_evidence_path": "specs//bad.json",
        "tdd_evidence_hash": "0" * 64,
    }
    real_is_file = Path.is_file
    checked: list[Path] = []

    def spy_is_file(self: Path) -> bool:
        checked.append(self)
        return real_is_file(self)

    with patch.object(Path, "is_file", spy_is_file):
        assert historical_changes(manifest, root=root) == ["spec", "artifact"]
    assert set(checked) == {spec.resolve(), artifact.resolve()}

    # Root resolve OS error returns [] without raising
    with patch.object(Path, "resolve", side_effect=OSError("bad root")):
        assert historical_changes(manifest, root=root) == []

    # Symlink escape is skipped when OS permits symlinks
    secret = outside / "secret.yaml"
    secret.write_text("secret\n", encoding="utf-8")
    link = root / "config.yaml"
    try:
        link.symlink_to(secret)
    except (OSError, NotImplementedError):
        return
    symlink_manifest = {
        "config_path": "config.yaml",
        "config_hash": "0" * 64,
    }
    with (
        patch("poseidon.evidence.hash_file", side_effect=AssertionError("must not hash")),
        patch.object(Path, "is_file", side_effect=AssertionError("must not stat target")),
    ):
        assert historical_changes(symlink_manifest, root=root) == []


def test_us036_hash_file_follows_symlink_to_regular_file(tmp_path: Path) -> None:
    target = tmp_path / "regular.txt"
    target.write_bytes(b"us-036 symlink content")
    link = tmp_path / "symlink.txt"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available on this platform")
    assert hash_file(link) == _sha(b"us-036 symlink content")


def test_us036_verify_run_manifest_handles_root_resolve_error(
    tmp_path: Path,
) -> None:
    manifest = _manifest()
    with patch.object(Path, "resolve", side_effect=OSError("bad root")):
        problems = verify_run_manifest(manifest, root=tmp_path)
    assert problems == ["invalid manifest: unexpected error: bad root"]
