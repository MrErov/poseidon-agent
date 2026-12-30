"""US-050: Audited human-decision commands (approve & observe) tests (T-1..T-5)."""

from __future__ import annotations

import json
import os
import re
import socket
import stat
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from tests.goldfish_fixtures import make_spec, write_audit_report
from typer.testing import CliRunner

import poseidon.utils as poseidon_utils
from poseidon.exceptions import ArtifactSaveError
from poseidon.main import app
from poseidon.spec_state_machine import SpecStateMachine

REPO_ROOT = Path(__file__).resolve().parents[1]
cli = CliRunner()

EXPECTED_DECISION_KEYS = {
    "actor",
    "artifact",
    "blockers",
    "command",
    "detail",
    "error",
    "exit_code",
    "gate",
    "next_action",
    "ok",
    "reason",
    "requires_navigator_approval",
    "schema_version",
    "spec",
    "spec_status",
    "verdict",
}


def _assert_canonical_json(stdout: str) -> dict:
    assert "\x1b" not in stdout, f"ANSI leaked to stdout: {stdout!r}"
    payload = json.loads(stdout)
    expected = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert stdout == expected
    assert set(payload.keys()) == EXPECTED_DECISION_KEYS
    assert payload["schema_version"] == 1
    return payload


def _setup_audited_spec(
    root: Path,
    *,
    name: str = "US-950-demo",
    status: str = "audited",
    with_audit: bool = True,
    with_comment: bool = False,
) -> Path:
    specs_dir = root / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    audit_rel = f"specs/{name}.audit.1.md"
    spec_path = specs_dir / f"{name}.spec.md"
    content = make_spec(
        us_id=name,
        spec_version="0.3.0",
        status=status,
        goldfish_audit=audit_rel if with_audit else "pending",
    )
    if with_comment:
        content = content.replace(
            "status: " + status + "\n",
            "# preserve-this-comment\nstatus: " + status + "\n",
            1,
        )
    spec_path.write_text(content, encoding="utf-8")
    if with_audit:
        write_audit_report(
            root / audit_rel,
            spec_id=name,
            spec_version="0.3.0",
            audit_round=1,
            verdict="audited",
        )
    return spec_path


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    lines = text.splitlines()
    assert lines and lines[0].strip() == "---"
    end_idx = next(i for i, line in enumerate(lines[1:], start=1) if line.strip() == "---")
    fm = yaml.safe_load("\n".join(lines[1:end_idx]))
    body = "\n".join(lines[end_idx + 1 :])
    return fm, body


# --- T-1 (AC-1): poseidon approve (plain, --json, comment preservation, JSONL) ---


def test_t1_approve_transitions_audited_spec_plain_json_and_jsonl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(poseidon_utils, "_LOG_FILE", None)
    monkeypatch.delenv("POSEIDON_LOG_JSON", raising=False)

    # 1. Plain mode with comment preservation and no new frontmatter keys
    spec_plain = _setup_audited_spec(
        tmp_path, name="US-950-plain", status="audited", with_comment=True
    )
    before_keys = set(_parse_frontmatter(spec_plain.read_text(encoding="utf-8"))[0].keys())

    res_plain = cli.invoke(
        app,
        [
            "approve",
            "--spec",
            "specs/US-950-plain.spec.md",
            "--approved-by",
            "Navigator Jane",
            "--reason",
            "Reviewed AC-1..5",
        ],
    )
    assert res_plain.exit_code == 0, res_plain.stderr
    assert res_plain.stderr == ""
    assert (
        res_plain.stdout
        == "Approved specs/US-950-plain.spec.md -> approved (by Navigator Jane)\n"
    )
    after_text = spec_plain.read_text(encoding="utf-8")
    assert "# preserve-this-comment" in after_text
    after_fm, _ = _parse_frontmatter(after_text)
    assert after_fm["status"] == "approved"
    assert set(after_fm.keys()) == before_keys
    assert not (tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl").exists()

    # 2. JSON mode with POSEIDON_LOG_JSON=1 and trimmed reason
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.setattr(poseidon_utils, "_LOG_FILE", None)
    spec_json = _setup_audited_spec(tmp_path, name="US-950-json", status="audited")

    res_json = cli.invoke(
        app,
        [
            "approve",
            "--spec",
            "specs/US-950-json.spec.md",
            "--approved-by",
            "Navigator Jane",
            "--reason",
            "  Ship it  ",
            "--json",
        ],
    )
    assert res_json.exit_code == 0, res_json.stderr
    assert res_json.stderr == ""
    payload = _assert_canonical_json(res_json.stdout)
    assert payload == {
        "actor": "Navigator Jane",
        "artifact": None,
        "blockers": [],
        "command": "approve",
        "detail": None,
        "error": None,
        "exit_code": 0,
        "gate": "pass",
        "next_action": "run:2",
        "ok": True,
        "reason": "Ship it",
        "requires_navigator_approval": False,
        "schema_version": 1,
        "spec": "specs/US-950-json.spec.md",
        "spec_status": "approved",
        "verdict": None,
    }
    assert SpecStateMachine().read_status(spec_json).value == "approved"

    log_path = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    assert log_path.is_file()
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    approval_events = [e for e in events if e.get("event") == "human_approval"]
    assert len(approval_events) == 1
    assert approval_events[0]["spec"] == "specs/US-950-json.spec.md"
    assert approval_events[0]["approved_by"] == "Navigator Jane"
    assert approval_events[0]["reason"] == "Ship it"
    assert approval_events[0]["spec_status"] == "approved"


# --- T-2 (AC-2): poseidon observe (verdicts, normalization, overwrite, JSONL) ---


def test_t2_observe_verdicts_overwrite_frontmatter_status_and_jsonl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.setattr(poseidon_utils, "_LOG_FILE", None)

    # 1. implemented spec (with Section 6 ODD) + mixed-case "failed" + YAML-special actor
    spec_impl = _setup_audited_spec(tmp_path, name="US-950-obs", status="implemented")
    spec_impl.write_text(
        spec_impl.read_text(encoding="utf-8").replace(
            "## 7. [M]",
            "## 6. [O] Observation Notes\n\n- Manual verification required.\n\n## 7. [M]",
            1,
        ),
        encoding="utf-8",
    )
    before_keys = set(_parse_frontmatter(spec_impl.read_text(encoding="utf-8"))[0].keys())

    res_fail = cli.invoke(
        app,
        [
            "observe",
            "--spec",
            "specs/US-950-obs.spec.md",
            "--verdict",
            "  FaIlEd  ",
            "--observed-by",
            "Nav: Jane #1",
            "--json",
        ],
    )
    assert res_fail.exit_code == 0, res_fail.stderr
    assert res_fail.stderr == ""
    p_fail = _assert_canonical_json(res_fail.stdout)
    assert p_fail == {
        "actor": "Nav: Jane #1",
        "artifact": "specs/US-950-obs.observation.md",
        "blockers": [],
        "command": "observe",
        "detail": None,
        "error": None,
        "exit_code": 0,
        "gate": "pass",
        "next_action": "run:3",
        "ok": True,
        "reason": None,
        "requires_navigator_approval": False,
        "schema_version": 1,
        "spec": "specs/US-950-obs.spec.md",
        "spec_status": "implemented",
        "verdict": "failed",
    }
    assert SpecStateMachine().read_status(spec_impl).value == "implemented"

    obs_path = tmp_path / "specs" / "US-950-obs.observation.md"
    assert obs_path.is_file()
    obs_fm, obs_body = _parse_frontmatter(obs_path.read_text(encoding="utf-8"))
    assert obs_fm["phase"] == "odd"
    assert obs_fm["spec_id"] == "US-950-obs"
    assert obs_fm["spec_version"] == "0.3.0"
    assert obs_fm["verdict"] == "failed"
    assert obs_fm["effective_verdict"] == "failed"
    assert obs_fm["observed_by"] == "Nav: Jane #1"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(obs_fm["observed_at"]))
    assert "# ODD Observation: US-950-obs" in obs_body
    assert "## Verdict" in obs_body
    assert "**failed**" in obs_body
    assert "## Notes" in obs_body
    assert "None." in obs_body

    # 2. approved spec + blocked verdict (plain mode, then --json overwrite)
    spec_app = _setup_audited_spec(tmp_path, name="US-950-app", status="approved")
    res_plain = cli.invoke(
        app,
        [
            "observe",
            "--spec",
            "specs/US-950-app.spec.md",
            "--verdict",
            "blocked",
            "--observed-by",
            "Navigator",
            "--notes",
            "  Waiting on staging  ",
        ],
    )
    assert res_plain.exit_code == 0, res_plain.stderr
    assert res_plain.stderr == ""
    assert (
        res_plain.stdout
        == "Observed specs/US-950-app.spec.md -> approved "
        "(verdict=blocked, artifact=specs/US-950-app.observation.md, by Navigator)\n"
    )
    assert SpecStateMachine().read_status(spec_app).value == "approved"

    res_app_json = cli.invoke(
        app,
        [
            "observe",
            "--spec",
            "specs/US-950-app.spec.md",
            "--verdict",
            "BLOCKED",
            "--observed-by",
            "Navigator",
            "--notes",
            "Still blocked",
            "--json",
        ],
    )
    assert res_app_json.exit_code == 0, res_app_json.stderr
    assert res_app_json.stderr == ""
    p_blocked = _assert_canonical_json(res_app_json.stdout)
    assert p_blocked["spec_status"] == "approved"
    assert p_blocked["next_action"] == "run:2"
    assert p_blocked["gate"] == "pass"
    assert p_blocked["requires_navigator_approval"] is False
    assert p_blocked["verdict"] == "blocked"
    assert p_blocked["reason"] == "Still blocked"

    # 3. Repeat overwrite on implemented spec with verdict=approved -> status: observed
    res_ok = cli.invoke(
        app,
        [
            "observe",
            "--spec",
            "specs/US-950-obs.spec.md",
            "--verdict",
            "Approved",
            "--observed-by",
            "Navigator",
            "--notes",
            "  Smoke passed  ",
            "--json",
        ],
    )
    assert res_ok.exit_code == 0, res_ok.stderr
    assert res_ok.stderr == ""
    p_ok = _assert_canonical_json(res_ok.stdout)
    assert p_ok["spec_status"] == "observed"
    assert p_ok["verdict"] == "approved"
    assert p_ok["next_action"] == "run:4"
    assert p_ok["gate"] == "pass"
    assert p_ok["requires_navigator_approval"] is False
    assert p_ok["reason"] == "Smoke passed"
    assert SpecStateMachine().read_status(spec_impl).value == "observed"
    after_keys = set(_parse_frontmatter(spec_impl.read_text(encoding="utf-8"))[0].keys())
    assert after_keys == before_keys

    obs_fm2, obs_body2 = _parse_frontmatter(obs_path.read_text(encoding="utf-8"))
    assert obs_fm2["verdict"] == "approved"
    assert obs_fm2["effective_verdict"] == "approved"
    assert "**approved**" in obs_body2
    assert "Smoke passed" in obs_body2

    log_path = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    obs_events = [e for e in events if e.get("event") == "human_observation"]
    assert len(obs_events) == 4
    assert obs_events[-1]["spec"] == "specs/US-950-obs.spec.md"
    assert obs_events[-1]["observed_by"] == "Navigator"
    assert obs_events[-1]["verdict"] == "approved"
    assert obs_events[-1]["artifact"] == "specs/US-950-obs.observation.md"
    assert obs_events[-1]["notes"] == "Smoke passed"
    assert obs_events[-1]["spec_status"] == "observed"


# --- T-3 (AC-3): validation, confinement, gates, symlinks, and rollback ---


def test_t3_validation_confinement_gates_symlinks_and_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(poseidon_utils, "_LOG_FILE", None)
    spec_aud = _setup_audited_spec(tmp_path, name="US-950-err", status="audited")
    spec_impl = _setup_audited_spec(tmp_path, name="US-950-err-obs", status="implemented")

    def _assert_err(
        args: list[str], *, exit_code: int, error: str, detail: str | None = None
    ) -> dict:
        res = cli.invoke(app, args)
        assert res.exit_code == exit_code, f"args={args} stderr={res.stderr} stdout={res.stdout}"
        assert res.stderr == ""
        payload = _assert_canonical_json(res.stdout)
        assert payload["ok"] is False
        assert payload["exit_code"] == exit_code
        assert payload["error"] == error
        assert payload["actor"] is None
        assert payload["reason"] is None
        assert payload["spec"] is None
        assert payload["spec_status"] is None
        assert payload["artifact"] is None
        assert payload["verdict"] is None
        assert payload["gate"] == "blocked"
        assert payload["next_action"] == "none"
        assert payload["blockers"] == []
        assert payload["requires_navigator_approval"] is False
        if detail is not None:
            assert payload["detail"] == detail
        else:
            assert isinstance(payload["detail"], str) and payload["detail"]
        return payload

    # Raw leading/trailing control chars and blank actors
    for bad_actor in ("\nNav", "Nav\r", "Nav\x00", "\r\nNav"):
        _assert_err(
            ["approve", "--spec", "specs/US-950-err.spec.md", "--approved-by", bad_actor, "--json"],
            exit_code=2,
            error="invalid-arguments",
            detail="--approved-by contains invalid characters",
        )
        _assert_err(
            [
                "observe",
                "--spec",
                "specs/US-950-err-obs.spec.md",
                "--verdict",
                "approved",
                "--observed-by",
                bad_actor,
                "--json",
            ],
            exit_code=2,
            error="invalid-arguments",
            detail="--observed-by contains invalid characters",
        )

    _assert_err(
        ["approve", "--spec", "specs/US-950-err.spec.md", "--approved-by", "   ", "--json"],
        exit_code=2,
        error="invalid-arguments",
        detail="--approved-by must not be blank",
    )
    _assert_err(
        [
            "observe",
            "--spec",
            "specs/US-950-err-obs.spec.md",
            "--verdict",
            "approved",
            "--observed-by",
            "   ",
            "--json",
        ],
        exit_code=2,
        error="invalid-arguments",
        detail="--observed-by must not be blank",
    )
    _assert_err(
        [
            "approve",
            "--spec",
            "specs/US-950-err.spec.md",
            "--approved-by",
            "Nav",
            "--reason",
            "   ",
            "--json",
        ],
        exit_code=2,
        error="invalid-arguments",
        detail="--reason must not be blank",
    )
    _assert_err(
        [
            "observe",
            "--spec",
            "specs/US-950-err-obs.spec.md",
            "--verdict",
            "approved",
            "--observed-by",
            "Nav",
            "--notes",
            "   ",
            "--json",
        ],
        exit_code=2,
        error="invalid-arguments",
        detail="--notes must not be blank",
    )
    _assert_err(
        [
            "observe",
            "--spec",
            "specs/US-950-err-obs.spec.md",
            "--verdict",
            "maybe",
            "--observed-by",
            "Nav",
            "--json",
        ],
        exit_code=2,
        error="invalid-arguments",
        detail="--verdict must be one of: approved, failed, blocked",
    )

    # Outside workspace and missing spec
    _assert_err(
        ["approve", "--spec", "../outside.spec.md", "--approved-by", "Nav", "--json"],
        exit_code=2,
        error="spec-outside-workspace",
        detail="spec path is outside workspace",
    )
    _assert_err(
        ["approve", "--spec", "specs/does-not-exist.spec.md", "--approved-by", "Nav", "--json"],
        exit_code=2,
        error="spec-not-found",
        detail="spec not found or not a regular file",
    )

    # Plain mode error prints to stderr with exit 2
    res_plain_err = cli.invoke(
        app,
        ["approve", "--spec", "specs/does-not-exist.spec.md", "--approved-by", "Nav"],
    )
    assert res_plain_err.exit_code == 2
    assert res_plain_err.stdout == ""
    assert "spec not found" in res_plain_err.stderr

    # Native Click/Typer omitted required option exits 2 on stderr
    res_missing_opt = cli.invoke(app, ["approve", "--spec", "specs/US-950-err.spec.md"])
    assert res_missing_opt.exit_code == 2
    assert res_missing_opt.stderr != ""

    # Wrong current statuses
    for bad_status in ("draft", "approved", "implemented", "observed", "certified"):
        s = _setup_audited_spec(tmp_path, name=f"US-950-st-{bad_status}", status=bad_status)
        before = s.read_text(encoding="utf-8")
        _assert_err(
            ["approve", "--spec", f"specs/{s.name}", "--approved-by", "Nav", "--json"],
            exit_code=1,
            error="illegal-transition",
        )
        assert s.read_text(encoding="utf-8") == before

    for bad_status in ("draft", "audited", "observed", "certified"):
        s = _setup_audited_spec(tmp_path, name=f"US-950-obs-st-{bad_status}", status=bad_status)
        before = s.read_text(encoding="utf-8")
        _assert_err(
            [
                "observe",
                "--spec",
                f"specs/{s.name}",
                "--verdict",
                "approved",
                "--observed-by",
                "Nav",
                "--json",
            ],
            exit_code=1,
            error="illegal-transition",
        )
        assert s.read_text(encoding="utf-8") == before
        assert not (tmp_path / "specs" / f"US-950-obs-st-{bad_status}.observation.md").exists()

    # Missing/invalid audit evidence -> gate-blocked
    spec_no_audit = _setup_audited_spec(
        tmp_path, name="US-950-no-audit", status="audited", with_audit=False
    )
    before_no_audit = spec_no_audit.read_text(encoding="utf-8")
    _assert_err(
        ["approve", "--spec", "specs/US-950-no-audit.spec.md", "--approved-by", "Nav", "--json"],
        exit_code=1,
        error="gate-blocked",
    )
    assert spec_no_audit.read_text(encoding="utf-8") == before_no_audit

    # Symlinked specs/ directory and symlinked observation target -> artifact-save-failed
    # Place spec & audit under custom/ so verify_audit_evidence passes and observe_spec's
    # specs/ directory lstat guard is exercised directly.
    custom_dir = tmp_path / "custom"
    custom_dir.mkdir(parents=True, exist_ok=True)
    custom_spec = custom_dir / "US-950-symdir.spec.md"
    custom_audit_rel = "custom/US-950-symdir.audit.1.md"
    custom_spec.write_text(
        make_spec(
            us_id="US-950-symdir",
            spec_version="0.3.0",
            status="implemented",
            goldfish_audit=custom_audit_rel,
        ),
        encoding="utf-8",
    )
    write_audit_report(
        tmp_path / custom_audit_rel,
        spec_id="US-950-symdir",
        spec_version="0.3.0",
        audit_round=1,
        verdict="audited",
    )

    real_lstat = os.lstat
    specs_dir_norms = {
        os.path.normcase(os.path.abspath(str(tmp_path / "specs"))),
        os.path.normcase(os.path.abspath(str((tmp_path / "specs").resolve()))),
    }
    obs_target_resolved = (tmp_path / "specs" / "US-950-err-obs.observation.md").resolve()

    class _FakeSymlinkStat:
        st_mode = stat.S_IFLNK | 0o777

    def _lstat_symlink_dir(path, *args, **kwargs):
        if os.path.normcase(os.path.abspath(str(path))) in specs_dir_norms:
            return _FakeSymlinkStat()
        return real_lstat(path, *args, **kwargs)

    with patch("os.lstat", side_effect=_lstat_symlink_dir):
        _assert_err(
            [
                "observe",
                "--spec",
                "custom/US-950-symdir.spec.md",
                "--verdict",
                "approved",
                "--observed-by",
                "Nav",
                "--json",
            ],
            exit_code=1,
            error="artifact-save-failed",
        )
    assert not (tmp_path / "specs" / "US-950-symdir.observation.md").exists()

    def _lstat_symlink_target(path, *args, **kwargs):
        if Path(path) == tmp_path / "specs" / "US-950-err-obs.observation.md":
            return _FakeSymlinkStat()
        return real_lstat(path, *args, **kwargs)

    with patch("os.lstat", side_effect=_lstat_symlink_target):
        _assert_err(
            [
                "observe",
                "--spec",
                "specs/US-950-err-obs.spec.md",
                "--verdict",
                "approved",
                "--observed-by",
                "Nav",
                "--json",
            ],
            exit_code=1,
            error="artifact-save-failed",
        )
    assert not obs_target_resolved.exists()

    # Rollback when transition() raises ArtifactSaveError: Case A (new file unlinked)
    with patch.object(
        SpecStateMachine,
        "transition",
        side_effect=ArtifactSaveError("disk full during spec transition"),
    ):
        _assert_err(
            [
                "observe",
                "--spec",
                "specs/US-950-err-obs.spec.md",
                "--verdict",
                "approved",
                "--observed-by",
                "Nav",
                "--json",
            ],
            exit_code=1,
            error="artifact-save-failed",
        )
    assert not obs_target_resolved.exists()

    # Rollback when transition() raises ArtifactSaveError: Case B (existing bytes restored)
    original_bytes = b"ORIGINAL OBSERVATION CONTENT\n"
    obs_target_resolved.write_bytes(original_bytes)
    with patch.object(
        SpecStateMachine,
        "transition",
        side_effect=ArtifactSaveError("disk full on overwrite"),
    ):
        _assert_err(
            [
                "observe",
                "--spec",
                "specs/US-950-err-obs.spec.md",
                "--verdict",
                "approved",
                "--observed-by",
                "Nav",
                "--json",
            ],
            exit_code=1,
            error="artifact-save-failed",
        )
    assert obs_target_resolved.read_bytes() == original_bytes
    assert SpecStateMachine().read_status(spec_aud).value == "audited"
    assert SpecStateMachine().read_status(spec_impl).value == "implemented"


# --- T-4 (AC-4): import isolation, _configure_utf8_output, zero questionary/network/subprocess ---


def test_t4_import_isolation_utf8_and_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Clean subprocess import isolation (matching test_status.py / test_run_json.py)
    source = REPO_ROOT / "src" / "poseidon"
    probe = (
        "import sys, types\n"
        f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
        "sys.modules['poseidon'] = pkg\n"
        "import poseidon.human_decisions\n"
        "bad = [name for name in sys.modules if name == 'poseidon.core' "
        "or name == 'litellm' or name.startswith('opentelemetry')]\n"
        "assert not bad, f'forbidden imports: {bad}'\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    # 2. approve and observe call _configure_utf8_output, never questionary/network/subprocess
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(poseidon_utils, "_LOG_FILE", None)
    _setup_audited_spec(tmp_path, name="US-950-iso", status="audited")

    utf8_calls: list[bool] = []
    with (
        patch("poseidon.main._configure_utf8_output", side_effect=lambda: utf8_calls.append(True)),
        patch("poseidon.main.questionary.select", side_effect=AssertionError("no questionary")),
        patch("poseidon.main.questionary.text", side_effect=AssertionError("no questionary")),
        patch.object(socket, "create_connection", side_effect=AssertionError("no network")),
        patch.object(subprocess, "run", side_effect=AssertionError("no subprocess")),
        patch.object(subprocess, "Popen", side_effect=AssertionError("no subprocess")),
    ):
        r1 = cli.invoke(
            app,
            ["approve", "--spec", "specs/US-950-iso.spec.md", "--approved-by", "Nav", "--json"],
        )
        assert r1.exit_code == 0, r1.stderr
        r2 = cli.invoke(
            app,
            [
                "observe",
                "--spec",
                "specs/US-950-iso.spec.md",
                "--verdict",
                "approved",
                "--observed-by",
                "Nav",
                "--json",
            ],
        )
        assert r2.exit_code == 0, r2.stderr
    assert len(utf8_calls) == 2


# --- T-5 (AC-5): template & documentation contracts ---


def test_t5_template_and_documentation_contracts() -> None:
    tpl_path = REPO_ROOT / "templates" / "observation-report.template.md"
    assert tpl_path.is_file(), "missing templates/observation-report.template.md"
    tpl_text = tpl_path.read_text(encoding="utf-8")
    for token in (
        "phase: odd",
        "spec_id",
        "spec_version",
        "verdict",
        "effective_verdict",
        "observed_by",
        "observed_at",
        "# ODD Observation:",
        "## Verdict",
        "## Notes",
    ):
        assert token in tpl_text, f"{token!r} missing from observation-report.template.md"

    contract = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    assert "No CLI `approve` command exists today" not in contract
    for token in (
        "poseidon approve",
        "poseidon observe",
        "invalid-arguments",
        "spec-outside-workspace",
        "spec-not-found",
        "gate-blocked",
        "illegal-transition",
        "artifact-save-failed",
        "schema_version",
    ):
        assert token in contract, f"{token!r} missing from docs/harness-contract.md"

    skill_text = (
        REPO_ROOT / "skills" / "poseidon-harness-driver" / "SKILL.md"
    ).read_text(encoding="utf-8")
    sec4 = skill_text.split("## 4.", 1)[1].split("## 5.", 1)[0]
    assert "poseidon approve" in sec4
    assert "poseidon observe" in sec4

    for usage_rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        usage_text = (REPO_ROOT / usage_rel).read_text(encoding="utf-8")
        assert "poseidon approve" in usage_text, f"poseidon approve missing from {usage_rel}"
        assert "poseidon observe" in usage_text, f"poseidon observe missing from {usage_rel}"

    cli_ctx = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert len(cli_ctx) <= 5500, f"docs/context/cli.md exceeds 5500 chars ({len(cli_ctx)})"
    for token in ("approve", "observe", "US-050"):
        assert token in cli_ctx, f"{token!r} missing from docs/context/cli.md"
