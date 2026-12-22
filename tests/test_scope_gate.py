"""US-029: opt-in write scope gate with post-hoc workspace snapshot detection."""

from __future__ import annotations

import ast
import json
from dataclasses import FrozenInstanceError
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import write_audit_report
from typer.testing import CliRunner

from poseidon.config_manager import ConfigManager
from poseidon.exceptions import (
    ConfigValidationError,
    InputValidationError,
    PoseidonError,
    ScopeViolationError,
)
from poseidon.main import app
from poseidon.scope_gate import (
    ScopeChange,
    ScopeEvaluation,
    builtin_scope,
    evaluate_scope,
    parse_write_scope,
    snapshot_workspace,
    write_scope_report,
)
from poseidon.snapshots import apply_rollback, plan_rollback
from poseidon.spec_state_machine import SpecStateMachine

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


def _spec_text(status: str = "audited", write_scope: list[str] | None = None) -> str:
    lines = [
        "---",
        "template: spec",
        "version: 0.1.0",
        "phase: 1",
        "consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]",
        "estimated_tokens_to_fill: 2000-4000",
        "max_lines: 120",
        "us_id: US-029",
        "spec_version: 0.1.0",
        "created_by: 01-sdd-spec-writer",
        "created_at: 2026-12-20",
        f"status: {status}",
        "goldfish_audit: specs/US-029-write-scope-snapshot-gate.audit.1.md",
        "drift_report: pending",
    ]
    if write_scope is not None:
        if write_scope:
            lines.append("write_scope:")
            lines.extend(f"  - {pattern}" for pattern in write_scope)
        else:
            lines.append("write_scope: []")
    lines.extend(["---", "# SPEC: US-029"])
    return "\n".join(lines) + "\n"


def _write_audit_report(root: Path) -> None:
    write_audit_report(
        root / "specs" / "US-029-write-scope-snapshot-gate.audit.1.md",
        spec_id="US-029",
        spec_version="0.1.0",
        audit_round=1,
    )


def _tdd_content() -> str:
    return (
        "---\n"
        "phase: tdd\n"
        'test_plan: "Execute US-029 T-1..T-7 tests-first"\n'
        "tests:\n"
        "  - name: T-1 config and CLI\n"
        "    path: tests/test_scope_gate.py\n"
        "passed: true\n"
        'timestamp: "2026-12-20T00:00:00Z"\n'
        "---\n\n# TDD\n"
    )


def _setup_skill(root: Path, filename: str = "00-context-bootstrap.md") -> None:
    _write(root, f".meta-skills/{filename}", "Phase instructions.\n")


def _make_runner():
    from poseidon.core import PhaseRunner

    console = Console(
        file=StringIO(), force_terminal=False, color_system=None, width=120
    )
    return PhaseRunner(console=console)


def _fake_execute(actions, content: str):
    def execute(
        messages,
        executor,
        model_name=None,
        herdr_agent=None,
        phase_kind=None,
        artifact_path=None,
        cancel_event=None,
    ):
        actions()
        return content

    return execute


def _reports(root: Path) -> list[Path]:
    report_dir = root / ".poseidon" / "scope-gate"
    if not report_dir.is_dir():
        return []
    return sorted(report_dir.glob("*.json"))


# T-1: config defaults, validation, and run override precedence
def test_t1_config_scope_gate_valid_values_and_absent_default(tmp_path: Path) -> None:
    path = _write_config(
        tmp_path,
        scope_gate="observe",
        scope_gate_ignore=["scratch/**", "docs/**"],
    )
    data = ConfigManager(path).load()
    assert data["scope_gate"] == "observe"
    assert data["scope_gate_ignore"] == ["scratch/**", "docs/**"]

    for mode in ("off", "observe", "enforce"):
        path = _write_config(tmp_path, scope_gate=mode)
        assert ConfigManager(path).load()["scope_gate"] == mode

    assert ConfigManager(tmp_path / "missing.yaml").load() == {}


@pytest.mark.parametrize("value", ["bad", 1, True, None, ["observe"]])
def test_t1_config_scope_gate_rejects_invalid_values(tmp_path: Path, value) -> None:
    path = _write_config(tmp_path, scope_gate=value)
    with pytest.raises(ConfigValidationError, match="scope_gate"):
        ConfigManager(path).load()


@pytest.mark.parametrize(
    "value",
    [
        "scratch/**",
        3,
        None,
        ["scratch/**", 1],
        [""],
        ["../escape"],
        ["/abs/**"],
        ["src\\x.py"],
        ["C:/x/**"],
        ["src//x"],
        ["."],
    ],
)
def test_t1_config_scope_gate_ignore_rejects_invalid_values(
    tmp_path: Path, value
) -> None:
    path = _write_config(tmp_path, scope_gate_ignore=value)
    with pytest.raises(ConfigValidationError, match="scope_gate_ignore"):
        ConfigManager(path).load()


def test_t1_run_scope_gate_override_beats_config(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root, "00-context-bootstrap.md")
    _write_config(root, scope_gate="enforce")
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(lambda: _write(root, "outside.txt", "bad\n"), "context done"),
    )
    content = runner.run("0", None, model_name="m", executor="api", scope_gate="off")
    assert content == "context done"
    assert _reports(root) == []
    assert not (root / ".poseidon" / "snapshots").exists()
    assert (root / "outside.txt").is_file()


# T-2: template, write_scope parsing, built-in scopes, matching
def test_t2_template_declares_empty_write_scope() -> None:
    text = (REPO_ROOT / "templates" / "spec.template.md").read_text(encoding="utf-8")
    assert "write_scope: []" in [line.strip() for line in text.splitlines()]


def test_t2_parse_write_scope_absent_empty_and_valid(tmp_path: Path) -> None:
    assert parse_write_scope(tmp_path / "missing.spec.md") == []
    cases = [
        ("no-key", "---\nus_id: US-029\n---\n# spec\n", []),
        ("null", "---\nwrite_scope:\n---\n", []),
        ("empty", "---\nwrite_scope: []\n---\n", []),
        (
            "valid",
            "---\nwrite_scope:\n  - src/**\n  - docs/*.md\n"
            "  - tests/test_x.py\n---\n",
            ["src/**", "docs/*.md", "tests/test_x.py"],
        ),
    ]
    for name, text, expected in cases:
        path = _write(tmp_path, f"{name}.spec.md", text)
        assert parse_write_scope(path) == expected


@pytest.mark.parametrize(
    "body",
    [
        "write_scope: src/**\n",
        "write_scope: 1\n",
        "write_scope:\n  - ''\n",
        "write_scope:\n  - src\\foo.py\n",
        "write_scope:\n  - /etc/passwd\n",
        "write_scope:\n  - C:/abs/file.py\n",
        "write_scope:\n  - ../escape.txt\n",
        "write_scope:\n  - ./local.txt\n",
        "write_scope:\n  - src//file.py\n",
        "write_scope:\n  - src/\n",
        "write_scope:\n  - .\n",
        "write_scope:\n  - ..\n",
        "write_scope:\n  - 123\n",
    ],
)
def test_t2_parse_write_scope_rejects_invalid_patterns(
    tmp_path: Path, body: str
) -> None:
    path = _write(tmp_path, "bad.spec.md", f"---\n{body}---\n")
    with pytest.raises(InputValidationError, match=r"^invalid write_scope: "):
        parse_write_scope(path)


def test_t2_parse_write_scope_rejects_unreadable_frontmatter(tmp_path: Path) -> None:
    no_frontmatter = _write(tmp_path, "no-fm.spec.md", "# no frontmatter\n")
    with pytest.raises(InputValidationError, match=r"^invalid write_scope: "):
        parse_write_scope(no_frontmatter)
    bad_yaml = _write(tmp_path, "bad-yaml.spec.md", "---\nwrite_scope: [\n---\n")
    with pytest.raises(InputValidationError, match=r"^invalid write_scope: "):
        parse_write_scope(bad_yaml)


def test_t2_builtin_scope_table_and_artifact_relativization(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    spec = root / "specs" / "US-029.spec.md"
    assert builtin_scope("context", None, root) == {"docs/context/**"}
    assert builtin_scope("spec", spec, root) == {"specs/US-029.spec.md"}
    assert builtin_scope(
        "goldfish", root / "specs" / "US-029.audit.2.md", root
    ) == {"specs/US-029.audit.2.md"}
    assert builtin_scope("tdd", root / "specs" / "US-029.tdd.1.md", root) == {
        "tests/**",
        "src/**",
        "specs/US-029.tdd.1.md",
    }
    assert builtin_scope("odd", root / "specs" / "US-029.observation.md", root) == {
        "tests/**",
        "src/**",
        "specs/US-029.observation.md",
    }
    assert builtin_scope(
        "drift", root / "specs" / "US-029.drift.1.md", root
    ) == {"specs/US-029.drift.1.md"}
    assert builtin_scope("unknown", spec, root) == set()
    assert builtin_scope("spec", None, root) == set()
    assert builtin_scope("spec", Path("specs/US-029.spec.md"), root) == {
        "specs/US-029.spec.md"
    }
    outside = tmp_path.parent / "outside.spec.md"
    assert builtin_scope("spec", outside, root) == set()


def test_t2_matching_is_case_sensitive_and_star_crosses_slash(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    _write(root, "src/Keep.py", "old\n")
    snapshot_id = snapshot_workspace(root)
    _write(root, "src/Keep.py", "new\n")

    case_mismatch = evaluate_scope(
        root, snapshot_id, allowed=["src/keep.*"], ignored=[]
    )
    assert case_mismatch.violations == ("src/Keep.py",)
    assert case_mismatch.changes[0].allowed is False

    crossing = evaluate_scope(root, snapshot_id, allowed=["src/*.py"], ignored=[])
    assert crossing.violations == ()
    assert crossing.changes[0].allowed is True


# T-3: workspace snapshot, evaluation, and report
def test_t3_snapshot_workspace_excludes_internal_and_env_files(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    _write(root, "src/a.py", "a\n")
    _write(root, "docs/readme.md", "doc\n")
    _write(root, ".env", "SECRET=1\n")
    _write(root, ".env.local", "SECRET=2\n")
    _write(root, ".poseidon/ignored.txt", "x\n")
    _write(root, ".git/HEAD", "ref\n")
    _write(root, ".venv/lib.py", "x\n")
    _write(root, "node_modules/pkg/index.js", "x\n")

    snapshot_id = snapshot_workspace(root)
    assert len(snapshot_id) == 64
    assert all(ch in "0123456789abcdef" for ch in snapshot_id)

    _write(root, ".env", "SECRET=changed\n")
    _write(root, ".poseidon/ignored.txt", "changed\n")
    _write(root, ".git/HEAD", "changed\n")
    assert evaluate_scope(root, snapshot_id, allowed=[], ignored=[]).changes == ()

    _write(root, "src/a.py", "changed\n")
    ev = evaluate_scope(root, snapshot_id, allowed=["src/**"], ignored=[])
    assert [(c.path, c.status) for c in ev.changes] == [("src/a.py", "modified")]


def test_t3_evaluate_scope_flags_ignored_and_violations(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    _write(root, "src/a.py", "old\n")
    _write(root, "src/delete.py", "delete\n")
    _write(root, "scratch/tmp.log", "old\n")
    _write(root, "untouched.txt", "same\n")
    snapshot_id = snapshot_workspace(root)

    _write(root, "src/a.py", "new\n")
    _write(root, "src/added.py", "added\n")
    (root / "src" / "delete.py").unlink()
    _write(root, "scratch/tmp.log", "new\n")
    _write(root, "other.txt", "bad\n")
    _write(root, "src/both.log", "both\n")

    ev = evaluate_scope(
        root,
        snapshot_id,
        allowed=["src/**", "src/**"],
        ignored=["scratch/**", "*.log", "*.log"],
    )
    assert ev.snapshot_id == snapshot_id
    assert ev.allowed == ("src/**",)
    assert ev.ignored == ("*.log", "scratch/**")
    assert [c.path for c in ev.changes] == sorted(c.path for c in ev.changes)
    by_path = {c.path: c for c in ev.changes}
    assert by_path["src/a.py"] == ScopeChange("src/a.py", "modified", True, False)
    assert by_path["src/added.py"] == ScopeChange("src/added.py", "added", True, False)
    assert by_path["src/delete.py"] == ScopeChange(
        "src/delete.py", "deleted", True, False
    )
    assert by_path["scratch/tmp.log"] == ScopeChange(
        "scratch/tmp.log", "modified", False, True
    )
    assert by_path["other.txt"] == ScopeChange("other.txt", "added", False, False)
    both = by_path["src/both.log"]
    assert both.allowed is True and both.ignored is True
    assert ev.violations == ("other.txt",)
    assert isinstance(ev.changes, tuple) and isinstance(ev.violations, tuple)
    with pytest.raises(FrozenInstanceError):
        ev.violations = ()  # type: ignore[misc]


def test_t3_write_scope_report_schema_sort_and_atomic(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    evaluation = ScopeEvaluation(
        snapshot_id="a" * 64,
        allowed=("docs/context/**", "specs/US-029.spec.md"),
        ignored=("scratch/**",),
        changes=(
            ScopeChange("src/b.py", "modified", True, False),
            ScopeChange("z.txt", "added", False, False),
        ),
        violations=("z.txt",),
    )
    rel = write_scope_report(
        root,
        run_id="run-1.abc",
        phase="1a",
        phase_kind="spec",
        mode="observe",
        evaluation=evaluation,
    )
    assert rel == ".poseidon/scope-gate/run-1.abc.json"
    path = root / rel
    text = path.read_text(encoding="utf-8")
    assert text.endswith("\n")
    data = json.loads(text)
    assert set(data) == {
        "schema_version",
        "kind",
        "run_id",
        "phase",
        "phase_kind",
        "mode",
        "snapshot_id",
        "allowed",
        "ignored",
        "changes",
        "violations",
    }
    assert data["schema_version"] == 1
    assert data["kind"] == "scope-gate"
    assert data["run_id"] == "run-1.abc"
    assert data["phase"] == "1a"
    assert data["phase_kind"] == "spec"
    assert data["mode"] == "observe"
    assert data["snapshot_id"] == "a" * 64
    assert data["allowed"] == ["docs/context/**", "specs/US-029.spec.md"]
    assert data["ignored"] == ["scratch/**"]
    assert data["changes"] == [
        {"path": "src/b.py", "status": "modified", "allowed": True, "ignored": False},
        {"path": "z.txt", "status": "added", "allowed": False, "ignored": False},
    ]
    assert data["violations"] == ["z.txt"]
    assert list(data) == sorted(data)
    assert text.splitlines()[1].startswith('  "allowed":')
    assert [item.name for item in path.parent.iterdir()] == ["run-1.abc.json"]

    empty = ScopeEvaluation(
        snapshot_id="b" * 64,
        allowed=(),
        ignored=(),
        changes=(),
        violations=(),
    )
    rel2 = write_scope_report(
        root,
        run_id="run-2",
        phase="0",
        phase_kind="context",
        mode="enforce",
        evaluation=empty,
    )
    data2 = json.loads((root / rel2).read_text(encoding="utf-8"))
    assert data2["changes"] == []
    assert data2["violations"] == []


@pytest.mark.parametrize("run_id", ["", "bad/id", "bad id", "a\\b", "bad\n"])
def test_t3_write_scope_report_rejects_invalid_run_id(
    tmp_path: Path, run_id: str
) -> None:
    empty = ScopeEvaluation("a" * 64, (), (), (), ())
    with pytest.raises(InputValidationError, match="invalid run_id"):
        write_scope_report(
            tmp_path,
            run_id=run_id,
            phase="0",
            phase_kind="context",
            mode="observe",
            evaluation=empty,
        )
    assert not (tmp_path / ".poseidon" / "scope-gate").exists()


def test_t3_write_scope_report_cleans_temp_on_failure(tmp_path: Path) -> None:
    empty = ScopeEvaluation("a" * 64, (), (), (), ())
    with patch(
        "poseidon.scope_gate.json.dump", side_effect=RuntimeError("boom")
    ):
        with pytest.raises(RuntimeError, match="boom"):
            write_scope_report(
                tmp_path,
                run_id="run-fail",
                phase="0",
                phase_kind="context",
                mode="observe",
                evaluation=empty,
            )
    report_dir = tmp_path / ".poseidon" / "scope-gate"
    assert report_dir.is_dir()
    assert list(report_dir.iterdir()) == []


def test_t3_off_mode_is_noop_and_never_parses_write_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    spec = _write(
        root,
        "specs/US-029.spec.md",
        "---\nwrite_scope:\n  - ../bad\n---\n# spec\n",
    )
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(lambda: _write(root, "evil.txt", "bad\n"), "context ok"),
    )
    content = runner.run("0", str(spec), model_name="m", executor="api")
    assert content == "context ok"
    assert _reports(root) == []
    assert not (root / ".poseidon" / "snapshots").exists()
    assert (root / "evil.txt").is_file()


# T-4: invalid write_scope, observe vs enforce behavior
def test_t4_invalid_write_scope_fails_before_snapshot_or_model_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="observe")
    spec = _write(
        root,
        "specs/US-029.spec.md",
        "---\nwrite_scope:\n  - ../bad\n---\n# spec\n",
    )
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        lambda *args, **kwargs: pytest.fail("model called"),
    )
    with pytest.raises(InputValidationError, match=r"^invalid write_scope: "):
        runner.run("0", str(spec), model_name="m", executor="api")
    assert _reports(root) == []
    assert not (root / ".poseidon" / "snapshots").exists()


def test_t4_observe_records_violations_and_continues_transition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root, "03-tdd-cycle.md")
    _write_config(root, scope_gate="observe", scope_gate_ignore=["scratch/**"])
    spec = _write(
        root,
        "specs/US-029.spec.md",
        _spec_text(status="audited", write_scope=["custom/**"]),
    )
    _write_audit_report(root)
    runner = _make_runner()

    def actions() -> None:
        _write(root, "custom/ok.txt", "allowed\n")
        _write(root, "scratch/tmp.log", "ignored\n")
        _write(root, "outside.txt", "bad\n")

    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(actions, _tdd_content()),
    )
    content = runner.run("2", str(spec), model_name="m", executor="api")
    assert content == _tdd_content()
    fields = SpecStateMachine().read_frontmatter_fields(spec)
    assert fields["status"] == "implemented"
    assert (root / "specs" / "US-029.tdd.1.md").is_file()
    reports = _reports(root)
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["mode"] == "observe"
    assert report["phase"] == "2"
    assert report["phase_kind"] == "tdd"
    assert report["allowed"] == sorted(
        ["tests/**", "src/**", "specs/US-029.tdd.1.md", "custom/**"]
    )
    assert report["ignored"] == ["scratch/**"]
    assert report["violations"] == ["outside.txt"]
    changes = {change["path"]: change for change in report["changes"]}
    assert changes["custom/ok.txt"] == {
        "path": "custom/ok.txt",
        "status": "added",
        "allowed": True,
        "ignored": False,
    }
    assert changes["outside.txt"] == {
        "path": "outside.txt",
        "status": "added",
        "allowed": False,
        "ignored": False,
    }
    assert changes["scratch/tmp.log"] == {
        "path": "scratch/tmp.log",
        "status": "added",
        "allowed": False,
        "ignored": True,
    }
    manifest = json.loads(
        (root / ".poseidon" / "evidence" / f"{reports[0].stem}.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["status"] == "success"
    assert manifest["error_type"] is None


def test_t4_enforce_violations_writes_report_then_raises_exact_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root, "03-tdd-cycle.md")
    _write_config(root, scope_gate="enforce")
    spec = _write(root, "specs/US-029.spec.md", _spec_text(status="audited"))
    _write_audit_report(root)
    output = StringIO()
    console = Console(
        file=output, force_terminal=False, color_system=None, width=120
    )
    from poseidon.core import PhaseRunner

    runner = PhaseRunner(console=console)

    def actions() -> None:
        _write(root, "z.txt", "bad z\n")
        _write(root, "a/violation.txt", "bad a\n")
        _write(root, "src/ok.py", "allowed\n")

    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(actions, _tdd_content()),
    )
    with pytest.raises(ScopeViolationError) as excinfo:
        runner.run("2", str(spec), model_name="m", executor="api")

    reports = _reports(root)
    assert len(reports) == 1
    report_rel = f".poseidon/scope-gate/{reports[0].name}"
    expected = f"scope violation: a/violation.txt, z.txt; report: {report_rel}"
    assert str(excinfo.value) == expected
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["mode"] == "enforce"
    assert report["violations"] == ["a/violation.txt", "z.txt"]
    changes = {change["path"]: change for change in report["changes"]}
    assert changes["src/ok.py"]["allowed"] is True

    fields = SpecStateMachine().read_frontmatter_fields(spec)
    assert fields["status"] == "audited"
    assert not (root / "specs" / "US-029.tdd.1.md").exists()
    assert runner._last_artifact_path is None
    assert (root / "a" / "violation.txt").read_text(encoding="utf-8") == "bad a\n"
    assert (root / "z.txt").read_text(encoding="utf-8") == "bad z\n"
    rendered = output.getvalue()
    assert "Saved to" not in rendered
    assert "Spec updated" not in rendered
    manifest = json.loads(
        (root / ".poseidon" / "evidence" / f"{reports[0].stem}.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "ScopeViolationError"
    assert manifest["artifact_path"] is None


def test_t4_enforce_zero_violations_proceeds_normally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root, "03-tdd-cycle.md")
    _write_config(root, scope_gate="enforce")
    spec = _write(root, "specs/US-029.spec.md", _spec_text(status="audited"))
    _write_audit_report(root)
    runner = _make_runner()
    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(lambda: _write(root, "src/ok.py", "allowed\n"), _tdd_content()),
    )
    runner.run("2", str(spec), model_name="m", executor="api")
    reports = _reports(root)
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["violations"] == []
    assert report["mode"] == "enforce"
    fields = SpecStateMachine().read_frontmatter_fields(spec)
    assert fields["status"] == "implemented"
    assert (root / "specs" / "US-029.tdd.1.md").is_file()


# T-5: rollback roundtrip from a gate report
def test_t5_report_violations_roundtrip_through_selective_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="observe", scope_gate_ignore=["scratch/**"])
    _write(root, "notes.txt", "keep original\n")
    _write(root, "old.txt", "old file\n")
    runner = _make_runner()

    def actions() -> None:
        _write(root, "notes.txt", "changed by agent\n")
        (root / "old.txt").unlink()
        _write(root, "outside.txt", "new outside\n")
        _write(root, "docs/context/new.md", "allowed context\n")
        _write(root, "scratch/tmp.log", "ignored\n")

    monkeypatch.setattr(
        runner.execution_engine,
        "execute",
        _fake_execute(actions, "context ok"),
    )
    runner.run("0", None, model_name="m", executor="api")

    reports = _reports(root)
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["violations"] == ["notes.txt", "old.txt", "outside.txt"]
    assert (root / "outside.txt").is_file()
    assert (root / "notes.txt").read_text(encoding="utf-8") == "changed by agent\n"

    plan = plan_rollback(root, report["snapshot_id"], report["violations"])
    applied = apply_rollback(root, plan)
    assert applied.applied is True
    assert (root / "notes.txt").read_text(encoding="utf-8") == "keep original\n"
    assert (root / "old.txt").read_text(encoding="utf-8") == "old file\n"
    assert not (root / "outside.txt").exists()
    assert (root / "docs" / "context" / "new.md").read_text(
        encoding="utf-8"
    ) == "allowed context\n"
    assert (root / "scratch" / "tmp.log").read_text(encoding="utf-8") == "ignored\n"
    assert reports[0].is_file()


# T-6: module isolation, exception hierarchy, docs/template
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


def test_t6_scope_gate_module_isolation_and_error_hierarchy() -> None:
    source = REPO_ROOT / "src" / "poseidon" / "scope_gate.py"
    assert source.is_file()
    imports = _imported_modules(source)
    top_levels = {name.split(".")[0] for name in imports}
    allowed_stdlib = {
        "__future__",
        "collections",
        "dataclasses",
        "fnmatch",
        "json",
        "os",
        "pathlib",
        "re",
        "tempfile",
        "typing",
    }
    assert top_levels <= allowed_stdlib | {"yaml", "poseidon"}
    poseidon_imports = {name for name in imports if name.startswith("poseidon")}
    assert poseidon_imports <= {
        "poseidon.exceptions",
        "poseidon.snapshots",
        "poseidon.types",
    }
    forbidden = {
        "subprocess",
        "socket",
        "urllib",
        "http",
        "requests",
        "httpx",
        "litellm",
        "poseidon.core",
        "poseidon.config_manager",
        "poseidon.execution_engine",
    }
    assert not (imports & forbidden)
    assert issubclass(ScopeViolationError, PoseidonError)


def test_t6_docs_and_template_reflect_scope_gate() -> None:
    cli_text = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    config_text = (REPO_ROOT / "docs" / "context" / "config.md").read_text(
        encoding="utf-8"
    )
    orchestrator_text = (REPO_ROOT / "docs" / "context" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    assert "--scope-gate" in cli_text
    assert "scope_gate" in config_text and "scope_gate_ignore" in config_text
    assert "scope_gate" in orchestrator_text


# T-7: CLI --scope-gate end-to-end behavior
def test_t7_cli_invalid_scope_gate_fails_before_model_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    with patch("poseidon.core.litellm.completion") as completion:
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "0",
                "--executor",
                "api",
                "--model",
                "m",
                "--scope-gate",
                "bogus",
            ],
        )
    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "invalid scope_gate: 'bogus'; expected off, observe or enforce" in result.output
    completion.assert_not_called()


def test_t7_cli_scope_gate_observe_override_reports_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="off")

    def completion_side_effect(**kwargs):
        _write(root, "outside.txt", "bad\n")
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content="context done"))
            ]
        )

    with patch(
        "poseidon.core.litellm.completion", side_effect=completion_side_effect
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "0",
                "--executor",
                "api",
                "--model",
                "m",
                "--scope-gate",
                "observe",
            ],
        )
    assert result.exit_code == 0, result.output
    reports = _reports(root)
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["mode"] == "observe"
    assert report["violations"] == ["outside.txt"]


def test_t7_cli_scope_gate_enforce_exits_1_with_exact_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="enforce")

    def completion_side_effect(**kwargs):
        _write(root, "outside.txt", "bad\n")
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content="context done"))
            ]
        )

    with patch(
        "poseidon.core.litellm.completion", side_effect=completion_side_effect
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "0",
                "--executor",
                "api",
                "--model",
                "m",
            ],
        )
    assert result.exit_code == 1
    reports = _reports(root)
    assert len(reports) == 1
    expected = (
        f"Error: scope violation: outside.txt; "
        f"report: .poseidon/scope-gate/{reports[0].name}"
    )
    assert expected in " ".join(result.output.split())
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["mode"] == "enforce"
    assert report["violations"] == ["outside.txt"]
    manifest = json.loads(
        (root / ".poseidon" / "evidence" / f"{reports[0].stem}.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["error_type"] == "ScopeViolationError"


def test_t7_cli_scope_gate_off_override_disables_enforce(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="enforce")

    def completion_side_effect(**kwargs):
        _write(root, "outside.txt", "bad\n")
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content="context done"))
            ]
        )

    with patch(
        "poseidon.core.litellm.completion", side_effect=completion_side_effect
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "0",
                "--executor",
                "api",
                "--model",
                "m",
                "--scope-gate",
                "off",
            ],
        )
    assert result.exit_code == 0, result.output
    assert _reports(root) == []
    assert (root / "outside.txt").is_file()


def test_t7_cli_scope_gate_override_applies_on_api_resume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    _write_config(root, scope_gate="off")

    def completion_side_effect(**kwargs):
        _write(root, "outside.txt", "bad\n")
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content="context done"))
            ]
        )

    with patch(
        "poseidon.core.litellm.completion", side_effect=completion_side_effect
    ):
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "0",
                "--executor",
                "api",
                "--model",
                "m",
                "--resume",
                "missing-session.json",
                "--scope-gate",
                "observe",
            ],
        )
    assert result.exit_code == 0, result.output
    reports = _reports(root)
    assert len(reports) == 1
    report = json.loads(reports[0].read_text(encoding="utf-8"))
    assert report["mode"] == "observe"
    assert report["violations"] == ["outside.txt"]
