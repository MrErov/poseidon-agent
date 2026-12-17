"""Tests for US-021 historical evidence and Lens CI signal (T-1..T-5)."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from poseidon.checks import verify_checks
from poseidon.evidence import (
    build_run_manifest,
    hash_event_chain,
    hash_file,
    historical_changes,
    verify_run_manifest,
)
from poseidon.lens import checks_lines, read_manifest, replay_lines, replay_report
from poseidon.main import app

RUN_ID = "run-1"
EVENT_ID = "12345678-1234-4678-8234-567812345678"
JOURNAL = Path(".poseidon") / "logs" / "poseidon.log.jsonl"
EVIDENCE = Path(".poseidon") / "evidence"
SPEC = "specs/US-021.spec.md"
CONFIG = "config.yaml"
ARTIFACT = "specs/US-021.audit.1.md"
cli = CliRunner()


def _event(event: str, **fields) -> dict:
    return {
        "schema_version": 1,
        "event_id": EVENT_ID,
        "event": event,
        "timestamp": 1.0,
        "run_id": RUN_ID,
        **fields,
    }


def _line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False)


def _write_journal(root: Path, events: list[dict]) -> None:
    journal = root / JOURNAL
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text("\n".join(_line(event) for event in events) + "\n", encoding="utf-8")


def _write_file(root: Path, relative: str, content: bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _write_spec(root: Path, status: str = "audited") -> Path:
    return _write_file(
        root,
        SPEC,
        f"---\ntemplate: spec\nstatus: {status}\n---\n\n# SPEC\n".encode(),
    )


def _write_sidecar(root: Path, checks: list[dict], *, schema_version: int = 1) -> Path:
    path = root / "specs" / "US-021.checks.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump({"schema_version": schema_version, "checks": checks}, sort_keys=False),
        encoding="utf-8",
    )
    return path


def _passing_checks() -> list[dict]:
    return [
        {"id": "status", "type": "spec_status", "equals": "audited"},
        {"id": "outcome", "type": "manifest_field", "field": "status", "equals": "success"},
        {"id": "spec-file", "type": "file_exists", "path": SPEC},
    ]


def _manifest(root: Path, events: list[dict], **overrides) -> dict:
    spec = _write_spec(root)
    config = _write_file(root, CONFIG, b"config bytes")
    artifact = _write_file(root, ARTIFACT, b"artifact bytes")
    count, head = hash_event_chain(events)
    values = {
        "phase": "1a",
        "run_context": {
            "run_id": RUN_ID,
            "phase_id": "1a",
            "attempt": 1,
            "executor": "api",
            "model": "test-model",
            "policy_version": "2",
        },
        "outcome": {"status": "success", "error_type": None},
        "spec_path": SPEC,
        "spec_input_hash": hash_file(spec),
        "spec_hash": hash_file(spec),
        "config_path": CONFIG,
        "config_hash": hash_file(config),
        "artifact_path": ARTIFACT,
        "artifact_hash": hash_file(artifact),
        "event_count": count,
        "events_hash": head,
        "created_at": "2026-12-16T00:00:00Z",
        "human_override": None,
    }
    values.update(overrides)
    return build_run_manifest(**values)


def _write_manifest(root: Path, manifest: dict) -> Path:
    path = root / EVIDENCE / f"{manifest['run_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def _tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


# T-1: historical verifier and change listing.
def test_t1_historical_verifier_ignores_only_content_mismatches(tmp_path: Path) -> None:
    events = [_event("phase_start"), _event("phase_end")]
    manifest = _manifest(tmp_path, events)

    assert verify_run_manifest(manifest, root=tmp_path, events=events) == []
    assert verify_run_manifest(manifest, root=tmp_path, events=events, historical=True) == []
    assert historical_changes(manifest, root=tmp_path) == []

    spec = tmp_path / SPEC
    original_spec = spec.read_bytes()
    spec.write_bytes(original_spec + b"x")
    assert verify_run_manifest(manifest, root=tmp_path, events=events) == [
        "hash mismatch: spec"
    ]
    assert verify_run_manifest(manifest, root=tmp_path, events=events, historical=True) == []
    assert historical_changes(manifest, root=tmp_path) == ["spec"]
    spec.write_bytes(original_spec)

    config = tmp_path / CONFIG
    original_config = config.read_bytes()
    config.write_bytes(original_config + b"x")
    assert verify_run_manifest(manifest, root=tmp_path, events=events) == [
        "hash mismatch: config"
    ]
    assert verify_run_manifest(manifest, root=tmp_path, events=events, historical=True) == []
    assert historical_changes(manifest, root=tmp_path) == ["config"]
    config.write_bytes(original_config)

    artifact = tmp_path / ARTIFACT
    original_artifact = artifact.read_bytes()
    artifact.write_bytes(original_artifact + b"x")
    assert verify_run_manifest(manifest, root=tmp_path, events=events) == [
        "hash mismatch: artifact"
    ]
    assert verify_run_manifest(manifest, root=tmp_path, events=events, historical=True) == []
    assert historical_changes(manifest, root=tmp_path) == ["artifact"]

    config.write_bytes(original_config + b"y")
    spec.write_bytes(original_spec + b"y")
    assert historical_changes(manifest, root=tmp_path) == ["spec", "config", "artifact"]
    artifact.write_bytes(original_artifact)
    config.write_bytes(original_config)
    spec.write_bytes(original_spec)

    structural = dict(manifest)
    structural["schema_version"] = 2
    assert verify_run_manifest(structural, root=tmp_path, events=events, historical=True) == [
        "invalid manifest: unsupported schema_version"
    ]

    missing_hash = dict(manifest)
    missing_hash["artifact_hash"] = None
    assert verify_run_manifest(missing_hash, root=tmp_path, events=events, historical=True) == [
        "missing hash: artifact"
    ]

    override = dict(manifest)
    override["human_override"] = "wrong"
    assert verify_run_manifest(override, root=tmp_path, events=events, historical=True) == [
        "human_override: must be an object or null"
    ]

    altered = [dict(events[0]), dict(events[1])]
    altered[0]["phase"] = "2"
    assert verify_run_manifest(manifest, root=tmp_path, events=altered, historical=True) == [
        "event chain head mismatch"
    ]

    artifact.unlink()
    assert verify_run_manifest(manifest, root=tmp_path, events=events, historical=True) == [
        f"missing file: {ARTIFACT}"
    ]
    assert historical_changes(manifest, root=tmp_path) == []

    assert historical_changes(None, root=tmp_path) == []
    assert historical_changes([], root=tmp_path) == []
    assert historical_changes({"spec_path": 1}, root=tmp_path) == []
    invalid_hash = dict(manifest)
    invalid_hash["artifact_hash"] = "A" * 64
    assert historical_changes(invalid_hash, root=tmp_path) == []


# T-2: read_manifest exact historical lines.
def test_t2_read_manifest_historical_lines(tmp_path: Path) -> None:
    events = [_event("phase_start")]
    manifest = _manifest(tmp_path, events)
    _write_manifest(tmp_path, manifest)

    assert read_manifest(tmp_path, RUN_ID, events, historical=True) == (
        manifest,
        "EVIDENCE ok",
    )
    assert read_manifest(tmp_path, RUN_ID, events) == (manifest, "EVIDENCE ok")

    spec = tmp_path / SPEC
    original_spec = spec.read_bytes()
    spec.write_bytes(original_spec + b"x")
    assert read_manifest(tmp_path, RUN_ID, events, historical=True) == (
        manifest,
        "EVIDENCE ok historical: spec",
    )
    assert read_manifest(tmp_path, RUN_ID, events) == (
        manifest,
        "EVIDENCE invalid: hash mismatch: spec",
    )

    artifact = tmp_path / ARTIFACT
    original_artifact = artifact.read_bytes()
    artifact.write_bytes(original_artifact + b"x")
    assert read_manifest(tmp_path, RUN_ID, events, historical=True) == (
        manifest,
        "EVIDENCE ok historical: spec, artifact",
    )
    spec.write_bytes(original_spec)
    artifact.write_bytes(original_artifact)

    altered = [dict(events[0])]
    altered[0]["phase"] = "2"
    assert read_manifest(tmp_path, RUN_ID, altered, historical=True) == (
        manifest,
        "EVIDENCE invalid: event chain head mismatch",
    )

    before = _tree(tmp_path)
    read_manifest(tmp_path, RUN_ID, events, historical=True)
    assert _tree(tmp_path) == before

    (tmp_path / EVIDENCE / f"{RUN_ID}.json").unlink()
    assert read_manifest(tmp_path, RUN_ID, events, historical=True) == (
        None,
        "EVIDENCE missing",
    )


# T-3: checks separation from the synthetic manifest result.
def test_t3_lens_checks_omit_synthetic_manifest_result(tmp_path: Path) -> None:
    events = [_event("phase_start")]
    manifest = _manifest(tmp_path, events)
    bad = dict(manifest)
    bad["event_count"] = 99
    bad["events_hash"] = "f" * 64
    checks = {"schema_version": 1, "checks": _passing_checks()}
    spec_path = tmp_path / SPEC

    default = verify_checks(
        checks, root=tmp_path, spec_path=spec_path, manifest=bad, events=events
    )
    assert [result.id for result in default] == [
        "status",
        "outcome",
        "spec-file",
        "manifest",
    ]
    assert not default[-1].ok

    lens = verify_checks(
        checks,
        root=tmp_path,
        spec_path=spec_path,
        manifest=bad,
        events=events,
        include_manifest_check=False,
    )
    assert [result.id for result in lens] == ["status", "outcome", "spec-file"]
    assert all(result.ok for result in lens)

    _write_sidecar(tmp_path, _passing_checks())
    lines = checks_lines(tmp_path, bad, events)
    assert lines == ["CHECKS ok passed=3 failed=0"]


# T-4: CLI exit matrix.
def test_t4_cli_exit_matrix(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    events = [_event("phase_start")]
    manifest = _manifest(tmp_path, events)
    _write_journal(tmp_path, events)
    _write_manifest(tmp_path, manifest)

    missing_sidecar = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert missing_sidecar.exit_code == 0
    assert missing_sidecar.stdout.splitlines()[-2:] == [
        "CHECKS missing",
        "events=1 skipped=0",
    ]
    assert missing_sidecar.stderr == ""

    _write_sidecar(tmp_path, _passing_checks())
    passing = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert passing.exit_code == 0
    assert passing.stdout.splitlines()[-2:] == [
        "CHECKS ok passed=3 failed=0",
        "events=1 skipped=0",
    ]
    assert passing.stderr == ""

    _write_sidecar(
        tmp_path,
        [
            {"id": "status", "type": "spec_status", "equals": "draft"},
            {"id": "outcome", "type": "manifest_field", "field": "status", "equals": "success"},
            {"id": "spec-file", "type": "file_exists", "path": SPEC},
        ],
    )
    failing = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert failing.exit_code == 1
    assert failing.stdout.splitlines()[-3:] == [
        "FAIL status: expected draft, got audited",
        "CHECKS failed passed=2 failed=1",
        "events=1 skipped=0",
    ]
    assert failing.stderr == ""

    _write_sidecar(tmp_path, _passing_checks(), schema_version=2)
    invalid = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert invalid.exit_code == 1
    assert invalid.stdout.splitlines()[-2] == "CHECKS invalid: schema_version must be 1: 2"
    assert invalid.stderr == ""

    (tmp_path / EVIDENCE / f"{RUN_ID}.json").unlink()
    no_evidence = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert no_evidence.exit_code == 1
    lines = no_evidence.stdout.splitlines()
    assert lines[-3] == "EVIDENCE missing"
    assert lines[-2] == "CHECKS skipped"
    assert no_evidence.stderr == ""

    _write_manifest(tmp_path, manifest)
    _write_sidecar(tmp_path, _passing_checks())
    broken = dict(manifest)
    broken["event_count"] = 99
    broken["events_hash"] = "f" * 64
    _write_manifest(tmp_path, broken)
    invalid_evidence = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert invalid_evidence.exit_code == 1
    assert invalid_evidence.stdout.splitlines()[-2] == "CHECKS ok passed=3 failed=0"
    assert invalid_evidence.stdout.splitlines()[-3].startswith("EVIDENCE invalid: ")
    assert invalid_evidence.stderr == ""

    _write_manifest(tmp_path, manifest)
    spec = tmp_path / SPEC
    spec.write_bytes(spec.read_bytes() + b"x")
    historical = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert historical.exit_code == 0
    assert historical.stdout.splitlines()[-3:] == [
        "EVIDENCE ok historical: spec",
        "CHECKS ok passed=3 failed=0",
        "events=1 skipped=0",
    ]
    assert historical.stderr == ""

    unsafe = dict(manifest)
    unsafe["spec_path"] = "../escape.spec.md"
    _write_manifest(tmp_path, unsafe)
    skipped = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert skipped.exit_code == 1
    assert skipped.stdout.splitlines()[-2] == "CHECKS skipped"
    assert skipped.stderr == ""


# T-5: replay_report parity, historical + passing sidecar, read-only.
def test_t5_replay_report_parity_and_read_only(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    events = [_event("phase_start"), _event("phase_end")]
    manifest = _manifest(tmp_path, events)
    _write_journal(tmp_path, events)
    _write_manifest(tmp_path, manifest)
    _write_sidecar(tmp_path, _passing_checks())

    before = _tree(tmp_path)
    report = replay_report(tmp_path, RUN_ID)
    assert report.lines == replay_lines(tmp_path, RUN_ID)
    assert report.exit_code == 0
    assert _tree(tmp_path) == before

    spec = tmp_path / SPEC
    spec.write_bytes(spec.read_bytes() + b"x")
    before = _tree(tmp_path)
    historical = replay_report(tmp_path, RUN_ID)
    assert "EVIDENCE ok historical: spec" in historical.lines
    assert "CHECKS ok passed=3 failed=0" in historical.lines
    assert historical.exit_code == 0
    assert _tree(tmp_path) == before
