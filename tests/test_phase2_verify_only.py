"""US-055: Zero-LLM Phase 2 --verify-only gate & read-only Phase 4 drift prompt tests."""

from __future__ import annotations

import json
import os
import re
import stat
from datetime import date
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import write_audit_report
from typer.testing import CliRunner

from poseidon.core import PhaseRunner
from poseidon.exceptions import InputValidationError
from poseidon.main import app
from poseidon.prompt_builder import PromptBuilder
from poseidon.run_output import build_run_payload
from poseidon.tdd_evidence import TestCommandResult

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = REPO_ROOT / "skills" / "poseidon-harness-driver" / "SKILL.md"
cli = CliRunner()

RUN_KEYS = set(
    build_run_payload(
        ok=True,
        exit_code=0,
        phase="2",
        executor="api",
        model=None,
        spec="specs/US-955.spec.md",
        spec_status="implemented",
        verdict=None,
        gate="pass",
        next_action="run:3",
        blockers=[],
        requires_navigator_approval=False,
        artifacts=[],
        run_id="r1",
        duration_seconds=0.0,
        usage=None,
        error=None,
        detail=None,
    ).keys()
)

VERIFY_ONLY_INVALID_ARG_DETAILS = (
    "--verify-only cannot be combined with --interactive",
    "--verify-only requires --phase 2",
    "--verify-only cannot be combined with --resume",
    "--verify-only cannot be combined with --allow-unverified-tdd",
    "--verify-only cannot be combined with --scope-gate",
)


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _assert_run_json(stdout: str) -> dict:
    assert "\x1b" not in stdout
    payload = json.loads(stdout)
    expected = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert stdout == expected
    assert set(payload.keys()) == RUN_KEYS
    assert payload["schema_version"] == 1
    return payload


def _write_spec_and_audit(
    root: Path,
    *,
    name: str = "US-955-demo",
    status: str = "audited",
    write_scope: object = ("src/demo.py", "tests/test_demo.py"),
    include_write_scope: bool = True,
    test_command: object = "python -c \"print('ok')\"",
    include_test_command: bool = True,
    create_audit: bool = True,
) -> Path:
    specs_dir = root / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    audit_rel = f"specs/{name}.audit.1.md"
    today = date.today().isoformat()
    if create_audit:
        write_audit_report(
            specs_dir / f"{name}.audit.1.md",
            spec_id=name,
            spec_version="0.1.0",
            audit_round=1,
        )
    lines = [
        "---",
        "template: spec",
        "version: 0.1.0",
        "phase: 1",
        "consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]",
        "estimated_tokens_to_fill: 2000-4000",
        "max_lines: 120",
        f"us_id: {name}",
        "spec_version: 0.1.0",
        "created_by: 01-sdd-spec-writer",
        f"created_at: {today}",
        f"status: {status}",
        f"goldfish_audit: {audit_rel if status != 'draft' else 'pending'}",
        "drift_report: pending",
    ]
    if include_write_scope:
        if isinstance(write_scope, (list, tuple)):
            lines.append("write_scope:")
            for item in write_scope:
                lines.append(f"  - {item!r}")
        else:
            lines.append(f"write_scope: {write_scope!r}")
    if include_test_command:
        if test_command is None:
            lines.append("test_command: null")
        elif isinstance(test_command, str):
            lines.append(f"test_command: {json.dumps(test_command)}")
        else:
            lines.append(f"test_command: {test_command}")
    lines.extend(["---", "", f"# SPEC: {name}", ""])
    spec_file = specs_dir / f"{name}.spec.md"
    spec_file.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return spec_file


def _frontmatter(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    return yaml.safe_load(parts[1]) or {}


# --- T-1 (AC-1): CLI pre-checks, order, plain & --json exit 2, programmatic guards ---


def test_t1_cli_prechecks_order_and_programmatic_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    # Audit --help must NOT expose --verify-only; run --help MUST expose --verify-only
    audit_help = _strip_ansi(cli.invoke(app, ["audit", "--help"]).stdout)
    assert "--verify-only" not in audit_help
    run_help = _strip_ansi(cli.invoke(app, ["run", "--help"]).stdout)
    assert "--verify-only" in run_help

    # Wizard must never be called on any pre-check failure
    with patch("poseidon.main._wizard_defaults", side_effect=AssertionError("wizard called")):
        # 0. --json + --interactive wins over --verify-only + --interactive
        r0 = cli.invoke(app, ["run", "--verify-only", "-i", "--json"])
        assert r0.exit_code == 2
        assert r0.stderr == ""
        p0 = _assert_run_json(r0.stdout)
        assert p0["error"] == "invalid-arguments"
        assert p0["detail"] == "--json cannot be combined with --interactive"

        # 1. plain --verify-only + -i -> "--verify-only cannot be combined with --interactive"
        r1 = cli.invoke(app, ["run", "--verify-only", "-i"])
        assert r1.exit_code == 2
        assert r1.stdout == ""
        assert "--verify-only cannot be combined with --interactive" in r1.stderr

        # 2. --json without --phase -> "--json requires --phase"
        r2 = cli.invoke(app, ["run", "--verify-only", "--json"])
        assert r2.exit_code == 2
        assert r2.stderr == ""
        p2 = _assert_run_json(r2.stdout)
        assert p2["detail"] == "--json requires --phase"
        assert p2["phase"] is None

        # 3. plain without --phase, and --json / plain with non-2 phases
        r3_plain_missing = cli.invoke(app, ["run", "--verify-only"])
        assert r3_plain_missing.exit_code == 2
        assert r3_plain_missing.stdout == ""
        assert "--verify-only requires --phase 2" in r3_plain_missing.stderr

        for bad_phase in ("0", "1a", "1b", "3", "4", "custom"):
            rj = cli.invoke(app, ["run", "--phase", bad_phase, "--verify-only", "--json"])
            assert rj.exit_code == 2
            assert rj.stderr == ""
            pj = _assert_run_json(rj.stdout)
            assert pj["error"] == "invalid-arguments"
            assert pj["detail"] == "--verify-only requires --phase 2"

            rp = cli.invoke(app, ["run", "--phase", bad_phase, "--verify-only"])
            assert rp.exit_code == 2
            assert "--verify-only requires --phase 2" in rp.stderr

        # 4. --resume
        r4j = cli.invoke(
            app, ["run", "--phase", "2", "--verify-only", "--resume", "s1", "--json"]
        )
        assert r4j.exit_code == 2 and r4j.stderr == ""
        assert (
            _assert_run_json(r4j.stdout)["detail"]
            == "--verify-only cannot be combined with --resume"
        )
        r4p = cli.invoke(app, ["run", "--phase", "2", "--verify-only", "--resume", "s1"])
        assert r4p.exit_code == 2 and "--verify-only cannot be combined with --resume" in r4p.stderr

        # 5. --allow-unverified-tdd
        r5j = cli.invoke(
            app,
            ["run", "--phase", "2", "--verify-only", "--allow-unverified-tdd", "--json"],
        )
        assert r5j.exit_code == 2 and r5j.stderr == ""
        assert (
            _assert_run_json(r5j.stdout)["detail"]
            == "--verify-only cannot be combined with --allow-unverified-tdd"
        )

        # 6. --scope-gate (strict: OFF, enforce, observe rejected; "off" accepted past pre-check)
        for bad_sg in ("OFF", "enforce", "observe"):
            r6j = cli.invoke(
                app,
                ["run", "--phase", "2", "--verify-only", "--scope-gate", bad_sg, "--json"],
            )
            assert r6j.exit_code == 2 and r6j.stderr == ""
            assert (
                _assert_run_json(r6j.stdout)["detail"]
                == "--verify-only cannot be combined with --scope-gate"
            )
            r6p = cli.invoke(
                app, ["run", "--phase", "2", "--verify-only", "--scope-gate", bad_sg]
            )
            assert r6p.exit_code == 2
            assert "--verify-only cannot be combined with --scope-gate" in r6p.stderr

        # 7. invalid --executor in both --json and plain --verify-only
        r7j = cli.invoke(
            app,
            ["run", "--phase", "2", "--verify-only", "--executor", "bogus", "--json"],
        )
        assert r7j.exit_code == 2 and r7j.stderr == ""
        assert _assert_run_json(r7j.stdout)["detail"] == "invalid --executor value"

        r7p = cli.invoke(
            app, ["run", "--phase", "2", "--verify-only", "--executor", "bogus"]
        )
        assert r7p.exit_code == 2
        assert "invalid --executor value" in r7p.stderr

    # Programmatic PhaseRunner.run(..., verify_only=True) 5 guards
    runner = PhaseRunner(console=Console(file=StringIO()))
    with pytest.raises(InputValidationError, match="Unsupported executor"):
        runner.run("2", "specs/x.spec.md", executor="bogus", verify_only=True)
    with pytest.raises(InputValidationError, match="--verify-only requires --phase 2"):
        runner.run("4", "specs/x.spec.md", verify_only=True)
    with pytest.raises(InputValidationError, match="--resume"):
        runner.run("2", "specs/x.spec.md", resume_session="abc", verify_only=True)
    with pytest.raises(InputValidationError, match="--allow-unverified-tdd"):
        runner.run(
            "2",
            "specs/x.spec.md",
            allow_unverified_tdd=True,
            approved_by="Nav",
            verify_only=True,
        )
    with pytest.raises(InputValidationError, match="--scope-gate"):
        runner.run("2", "specs/x.spec.md", scope_gate="OFF", verify_only=True)


# --- T-2 (AC-2): Zero-LLM Phase 2 --verify-only pass (plain & JSON) ---


def test_t2_verify_only_success_without_llm_or_meta_skills(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    for key in ("NVIDIA_NIM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *a, **kw: False)

    # No .meta-skills/ directory in tmp_path; config sets antigravity + model + scope_gate: enforce
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "scope_gate: enforce\n"
        "roles:\n"
        "  tester:\n"
        "    executor: antigravity\n"
        "    model: gemini-4-neon-medium\n",
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "demo.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_demo.py").write_text(
        "def test_ok():\n    assert True\n", encoding="utf-8"
    )
    spec = _write_spec_and_audit(tmp_path, status="audited")
    spec_rel = "specs/US-955-demo.spec.md"

    with (
        patch(
            "poseidon.execution_engine.ExecutionEngine.execute",
            side_effect=AssertionError("LLM executor must NOT be called"),
        ),
        patch(
            "poseidon.core.run_test_command",
            return_value=TestCommandResult(
                exit_code=0, stdout="1 passed\n", stderr="", timed_out=False
            ),
        ) as run_cmd,
    ):
        res = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "03-tdd-cycle",
                "--verify-only",
                "--spec",
                spec_rel,
                "--model",
                "ignored-model",
                "--scope-gate",
                "off",
                "--json",
            ],
        )

    assert res.exit_code == 0, res.stderr
    run_cmd.assert_called_once()
    payload = _assert_run_json(res.stdout)
    assert payload["ok"] is True
    assert payload["phase"] == "2"
    assert payload["executor"] == "antigravity"
    assert payload["model"] is None
    assert payload["usage"] is None
    assert payload["verdict"] is None
    assert payload["spec_status"] == "implemented"
    assert payload["artifacts"] == [
        "specs/US-955-demo.tdd.1.evidence.json",
        "specs/US-955-demo.tdd.1.md",
    ]
    assert _frontmatter(spec)["status"] == "implemented"

    tdd_md = tmp_path / "specs" / "US-955-demo.tdd.1.md"
    ev_json = tmp_path / "specs" / "US-955-demo.tdd.1.evidence.json"
    assert tdd_md.is_file() and ev_json.is_file()
    tdd_fm = _frontmatter(tdd_md)
    assert tdd_fm["phase"] == "tdd"
    assert tdd_fm["test_plan"] == spec_rel
    assert tdd_fm["passed"] is True
    assert tdd_fm["tests"] == [{"name": "test_demo", "path": "tests/test_demo.py"}]
    ev_data = json.loads(ev_json.read_text(encoding="utf-8"))
    assert ev_data["verified"] is True
    assert ev_data["status"] == "passed"
    assert ev_data["exit_code"] == 0
    assert ev_data["test_paths"] == ["tests/test_demo.py"]

    manifests = list((tmp_path / ".poseidon" / "evidence").glob("*.json"))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert manifest["artifact_path"] == "specs/US-955-demo.tdd.1.md"
    assert manifest["tdd_evidence_path"] == "specs/US-955-demo.tdd.1.evidence.json"

    # Run on approved spec (--json, omitted write_scope, --test-command) -> round 1, implemented
    spec2 = _write_spec_and_audit(
        tmp_path,
        name="US-955-plain",
        status="approved",
        include_write_scope=False,
        include_test_command=False,
    )
    with patch(
        "poseidon.core.run_test_command",
        return_value=TestCommandResult(exit_code=0, stdout="ok", stderr="", timed_out=False),
    ) as run_cmd_approved:
        res_approved = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--verify-only",
                "--spec",
                "specs/US-955-plain.spec.md",
                "--test-command",
                r".venv\Scripts\python.exe -m pytest -q",
                "--json",
            ],
        )
    assert res_approved.exit_code == 0, res_approved.stderr
    run_cmd_approved.assert_called_once()
    p_approved = _assert_run_json(res_approved.stdout)
    assert p_approved["spec_status"] == "implemented"
    assert _frontmatter(spec2)["status"] == "implemented"
    assert (tmp_path / "specs" / "US-955-plain.tdd.1.md").is_file()
    assert (tmp_path / "specs" / "US-955-plain.tdd.1.evidence.json").is_file()

    # Re-running on implemented spec (plain + omitted write_scope + --test-command) -> round 2
    with patch(
        "poseidon.core.run_test_command",
        return_value=TestCommandResult(exit_code=0, stdout="ok", stderr="", timed_out=False),
    ) as run_cmd2:
        res_plain = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--verify-only",
                "--spec",
                "specs/US-955-plain.spec.md",
                "--test-command",
                r".venv\Scripts\python.exe -m pytest -q",
            ],
        )
    assert res_plain.exit_code == 0, res_plain.stderr
    run_cmd2.assert_called_once()
    assert run_cmd2.call_args.args[0] == r".venv\Scripts\python.exe -m pytest -q"
    assert (tmp_path / "specs" / "US-955-plain.tdd.2.md").is_file()
    assert (tmp_path / "specs" / "US-955-plain.tdd.2.evidence.json").is_file()
    assert "TDD" in res_plain.stdout

    # Programmatic return value is the .tdd.<N>.md content
    out_buf = StringIO()
    runner = PhaseRunner(console=Console(file=out_buf))
    with patch(
        "poseidon.core.run_test_command",
        return_value=TestCommandResult(exit_code=0, stdout="ok", stderr="", timed_out=False),
    ):
        returned = runner.run(
            "2",
            "specs/US-955-plain.spec.md",
            test_command="pytest -q",
            verify_only=True,
        )
    assert returned == (tmp_path / "specs" / "US-955-plain.tdd.3.md").read_text(encoding="utf-8")

    # Invalid config.yaml fails closed (exit 2 on --json with empty stderr; exit 1 on plain)
    (tmp_path / "config.yaml").write_text("version: [\n", encoding="utf-8")
    bad_json = cli.invoke(
        app, ["run", "--phase", "2", "--verify-only", "--spec", spec_rel, "--json"]
    )
    assert bad_json.exit_code == 2
    assert bad_json.stderr == ""
    assert _assert_run_json(bad_json.stdout)["error"] == "config-invalid"

    bad_plain = cli.invoke(
        app, ["run", "--phase", "2", "--verify-only", "--spec", spec_rel]
    )
    assert bad_plain.exit_code == 1
    assert "Configuration error" in bad_plain.stderr


# --- T-3 (AC-3): Fail-closed order, symlink safety, precedence, and round reuse ---


def test_t3_verify_only_fail_closed_order_and_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *a, **kw: False)

    # 1. Missing, outside-workspace, backslash, drive/absolute, symlinked spec -> invalid-input
    for bad_spec in (
        "specs/missing.spec.md",
        "../outside.spec.md",
        r"specs\US-955.spec.md",
        "/abs/US-955.spec.md",
        "C:/abs/US-955.spec.md",
    ):
        r_bad = cli.invoke(
            app, ["run", "--phase", "2", "--verify-only", "--spec", bad_spec, "--json"]
        )
        assert r_bad.exit_code == 1, f"expected exit 1 for {bad_spec!r}, got {r_bad.stdout}"
        p_bad = _assert_run_json(r_bad.stdout)
        assert p_bad["error"] == "invalid-input"

    # Symlinked spec via POSIX-safe os.lstat monkeypatch (no Path.resolve inside hook!)
    real_spec = _write_spec_and_audit(tmp_path, name="US-955-sym", status="draft")
    real_lstat = os.lstat
    sym_spec_str = str(real_spec)

    def _fake_spec_lstat(p, *args, **kwargs):
        st = real_lstat(p, *args, **kwargs)
        if os.fspath(p) == sym_spec_str or os.path.basename(os.fspath(p)) == "US-955-sym.spec.md":
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return st

    with patch("os.lstat", side_effect=_fake_spec_lstat):
        r_sym = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--verify-only",
                "--spec",
                "specs/US-955-sym.spec.md",
                "--json",
            ],
        )
    assert r_sym.exit_code == 1
    assert _assert_run_json(r_sym.stdout)["error"] == "invalid-input"

    # 2. Draft spec or missing audit report -> gate-blocked
    _write_spec_and_audit(tmp_path, name="US-955-draft", status="draft", create_audit=False)
    r_draft = cli.invoke(
        app,
        [
            "run",
            "--phase",
            "2",
            "--verify-only",
            "--spec",
            "specs/US-955-draft.spec.md",
            "--json",
        ],
    )
    assert r_draft.exit_code == 1
    assert _assert_run_json(r_draft.stdout)["error"] == "gate-blocked"

    # 3. Malformed write_scope and blank --test-command "" -> invalid-input before test_command
    _write_spec_and_audit(
        tmp_path, name="US-955-badscope", status="audited", write_scope=["../escape.py"]
    )
    r_scope = cli.invoke(
        app,
        [
            "run",
            "--phase",
            "2",
            "--verify-only",
            "--spec",
            "specs/US-955-badscope.spec.md",
            "--json",
        ],
    )
    assert r_scope.exit_code == 1
    assert _assert_run_json(r_scope.stdout)["error"] == "invalid-input"

    _write_spec_and_audit(tmp_path, name="US-955-blankcmd", status="audited")
    r_blank = cli.invoke(
        app,
        [
            "run",
            "--phase",
            "2",
            "--verify-only",
            "--spec",
            "specs/US-955-blankcmd.spec.md",
            "--test-command",
            "   ",
            "--json",
        ],
    )
    assert r_blank.exit_code == 1
    assert _assert_run_json(r_blank.stdout)["error"] == "invalid-input"

    # 4. Precedence (1): missing test_command wins over zero test files -> missing-command
    _write_spec_and_audit(
        tmp_path,
        name="US-955-nocmd",
        status="audited",
        write_scope=["tests/test_absent.py"],
        test_command=None,
    )
    r_nocmd = cli.invoke(
        app,
        [
            "run",
            "--phase",
            "2",
            "--verify-only",
            "--spec",
            "specs/US-955-nocmd.spec.md",
            "--json",
        ],
    )
    assert r_nocmd.exit_code == 1
    assert _assert_run_json(r_nocmd.stdout)["error"] == "tdd-evidence-failed"
    ev_nocmd = json.loads(
        (tmp_path / "specs" / "US-955-nocmd.tdd.1.evidence.json").read_text(encoding="utf-8")
    )
    assert ev_nocmd["status"] == "missing-command"
    assert ev_nocmd["verified"] is False
    assert not (tmp_path / "specs" / "US-955-nocmd.tdd.1.md").exists()

    # 5. Precedence (2): conftest, __init__, fixtures, symlinked test_sym ignored -> invalid-paths
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(exist_ok=True)
    (tests_dir / "conftest.py").write_text("X = 1\n", encoding="utf-8")
    (tests_dir / "__init__.py").write_text("", encoding="utf-8")
    (tests_dir / "fixtures").mkdir(exist_ok=True)
    (tests_dir / "fixtures" / "sample.json").write_text("{}", encoding="utf-8")
    (tests_dir / "test_sym.py").write_text("def test_s(): pass\n", encoding="utf-8")
    _write_spec_and_audit(
        tmp_path,
        name="US-955-notests",
        status="audited",
        write_scope=["tests/**"],
        test_command="pytest -q",
    )

    def _fake_test_lstat(p, *args, **kwargs):
        st = real_lstat(p, *args, **kwargs)
        if os.path.basename(os.fspath(p)) == "test_sym.py":
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return st

    with (
        patch("os.lstat", side_effect=_fake_test_lstat),
        patch("poseidon.core.run_test_command") as not_called_cmd,
    ):
        r_notests = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--verify-only",
                "--spec",
                "specs/US-955-notests.spec.md",
                "--json",
            ],
        )
    not_called_cmd.assert_not_called()
    assert r_notests.exit_code == 1
    assert _assert_run_json(r_notests.stdout)["error"] == "tdd-evidence-failed"
    ev_notests = json.loads(
        (tmp_path / "specs" / "US-955-notests.tdd.1.evidence.json").read_text(encoding="utf-8")
    )
    assert ev_notests["status"] == "invalid-paths"
    assert ev_notests["invalid_paths"] == ["<no-confined-test-files>"]

    # 6. Precedence (3): failing & timed-out test_command -> failed, retry reuses round 1
    (tests_dir / "test_real.py").write_text("def test_r(): assert True\n", encoding="utf-8")
    retry_spec = _write_spec_and_audit(
        tmp_path,
        name="US-955-retry",
        status="audited",
        write_scope=["tests/test_real.py"],
        test_command="pytest -q",
    )
    with patch(
        "poseidon.core.run_test_command",
        return_value=TestCommandResult(exit_code=1, stdout="1 failed", stderr="", timed_out=False),
    ):
        r_fail = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--verify-only",
                "--spec",
                "specs/US-955-retry.spec.md",
                "--json",
            ],
        )
    assert r_fail.exit_code == 1
    assert _assert_run_json(r_fail.stdout)["error"] == "tdd-evidence-failed"
    assert _frontmatter(retry_spec)["status"] == "audited"
    assert not (tmp_path / "specs" / "US-955-retry.tdd.1.md").exists()

    with patch(
        "poseidon.core.run_test_command",
        return_value=TestCommandResult(exit_code=None, stdout="", stderr="timeout", timed_out=True),
    ):
        r_timeout_plain = cli.invoke(
            app,
            ["run", "--phase", "2", "--verify-only", "--spec", "specs/US-955-retry.spec.md"],
        )
    assert r_timeout_plain.exit_code == 1
    assert _frontmatter(retry_spec)["status"] == "audited"
    ev_timeout = json.loads(
        (tmp_path / "specs" / "US-955-retry.tdd.1.evidence.json").read_text(encoding="utf-8")
    )
    assert ev_timeout["status"] == "failed"
    assert ev_timeout["timed_out"] is True

    # Passing retry still uses round 1!
    with patch(
        "poseidon.core.run_test_command",
        return_value=TestCommandResult(exit_code=0, stdout="1 passed", stderr="", timed_out=False),
    ):
        r_pass = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--verify-only",
                "--spec",
                "specs/US-955-retry.spec.md",
                "--json",
            ],
        )
    assert r_pass.exit_code == 0
    assert (tmp_path / "specs" / "US-955-retry.tdd.1.md").is_file()
    assert not (tmp_path / "specs" / "US-955-retry.tdd.2.md").exists()
    assert _frontmatter(retry_spec)["status"] == "implemented"


# --- T-4 (AC-4): Phase 4 drift read-only stdout prompt + stdout save vs owned_path keep ---


def test_t4_drift_prompt_allows_stdout_response_and_saves_or_keeps_owned_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    msgs = PromptBuilder().build_messages(
        phase="4",
        spec_path=Path("specs/US-955.spec.md"),
        cold_memory="drift rules",
        artifact_path=Path("specs/US-955.drift.1.md"),
        phase_kind="drift",
    )
    user_msg = msgs[-1]["content"]
    assert "--- POSEIDON ARTIFACT OWNERSHIP ---" in user_msg
    assert "Return the complete drift report directly in your response" in user_msg
    assert "do not fail if file-writing tools are unavailable" in user_msg

    monkeypatch.chdir(tmp_path)
    spec_stdout = _write_spec_and_audit(tmp_path, name="US-955-drift-stdout", status="implemented")
    drift_report = (
        "---\n"
        "phase: drift\n"
        "spec_id: US-955-drift-stdout\n"
        "spec_version: 0.1.0\n"
        "verdict: no-drift\n"
        "effective_verdict: no-drift\n"
        "---\n\n"
        "# Drift Report\n\nNo drift.\n"
    )
    delegator_stdout = Mock()
    delegator_stdout.last_artifact_path = None
    delegator_stdout.adopted_after_timeout = False
    delegator_stdout.execute.return_value = drift_report

    runner = PhaseRunner(console=Console(file=StringIO()), delegator=delegator_stdout)
    runner.run("4", "specs/US-955-drift-stdout.spec.md", executor="antigravity")
    saved_drift = tmp_path / "specs" / "US-955-drift-stdout.drift.1.md"
    assert saved_drift.is_file()
    assert "No drift." in saved_drift.read_text(encoding="utf-8")
    assert _frontmatter(spec_stdout)["status"] == "certified"

    # When executor pre-writes owned_path on disk, Poseidon keeps it untouched
    spec_owned = _write_spec_and_audit(tmp_path, name="US-955-drift-owned", status="implemented")
    owned_file = tmp_path / "specs" / "US-955-drift-owned.drift.1.md"
    owned_text = (
        drift_report.replace("US-955-drift-stdout", "US-955-drift-owned")
        + "\n<!-- owned -->\n"
    )
    owned_file.write_text(owned_text, encoding="utf-8")
    delegator_owned = Mock()
    delegator_owned.last_artifact_path = owned_file
    delegator_owned.adopted_after_timeout = False
    delegator_owned.execute.return_value = owned_text

    runner_owned = PhaseRunner(console=Console(file=StringIO()), delegator=delegator_owned)
    runner_owned.run("4", "specs/US-955-drift-owned.spec.md", executor="antigravity")
    assert owned_file.read_text(encoding="utf-8") == owned_text
    assert _frontmatter(spec_owned)["status"] == "certified"


# --- T-5 (AC-5): Driver skill & documentation sync + budgets ---


def test_t5_driver_skill_and_docs_document_verify_only_within_budgets() -> None:
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    skill_lines = skill_text.splitlines()
    assert len(skill_lines) <= 250
    fm = yaml.safe_load("\n".join(skill_lines[1 : skill_lines.index("---", 1)]))
    assert len(fm["consumes_commands"]) == 8
    assert "--verify-only" in skill_text
    for detail in VERIFY_ONLY_INVALID_ARG_DETAILS:
        assert detail in skill_text, f"missing detail in SKILL.md: {detail!r}"

    contract = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    assert "--verify-only" in contract

    for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        usage_text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "--verify-only" in usage_text, f"missing --verify-only in {rel}"

    for ctx_name in ("cli.md", "orchestrator.md"):
        ctx_text = (REPO_ROOT / "docs" / "context" / ctx_name).read_text(encoding="utf-8")
        assert len(ctx_text) <= 5500, f"{ctx_name} exceeded 5500 chars: {len(ctx_text)}"
        assert "--verify-only" in ctx_text
        assert "US-055" in ctx_text
