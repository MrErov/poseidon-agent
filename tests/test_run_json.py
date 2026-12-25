"""US-047: poseidon run --json canonical schema-v1 harness contract tests (T-1..T-6)."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from tests.goldfish_fixtures import make_report, make_spec, write_audit_report
from typer.testing import CliRunner

import poseidon.provision as provision
from poseidon.core import PhaseRunner
from poseidon.exceptions import (
    ArtifactSaveError,
    ArtifactValidationError,
    CompletionError,
    ConfigError,
    ConfigValidationError,
    DelegationError,
    GateError,
    IllegalTransitionError,
    InputValidationError,
    PolicyViolationError,
    ScopeViolationError,
    TestEvidenceError,
)
from poseidon.main import app
from poseidon.status import collect_spec_info, spec_status_entry

cli = CliRunner()
REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_KEYS = {
    "artifacts",
    "blockers",
    "detail",
    "duration_seconds",
    "error",
    "executor",
    "exit_code",
    "gate",
    "model",
    "next_action",
    "ok",
    "phase",
    "requires_navigator_approval",
    "run_id",
    "schema_version",
    "spec",
    "spec_status",
    "usage",
    "verdict",
}


def _assert_canonical_json(stdout: str) -> dict:
    assert "\x1b" not in stdout, f"ANSI escape leaked into stdout: {stdout!r}"
    payload = json.loads(stdout)
    expected = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert stdout == expected
    assert set(payload.keys()) == EXPECTED_KEYS
    assert payload["schema_version"] == 1
    assert isinstance(payload["duration_seconds"], (int, float))
    assert not isinstance(payload["duration_seconds"], bool)
    assert payload["duration_seconds"] >= 0.0
    return payload


def _api_response(
    content: str,
    *,
    prompt_tokens: int | None = 120,
    completion_tokens: int | None = 45,
    cost_usd: float | None = 0.0012,
) -> SimpleNamespace:
    usage = {}
    if prompt_tokens is not None:
        usage["prompt_tokens"] = prompt_tokens
    if completion_tokens is not None:
        usage["completion_tokens"] = completion_tokens
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=usage or None,
        response_cost=cost_usd,
    )


def _write_minimal_config(root: Path, executor: str = "api") -> None:
    (root / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  architect:\n"
        f"    executor: {executor}\n"
        "  tester:\n"
        f"    executor: {executor}\n",
        encoding="utf-8",
    )


def _write_spec(
    root: Path,
    *,
    name: str = "US-047-demo",
    status: str = "draft",
    goldfish_audit: str = "pending",
    drift_report: str = "pending",
) -> Path:
    specs_dir = root / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    spec = specs_dir / f"{name}.spec.md"
    spec.write_text(
        make_spec(
            us_id=name,
            spec_version="0.1.0",
            status=status,
            goldfish_audit=goldfish_audit,
            drift_report=drift_report,
        ),
        encoding="utf-8",
    )
    return spec


def _write_valid_audited_spec(
    root: Path,
    *,
    name: str = "US-047-demo",
    status: str = "audited",
) -> Path:
    audit_rel = f"specs/{name}.audit.1.md"
    spec = _write_spec(root, name=name, status=status, goldfish_audit=audit_rel)
    write_audit_report(
        root / audit_rel,
        spec_id=name,
        spec_version="0.1.0",
        audit_round=1,
        audited_at="2020-01-02",
    )
    return spec


# --- T-1 (AC-1): non-interactive guard & stdout/stderr purity ----------------


def test_t1_precheck_invalid_arguments_and_zero_questionary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    # Put broken config.yaml to prove pre-check runs BEFORE ConfigManager / load_dotenv
    (tmp_path / "config.yaml").write_text("invalid: [yaml\n", encoding="utf-8")
    load_dotenv_called = Mock(side_effect=AssertionError("load_dotenv must not run"))
    monkeypatch.setattr("poseidon.main.load_dotenv", load_dotenv_called)
    for fn in ("select", "confirm", "text"):
        monkeypatch.setattr(
            f"poseidon.main.questionary.{fn}",
            lambda *a, **kw: (_ for _ in ()).throw(AssertionError("questionary called")),
        )

    # 1) --json with -i/--interactive
    r_inter = cli.invoke(app, ["run", "--phase", "0", "-i", "--json"])
    assert r_inter.exit_code == 2
    assert r_inter.stderr == ""
    p_inter = _assert_canonical_json(r_inter.stdout)
    assert p_inter["ok"] is False
    assert p_inter["exit_code"] == 2
    assert p_inter["error"] == "invalid-arguments"
    assert p_inter["detail"] == "--json cannot be combined with --interactive"
    assert p_inter["gate"] == "blocked"
    assert p_inter["run_id"] is None
    assert p_inter["duration_seconds"] == 0.0
    assert p_inter["executor"] is None
    assert p_inter["model"] is None
    assert p_inter["artifacts"] == []

    # 2) --json without --phase (even when --resume is given!)
    for args in (
        ["run", "--json"],
        ["run", "--json", "--phase", "   "],
        ["run", "--json", "--resume", "t19", "--model", "raw/model"],
    ):
        res = cli.invoke(app, args)
        assert res.exit_code == 2, res.stdout
        assert res.stderr == ""
        payload = _assert_canonical_json(res.stdout)
        assert payload["ok"] is False
        assert payload["exit_code"] == 2
        assert payload["error"] == "invalid-arguments"
        assert payload["detail"] == "--json requires --phase"
        assert payload["phase"] is None
        assert payload["executor"] is None
        assert payload["model"] is None
        assert payload["run_id"] is None
        assert payload["duration_seconds"] == 0.0

    # 3) --json with invalid CLI --executor
    r_exec = cli.invoke(
        app,
        ["run", "--phase", "1a", "--executor", "bogus-cli", "--model", "raw/m", "--json"],
    )
    assert r_exec.exit_code == 2
    assert r_exec.stderr == ""
    p_exec = _assert_canonical_json(r_exec.stdout)
    assert p_exec["ok"] is False
    assert p_exec["exit_code"] == 2
    assert p_exec["error"] == "invalid-arguments"
    assert p_exec["detail"] == "invalid --executor value"
    assert p_exec["phase"] == "1a"
    assert p_exec["executor"] is None
    assert p_exec["model"] is None
    load_dotenv_called.assert_not_called()


def test_t1_stdout_pure_json_and_rich_markdown_routed_to_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "api")
    spec = _write_spec(tmp_path, name="US-047-t1", status="draft")
    report = make_report(spec_id="US-047-t1", spec_version="0.1.0", audit_round=1)

    with patch("poseidon.core.litellm.completion", return_value=_api_response(report)):
        # Omit --spec so auto-detection prints Rich notice -> must go to stderr!
        res = cli.invoke(
            app, ["run", "--phase", "1b", "--model", "test/model", "--json"]
        )

    assert res.exit_code == 0, res.stderr
    payload = _assert_canonical_json(res.stdout)
    assert payload["ok"] is True
    assert payload["phase"] == "1b"
    assert payload["spec"] == f"specs/{spec.name}"
    assert "Auto-detected spec" in res.stderr
    assert "Isolating memory for Goldfish" in res.stderr
    assert "Auto-detected spec" not in res.stdout


def test_t1_local_cli_and_herdr_normal_route_output_to_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "claude-code")

    with patch("poseidon.delegator.LocalCLIDelegator.execute", return_value="## Context map"):
        r_local = cli.invoke(app, ["run", "--phase", "0", "--json"])
    assert r_local.exit_code == 0, r_local.stderr
    p_local = _assert_canonical_json(r_local.stdout)
    assert p_local["ok"] is True
    assert p_local["executor"] == "claude-code"
    assert p_local["phase"] == "0"
    assert p_local["usage"] is None
    assert "Context map" in r_local.stderr
    assert "Context map" not in r_local.stdout

    # Normal Herdr execution assigns stderr console without changing from_settings kwargs
    fake_herdr = Mock()
    fake_herdr.console = None
    fake_herdr.last_artifact_path = None
    fake_herdr.execute.return_value = "## Herdr context"
    with patch("poseidon.main.HerdrDelegator.from_settings", return_value=fake_herdr) as fs:
        r_herdr = cli.invoke(
            app, ["run", "--phase", "0", "--executor", "herdr", "--json"]
        )
    assert r_herdr.exit_code == 0, r_herdr.stderr
    p_herdr = _assert_canonical_json(r_herdr.stdout)
    assert p_herdr["ok"] is True
    assert p_herdr["executor"] == "herdr"
    assert fake_herdr.console is not None
    assert fake_herdr.console.stderr is True
    assert "console" not in fs.call_args.kwargs


# --- T-2 (AC-2): success payloads, verdicts, aliases, artifacts, resumes -----


def test_t2_phase_alias_custom_phase_and_phase_0_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.run_output import canonical_phase_for_output

    for raw, expected in (
        ("0", "0"),
        ("00-context-bootstrap", "0"),
        ("spec", "1a"),
        ("01-sdd-spec-writer", "1a"),
        ("goldfish", "1b"),
        ("02-egm-goldfish-audit", "1b"),
        ("2", "2"),
        ("tdd", "2"),
        ("03-tdd-cycle", "2"),
        ("odd", "3"),
        ("04-odd-vertical-slice", "3"),
        ("drift", "4"),
        ("05-drift-control", "4"),
        ("99-custom", "99-custom"),
        ("  ", None),
        (None, None),
    ):
        assert canonical_phase_for_output(raw) == expected
        if raw and raw.strip():
            assert canonical_phase_for_output(raw) == PhaseRunner._canonical_phase_id(raw)

    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "api")

    # Phase 0 spec-less defaults
    with patch("poseidon.core.litellm.completion", return_value=_api_response("# Context")):
        r0 = cli.invoke(app, ["run", "--phase", "0", "--model", "m", "--json"])
    assert r0.exit_code == 0, r0.stderr
    p0 = _assert_canonical_json(r0.stdout)
    assert p0["ok"] is True
    assert p0["exit_code"] == 0
    assert p0["phase"] == "0"
    assert p0["spec"] is None
    assert p0["spec_status"] is None
    assert p0["verdict"] is None
    assert p0["gate"] == "pass"
    assert p0["next_action"] == "none"
    assert p0["blockers"] == []
    assert p0["requires_navigator_approval"] is False
    assert p0["artifacts"] == []
    assert p0["run_id"] is not None
    assert p0["usage"] == {
        "prompt_tokens": 120,
        "completion_tokens": 45,
        "cost_usd": 0.0012,
    }

    # Phase 1a via alias --phase spec -> phase "1a", saved spec in spec & artifacts
    new_spec_text = make_spec(us_id="US-047-NEW", status="draft", goldfish_audit="pending")
    with patch(
        "poseidon.core.litellm.completion", return_value=_api_response(new_spec_text)
    ):
        r1a = cli.invoke(
            app,
            ["run", "--phase", "spec", "--spec", "specs/US-047-NEW.md", "--model", "m", "--json"],
        )
    assert r1a.exit_code == 0, r1a.stderr
    p1a = _assert_canonical_json(r1a.stdout)
    assert p1a["phase"] == "1a"
    assert p1a["spec"] == "specs/US-047-NEW.spec.md"
    assert p1a["artifacts"] == ["specs/US-047-NEW.spec.md"]
    assert p1a["spec_status"] == "draft"
    assert p1a["verdict"] is None
    assert p1a["gate"] == "pass"
    assert p1a["next_action"] == "run:1b"
    assert p1a["blockers"] == []
    assert p1a["requires_navigator_approval"] is False

    # Custom phase
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir(exist_ok=True)
    (skills_dir / "99-custom.md").write_text("Custom instructions", encoding="utf-8")
    with patch("poseidon.core.litellm.completion", return_value=_api_response("Custom out")):
        rc = cli.invoke(app, ["run", "--phase", "99-custom", "--model", "m", "--json"])
    assert rc.exit_code == 0, rc.stderr
    pc = _assert_canonical_json(rc.stdout)
    assert pc["phase"] == "99-custom"
    assert pc["verdict"] is None


def test_t2_goldfish_audited_rejected_effective_verdict_and_round_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "api")
    spec = _write_spec(tmp_path, name="US-047-gf", status="draft")

    # Round 1 rejected -> ok: true, exit_code: 0, verdict: "rejected", status still draft
    rej1 = make_report(
        spec_id="US-047-gf", spec_version="0.1.0", audit_round=1, verdict="rejected"
    )
    with patch("poseidon.core.litellm.completion", return_value=_api_response(rej1)):
        r1 = cli.invoke(
            app, ["run", "--phase", "1b", "--spec", str(spec), "--model", "m", "--json"]
        )
    assert r1.exit_code == 0, r1.stderr
    p1 = _assert_canonical_json(r1.stdout)
    assert p1["ok"] is True
    assert p1["exit_code"] == 0
    assert p1["verdict"] == "rejected"
    assert p1["spec_status"] == "draft"
    assert p1["next_action"] == "run:1b"
    assert p1["gate"] == "pass"
    assert p1["blockers"] == []
    assert p1["artifacts"] == ["specs/US-047-gf.audit.1.md"]

    # Round 2 and Round 3 rejected -> hits round-3 limit -> gate: blocked, audit-limit-reached
    for rnd in (2, 3):
        rep = make_report(
            spec_id="US-047-gf", spec_version="0.1.0", audit_round=rnd, verdict="rejected"
        )
        with patch("poseidon.core.litellm.completion", return_value=_api_response(rep)):
            rr = cli.invoke(
                app, ["run", "--phase", "1b", "--spec", str(spec), "--model", "m", "--json"]
            )
        assert rr.exit_code == 0, rr.stderr
        pr = _assert_canonical_json(rr.stdout)
    assert pr["verdict"] == "rejected"
    assert pr["blockers"] == ["audit-limit-reached"]
    assert pr["gate"] == "blocked"
    assert pr["requires_navigator_approval"] is True

    # Override with verdict: rejected but effective_verdict: audited -> reports "audited"
    override_spec = _write_spec(tmp_path, name="US-047-ov", status="draft")
    ov_report = make_report(
        spec_id="US-047-ov",
        spec_version="0.1.0",
        audit_round=1,
        verdict="rejected",
        effective_verdict="audited",
    )
    with patch("poseidon.core.litellm.completion", return_value=_api_response(ov_report)):
        rov = cli.invoke(
            app,
            ["run", "--phase", "1b", "--spec", str(override_spec), "--model", "m", "--json"],
        )
    assert rov.exit_code == 0, rov.stderr
    pov = _assert_canonical_json(rov.stdout)
    assert pov["verdict"] == "audited"
    assert pov["spec_status"] == "audited"
    assert pov["next_action"] == "run:2"
    assert pov["gate"] == "pass"
    assert pov["requires_navigator_approval"] is True
    expected_entry = spec_status_entry(collect_spec_info(override_spec, tmp_path.resolve()))
    assert pov["gate"] == expected_entry["gate"]
    assert pov["next_action"] == expected_entry["next_action"]
    assert pov["blockers"] == expected_entry["blockers"]
    assert pov["requires_navigator_approval"] == expected_entry["requires_navigator_approval"]


def test_t2_phase_2_tdd_phase_3_odd_and_phase_4_drift_verdicts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "api")
    spec = _write_valid_audited_spec(tmp_path, name="US-047-flow", status="audited")

    tdd_md = (
        "---\nphase: tdd\ntest_plan: verify\ntests:\n"
        "  - name: t1\n    path: tests/t.py\npassed: true\n"
        "timestamp: '2026-12-25T00:00:00Z'\n---\n# TDD\n"
    )
    # Phase 2 without tdd_evidence
    with patch("poseidon.core.litellm.completion", return_value=_api_response(tdd_md)):
        r2 = cli.invoke(
            app, ["run", "--phase", "2", "--spec", str(spec), "--model", "m", "--json"]
        )
    assert r2.exit_code == 0, r2.stderr
    p2 = _assert_canonical_json(r2.stdout)
    assert p2["phase"] == "2"
    assert p2["spec_status"] == "implemented"
    assert p2["verdict"] is None
    assert p2["next_action"] == "run:3"
    assert p2["artifacts"] == ["specs/US-047-flow.tdd.1.md"]

    # Phase 2 WITH evidence_mode: warn + passing test_command -> includes tdd evidence JSON
    (tmp_path / "config.yaml").write_text(
        "version: 2\ndefault_role: tester\nevidence_mode: warn\n"
        "roles:\n  tester:\n    executor: api\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "t.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    with patch("poseidon.core.litellm.completion", return_value=_api_response(tdd_md)):
        r2_ev = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                str(spec),
                "--model",
                "m",
                "--test-command",
                f"{sys.executable} -c pass",
                "--json",
            ],
        )
    assert r2_ev.exit_code == 0, r2_ev.stderr
    p2_ev = _assert_canonical_json(r2_ev.stdout)
    assert p2_ev["artifacts"] == [
        "specs/US-047-flow.tdd.2.evidence.json",
        "specs/US-047-flow.tdd.2.md",
    ]

    # Phase 3 (odd) approved -> status observed, verdict "approved"
    obs_md = "---\nphase: odd\nverdict: approved\neffective_verdict: approved\n---\n# Obs\n"
    with patch("poseidon.core.litellm.completion", return_value=_api_response(obs_md)):
        r3 = cli.invoke(
            app, ["run", "--phase", "3", "--spec", str(spec), "--model", "m", "--json"]
        )
    assert r3.exit_code == 0, r3.stderr
    p3 = _assert_canonical_json(r3.stdout)
    assert p3["phase"] == "3"
    assert p3["verdict"] == "approved"
    assert p3["spec_status"] == "observed"
    assert p3["next_action"] == "run:4"
    assert p3["artifacts"] == ["specs/US-047-flow.observation.md"]

    # Phase 4 drift: observation-blocked, drifted, drifted-accepted, no-drift all ok:true exit 0
    for verdict, expected_status, expected_next in (
        ("observation-blocked", "observed", "run:4"),
        ("drifted", "observed", "run:4"),
        ("drifted-accepted", "certified", "none"),
    ):
        drift_md = (
            f"---\ndrift_control: true\nverdict: {verdict}\n"
            f"effective_verdict: {verdict}\n---\n# Drift\n"
        )
        with patch("poseidon.core.litellm.completion", return_value=_api_response(drift_md)):
            r4 = cli.invoke(
                app, ["run", "--phase", "4", "--spec", str(spec), "--model", "m", "--json"]
            )
        assert r4.exit_code == 0, r4.stderr
        p4 = _assert_canonical_json(r4.stdout)
        assert p4["ok"] is True
        assert p4["exit_code"] == 0
        assert p4["verdict"] == verdict
        assert p4["spec_status"] == expected_status
        assert p4["next_action"] == expected_next

    # Separate observed spec -> no-drift -> certified
    spec_nd = _write_valid_audited_spec(tmp_path, name="US-047-nd", status="observed")
    nd_md = "---\ndrift_control: true\nverdict: no-drift\neffective_verdict: no-drift\n---\n# ND\n"
    with patch("poseidon.core.litellm.completion", return_value=_api_response(nd_md)):
        rnd = cli.invoke(
            app, ["run", "--phase", "4", "--spec", str(spec_nd), "--model", "m", "--json"]
        )
    assert rnd.exit_code == 0, rnd.stderr
    pnd = _assert_canonical_json(rnd.stdout)
    assert pnd["verdict"] == "no-drift"
    assert pnd["spec_status"] == "certified"
    assert pnd["next_action"] == "none"


def test_t2_valid_api_and_herdr_resume_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "api")
    sessions = tmp_path / ".poseidon" / "sessions"
    sessions.mkdir(parents=True)
    session_file = sessions / "session_0_123.json"
    session_file.write_text(
        json.dumps(
            {
                "phase": "0",
                "messages": [
                    {"role": "system", "content": "sys"},
                    {"role": "user", "content": "usr"},
                ],
                "model_name": "m",
                "executor": "api",
            }
        ),
        encoding="utf-8",
    )

    with patch("poseidon.core.litellm.completion", return_value=_api_response("# Resumed")):
        r_api = cli.invoke(
            app,
            ["run", "--phase", "0", "--model", "m", "--resume", str(session_file), "--json"],
        )
    assert r_api.exit_code == 0, r_api.stderr
    p_api = _assert_canonical_json(r_api.stdout)
    assert p_api["ok"] is True
    assert p_api["phase"] == "0"
    assert p_api["run_id"] is not None

    # herdr --resume on non-1b with confined spec
    spec = _write_valid_audited_spec(tmp_path, name="US-047-herdr", status="audited")
    fake_herdr = Mock()
    fake_herdr.console = None
    fake_herdr.resume.return_value = "## Resumed terminal output"
    with patch("poseidon.main.HerdrDelegator.from_settings", return_value=fake_herdr):
        r_h = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                str(spec),
                "--executor",
                "herdr",
                "--resume",
                "t19",
                "--json",
            ],
        )
    assert r_h.exit_code == 0, r_h.stderr
    p_h = _assert_canonical_json(r_h.stdout)
    assert p_h["ok"] is True
    assert p_h["exit_code"] == 0
    assert p_h["phase"] == "2"
    assert p_h["executor"] == "herdr"
    assert p_h["run_id"] is None
    assert p_h["artifacts"] == []
    assert p_h["verdict"] is None
    assert p_h["usage"] is None
    assert p_h["spec"] == "specs/US-047-herdr.spec.md"
    assert p_h["spec_status"] == "audited"
    assert p_h["next_action"] == "run:2"
    assert "Resumed terminal output" in r_h.stderr
    assert "Resumed terminal output" not in r_h.stdout


# --- T-3 (AC-3): structured error matrix & pre-vs-in-run fields --------------


def test_t3_pre_execution_and_pre_run_context_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    # 1) config-invalid -> exit 2, empty stderr, executor/model null, precedence over auto-detect
    _write_spec(tmp_path, name="US-047-cfg", status="draft")
    (tmp_path / "config.yaml").write_text("default_role: [broken\n", encoding="utf-8")
    r_cfg = cli.invoke(
        app, ["run", "--phase", "1b", "--executor", "api", "--model", "raw/m", "--json"]
    )
    assert r_cfg.exit_code == 2
    assert r_cfg.stderr == ""
    p_cfg = _assert_canonical_json(r_cfg.stdout)
    assert p_cfg["ok"] is False
    assert p_cfg["exit_code"] == 2
    assert p_cfg["error"] == "config-invalid"
    assert p_cfg["detail"] == "invalid config.yaml"
    assert p_cfg["executor"] is None
    assert p_cfg["model"] is None
    assert p_cfg["run_id"] is None
    assert p_cfg["duration_seconds"] == 0.0
    assert p_cfg["usage"] is None
    assert p_cfg["artifacts"] == []

    # Valid minimal config for remaining tests
    _write_minimal_config(tmp_path, "claude-code")

    # 2) Unsupported --resume executor -> invalid-input, exit 1, resolved executor non-null
    r_unsup = cli.invoke(
        app, ["run", "--phase", "2", "--executor", "claude-code", "--resume", "x", "--json"]
    )
    assert r_unsup.exit_code == 1
    p_unsup = _assert_canonical_json(r_unsup.stdout)
    assert p_unsup["error"] == "invalid-input"
    assert p_unsup["exit_code"] == 1
    assert p_unsup["executor"] == "claude-code"
    assert p_unsup["run_id"] is None
    assert p_unsup["duration_seconds"] == 0.0
    assert p_unsup["usage"] is None

    # 3) Phase 1b --resume (herdr and api) -> invalid-input, exit 1, run_id null, duration 0.0
    fake_herdr = Mock()
    with patch("poseidon.main.HerdrDelegator.from_settings", return_value=fake_herdr):
        r_h1b = cli.invoke(
            app, ["run", "--phase", "1b", "--executor", "herdr", "--resume", "t1", "--json"]
        )
    assert r_h1b.exit_code == 1
    p_h1b = _assert_canonical_json(r_h1b.stdout)
    assert p_h1b["error"] == "invalid-input"
    assert p_h1b["executor"] == "herdr"
    assert p_h1b["run_id"] is None
    assert p_h1b["duration_seconds"] == 0.0

    r_a1b = cli.invoke(
        app,
        [
            "run",
            "--phase",
            "1b",
            "--executor",
            "api",
            "--model",
            "test/m",
            "--resume",
            "sess.json",
            "--json",
        ],
    )
    assert r_a1b.exit_code == 1
    p_a1b = _assert_canonical_json(r_a1b.stdout)
    assert p_a1b["error"] == "invalid-input"
    assert p_a1b["executor"] == "api"
    assert p_a1b["model"] == "test/m"
    assert p_a1b["run_id"] is None
    assert p_a1b["duration_seconds"] == 0.0

    # 4) Missing/whitespace API --model -> invalid-input, exit 1, model collapsed to null
    r_nomodel = cli.invoke(
        app, ["run", "--phase", "0", "--executor", "api", "--model", "   ", "--json"]
    )
    assert r_nomodel.exit_code == 1
    p_nomodel = _assert_canonical_json(r_nomodel.stdout)
    assert p_nomodel["error"] == "invalid-input"
    assert p_nomodel["executor"] == "api"
    assert p_nomodel["model"] is None
    assert p_nomodel["run_id"] is None
    assert p_nomodel["duration_seconds"] == 0.0

    # 5) Missing or outside-workspace --spec -> spec: null on error
    r_badspec = cli.invoke(
        app,
        [
            "run",
            "--phase",
            "1b",
            "--spec",
            "../outside.spec.md",
            "--executor",
            "api",
            "--model",
            "m",
            "--json",
        ],
    )
    assert r_badspec.exit_code == 1
    p_badspec = _assert_canonical_json(r_badspec.stdout)
    assert p_badspec["spec"] is None

    # 6) Native Click/Typer unknown option -> exit 2 on stderr
    r_unk = cli.invoke(app, ["run", "--phase", "0", "--json", "--unknown-flag"])
    assert r_unk.exit_code == 2
    assert r_unk.stderr.strip() != ""


def test_t3_herdr_resume_and_in_run_errors_classification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.run_output import classify_run_error

    # Pure error classification matrix
    assert classify_run_error(ConfigError("raw yaml")) == (
        "config-invalid",
        2,
        "invalid config.yaml",
    )
    assert classify_run_error(ConfigValidationError("bad")) == (
        "config-invalid",
        2,
        "invalid config.yaml",
    )
    assert classify_run_error(CompletionError("secret raw stdout")) == (
        "executor-failed",
        1,
        "executor execution failed",
    )
    assert classify_run_error(DelegationError("raw cli dump")) == (
        "executor-failed",
        1,
        "executor execution failed",
    )
    assert classify_run_error(GateError("blocked"))[0:2] == ("gate-blocked", 1)
    assert classify_run_error(ScopeViolationError("scope"))[0:2] == ("scope-violation", 1)
    assert classify_run_error(TestEvidenceError("tdd"))[0:2] == ("tdd-evidence-failed", 1)
    assert classify_run_error(PolicyViolationError("pol"))[0:2] == ("policy-violation", 1)
    assert classify_run_error(ArtifactValidationError("art"))[0:2] == ("artifact-invalid", 1)
    assert classify_run_error(ArtifactSaveError("save"))[0:2] == ("artifact-invalid", 1)
    assert classify_run_error(IllegalTransitionError("tr"))[0:2] == ("illegal-transition", 1)
    assert classify_run_error(InputValidationError("inp"))[0:2] == ("invalid-input", 1)
    assert classify_run_error(RuntimeError("boom")) == (
        "internal-error",
        1,
        "unexpected run failure",
    )

    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "api")

    # herdr.resume exceptions route via classify_run_error with run_id null + measured duration
    for exc, expected_code, expected_detail in (
        (DelegationError("cli failure"), "executor-failed", "executor execution failed"),
        (InputValidationError("bad terminal"), "invalid-input", "bad terminal"),
        (RuntimeError("crash"), "internal-error", "unexpected run failure"),
    ):
        fake_herdr = Mock()
        fake_herdr.resume.side_effect = exc
        with patch("poseidon.main.HerdrDelegator.from_settings", return_value=fake_herdr):
            res = cli.invoke(
                app,
                ["run", "--phase", "2", "--executor", "herdr", "--resume", "t7", "--json"],
            )
        assert res.exit_code == 1
        p = _assert_canonical_json(res.stdout)
        assert p["error"] == expected_code
        assert p["detail"] == expected_detail
        assert p["run_id"] is None
        assert p["usage"] is None
        assert p["artifacts"] == []
        assert p["duration_seconds"] >= 0.0

    # Unknown phase -> invalid-input with run_id from last_run_result
    r_unk = cli.invoke(app, ["run", "--phase", "does-not-exist", "--model", "m", "--json"])
    assert r_unk.exit_code == 1
    p_unk = _assert_canonical_json(r_unk.stdout)
    assert p_unk["error"] == "invalid-input"
    assert p_unk["phase"] == "does-not-exist"
    assert p_unk["run_id"] is not None
    assert p_unk["artifacts"] == []

    # GateError BEFORE missing cold memory when bundle unavailable
    draft_spec = _write_spec(tmp_path, name="US-047-draft", status="draft")
    empty_bundle = tmp_path / "empty-bundle"
    empty_bundle.mkdir()
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty_bundle)
    monkeypatch.setattr(provision, "_source_checkout_skills_dir", lambda: empty_bundle)
    r_gate = cli.invoke(
        app,
        ["run", "--phase", "2", "--spec", str(draft_spec), "--model", "m", "--json"],
    )
    assert r_gate.exit_code == 1
    p_gate = _assert_canonical_json(r_gate.stdout)
    assert p_gate["error"] == "gate-blocked"
    assert p_gate["gate"] == "blocked"
    assert p_gate["spec"] == "specs/US-047-draft.spec.md"
    assert p_gate["spec_status"] is None
    assert p_gate["run_id"] is not None

    # Missing cold memory (on phase 0 with unavailable bundle) -> invalid-input
    r_cold = cli.invoke(app, ["run", "--phase", "0", "--model", "m", "--json"])
    assert r_cold.exit_code == 1
    p_cold = _assert_canonical_json(r_cold.stdout)
    assert p_cold["error"] == "invalid-input"
    assert p_cold["run_id"] is not None

    # Restore bundle for local symlink conflict check
    monkeypatch.undo()
    monkeypatch.chdir(tmp_path)
    skills = tmp_path / ".meta-skills"
    skills.mkdir(exist_ok=True)
    sym_skill = skills / "00-context-bootstrap.md"
    sym_skill.write_text("target", encoding="utf-8")
    orig_lstat = os.lstat

    def _lstat_sym(path):
        if Path(path) == sym_skill:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return orig_lstat(path)

    monkeypatch.setattr(provision.os, "lstat", _lstat_sym)
    monkeypatch.setattr("poseidon.core.os.lstat", _lstat_sym)
    r_sym = cli.invoke(app, ["run", "--phase", "0", "--model", "m", "--json"])
    assert r_sym.exit_code == 1
    p_sym = _assert_canonical_json(r_sym.stdout)
    assert p_sym["error"] == "invalid-input"
    assert p_sym["run_id"] is not None
    monkeypatch.setattr(provision.os, "lstat", orig_lstat)
    monkeypatch.setattr("poseidon.core.os.lstat", orig_lstat)
    sym_skill.unlink()

    # In-run billable usage preserved when ArtifactValidationError fails after LLM call
    with patch(
        "poseidon.core.litellm.completion",
        return_value=_api_response(
            "not valid goldfish report",
            prompt_tokens=99,
            completion_tokens=11,
            cost_usd=0.05,
        ),
    ):
        r_art = cli.invoke(
            app,
            ["run", "--phase", "1b", "--spec", str(draft_spec), "--model", "m", "--json"],
        )
    assert r_art.exit_code == 1
    p_art = _assert_canonical_json(r_art.stdout)
    assert p_art["error"] == "artifact-invalid"
    assert p_art["run_id"] is not None
    assert p_art["artifacts"] == []
    assert p_art["usage"] == {
        "prompt_tokens": 99,
        "completion_tokens": 11,
        "cost_usd": 0.05,
    }

    # Reused PhaseRunner resets _last_verdict and last_run_result on next run
    runner = PhaseRunner()
    with patch(
        "poseidon.core.litellm.completion",
        return_value=_api_response(
            make_report(spec_id="US-047-draft", spec_version="0.1.0", audit_round=1)
        ),
    ):
        runner.run("1b", str(draft_spec), "m", executor="api")
    assert runner.last_run_result is not None
    assert runner.last_run_result["verdict"] == "audited"
    with pytest.raises(InputValidationError):
        runner.run("1b", str(draft_spec), "m", executor="api", resume_session="s.json")
    assert runner.last_run_result is None
    assert runner._last_verdict is None


# --- T-4 (AC-4): sanitization, zero raw/secret leakage, static details -------


def test_t4_sanitization_static_details_and_zero_leakage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.run_output import MAX_DETAIL_CHARS, sanitize_run_detail, sanitize_usage

    assert MAX_DETAIL_CHARS == 500
    env = {
        "POSEIDON_OTLP_ENDPOINT": "http://otel.internal:4318/v1/traces",
        "POSEIDON_OTLP_METRICS_ENDPOINT": "https://metrics.internal:4318/v1/metrics",
        "POSEIDON_NOTIFY_WEBHOOK_URL": "custom-hook://notify.local/hook",
    }
    raw = (
        "\x1b[31mError\x1b[0m calling http://otel.internal:4318/v1/traces "
        "and HTTPS://Other.Example:8443/v1/traces?foo=1 "
        "and postgres://admin:superpass@db.internal/prod "
        "with Bearer tok_secret_1234567890 sk-1234567890abcdefghij "
        "NVIDIA_NIM_API_KEY=nvapi-verysecret "
        "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n"
        "hook custom-hook://notify.local/hook"
    )
    cleaned = sanitize_run_detail(raw, environ=env)
    assert "\x1b" not in cleaned
    assert "\n" not in cleaned
    for secret in (
        "otel.internal",
        "Other.Example",
        "superpass",
        "tok_secret_1234567890",
        "sk-1234567890abcdefghij",
        "nvapi-verysecret",
        "BEGIN PRIVATE KEY",
        "notify.local",
    ):
        assert secret not in cleaned
    assert "[REDACTED]" in cleaned

    # Default environ uses os.environ
    monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://default-env-otel:4318/v1/traces")
    assert "default-env-otel" not in sanitize_run_detail(
        "failed at http://default-env-otel:4318/v1/traces"
    )

    # Length cap
    long_clean = sanitize_run_detail("a" * 1200, environ={})
    assert len(long_clean) == 500

    # sanitize_usage exact behavior
    assert sanitize_usage(None) is None
    assert sanitize_usage({}) is None
    assert sanitize_usage({"prompt_tokens": True, "cost_usd": -1.0}) is None
    assert sanitize_usage({"prompt_tokens": 10, "completion_tokens": "bad", "cost_usd": 0.25}) == {
        "prompt_tokens": 10,
        "cost_usd": 0.25,
    }
    assert sanitize_usage({"prompt_tokens": 5.0, "completion_tokens": float("nan")}) == {
        "prompt_tokens": 5
    }

    # executor-failed emits fixed static detail on stdout and routes raw diagnostic to stderr
    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, "claude-code")
    leaked_marker = "RAW_CLI_STDOUT_PROMPT_ECHO_SECRET_MARKER"
    with patch(
        "poseidon.delegator.LocalCLIDelegator.execute",
        side_effect=DelegationError(f"CLI crashed echoing {leaked_marker}"),
    ):
        r_fail = cli.invoke(app, ["run", "--phase", "0", "--json"])
    assert r_fail.exit_code == 1
    p_fail = _assert_canonical_json(r_fail.stdout)
    assert p_fail["error"] == "executor-failed"
    assert p_fail["detail"] == "executor execution failed"
    assert leaked_marker not in r_fail.stdout
    assert leaked_marker in r_fail.stderr


# --- T-5 (AC-5): import isolation --------------------------------------------


def test_t5_run_output_import_isolation() -> None:
    source = REPO_ROOT / "src" / "poseidon"
    code = (
        "import sys, types\n"
        f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
        "sys.modules['poseidon'] = pkg\n"
        "import poseidon.run_output\n"
        "bad = [name for name in sys.modules if name == 'poseidon.core' "
        "or name == 'litellm' or name.startswith('opentelemetry')]\n"
        "print(','.join(bad))\n"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == ""


# --- T-6 (AC-6): documentation contracts -------------------------------------


def test_t6_docs_harness_contract_usage_and_context_updated() -> None:
    contract = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    for token in (
        "poseidon run --json",
        "invalid-arguments",
        "executor-failed",
        "executor execution failed",
        "gate-blocked",
        "internal-error",
        "duration_seconds",
        "POSEIDON_TRACE=1",
        "stderr",
    ):
        assert token in contract, f"{token!r} missing from docs/harness-contract.md"

    for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "--json" in text and "poseidon run" in text, f"missing run --json in {rel}"

    cli_ctx = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    for token in ("US-047", "--json", "-i/--interactive", "run_output.py"):
        assert token in cli_ctx, f"{token!r} missing from docs/context/cli.md"

    orch_ctx = (REPO_ROOT / "docs" / "context" / "orchestrator.md").read_text(encoding="utf-8")
    for token in ("US-047", "last_run_result"):
        assert token in orch_ctx, f"{token!r} missing from docs/context/orchestrator.md"
