"""Tests for the US-018 Poseidon Lens (T-1..T-8)."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import yaml
from typer.testing import CliRunner

from poseidon.evidence import build_run_manifest, hash_event_chain
from poseidon.main import app

RUN_ID = "run-1"
EVENT_ID = "12345678-1234-4678-8234-567812345678"
JOURNAL = Path(".poseidon") / "logs" / "poseidon.log.jsonl"
EVIDENCE = Path(".poseidon") / "evidence"
cli = CliRunner()


def _event(event: str, *, run_id: str | None = RUN_ID, **fields) -> dict:
    data = {
        "schema_version": 1,
        "event_id": EVENT_ID,
        "event": event,
        "timestamp": 1.0,
        **fields,
    }
    if run_id is not None:
        data["run_id"] = run_id
    return data


def _line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False)


def _legacy(event: str = "legacy") -> dict:
    return {"event": event, "timestamp": 1.0}


def _write_journal(root: Path, lines: list[str]) -> Path:
    journal = root / JOURNAL
    journal.parent.mkdir(parents=True, exist_ok=True)
    journal.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return journal


def _write_spec(root: Path, status: str = "audited") -> Path:
    spec = root / "specs" / "US-018-lens.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        f"---\ntemplate: spec\nstatus: {status}\n---\n\n# SPEC\n",
        encoding="utf-8",
    )
    return spec


def _manifest(
    root: Path,
    *,
    events: list[dict] | None = None,
    spec_path: str = "specs/US-018-lens.spec.md",
) -> dict:
    events = list(events or [])
    spec = root / spec_path
    if not spec.is_file():
        _write_spec(root)
    count, head = hash_event_chain(events)
    spec_hash = hashlib.sha256(spec.read_bytes()).hexdigest()
    return build_run_manifest(
        phase="1a",
        run_context={
            "run_id": RUN_ID,
            "phase_id": "1a",
            "attempt": 1,
            "executor": "api",
            "model": "test-model",
            "policy_version": "2",
        },
        outcome={"status": "success", "error_type": None},
        spec_path=spec_path,
        spec_input_hash=spec_hash,
        spec_hash=spec_hash,
        config_path=None,
        config_hash=None,
        artifact_path=None,
        artifact_hash=None,
        event_count=count,
        events_hash=head,
        created_at="2026-12-16T00:00:00Z",
    )


def _write_manifest(root: Path, manifest: dict) -> Path:
    path = root / EVIDENCE / f"{manifest['run_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def _write_sidecar(root: Path, checks: list[dict], *, schema_version: int = 1) -> Path:
    sidecar = root / "specs" / "US-018-lens.checks.yaml"
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar.write_text(
        yaml.safe_dump({"schema_version": schema_version, "checks": checks}, sort_keys=False),
        encoding="utf-8",
    )
    return sidecar


def _tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_t1_replay_prints_exact_format_in_file_order(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _write_journal(
        tmp_path,
        [
            _line(_event("phase_start", phase_id="1a", attempt=1, status="running")),
            "{not json",
            _line(_legacy()),
            _line(_event("other", run_id="run-2")),
            _line(_event("phase_end", phase_id="", phase="1b", attempt=True, status=5)),
            _line(
                {
                    "schema_version": 1,
                    "event_id": "not-a-uuid",
                    "event": "bad",
                    "timestamp": 1.0,
                    "run_id": RUN_ID,
                }
            ),
        ],
    )
    before = _tree(tmp_path)

    result = cli.invoke(app, ["lens", "replay", RUN_ID])

    assert result.exit_code == 1, result.output
    assert result.stdout.splitlines() == [
        f"RUN {RUN_ID}",
        "#1 phase_start phase=1a attempt=1 status=running",
        "#2 phase_end phase=1b attempt=- status=-",
        "EVIDENCE missing",
        "CHECKS skipped",
        "events=2 skipped=4",
    ]
    assert result.stderr == ""
    assert _tree(tmp_path) == before


def test_t2_run_filtering_and_not_found(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _write_journal(
        tmp_path,
        [
            _line(_legacy()),
            _line(_event("other", run_id="run-10")),
            _line(_event("a")),
            _line(_event("b")),
        ],
    )

    filtered = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert filtered.exit_code == 1, filtered.output
    assert filtered.stdout.splitlines() == [
        f"RUN {RUN_ID}",
        "#1 a phase=- attempt=- status=-",
        "#2 b phase=- attempt=- status=-",
        "EVIDENCE missing",
        "CHECKS skipped",
        "events=2 skipped=2",
    ]

    _write_journal(tmp_path, [_line(_legacy()), _line(_event("other", run_id="run-10"))])
    missing = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert missing.exit_code == 1
    assert missing.stdout == ""
    assert missing.stderr == f"lens: run not found: {RUN_ID}\n"


def test_t3_evidence_lines(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    events = [_event("a"), _event("b")]
    _write_journal(tmp_path, [_line(event) for event in events])
    manifest = _manifest(tmp_path, events=events)
    _write_manifest(tmp_path, manifest)

    ok = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert ok.exit_code == 0, ok.output
    assert ok.stdout.splitlines()[-3] == "EVIDENCE ok"

    altered = dict(manifest)
    altered["event_count"] = 99
    altered["events_hash"] = "f" * 64
    _write_manifest(tmp_path, altered)
    mismatch = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert mismatch.exit_code == 1, mismatch.output
    assert mismatch.stdout.splitlines()[-3] == (
        "EVIDENCE invalid: event count mismatch: expected 99, got 2; event chain head mismatch"
    )

    (tmp_path / EVIDENCE / f"{RUN_ID}.json").unlink()
    missing = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert missing.exit_code == 1, missing.output
    assert missing.stdout.splitlines()[-3] == "EVIDENCE missing"

    path = tmp_path / EVIDENCE / f"{RUN_ID}.json"
    path.write_bytes(b"\xff\xfe")
    unreadable = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert unreadable.exit_code == 1, unreadable.output
    assert unreadable.stdout.splitlines()[-3] == ("EVIDENCE invalid: manifest unreadable")

    path.write_text("[]", encoding="utf-8")
    non_object = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert non_object.exit_code == 1, non_object.output
    assert non_object.stdout.splitlines()[-3] == ("EVIDENCE invalid: manifest unreadable")


def test_t4_checks_lines(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    events = [_event("a")]
    _write_journal(tmp_path, [_line(event) for event in events])
    manifest = _manifest(tmp_path, events=events)
    _write_manifest(tmp_path, manifest)
    _write_sidecar(
        tmp_path,
        [
            {"id": "status", "type": "spec_status", "equals": "audited"},
            {
                "id": "outcome",
                "type": "manifest_field",
                "field": "status",
                "equals": "success",
            },
        ],
    )

    ok = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert ok.exit_code == 0, ok.output
    assert ok.stdout.splitlines()[-2:] == [
        "CHECKS ok passed=2 failed=0",
        "events=1 skipped=0",
    ]

    _write_spec(tmp_path, status="draft")
    _write_manifest(tmp_path, _manifest(tmp_path, events=events))
    failed = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert failed.exit_code == 1, failed.output
    assert failed.stdout.splitlines()[-3:] == [
        "FAIL status: expected audited, got draft",
        "CHECKS failed passed=1 failed=1",
        "events=1 skipped=0",
    ]

    _write_spec(tmp_path)
    _write_manifest(tmp_path, manifest)
    (tmp_path / "specs" / "US-018-lens.checks.yaml").unlink()
    missing = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert missing.exit_code == 0, missing.output
    assert missing.stdout.splitlines()[-2] == "CHECKS missing"

    unsafe = dict(manifest)
    unsafe["spec_path"] = "../escape.spec.md"
    _write_manifest(tmp_path, unsafe)
    skipped = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert skipped.exit_code == 1, skipped.output
    assert skipped.stdout.splitlines()[-2] == "CHECKS skipped"

    _write_manifest(tmp_path, manifest)
    _write_sidecar(
        tmp_path,
        [{"id": "status", "type": "spec_status", "equals": "audited"}],
        schema_version=2,
    )
    invalid = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert invalid.exit_code == 1, invalid.output
    assert invalid.stdout.splitlines()[-2] == ("CHECKS invalid: schema_version must be 1: 2")


def test_t5_live_tail_filter_and_interrupt(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    from poseidon.lens import _tail_once

    journal = _write_journal(tmp_path, [_line(_event("first"))])

    live = cli.invoke(app, ["lens", "live", "--from-start", "--count", "1"])
    assert live.exit_code == 0, live.output
    assert live.stdout.splitlines() == [
        "LIVE *",
        "#1 first phase=- attempt=- status=-",
    ]

    offset = journal.stat().st_size
    second = _event("second")
    with journal.open("ab") as handle:
        handle.write((_line(second) + "\n").encode("utf-8"))
    events, new_offset = _tail_once(journal, offset, RUN_ID)
    assert events == [second]
    assert new_offset == journal.stat().st_size

    partial_offset = journal.stat().st_size
    with journal.open("ab") as handle:
        handle.write(b'{"event": "partial"')
    pending, pending_offset = _tail_once(journal, partial_offset, None)
    assert pending == []
    assert pending_offset == partial_offset
    with journal.open("ab") as handle:
        handle.write(b', "timestamp": 1.0}\n')
    completed, completed_offset = _tail_once(journal, pending_offset, None)
    assert [event["event"] for event in completed] == ["partial"]
    assert completed_offset == journal.stat().st_size

    _write_journal(tmp_path, [_line(_event("one")), _line(_event("two", run_id="run-2"))])
    filtered = cli.invoke(app, ["lens", "live", "--from-start", "--count", "1", "--run", RUN_ID])
    assert filtered.exit_code == 0, filtered.output
    assert filtered.stdout.splitlines() == [
        f"LIVE {RUN_ID}",
        "#1 one phase=- attempt=- status=-",
    ]

    (tmp_path / JOURNAL).unlink()
    missing = cli.invoke(app, ["lens", "live", "--from-start", "--count", "1"])
    assert missing.exit_code == 1
    assert missing.stderr == "lens: journal missing\n"

    _write_journal(tmp_path, [_line(_event("until-interrupt"))])

    def interrupt(_seconds: float) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr("time.sleep", interrupt)
    default = cli.invoke(app, ["lens", "live", "--from-start", "--count", "0"])
    assert default.exit_code == 0, default.output
    assert default.stdout.splitlines() == [
        "LIVE *",
        "#1 until-interrupt phase=- attempt=- status=-",
    ]
    assert default.stderr == ""


def test_t6_cli_errors_and_channels(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _write_journal(tmp_path, [_line(_event("a"))])

    ok = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert ok.exit_code == 1, ok.output
    assert ok.stderr == ""
    assert ok.stdout.splitlines()[0] == f"RUN {RUN_ID}"

    no_id = cli.invoke(app, ["lens", "replay"])
    assert no_id.exit_code == 1
    assert no_id.stdout == ""
    assert no_id.stderr == "lens: invalid arguments\n"

    two_ids = cli.invoke(app, ["lens", "replay", RUN_ID, "run-2"])
    assert two_ids.exit_code == 1
    assert two_ids.stdout == ""
    assert two_ids.stderr == "lens: invalid arguments\n"

    negative = cli.invoke(app, ["lens", "live", "--count=-1"])
    assert negative.exit_code == 1
    assert negative.stdout == ""
    assert negative.stderr == "lens: invalid count: -1\n"

    non_integer = cli.invoke(app, ["lens", "live", "--count", "x"])
    assert non_integer.exit_code == 2

    unknown = cli.invoke(app, ["lens", "live", "--bogus"])
    assert unknown.exit_code == 2


def test_t7_end_to_end_tree_unchanged(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    events = [
        _event("phase_start", phase_id="1a", attempt=1, status="running"),
        _event("phase_end", phase_id="1a", attempt=1, status="success"),
    ]
    _write_journal(
        tmp_path,
        [_line(event) for event in events] + [_line(_event("other", run_id="run-2"))],
    )
    _write_manifest(tmp_path, _manifest(tmp_path, events=events))
    _write_sidecar(
        tmp_path,
        [
            {"id": "status", "type": "spec_status", "equals": "audited"},
            {
                "id": "outcome",
                "type": "manifest_field",
                "field": "status",
                "equals": "success",
            },
        ],
    )
    before = _tree(tmp_path)

    result = cli.invoke(app, ["lens", "replay", RUN_ID])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [
        f"RUN {RUN_ID}",
        "#1 phase_start phase=1a attempt=1 status=running",
        "#2 phase_end phase=1a attempt=1 status=success",
        "EVIDENCE ok",
        "CHECKS ok passed=2 failed=0",
        "events=2 skipped=1",
    ]
    assert result.stderr == ""
    assert _tree(tmp_path) == before


def test_t8_read_only_offline_isolation(tmp_path: Path, monkeypatch) -> None:
    repo = Path(__file__).resolve().parents[1]
    source = (repo / "src" / "poseidon" / "lens.py").read_text(encoding="utf-8")
    parsed = ast.parse(source)
    roots: set[str] = set()
    poseidon_imports: set[str] = set()
    for node in ast.walk(parsed):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
            if node.module == "poseidon" or node.module.startswith("poseidon."):
                poseidon_imports.add(node.module)
    assert not ({"socket", "subprocess", "litellm", "opentelemetry", "typer", "click"} & roots)
    assert poseidon_imports <= {
        "poseidon.checks",
        "poseidon.evidence",
        "poseidon.exceptions",
        "poseidon.utils",
    }

    src = repo / "src"
    script = (
        "import sys, types\n"
        "from pathlib import Path\n"
        "src = Path(sys.argv[1])\n"
        "pkg = types.ModuleType('poseidon')\n"
        "pkg.__path__ = [str(src / 'poseidon')]\n"
        "sys.modules['poseidon'] = pkg\n"
        "import poseidon.lens\n"
        "blocked = [name for name in "
        "('poseidon.core', 'litellm', 'opentelemetry') if name in sys.modules]\n"
        "assert not blocked, blocked\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(src), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    imported = subprocess.run(
        [sys.executable, "-c", script, str(src)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
    )
    assert imported.returncode == 0, imported.stderr

    monkeypatch.chdir(tmp_path)
    _write_journal(tmp_path, [_line(_event("a"))])

    def no_network(*_args, **_kwargs):
        raise AssertionError("network access")

    def no_process(*_args, **_kwargs):
        raise AssertionError("subprocess")

    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(subprocess, "Popen", no_process)

    replay = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert replay.exit_code == 1, replay.output
    live = cli.invoke(app, ["lens", "live", "--from-start", "--count", "1"])
    assert live.exit_code == 0, live.output

    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    missing = cli.invoke(app, ["lens", "replay", RUN_ID])
    assert missing.exit_code == 1
    assert not (empty / ".poseidon").exists()
