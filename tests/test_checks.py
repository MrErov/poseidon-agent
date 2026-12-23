"""Tests for the US-013 checks sidecar (T-1..T-8)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from poseidon.checks import (
    ChecksError,
    checks_path_for_spec,
    load_checks,
    verify_checks,
)
from poseidon.evidence import build_run_manifest, hash_event_chain, write_run_manifest
from poseidon.types import SpecStatus

ZERO_HEAD = "0" * 64


def _spec_text(status: str | None = "audited") -> str:
    if status is None:
        return "# SPEC without frontmatter\n"
    return f"---\ntemplate: spec\nstatus: {status}\n---\n\n# SPEC\n"


def _write_spec(root: Path, status: str | None = "audited") -> Path:
    spec = root / "specs" / "US-013-checks-sidecar.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(_spec_text(status), encoding="utf-8")
    return spec


def _write_sidecar(root: Path, document: dict) -> Path:
    sidecar = root / "specs" / "US-013-checks-sidecar.checks.yaml"
    sidecar.write_text(
        yaml.safe_dump(document, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return sidecar


def _status_sidecar(root: Path, status: str = "audited") -> Path:
    return _write_sidecar(
        root,
        {
            "schema_version": 1,
            "checks": [{"id": "status", "type": "spec_status", "equals": status}],
        },
    )


def _manifest(root: Path, *, run_id: str = "run-1", event_count: int = 0,
              events_hash: str = ZERO_HEAD, artifact_path: str | None = "specs/out.md",
              artifact_hash: str | None = None) -> dict:
    spec = _write_spec(root)
    artifact = root / "specs" / "out.md"
    artifact.write_text("artifact\n", encoding="utf-8")
    if artifact_path is not None and artifact_hash is None:
        artifact_hash = hashlib.sha256(artifact.read_bytes()).hexdigest()
    return build_run_manifest(
        phase="1b",
        run_context={
            "run_id": run_id,
            "phase_id": "1b",
            "attempt": 1,
            "executor": "api",
            "model": "test-model",
            "policy_version": "2",
        },
        outcome={"status": "success", "error_type": None},
        spec_path="specs/US-013-checks-sidecar.spec.md",
        spec_input_hash=hashlib.sha256(spec.read_bytes()).hexdigest(),
        spec_hash=hashlib.sha256(spec.read_bytes()).hexdigest(),
        config_path=None,
        config_hash=None,
        artifact_path=artifact_path,
        artifact_hash=artifact_hash,
        event_count=event_count,
        events_hash=events_hash,
        created_at="2026-12-12T00:00:00Z",
    )


def _run_checks(root: Path, checks: list[dict], *, manifest: dict | None = None,
                events: list[dict] | None = None, spec: Path | None = None):
    return verify_checks(
        {"schema_version": 1, "checks": checks},
        root=root,
        spec_path=spec or (root / "specs" / "US-013-checks-sidecar.spec.md"),
        manifest=manifest,
        events=events,
    )


# T-1: load_checks rejects invalid structure and type-specific values.
_FILE_EXISTS = {"id": "a", "type": "file_exists", "path": "x"}


def _document(*checks: dict) -> dict:
    return {"schema_version": 1, "checks": list(checks)}


@pytest.mark.parametrize(
    ("document", "fragment"),
    [
        ({"schema_version": 2, "checks": [_FILE_EXISTS]}, "schema_version"),
        (_document() | {"extra": True}, "extra"),
        (_document({**_FILE_EXISTS, "extra": True}), "extra"),
        (_document(), "1..50"),
        (_document(*([_FILE_EXISTS] * 51)), "1..50"),
        (_document(_FILE_EXISTS, _FILE_EXISTS), "duplicate"),
        (_document({**_FILE_EXISTS, "id": "Bad_ID"}), "Bad_ID"),
        (_document({**_FILE_EXISTS, "id": "manifest"}), "reserved"),
        (_document({**_FILE_EXISTS, "type": "file_hash", "sha256": "abc"}), "sha256"),
        (_document({"id": "a", "type": "spec_status", "equals": "AUDITED"}), "equals"),
        (
            _document(
                {
                    "id": "a",
                    "type": "manifest_field",
                    "field": "config_hash",
                    "equals": "x",
                }
            ),
            "field",
        ),
        (_document({"id": "a", "type": "manifest_artifact", "glob": ""}), "glob"),
        (_document({**_FILE_EXISTS, "path": "../x"}), "path"),
    ],
)
def test_t1_load_checks_rejects_invalid_documents(
    tmp_path: Path, document: dict, fragment: str
) -> None:
    path = tmp_path / "x.checks.yaml"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(ChecksError, match=fragment):
        load_checks(path)


def test_t1_load_checks_accepts_valid_document(tmp_path: Path) -> None:
    path = tmp_path / "x.checks.yaml"
    document = {
        "schema_version": 1,
        "checks": [
            {"id": "exists", "type": "file_exists", "path": "docs/a.md"},
            {"id": "hash", "type": "file_hash", "path": "docs/a.md", "sha256": "0" * 64},
            {"id": "status", "type": "spec_status", "equals": "audited"},
            {"id": "field", "type": "manifest_field", "field": "event_count", "equals": 0},
            {"id": "artifact", "type": "manifest_artifact", "glob": "specs/*.md"},
        ],
    }
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    loaded = load_checks(path)
    assert loaded["schema_version"] == 1
    assert len(loaded["checks"]) == 5
    assert {status.value for status in SpecStatus} == {
        "draft",
        "audited",
        "approved",
        "implemented",
        "observed",
        "certified",
    }


# T-2: file_exists and file_hash against real files.
def test_t2_file_exists_and_hash_details(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    target = tmp_path / "docs" / "a.md"
    target.write_text("hola\n", encoding="utf-8")
    good = hashlib.sha256(target.read_bytes()).hexdigest()
    checks = [
        {"id": "exists-ok", "type": "file_exists", "path": "docs/a.md"},
        {"id": "exists-missing", "type": "file_exists", "path": "docs/missing.md"},
        {"id": "hash-ok", "type": "file_hash", "path": "docs/a.md", "sha256": good},
        {"id": "hash-bad", "type": "file_hash", "path": "docs/a.md", "sha256": "0" * 64},
    ]
    results = _run_checks(tmp_path, checks)
    by_id = {result.id: result for result in results}
    assert by_id["exists-ok"].ok and by_id["exists-ok"].detail == "ok"
    assert not by_id["exists-missing"].ok
    assert by_id["exists-missing"].detail == "missing file: docs/missing.md"
    assert by_id["hash-ok"].ok
    assert not by_id["hash-bad"].ok
    assert by_id["hash-bad"].detail == "hash mismatch: docs/a.md"


# T-3: path confinement and symlink handling.
def test_t3_unsafe_paths_and_symlinks(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("a\n", encoding="utf-8")
    outside = tmp_path.parent / "outside-us013"
    outside.mkdir(exist_ok=True)
    (outside / "secret.md").write_text("secret\n", encoding="utf-8")
    dir_link = tmp_path / "dir-link"
    file_link = tmp_path / "file-link"
    broken = tmp_path / "broken-link"
    escape = tmp_path / "escape-link"
    symlinks = True
    try:
        dir_link.symlink_to(tmp_path / "docs", target_is_directory=True)
        file_link.symlink_to(tmp_path / "docs" / "a.md")
        broken.symlink_to(tmp_path / "does-not-exist")
        escape.symlink_to(outside / "secret.md")
    except OSError:
        symlinks = False

    checks = [
        {"id": "abs", "type": "file_exists", "path": str(tmp_path / "docs" / "a.md")},
        {"id": "dotdot", "type": "file_exists", "path": "../outside-us013/secret.md"},
        {"id": "backslash", "type": "file_exists", "path": "docs\\a.md"},
        {"id": "drive", "type": "file_exists", "path": "C:/Windows/win.ini"},
        {"id": "file-ok", "type": "file_exists", "path": "docs/a.md"},
    ]
    if symlinks:
        checks.extend(
            [
                {"id": "dir-link", "type": "file_exists", "path": "dir-link"},
                {"id": "broken-link", "type": "file_exists", "path": "broken-link"},
                {"id": "escape-link", "type": "file_exists", "path": "escape-link"},
                {"id": "symlink-file", "type": "file_exists", "path": "file-link"},
            ]
        )
    results = _run_checks(tmp_path, checks)
    by_id = {result.id: result for result in results}
    for unsafe in ("abs", "dotdot", "backslash", "drive"):
        assert not by_id[unsafe].ok
        assert by_id[unsafe].detail == f"unsafe path: {unsafe}"
    assert by_id["file-ok"].ok
    if symlinks:
        assert by_id["symlink-file"].ok
        assert by_id["dir-link"].detail == "missing file: dir-link"
        assert by_id["broken-link"].detail == "missing file: broken-link"
        assert by_id["escape-link"].detail == "unsafe path: escape-link"


# T-4: spec_status reads frontmatter and confines spec_path.
@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("---\nstatus: audited\n---\n", None),
        ("---\nstatus: draft\n---\n", "expected audited, got draft"),
        ("# no frontmatter\n", "invalid spec frontmatter"),
        ("---\nstatus: [broken\n---\n", "invalid spec frontmatter"),
        ("---\ntemplate: spec\n---\n", "invalid spec frontmatter"),
        ("---\nstatus: 1\n---\n", "invalid spec frontmatter"),
    ],
)
def test_t4_spec_status(tmp_path: Path, content: str, expected: str | None) -> None:
    spec = tmp_path / "specs" / "US-013-checks-sidecar.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(content, encoding="utf-8")
    checks = [{"id": "status", "type": "spec_status", "equals": "audited"}]
    result = _run_checks(tmp_path, checks, spec=spec)[0]
    if expected is None:
        assert result.ok and result.detail == "ok"
    else:
        assert not result.ok
        assert result.detail == expected


def test_t4_spec_path_outside_root_is_unsafe(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-spec-us013.md"
    outside.write_text("---\nstatus: audited\n---\n", encoding="utf-8")
    checks = [{"id": "status", "type": "spec_status", "equals": "audited"}]
    result = _run_checks(tmp_path, checks, spec=outside)[0]
    assert not result.ok
    assert result.detail == "unsafe path: status"


# T-5: manifest_field and manifest_artifact assertions.
def test_t5_manifest_fields_and_artifact(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    checks = [
        {"id": "status", "type": "manifest_field", "field": "status", "equals": "success"},
        {"id": "count", "type": "manifest_field", "field": "event_count", "equals": 0},
        {"id": "attempt", "type": "manifest_field", "field": "attempt", "equals": 1},
        {"id": "wrong", "type": "manifest_field", "field": "status", "equals": "error"},
        {"id": "absent", "type": "manifest_field", "field": "nope", "equals": "x"},
        {"id": "artifact-ok", "type": "manifest_artifact", "glob": "specs/*.md"},
        {"id": "artifact-bad", "type": "manifest_artifact", "glob": "other/*.md"},
    ]
    results = _run_checks(tmp_path, checks, manifest=manifest, events=[])
    by_id = {result.id: result for result in results}
    assert by_id["status"].ok
    assert by_id["count"].ok
    assert by_id["attempt"].ok
    assert by_id["wrong"].detail == "expected error, got success"
    assert by_id["absent"].detail == "expected x, got <missing>"
    assert by_id["artifact-ok"].ok
    assert by_id["artifact-bad"].detail == "artifact does not match other/*.md"


def test_t5_null_artifact_fails_and_array_is_structural(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path, artifact_path=None, artifact_hash=None)
    checks = [{"id": "artifact", "type": "manifest_artifact", "glob": "specs/*.md"}]
    result = _run_checks(tmp_path, checks, manifest=manifest, events=[])[0]
    assert not result.ok
    assert result.detail == "artifact does not match specs/*.md"

    bad = _manifest(tmp_path)
    bad["artifact_path"] = ["specs/out.md"]
    results = _run_checks(tmp_path, checks, manifest=bad, events=[])
    synthetic = [r for r in results if r.id == "manifest"]
    assert synthetic and not synthetic[0].ok
    assert synthetic[0].detail.startswith("invalid manifest:")


def test_t5_unsafe_manifest_path_skips_verifier(tmp_path: Path, monkeypatch) -> None:
    manifest = _manifest(tmp_path)
    manifest["spec_path"] = "../escape.spec.md"
    calls = []

    def forbidden(*args, **kwargs):
        calls.append(1)
        raise AssertionError("verifier must not be called")

    monkeypatch.setattr("poseidon.checks.verify_run_manifest", forbidden)
    checks = [{"id": "status", "type": "manifest_field", "field": "status", "equals": "success"}]
    results = _run_checks(tmp_path, checks, manifest=manifest, events=[])
    by_id = {result.id: result for result in results}
    assert by_id["status"].ok
    assert by_id["manifest"].detail == "unsafe manifest path: spec_path"
    assert not calls


# T-6: CLI journal wiring.
def _write_journal(root: Path, events: list[dict]) -> None:
    journal = root / ".poseidon" / "logs" / "poseidon.log.jsonl"
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text(
        "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8"
    )


def _sidecar_for_cli(root: Path) -> Path:
    return _write_sidecar(
        root,
        {
            "schema_version": 1,
            "checks": [
                {"id": "status", "type": "spec_status", "equals": "audited"},
                {"id": "manifest-status", "type": "manifest_field", "field": "status",
                 "equals": "success"},
                {"id": "artifact", "type": "manifest_artifact", "glob": "specs/*.md"},
            ],
        },
    )


def test_t6_cli_passes_filtered_journal_events(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path)
    _sidecar_for_cli(tmp_path)
    events = [
        {"run_id": "run-1", "event": "phase_start", "phase": "1b"},
        {"run_id": "run-1", "event": "phase_end", "phase": "1b"},
        {"run_id": "other", "event": "phase_start", "phase": "1b"},
    ]
    _write_journal(tmp_path, events)
    count, head = hash_event_chain(events[:2])
    manifest = _manifest(tmp_path, event_count=count, events_hash=head)
    manifest_path = write_run_manifest(
        manifest, evidence_dir=tmp_path / ".poseidon" / "evidence"
    )

    from poseidon.main import app

    result = CliRunner().invoke(
        app, ["checks", "verify", str(spec), "--manifest", str(manifest_path)]
    )
    assert result.exit_code == 0, result.output
    assert "PASS manifest-status" in result.output
    assert "checks=3 passed=3 failed=0" in result.output


def test_t6_cli_missing_journal_and_no_match(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path)
    _sidecar_for_cli(tmp_path)
    manifest = _manifest(tmp_path, event_count=1, events_hash="a" * 64)
    manifest_path = write_run_manifest(
        manifest, evidence_dir=tmp_path / ".poseidon" / "evidence"
    )

    from poseidon.main import app

    runner = CliRunner()
    missing = runner.invoke(
        app, ["checks", "verify", str(spec), "--manifest", str(manifest_path)]
    )
    assert missing.exit_code == 1
    assert "FAIL manifest: journal missing" in missing.output

    unreadable = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    unreadable.parent.mkdir(parents=True, exist_ok=True)
    unreadable.write_bytes(b"\xff\xfe\x00")
    bad_journal = runner.invoke(
        app, ["checks", "verify", str(spec), "--manifest", str(manifest_path)]
    )
    assert bad_journal.exit_code == 1
    assert "FAIL manifest: journal missing" in bad_journal.output

    _write_journal(tmp_path, [{"run_id": "other", "event": "phase_start"}])
    no_match = runner.invoke(
        app, ["checks", "verify", str(spec), "--manifest", str(manifest_path)]
    )
    assert no_match.exit_code == 1
    assert "FAIL manifest: no events for run_id" in no_match.output


def test_t6_cli_short_journal_is_a_verifier_mismatch(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path)
    _sidecar_for_cli(tmp_path)
    events = [{"run_id": "run-1", "event": "phase_start", "phase": "1b"}]
    _write_journal(tmp_path, events)
    manifest = _manifest(tmp_path, event_count=2, events_hash=hash_event_chain(events)[1])
    manifest_path = write_run_manifest(
        manifest, evidence_dir=tmp_path / ".poseidon" / "evidence"
    )

    from poseidon.main import app

    result = CliRunner().invoke(
        app, ["checks", "verify", str(spec), "--manifest", str(manifest_path)]
    )
    assert result.exit_code == 1
    assert "FAIL manifest:" in result.output


# T-7: CLI text/JSON, exit codes, read-only isolation.
def test_t7_cli_text_and_json_output(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path)
    _write_sidecar(
        tmp_path,
        {
            "schema_version": 1,
            "checks": [
                {"id": "status", "type": "spec_status", "equals": "audited"},
                {"id": "missing", "type": "file_exists", "path": "nope.md"},
            ],
        },
    )

    from poseidon.main import app

    runner = CliRunner()
    text = runner.invoke(app, ["checks", "verify", str(spec)])
    assert text.exit_code == 1
    assert text.output.splitlines()[0] == "PASS status"
    assert text.output.splitlines()[1] == "FAIL missing: missing file: nope.md"
    assert text.output.splitlines()[2] == "checks=2 passed=1 failed=1"

    payload = runner.invoke(app, ["checks", "verify", str(spec), "--json"])
    assert payload.exit_code == 1
    data = json.loads(payload.output)
    assert data["ok"] is False
    assert data["passed"] == 1 and data["failed"] == 1
    assert data["checks"][1]["id"] == "missing"

    ok_spec = _write_spec(tmp_path, status="audited")
    _status_sidecar(tmp_path)
    ok = runner.invoke(app, ["checks", "verify", str(ok_spec)])
    assert ok.exit_code == 0


def test_t7_cli_invalid_inputs_exit_2(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path)
    _write_sidecar(
        tmp_path,
        {
            "schema_version": 9,
            "checks": [{"id": "a", "type": "file_exists", "path": "x"}],
        },
    )

    from poseidon.main import app

    runner = CliRunner()
    invalid = runner.invoke(app, ["checks", "verify", str(spec)])
    assert invalid.exit_code == 2
    assert json.loads(invalid.output)["error"] == "checks-invalid"

    (tmp_path / "specs" / "US-013-checks-sidecar.checks.yaml").write_bytes(
        b"\xff\xfe\x00"
    )
    unreadable_sidecar = runner.invoke(app, ["checks", "verify", str(spec)])
    assert unreadable_sidecar.exit_code == 2
    assert json.loads(unreadable_sidecar.output)["error"] == "checks-invalid"

    missing_spec = runner.invoke(app, ["checks", "verify", str(tmp_path / "nope.spec.md")])
    assert missing_spec.exit_code == 2
    assert json.loads(missing_spec.output)["error"] == "spec-missing"

    unreadable_spec = tmp_path / "specs" / "unreadable.spec.md"
    unreadable_spec.write_bytes(b"\xff\xfe\x00")
    bad_spec = runner.invoke(app, ["checks", "verify", str(unreadable_spec)])
    assert bad_spec.exit_code == 2
    assert json.loads(bad_spec.output)["error"] == "spec-missing"

    bad_name = runner.invoke(app, ["checks", "verify", str(tmp_path / "nope.md")])
    assert bad_name.exit_code == 2
    assert json.loads(bad_name.output)["error"] == "checks-invalid"
    assert checks_path_for_spec("specs/US-013-checks-sidecar.spec.md") == Path(
        "specs/US-013-checks-sidecar.checks.yaml"
    )
    assert checks_path_for_spec("specs/sub/X.spec.md") == Path("specs/sub/X.checks.yaml")

    _status_sidecar(tmp_path)
    bad_manifest = tmp_path / "bad.json"
    bad_manifest.write_text("{not json", encoding="utf-8")
    manifest_error = runner.invoke(
        app, ["checks", "verify", str(spec), "--manifest", str(bad_manifest)]
    )
    assert manifest_error.exit_code == 2
    assert json.loads(manifest_error.output)["error"] == "manifest-invalid"

    structural = tmp_path / "structural.json"
    structural.write_text(json.dumps({"status": "success"}), encoding="utf-8")
    structural_error = runner.invoke(
        app, ["checks", "verify", str(spec), "--manifest", str(structural)]
    )
    assert structural_error.exit_code == 2
    assert json.loads(structural_error.output)["error"] == "manifest-invalid"


def test_t7_cli_is_read_only_and_does_not_import_core(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path)
    _status_sidecar(tmp_path)
    before = {
        p.relative_to(tmp_path): p.read_bytes()
        for p in tmp_path.rglob("*")
        if p.is_file()
    }

    from poseidon.main import app

    result = CliRunner().invoke(app, ["checks", "verify", str(spec)])
    assert result.exit_code == 0
    after = {
        p.relative_to(tmp_path): p.read_bytes()
        for p in tmp_path.rglob("*")
        if p.is_file()
    }
    assert before == after

    code = (
        "import sys, poseidon.checks; "
        "assert 'litellm' not in sys.modules; "
        "assert 'opentelemetry' not in sys.modules"
    )
    subprocess.run([sys.executable, "-c", code], cwd=tmp_path, check=True)

    # The package __init__ imports core eagerly, so assert the module's own
    # imports are confined to the contract instead of inspecting sys.modules.
    import ast

    source_path = Path(__file__).resolve().parents[1] / "src" / "poseidon" / "checks.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = ("poseidon.core", "poseidon.config_manager", "litellm", "opentelemetry")
    assert not any(
        name == prefix or name.startswith(prefix + ".")
        for name in imported
        for prefix in forbidden
    )


# T-8: missing sidecar and manifest_* without --manifest.
def test_t8_missing_sidecar_and_manifest_not_provided(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path)
    (tmp_path / "specs" / "US-013-checks-sidecar.checks.yaml").unlink(missing_ok=True)

    from poseidon.main import app

    runner = CliRunner()
    missing = runner.invoke(app, ["checks", "verify", str(spec)])
    assert missing.exit_code == 2
    assert json.loads(missing.output)["error"] == "checks-missing"

    _write_sidecar(
        tmp_path,
        {
            "schema_version": 1,
            "checks": [
                {"id": "status", "type": "manifest_field", "field": "status", "equals": "success"},
                {"id": "artifact", "type": "manifest_artifact", "glob": "specs/*.md"},
            ],
        },
    )
    result = runner.invoke(app, ["checks", "verify", str(spec)])
    assert result.exit_code == 1
    assert "FAIL status: manifest not provided" in result.output
    assert "FAIL artifact: manifest not provided" in result.output


# US-036: _is_relative_posix, _unsafe_manifest_field, and tdd_evidence_path
@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        ".",
        "..",
        "../escape.json",
        "specs/./a.json",
        "specs//a.json",
        "specs\\a.json",
        "/abs/a.json",
        "C:/abs/a.json",
        "specs/a\x00.json",
        None,
        123,
    ],
)
def test_us036_is_relative_posix_rejects_unsafe_segments(bad_path: object) -> None:
    from poseidon.checks import _is_relative_posix

    assert _is_relative_posix(bad_path) is False


def test_us036_unsafe_tdd_evidence_path_skips_verifier_and_field_allowed(
    tmp_path: Path, monkeypatch
) -> None:
    from poseidon.checks import _unsafe_manifest_field, load_checks

    _write_spec(tmp_path)
    sidecar = _write_sidecar(
        tmp_path,
        {
            "schema_version": 1,
            "checks": [
                {
                    "id": "tdd-path",
                    "type": "manifest_field",
                    "field": "tdd_evidence_path",
                    "equals": "specs/../escape.evidence.json",
                }
            ],
        },
    )
    loaded = load_checks(sidecar)
    manifest = _manifest(tmp_path)
    manifest["tdd_evidence_path"] = "specs/../escape.evidence.json"
    assert _unsafe_manifest_field(manifest) == "tdd_evidence_path"

    def forbidden(*args, **kwargs):
        raise AssertionError("verifier must not be called")

    monkeypatch.setattr("poseidon.checks.verify_run_manifest", forbidden)
    from poseidon.checks import verify_checks

    results = verify_checks(
        loaded,
        root=tmp_path,
        spec_path=tmp_path / "specs" / "US-013-checks-sidecar.spec.md",
        manifest=manifest,
        events=[],
    )
    by_id = {result.id: result for result in results}
    assert by_id["tdd-path"].ok
    assert by_id["manifest"].ok is False
    assert by_id["manifest"].detail == "unsafe manifest path: tdd_evidence_path"


def test_us036_context_docs_reflect_manifest_confinement() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    shared = (repo_root / "docs" / "context" / "shared_kernel.md").read_text(
        encoding="utf-8"
    )
    cli_doc = (repo_root / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    for text in (shared, cli_doc):
        assert "US-036" in text
        assert "tdd_evidence_path" in text
