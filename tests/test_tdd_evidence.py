"""US-030: verifiable TDD evidence (T-1..T-7)."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import yaml
from rich.console import Console
from typer.testing import CliRunner

from poseidon.config_manager import ConfigManager, create_default_config
from poseidon.evidence import (
    build_run_manifest,
    hash_event_chain,
    verify_run_manifest,
)
from poseidon.exceptions import (
    ArtifactValidationError,
    ConfigValidationError,
    InputValidationError,
    PoseidonError,
    ScopeViolationError,
    TestEvidenceError,
)
from poseidon.main import app
from poseidon.spec_state_machine import SpecStateMachine
from poseidon.tdd_evidence import (
    DEFAULT_OVERRIDE_REASON,
    DEFAULT_TEST_TIMEOUT_SECONDS,
    MAX_OUTPUT_CHARS,
    TestCommandResult,
    evidence_path_for_artifact,
    extract_test_paths,
    parse_test_command,
    run_test_command,
    validate_test_paths,
    write_tdd_evidence,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
cli = CliRunner()


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _write_config(root: Path, **fields: object) -> Path:
    data: dict[str, object] = {"version": 2}
    data.update(fields)
    return _write(root, "config.yaml", yaml.safe_dump(data, sort_keys=False))


def _spec_text(
    *,
    status: str = "audited",
    test_command: str | None = "pytest -q",
    include_test_command: bool = True,
    write_scope: list[str] | None = None,
) -> str:
    lines = [
        "---",
        "template: spec",
        "version: 0.1.0",
        "phase: 1",
        "consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]",
        "estimated_tokens_to_fill: 2000-4000",
        "max_lines: 120",
        "us_id: US-030",
        "spec_version: 0.1.0",
        "created_by: 01-sdd-spec-writer",
        "created_at: 2026-12-20",
        f"status: {status}",
        "goldfish_audit: specs/US-030-verifiable-tdd-evidence.audit.1.md",
        "drift_report: pending",
    ]
    if include_test_command and test_command is not None:
        lines.append(f"test_command: {json.dumps(test_command)}")
    if write_scope is not None:
        if write_scope:
            lines.append("write_scope:")
            lines.extend(f"  - {pattern}" for pattern in write_scope)
        else:
            lines.append("write_scope: []")
    lines.extend(["---", "# SPEC: US-030"])
    return "\n".join(lines) + "\n"


def _tdd_content(
    paths: tuple[str, ...] = ("tests/test_tdd_evidence.py",),
    *,
    passed: bool = True,
) -> str:
    lines = [
        "---",
        "phase: tdd",
        'test_plan: "Verify verifiable TDD evidence"',
        "tests:",
    ]
    for index, path in enumerate(paths, start=1):
        lines.append(f"  - name: T-{index} evidence")
        lines.append(f"    path: {json.dumps(path)}")
    lines.extend(
        [
            f"passed: {'true' if passed else 'false'}",
            'timestamp: "2026-12-20T00:00:00Z"',
            "---",
            "",
            "# TDD: US-030",
            "",
        ]
    )
    return "\n".join(lines)


def _setup_skill(root: Path, filename: str = "03-tdd-cycle.md") -> None:
    _write(root, f".meta-skills/{filename}", "Phase instructions.\n")


def _make_runner(output: StringIO | None = None):
    from poseidon.core import PhaseRunner

    console = Console(
        file=output or StringIO(),
        force_terminal=False,
        color_system=None,
        width=120,
    )
    return PhaseRunner(console=console)


def _fake_execute(content: str, actions=None):
    def execute(
        messages,
        executor,
        model_name=None,
        herdr_agent=None,
        phase_kind=None,
        artifact_path=None,
        cancel_event=None,
    ):
        if actions is not None:
            actions()
        return content

    return execute


def _completion(content: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _patch_subprocess(
    monkeypatch: pytest.MonkeyPatch,
    *,
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
    side_effect: Exception | None = None,
) -> Mock:
    mock = Mock()
    if side_effect is not None:
        mock.side_effect = side_effect
    else:
        mock.return_value = SimpleNamespace(
            returncode=returncode, stdout=stdout, stderr=stderr
        )
    monkeypatch.setattr("poseidon.tdd_evidence.subprocess.run", mock)
    return mock


def _manifests(root: Path) -> list[dict]:
    directory = root / ".poseidon" / "evidence"
    if not directory.is_dir():
        return []
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(directory.glob("*.json"))
    ]


def _evidence_files(root: Path) -> list[Path]:
    specs = root / "specs"
    if not specs.is_dir():
        return []
    return sorted(specs.glob("*.tdd.*.evidence.json"))


def _read_evidence(root: Path, name: str = "US-030.tdd.1.evidence.json") -> dict:
    return json.loads((root / "specs" / name).read_text(encoding="utf-8"))


def _evidence_payload(run_id: str = "run-123") -> dict:
    return {
        "schema_version": 1,
        "kind": "tdd-evidence",
        "run_id": run_id,
        "phase": "2",
        "spec_path": "specs/US-030.spec.md",
        "tdd_artifact_path": "specs/US-030.tdd.1.md",
        "test_command": "pytest -q",
        "test_paths": ["tests/test_tdd_evidence.py"],
        "invalid_paths": [],
        "status": "passed",
        "verified": True,
        "exit_code": 0,
        "timed_out": False,
        "stdout": "ok\n",
        "stderr": "",
        "override": None,
        "generated_at": "2026-12-20T00:00:00Z",
    }


# T-1: config, template, run signature, flag validation


def test_t1_config_evidence_mode_valid_and_absent_default(tmp_path: Path) -> None:
    assert ConfigManager(tmp_path / "missing.yaml").load() == {}

    for mode in ("off", "warn", "enforce"):
        path = _write_config(tmp_path, evidence_mode=mode)
        assert ConfigManager(path).load()["evidence_mode"] == mode

    assert "evidence_mode" in ConfigManager._TOP_LEVEL_KEYS
    assert "evidence_mode" not in create_default_config()


@pytest.mark.parametrize("value", ["bad", 1, True, None, ["warn"]])
def test_t1_config_evidence_mode_rejects_invalid_values(
    tmp_path: Path, value
) -> None:
    path = _write_config(tmp_path, evidence_mode=value)
    with pytest.raises(ConfigValidationError) as excinfo:
        ConfigManager(path).load()
    assert str(excinfo.value) == (
        f"'evidence_mode' must be 'off', 'warn' or 'enforce', got: {value!r}"
    )


def test_t1_template_declares_empty_test_command() -> None:
    text = (REPO_ROOT / "templates" / "spec.template.md").read_text(encoding="utf-8")
    stripped = [line.strip() for line in text.splitlines()]
    assert 'test_command: ""' in stripped
    assert "write_scope: []" in stripped


def test_t1_run_signature_and_override_validation_before_model_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import inspect

    from poseidon.core import PhaseRunner

    signature = inspect.signature(PhaseRunner.run)
    assert signature.parameters["test_command"].default is None
    assert signature.parameters["allow_unverified_tdd"].default is False

    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        lambda *args, **kwargs: pytest.fail("model called"),
    )

    with pytest.raises(InputValidationError, match="approved-by"):
        runner.run(
            "2",
            str(spec),
            model_name="m",
            executor="api",
            allow_unverified_tdd=True,
        )
    with pytest.raises(InputValidationError, match="approved-by"):
        runner.run(
            "2",
            str(spec),
            model_name="m",
            executor="api",
            allow_unverified_tdd=True,
            approved_by="   ",
        )
    with pytest.raises(InputValidationError, match="override-reason"):
        runner.run(
            "2",
            str(spec),
            model_name="m",
            executor="api",
            allow_unverified_tdd=True,
            approved_by="Navigator",
            override_reason="   ",
        )
    with pytest.raises(InputValidationError, match=r"^invalid test_command: "):
        runner.run(
            "2",
            str(spec),
            model_name="m",
            executor="api",
            test_command="   ",
        )
    assert _evidence_files(root) == []


# T-2: parse_test_command and off no-op


def test_t2_parse_test_command_absent_null_blank_valid_and_override(
    tmp_path: Path,
) -> None:
    assert parse_test_command(None) is None
    assert parse_test_command(tmp_path / "missing.spec.md") is None
    assert parse_test_command(None, override="  pytest -q  ") == "pytest -q"

    cases = [
        ("no-key", "---\nus_id: US-030\n---\n# spec\n", None),
        ("null", "---\ntest_command:\n---\n", None),
        ("empty", '---\ntest_command: ""\n---\n', None),
        ("spaces", '---\ntest_command: "   "\n---\n', None),
        ("valid", '---\ntest_command: "  pytest -q  "\n---\n', "pytest -q"),
    ]
    for name, text, expected in cases:
        path = _write(tmp_path, f"{name}.spec.md", text)
        assert parse_test_command(path) == expected

    spec = _write(
        tmp_path,
        "override.spec.md",
        "---\ntest_command: from-spec\n---\n# spec\n",
    )
    assert parse_test_command(spec, override="from-cli") == "from-cli"


@pytest.mark.parametrize(
    "text",
    [
        "no frontmatter\n",
        "---\ntest_command: [unclosed\n---\n",
        "---\ntest_command:\n  - pytest\n---\n",
        "---\ntest_command: 123\n---\n",
        "---\ntest_command: true\n---\n",
    ],
)
def test_t2_parse_test_command_rejects_invalid_spec_values(
    tmp_path: Path, text: str
) -> None:
    path = _write(tmp_path, "invalid.spec.md", text)
    with pytest.raises(InputValidationError, match=r"^invalid test_command: "):
        parse_test_command(path)


def test_t2_parse_test_command_rejects_invalid_override(tmp_path: Path) -> None:
    spec = _write(
        tmp_path,
        "valid.spec.md",
        "---\ntest_command: pytest -q\n---\n# spec\n",
    )
    for value in ("", "   ", 123):
        with pytest.raises(InputValidationError, match=r"^invalid test_command: "):
            parse_test_command(spec, override=value)  # type: ignore[arg-type]


def test_t2_off_mode_never_parses_test_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="off")
    spec = _write(
        root,
        "specs/US-030.spec.md",
        _spec_text(include_test_command=False).replace(
            "drift_report: pending\n", "drift_report: pending\ntest_command: 123\n"
        ),
    )
    _write(root, "tests/test_tdd_evidence.py", "# test\n")
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content()),
    )
    subprocess_mock = _patch_subprocess(monkeypatch)

    assert runner.run("2", str(spec), model_name="m", executor="api") == _tdd_content()
    subprocess_mock.assert_not_called()
    assert _evidence_files(root) == []
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "implemented"
    assert (root / "specs" / "US-030.tdd.1.md").is_file()


# T-3: paths, command execution, evidence JSON, manifest link


def test_t3_extract_test_paths_returns_declared_paths() -> None:
    content = (
        "---\n"
        "phase: tdd\n"
        "test_plan: p\n"
        "tests:\n"
        "  - name: a\n"
        "    path: src/first.py\n"
        "  - name: b\n"
        "    path: tests/second.py\n"
        "  - name: c\n"
        "    path: src/first.py\n"
        "passed: true\n"
        'timestamp: "2026-12-20T00:00:00Z"\n'
        "extra: ignored\n"
        "---\n# body\n"
    )
    assert extract_test_paths(content) == [
        "src/first.py",
        "tests/second.py",
        "src/first.py",
    ]


def test_t3_validate_test_paths_accepts_existing_and_reports_invalid(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    _write(root, "tests/a.py", "# a\n")
    _write(root, "src/b.py", "# b\n")
    (root / "tests" / "dir").mkdir(parents=True, exist_ok=True)

    valid, invalid = validate_test_paths(
        root,
        [
            "tests/a.py",
            "tests/a.py",
            "src/b.py",
            "../outside.py",
            "/abs.py",
            "C:/abs.py",
            "tests\\a.py",
            "tests//a.py",
            "./tests/a.py",
            "",
            "tests/missing.py",
            "tests/dir",
        ],
    )
    assert valid == ["src/b.py", "tests/a.py"]
    assert invalid == [
        "",
        "../outside.py",
        "./tests/a.py",
        "/abs.py",
        "C:/abs.py",
        "tests//a.py",
        "tests/a.py\\",
        "tests/dir",
        "tests/missing.py",
    ] or invalid == sorted(
        [
            "",
            "../outside.py",
            "./tests/a.py",
            "/abs.py",
            "C:/abs.py",
            "tests//a.py",
            "tests\\a.py",
            "tests/dir",
            "tests/missing.py",
        ]
    )

    outside = root.parent / "outside-us030.py"
    outside.write_text("# outside\n", encoding="utf-8")
    link = root / "tests" / "link.py"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        link = None
    if link is not None:
        valid2, invalid2 = validate_test_paths(root, ["tests/link.py"])
        assert valid2 == []
        assert invalid2 == ["tests/link.py"]


def test_t3_validate_test_paths_invalid_exact(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    _write(root, "tests/a.py", "# a\n")
    (root / "tests" / "dir").mkdir(parents=True, exist_ok=True)
    bad = [
        "../outside.py",
        "/abs.py",
        "C:/abs.py",
        "tests\\a.py",
        "tests//a.py",
        "./tests/a.py",
        "",
        "tests/missing.py",
        "tests/dir",
    ]
    valid, invalid = validate_test_paths(root, ["tests/a.py", *bad, "tests/a.py"])
    assert valid == ["tests/a.py"]
    assert invalid == sorted(bad)


def test_t3_run_test_command_success_failure_timeout_and_truncation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    long_stdout = "o" * (MAX_OUTPUT_CHARS + 50)
    long_stderr = "e" * (MAX_OUTPUT_CHARS + 50)
    run_mock = Mock(
        return_value=SimpleNamespace(
            returncode=0, stdout=long_stdout, stderr=long_stderr
        )
    )
    monkeypatch.setattr("poseidon.tdd_evidence.subprocess.run", run_mock)

    result = run_test_command("pytest -q", cwd=root)
    assert result == TestCommandResult(
        exit_code=0,
        stdout="o" * MAX_OUTPUT_CHARS,
        stderr="e" * MAX_OUTPUT_CHARS,
        timed_out=False,
    )
    assert DEFAULT_TEST_TIMEOUT_SECONDS == 300.0
    assert MAX_OUTPUT_CHARS == 8000
    run_mock.assert_called_once_with(
        "pytest -q",
        shell=True,
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300.0,
    )

    run_mock.return_value = SimpleNamespace(returncode=2, stdout="out", stderr="err")
    assert run_test_command("pytest -q", cwd=root) == TestCommandResult(
        exit_code=2, stdout="out", stderr="err", timed_out=False
    )

    import subprocess as subprocess_module

    run_mock.side_effect = subprocess_module.TimeoutExpired(
        cmd="pytest -q", timeout=300.0, output="partial", stderr="slow"
    )
    timed = run_test_command("pytest -q", cwd=root)
    assert timed == TestCommandResult(
        exit_code=None, stdout="partial", stderr="slow", timed_out=True
    )


def test_t3_evidence_path_write_schema_atomic_and_run_id_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert evidence_path_for_artifact(Path("specs/US-030.tdd.2.md")) == Path(
        "specs/US-030.tdd.2.evidence.json"
    )
    root = tmp_path.resolve()
    target = root / "specs" / "US-030.tdd.1.evidence.json"
    payload = _evidence_payload()

    written = write_tdd_evidence(root, target, payload)
    assert written == target
    raw = target.read_text(encoding="utf-8")
    assert raw.endswith("\n") and not raw.endswith("\n\n")
    assert json.loads(raw) == payload
    expected_text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    assert raw == expected_text

    for bad_run_id in ("", "a/b", "../x", "x y", None):
        bad_target = root / "specs" / "bad.evidence.json"
        with pytest.raises(InputValidationError, match=r"^invalid run_id: "):
            write_tdd_evidence(root, bad_target, {**payload, "run_id": bad_run_id})
        assert not bad_target.exists()

    target.write_text('{"old": true}\n', encoding="utf-8")
    real_replace = __import__("os").replace

    def failing_replace(src, dst):
        raise OSError("replace failed")

    monkeypatch.setattr("poseidon.tdd_evidence.os.replace", failing_replace)
    with pytest.raises(OSError, match="replace failed"):
        write_tdd_evidence(root, target, {**payload, "stdout": "new"})
    assert target.read_text(encoding="utf-8") == '{"old": true}\n'
    assert [p.name for p in target.parent.glob("*.tmp")] == []
    assert not [p for p in target.parent.iterdir() if p.name.startswith(".")]
    monkeypatch.setattr("poseidon.tdd_evidence.os.replace", real_replace)


def test_t3_manifest_builder_and_verifier_link_tdd_evidence(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    spec = _write(root, "specs/US-030.spec.md", "# spec\n")
    config = _write(root, "config.yaml", "version: 2\n")
    artifact = _write(root, "specs/US-030.tdd.1.md", "# tdd\n")
    evidence = _write(
        root,
        "specs/US-030.tdd.1.evidence.json",
        json.dumps(_evidence_payload()) + "\n",
    )

    def sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    events = [{"event": "phase_start"}, {"event": "phase_end"}]
    count, head = hash_event_chain(events)
    manifest = build_run_manifest(
        phase="2",
        run_context={
            "run_id": "run-123",
            "phase_id": "2",
            "attempt": 1,
            "executor": "api",
            "model": "m",
            "policy_version": "2",
        },
        outcome={"status": "success", "error_type": None},
        spec_path="specs/US-030.spec.md",
        spec_input_hash=sha(spec),
        spec_hash=sha(spec),
        config_path="config.yaml",
        config_hash=sha(config),
        artifact_path="specs/US-030.tdd.1.md",
        artifact_hash=sha(artifact),
        event_count=count,
        events_hash=head,
        created_at="2026-12-20T00:00:00Z",
        human_override=None,
        tdd_evidence_path="specs/US-030.tdd.1.evidence.json",
        tdd_evidence_hash=sha(evidence),
    )
    assert manifest["tdd_evidence_path"] == "specs/US-030.tdd.1.evidence.json"
    assert manifest["tdd_evidence_hash"] == sha(evidence)
    assert verify_run_manifest(manifest, root=root, events=events) == []

    defaults = build_run_manifest(
        phase="2",
        run_context={
            "run_id": "run-123",
            "phase_id": "2",
            "attempt": 1,
            "executor": "api",
            "model": "m",
            "policy_version": "2",
        },
        outcome={"status": "success", "error_type": None},
        spec_path=None,
        spec_input_hash=None,
        spec_hash=None,
        config_path=None,
        config_hash=None,
        artifact_path=None,
        artifact_hash=None,
        event_count=0,
        events_hash="0" * 64,
        created_at="2026-12-20T00:00:00Z",
    )
    assert defaults["tdd_evidence_path"] is None
    assert defaults["tdd_evidence_hash"] is None
    assert verify_run_manifest(defaults, root=root) == []

    tampered = dict(manifest)
    tampered["tdd_evidence_hash"] = "0" * 64
    assert verify_run_manifest(tampered, root=root) == [
        "hash mismatch: tdd_evidence"
    ]
    assert verify_run_manifest(tampered, root=root, historical=True) == []

    missing = dict(manifest)
    missing["tdd_evidence_path"] = "specs/nope.json"
    assert verify_run_manifest(missing, root=root) == [
        "missing file: specs/nope.json"
    ]

    no_hash = dict(manifest)
    no_hash["tdd_evidence_hash"] = None
    assert verify_run_manifest(no_hash, root=root) == [
        "missing hash: tdd_evidence"
    ]

    legacy = dict(manifest)
    del legacy["tdd_evidence_path"]
    del legacy["tdd_evidence_hash"]
    assert verify_run_manifest(legacy, root=root) == []

    from poseidon.evidence import historical_changes

    assert historical_changes(tampered, root=root) == ["tdd_evidence"]


# T-4: PhaseRunner integration behavior


def test_t4_verified_evidence_proceeds_and_links_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real test file\n")
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content()),
    )
    run_mock = _patch_subprocess(monkeypatch, returncode=0, stdout="ok\n")

    content = runner.run(
        "2",
        str(spec),
        model_name="m",
        executor="api",
        allow_unverified_tdd=True,
        approved_by="Navigator",
    )
    assert content == _tdd_content()
    run_mock.assert_called_once()
    assert run_mock.call_args.args == ("pytest -q",)
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "implemented"
    assert (root / "specs" / "US-030.tdd.1.md").read_text(
        encoding="utf-8"
    ) == _tdd_content()

    evidence_path = root / "specs" / "US-030.tdd.1.evidence.json"
    evidence = _read_evidence(root)
    assert evidence["schema_version"] == 1
    assert evidence["kind"] == "tdd-evidence"
    assert evidence["phase"] == "2"
    assert evidence["spec_path"] == "specs/US-030.spec.md"
    assert evidence["tdd_artifact_path"] == "specs/US-030.tdd.1.md"
    assert evidence["test_command"] == "pytest -q"
    assert evidence["test_paths"] == ["tests/test_tdd_evidence.py"]
    assert evidence["invalid_paths"] == []
    assert evidence["status"] == "passed"
    assert evidence["verified"] is True
    assert evidence["exit_code"] == 0
    assert evidence["timed_out"] is False
    assert evidence["stdout"] == "ok\n"
    assert evidence["stderr"] == ""
    assert evidence["override"] is None
    assert re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", evidence["generated_at"]
    )

    manifests = _manifests(root)
    assert len(manifests) == 1
    manifest = manifests[0]
    assert manifest["run_id"] == evidence["run_id"]
    assert manifest["status"] == "success"
    assert manifest["error_type"] is None
    assert manifest["artifact_path"] == "specs/US-030.tdd.1.md"
    assert manifest["tdd_evidence_path"] == "specs/US-030.tdd.1.evidence.json"
    assert manifest["tdd_evidence_hash"] == hashlib.sha256(
        evidence_path.read_bytes()
    ).hexdigest()
    assert verify_run_manifest(manifest, root=root) == []


def test_t4_enforce_failure_raises_exact_error_and_leaves_state_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    original_spec = _spec_text()
    spec = _write(root, "specs/US-030.spec.md", original_spec)
    _write(root, "tests/test_tdd_evidence.py", "# real test file\n")
    output = StringIO()
    runner = _make_runner(output)
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content()),
    )
    _patch_subprocess(monkeypatch, returncode=1, stdout="out\n", stderr="boom\n")

    with pytest.raises(TestEvidenceError) as excinfo:
        runner.run("2", str(spec), model_name="m", executor="api")

    expected = (
        "unverified TDD evidence: test command failed with exit code 1; "
        "evidence: specs/US-030.tdd.1.evidence.json"
    )
    assert str(excinfo.value) == expected
    assert spec.read_text(encoding="utf-8") == original_spec
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "audited"
    assert not (root / "specs" / "US-030.tdd.1.md").exists()
    assert runner._last_artifact_path is None
    rendered = output.getvalue()
    assert "Saved to" not in rendered
    assert "Spec updated" not in rendered

    evidence = _read_evidence(root)
    assert evidence["status"] == "failed"
    assert evidence["verified"] is False
    assert evidence["exit_code"] == 1
    assert evidence["stdout"] == "out\n"
    assert evidence["stderr"] == "boom\n"
    assert evidence["override"] is None

    manifest = _manifests(root)[0]
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "TestEvidenceError"
    assert manifest["artifact_path"] is None
    assert manifest["artifact_hash"] is None
    assert manifest["tdd_evidence_path"] == "specs/US-030.tdd.1.evidence.json"
    assert manifest["tdd_evidence_hash"] == hashlib.sha256(
        (root / "specs" / "US-030.tdd.1.evidence.json").read_bytes()
    ).hexdigest()


def test_t4_enforce_missing_command_invalid_paths_and_timeout_reasons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess as subprocess_module

    scenarios = [
        (
            "missing",
            _spec_text(include_test_command=False),
            "tests/test_tdd_evidence.py",
            None,
            None,
            "missing test_command",
            "missing-command",
            [],
            None,
            False,
        ),
        (
            "invalid",
            _spec_text(),
            "tests/missing.py",
            None,
            None,
            "invalid test paths: tests/missing.py",
            "invalid-paths",
            ["tests/missing.py"],
            None,
            False,
        ),
        (
            "timeout",
            _spec_text(),
            "tests/test_tdd_evidence.py",
            "timeout",
            None,
            "test command timed out",
            "failed",
            [],
            None,
            True,
        ),
    ]
    for (
        name,
        spec_text,
        referenced_path,
        run_mode,
        _expected_code,
        expected_reason,
        expected_status,
        expected_invalid,
        expected_exit,
        expected_timed_out,
    ) in scenarios:
        root = (tmp_path / name).resolve()
        root.mkdir(parents=True)
        monkeypatch.chdir(root)
        _setup_skill(root)
        _write_config(root, evidence_mode="enforce")
        spec = _write(root, "specs/US-030.spec.md", spec_text)
        _write(root, "tests/test_tdd_evidence.py", "# real\n")
        runner = _make_runner()
        monkeypatch.setattr(
            runner.execution_engine,
            "execute",
            _fake_execute(_tdd_content((referenced_path,))),
        )
        if run_mode == "timeout":
            run_mock = _patch_subprocess(
                monkeypatch,
                side_effect=subprocess_module.TimeoutExpired(
                    cmd="pytest -q", timeout=300.0
                ),
            )
        else:
            run_mock = _patch_subprocess(monkeypatch, returncode=0)

        with pytest.raises(TestEvidenceError) as excinfo:
            runner.run("2", str(spec), model_name="m", executor="api")

        assert str(excinfo.value) == (
            f"unverified TDD evidence: {expected_reason}; "
            "evidence: specs/US-030.tdd.1.evidence.json"
        )
        if run_mode is None:
            run_mock.assert_not_called()
        else:
            run_mock.assert_called_once()
        evidence = _read_evidence(root)
        assert evidence["status"] == expected_status
        assert evidence["verified"] is False
        assert evidence["invalid_paths"] == expected_invalid
        assert evidence["exit_code"] == expected_exit
        assert evidence["timed_out"] is expected_timed_out
        assert not (root / "specs" / "US-030.tdd.1.md").exists()
        assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "audited"


def test_t4_warn_continues_and_prints_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="warn")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real test file\n")
    output = StringIO()
    runner = _make_runner(output)
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content()),
    )
    _patch_subprocess(monkeypatch, returncode=2, stdout="", stderr="failed\n")

    content = runner.run("2", str(spec), model_name="m", executor="api")
    assert content == _tdd_content()
    rendered = " ".join(output.getvalue().split())
    assert (
        "Unverified TDD evidence: test command failed with exit code 2; "
        "evidence: specs/US-030.tdd.1.evidence.json" in rendered
    )
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "implemented"
    assert (root / "specs" / "US-030.tdd.1.md").is_file()
    evidence = _read_evidence(root)
    assert evidence["status"] == "failed"
    assert evidence["verified"] is False
    manifest = _manifests(root)[0]
    assert manifest["status"] == "success"
    assert manifest["tdd_evidence_path"] == "specs/US-030.tdd.1.evidence.json"


def test_t4_override_allows_unverified_with_reason_and_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    output = StringIO()
    runner = _make_runner(output)
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content()),
    )
    _patch_subprocess(monkeypatch, returncode=1, stdout="", stderr="boom\n")

    runner.run(
        "2",
        str(spec),
        model_name="m",
        executor="api",
        allow_unverified_tdd=True,
        approved_by="Navigator",
        override_reason="known flaky",
    )
    evidence = _read_evidence(root)
    assert evidence["override"] == {
        "approved_by": "Navigator",
        "reason": "known flaky",
    }
    assert evidence["verified"] is False
    rendered = " ".join(output.getvalue().split())
    assert (
        "Unverified TDD allowed by Navigator: test command failed with exit code 1; "
        "evidence: specs/US-030.tdd.1.evidence.json" in rendered
    )
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "implemented"
    assert (root / "specs" / "US-030.tdd.1.md").is_file()
    manifest = _manifests(root)[-1]
    assert manifest["status"] == "success"
    assert manifest["tdd_evidence_path"] == "specs/US-030.tdd.1.evidence.json"

    second_root = (tmp_path / "second").resolve()
    second_root.mkdir()
    monkeypatch.chdir(second_root)
    _setup_skill(second_root)
    _write_config(second_root, evidence_mode="enforce")
    second_spec = _write(second_root, "specs/US-030.spec.md", _spec_text())
    _write(second_root, "tests/test_tdd_evidence.py", "# real\n")
    second_runner = _make_runner()
    monkeypatch.setattr(
        second_runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content()),
    )
    _patch_subprocess(monkeypatch, returncode=1)
    second_runner.run(
        "2",
        str(second_spec),
        model_name="m",
        executor="api",
        allow_unverified_tdd=True,
        approved_by="Navigator",
    )
    second_evidence = _read_evidence(second_root)
    assert second_evidence["override"] == {
        "approved_by": "Navigator",
        "reason": DEFAULT_OVERRIDE_REASON,
    }
    assert DEFAULT_OVERRIDE_REASON == "unverified TDD evidence"


def test_t4_invalid_tdd_contract_still_raises_artifact_validation_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content(passed=False)),
    )
    run_mock = _patch_subprocess(monkeypatch, returncode=0)

    with pytest.raises(ArtifactValidationError) as excinfo:
        runner.run("2", str(spec), model_name="m", executor="api")

    assert str(excinfo.value) == "artifact invalid: tests not passed"
    run_mock.assert_not_called()
    assert _evidence_files(root) == []
    assert not (root / "specs" / "US-030.tdd.1.md").exists()
    manifest = _manifests(root)[0]
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "ArtifactValidationError"
    assert manifest["artifact_path"] is None
    assert manifest["tdd_evidence_path"] is None


# T-5: CLI normal and API --resume paths


def test_t5_cli_enforce_failure_exits_1_with_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    _patch_subprocess(monkeypatch, returncode=1)

    with patch(
        "poseidon.core.litellm.completion", return_value=_completion(_tdd_content())
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-030.spec.md",
                "--executor",
                "api",
                "--model",
                "m",
            ],
        )
    assert result.exit_code == 1
    normalized = " ".join(result.output.split())
    assert (
        "Error: unverified TDD evidence: test command failed with exit code 1; "
        "evidence: specs/US-030.tdd.1.evidence.json" in normalized
    )
    assert not (root / "specs" / "US-030.tdd.1.md").exists()
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "audited"
    assert _evidence_files(root)
    assert _manifests(root)[0]["error_type"] == "TestEvidenceError"


def test_t5_cli_warn_continues_and_exits_0(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="warn")
    _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    _patch_subprocess(monkeypatch, returncode=3)

    with patch(
        "poseidon.core.litellm.completion", return_value=_completion(_tdd_content())
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-030.spec.md",
                "--executor",
                "api",
                "--model",
                "m",
            ],
        )
    assert result.exit_code == 0, result.output
    normalized = " ".join(result.output.split())
    assert (
        "Unverified TDD evidence: test command failed with exit code 3; "
        "evidence: specs/US-030.tdd.1.evidence.json" in normalized
    )
    assert (root / "specs" / "US-030.tdd.1.md").is_file()
    assert _manifests(root)[0]["status"] == "success"


def test_t5_cli_test_command_override_beats_spec_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    run_mock = _patch_subprocess(monkeypatch, returncode=0)

    with patch(
        "poseidon.core.litellm.completion", return_value=_completion(_tdd_content())
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-030.spec.md",
                "--executor",
                "api",
                "--model",
                "m",
                "--test-command",
                "python -m custom",
            ],
        )
    assert result.exit_code == 0, result.output
    assert run_mock.call_args.args == ("python -m custom",)
    evidence = _read_evidence(root)
    assert evidence["test_command"] == "python -m custom"
    assert evidence["status"] == "passed"


def test_t5_cli_allow_unverified_requires_approved_by_before_model_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")

    with patch("poseidon.core.litellm.completion") as completion:
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-030.spec.md",
                "--executor",
                "api",
                "--model",
                "m",
                "--allow-unverified-tdd",
            ],
        )
    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "approved-by" in result.output
    completion.assert_not_called()
    assert _evidence_files(root) == []

    with patch("poseidon.core.litellm.completion") as completion:
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-030.spec.md",
                "--executor",
                "api",
                "--model",
                "m",
                "--test-command",
                "   ",
            ],
        )
    assert result.exit_code == 1
    assert "invalid test_command:" in result.output
    completion.assert_not_called()


def test_t5_cli_override_applies_on_api_resume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    _patch_subprocess(monkeypatch, returncode=0)

    with patch(
        "poseidon.core.litellm.completion", return_value=_completion(_tdd_content())
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-030.spec.md",
                "--executor",
                "api",
                "--model",
                "m",
                "--resume",
                "missing-session.json",
                "--test-command",
                "resume-cmd",
            ],
        )
    assert result.exit_code == 0, result.output
    evidence = _read_evidence(root)
    assert evidence["test_command"] == "resume-cmd"
    assert evidence["status"] == "passed"


def test_t5_cli_override_with_approved_by_allows_unverified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    _patch_subprocess(monkeypatch, returncode=1)

    with patch(
        "poseidon.core.litellm.completion", return_value=_completion(_tdd_content())
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-030.spec.md",
                "--executor",
                "api",
                "--model",
                "m",
                "--allow-unverified-tdd",
                "--approved-by",
                "Navigator",
                "--override-reason",
                "demo",
            ],
        )
    assert result.exit_code == 0, result.output
    evidence = _read_evidence(root)
    assert evidence["override"] == {
        "approved_by": "Navigator",
        "reason": "demo",
    }
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "implemented"


# T-6: isolation, exception hierarchy, docs, ADR


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_t6_tdd_evidence_module_isolation_and_error_hierarchy() -> None:
    source = REPO_ROOT / "src" / "poseidon" / "tdd_evidence.py"
    assert source.is_file()
    imports = _imported_modules(source)
    top_levels = {name.split(".")[0] for name in imports}
    allowed_stdlib = {
        "__future__",
        "collections",
        "dataclasses",
        "datetime",
        "json",
        "os",
        "pathlib",
        "re",
        "subprocess",
        "tempfile",
        "typing",
    }
    assert top_levels <= allowed_stdlib | {"yaml", "poseidon"}
    poseidon_imports = {name for name in imports if name.startswith("poseidon")}
    assert poseidon_imports <= {"poseidon.exceptions", "poseidon.types"}
    forbidden = {
        "socket",
        "urllib",
        "http",
        "requests",
        "httpx",
        "litellm",
        "poseidon.core",
        "poseidon.config_manager",
        "poseidon.execution_engine",
        "poseidon.scope_gate",
        "poseidon.snapshots",
    }
    assert not (imports & forbidden)
    assert issubclass(TestEvidenceError, PoseidonError)


def test_t6_docs_template_and_adr_reflect_tdd_evidence() -> None:
    docs = REPO_ROOT / "docs" / "context"
    cli_text = (docs / "cli.md").read_text(encoding="utf-8")
    config_text = (docs / "config.md").read_text(encoding="utf-8")
    orchestrator_text = (docs / "orchestrator.md").read_text(encoding="utf-8")
    artifacts_text = (docs / "artifacts.md").read_text(encoding="utf-8")
    adr_text = (
        REPO_ROOT / "docs" / "adr" / "0001-phase-governed-execution.md"
    ).read_text(encoding="utf-8")
    template_text = (
        REPO_ROOT / "templates" / "spec.template.md"
    ).read_text(encoding="utf-8")

    assert "--test-command" in cli_text
    assert "--allow-unverified-tdd" in cli_text
    assert "evidence_mode" in config_text
    assert "evidence_mode" in orchestrator_text
    assert "tdd_evidence" in orchestrator_text
    assert "tdd-evidence" in artifacts_text
    assert "tdd_evidence_path" in artifacts_text
    assert "Implemented by US-030" in adr_text
    assert 'test_command: ""' in [
        line.strip() for line in template_text.splitlines()
    ]


# T-7: scope gate + evidence ordering


def test_t7_scope_gate_and_evidence_together_do_not_flag_evidence_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="enforce", evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(_tdd_content()),
    )
    _patch_subprocess(monkeypatch, returncode=0, stdout="ok\n")

    runner.run("2", str(spec), model_name="m", executor="api")

    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "implemented"
    assert (root / "specs" / "US-030.tdd.1.md").is_file()
    evidence_path = root / "specs" / "US-030.tdd.1.evidence.json"
    assert evidence_path.is_file()
    reports = sorted((root / ".poseidon" / "scope-gate").glob("*.json"))
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["violations"] == []
    changed = {change["path"] for change in report["changes"]}
    assert "specs/US-030.tdd.1.evidence.json" not in changed
    manifest = _manifests(root)[0]
    assert manifest["status"] == "success"
    assert manifest["tdd_evidence_path"] == "specs/US-030.tdd.1.evidence.json"


def test_t7_enforce_scope_violation_blocks_before_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="enforce", evidence_mode="enforce")
    spec = _write(root, "specs/US-030.spec.md", _spec_text())
    _write(root, "tests/test_tdd_evidence.py", "# real\n")
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(
            _tdd_content(),
            actions=lambda: _write(root, "outside.txt", "bad\n"),
        ),
    )
    run_mock = _patch_subprocess(monkeypatch, returncode=0)

    with pytest.raises(ScopeViolationError):
        runner.run("2", str(spec), model_name="m", executor="api")

    run_mock.assert_not_called()
    assert _evidence_files(root) == []
    assert not (root / "specs" / "US-030.tdd.1.md").exists()
    assert SpecStateMachine().read_frontmatter_fields(spec)["status"] == "audited"
    manifest = _manifests(root)[0]
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "ScopeViolationError"
    assert manifest["tdd_evidence_path"] is None
