"""US-048: standalone ``poseidon audit`` command tests (T-1..T-6)."""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from tests.goldfish_fixtures import make_report, make_spec
from typer.testing import CliRunner

import poseidon.provision as provision
from poseidon.exceptions import DelegationError
from poseidon.main import app
from poseidon.status import collect_spec_info, spec_status_entry

cli = CliRunner()
REPO_ROOT = Path(__file__).resolve().parents[1]
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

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
    assert payload["phase"] == "1b"
    assert isinstance(payload["duration_seconds"], (int, float))
    assert not isinstance(payload["duration_seconds"], bool)
    assert payload["duration_seconds"] >= 0.0
    return payload


def _api_response(
    content: str,
    *,
    prompt_tokens: int = 80,
    completion_tokens: int = 30,
    cost_usd: float = 0.002,
) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage={"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
        response_cost=cost_usd,
    )


def _write_config(root: Path, executor: str = "api") -> None:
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
    name: str = "US-048-demo",
    status: str = "draft",
    goldfish_audit: str = "pending",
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
        ),
        encoding="utf-8",
    )
    return spec


# --- T-1 (AC-1): CLI surface, disallowed flags, non-interactive, utf8 --------


def test_t1_audit_help_disallowed_flags_utf8_and_zero_wizard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    help_res = cli.invoke(app, ["audit", "--help"])
    assert help_res.exit_code == 0, help_res.stderr
    help_stdout = _ANSI_RE.sub("", help_res.stdout)
    for allowed in (
        "--spec",
        "--executor",
        "--model",
        "--role",
        "--herdr-agent",
        "--debug",
        "--no-debug",
        "--force",
        "--approved-by",
        "--override-reason",
        "--json",
    ):
        assert allowed in help_stdout
    for disallowed in (
        "--phase",
        "--context",
        "--resume",
        "--interactive",
        "--scope-gate",
        "--test-command",
        "--allow-unverified-tdd",
    ):
        assert disallowed not in help_stdout

    monkeypatch.chdir(tmp_path)
    spec = _write_spec(tmp_path, name="US-048-t1")

    # Every disallowed flag must fail natively in Click/Typer: empty stdout, stderr error, exit 2
    for bad_args in (
        ["audit", "--spec", str(spec), "--phase", "1b"],
        ["audit", "--spec", str(spec), "--context", "docs/context/cli.md"],
        ["audit", "--spec", str(spec), "--resume", "s.json"],
        ["audit", "--spec", str(spec), "-i"],
        ["audit", "--spec", str(spec), "--interactive"],
        ["audit", "--spec", str(spec), "--scope-gate", "off"],
        ["audit", "--spec", str(spec), "--test-command", "pytest"],
        ["audit", "--spec", str(spec), "--allow-unverified-tdd"],
    ):
        res = cli.invoke(app, bad_args)
        assert res.exit_code == 2, f"expected exit 2 for {bad_args}, got {res.exit_code}"
        assert res.stdout == ""
        assert res.stderr.strip() != ""

    # Never calls questionary or _wizard_defaults; calls _configure_utf8_output
    for fn in ("select", "confirm", "text"):
        monkeypatch.setattr(
            f"poseidon.main.questionary.{fn}",
            lambda *a, **kw: (_ for _ in ()).throw(AssertionError("questionary called")),
        )
    monkeypatch.setattr(
        "poseidon.main._wizard_defaults",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("wizard called")),
    )
    utf8_calls: list[int] = []
    monkeypatch.setattr(
        "poseidon.main._configure_utf8_output",
        lambda: utf8_calls.append(1),
    )

    r_plain = cli.invoke(app, ["audit", "--executor", "bogus"])
    r_json = cli.invoke(app, ["audit", "--executor", "bogus", "--json"])
    assert r_plain.exit_code == 2
    assert r_json.exit_code == 2
    assert len(utf8_calls) == 2


# --- T-2 (AC-2): pre-checks, confinement, auto-detect ordering ---------------


def test_t2_audit_prechecks_confinement_and_autodetect_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    # Broken config proves pre-checks fail BEFORE load_dotenv / ConfigManager
    (tmp_path / "config.yaml").write_text("default_role: [broken\n", encoding="utf-8")
    dotenv_mock = Mock(side_effect=AssertionError("load_dotenv must not run"))
    monkeypatch.setattr("poseidon.main.load_dotenv", dotenv_mock)

    def _assert_precheck_fail(args: list[str], expected_detail: str) -> None:
        rj = cli.invoke(app, [*args, "--json"])
        assert rj.exit_code == 2, f"{args}: {rj.stdout} / {rj.stderr}"
        assert rj.stderr == ""
        p = _assert_canonical_json(rj.stdout)
        assert p == {
            "artifacts": [],
            "blockers": [],
            "detail": expected_detail,
            "duration_seconds": 0.0,
            "error": "invalid-arguments",
            "executor": None,
            "exit_code": 2,
            "gate": "blocked",
            "model": None,
            "next_action": "none",
            "ok": False,
            "phase": "1b",
            "requires_navigator_approval": False,
            "run_id": None,
            "schema_version": 1,
            "spec": None,
            "spec_status": None,
            "usage": None,
            "verdict": None,
        }
        rp = cli.invoke(app, args)
        assert rp.exit_code == 2
        assert rp.stderr.strip() != ""

    # 1) Invalid CLI --executor
    _assert_precheck_fail(
        ["audit", "--executor", "bogus"], "invalid --executor value"
    )

    # 2) Blank --spec
    _assert_precheck_fail(["audit", "--spec", "   "], "--spec must not be blank")

    # 3) 0 specs without --spec
    _assert_precheck_fail(
        ["audit"],
        "audit requires --spec when specs/ does not contain exactly one spec",
    )

    # 4) Missing / non-regular explicit --spec
    _assert_precheck_fail(
        ["audit", "--spec", "specs/missing.spec.md"],
        "spec not found or not a regular file",
    )
    (tmp_path / "specs").mkdir(exist_ok=True)
    _assert_precheck_fail(
        ["audit", "--spec", "specs"],
        "spec not found or not a regular file",
    )

    # 5) Outside-workspace explicit --spec (traversal & absolute)
    outside = tmp_path.parent / "outside-us048.spec.md"
    _assert_precheck_fail(
        ["audit", "--spec", "../outside-us048.spec.md"],
        "spec path is outside workspace",
    )
    _assert_precheck_fail(
        ["audit", "--spec", str(outside)],
        "spec path is outside workspace",
    )

    # 6) Confined symlink explicit --spec & escaping symlink explicit --spec
    sym_spec = _write_spec(tmp_path, name="US-048-sym")
    orig_is_symlink = Path.is_symlink
    orig_resolve = Path.resolve

    def _fake_is_symlink(self: Path) -> bool:
        if self == sym_spec:
            return True
        return orig_is_symlink(self)

    with patch.object(Path, "is_symlink", _fake_is_symlink):
        _assert_precheck_fail(
            ["audit", "--spec", "specs/US-048-sym.spec.md"],
            "spec not found or not a regular file",
        )
        # Also rejected when it's the unique auto-detected candidate!
        _assert_precheck_fail(
            ["audit"],
            "spec not found or not a regular file",
        )

    def _fake_escape_resolve(self: Path, strict: bool = False) -> Path:
        if self == sym_spec:
            return outside
        return orig_resolve(self, strict=strict)

    with patch.object(Path, "resolve", _fake_escape_resolve):
        _assert_precheck_fail(
            ["audit", "--spec", "specs/US-048-sym.spec.md"],
            "spec path is outside workspace",
        )

    # 7) > 1 specs without --spec
    _write_spec(tmp_path, name="US-048-second")
    _assert_precheck_fail(
        ["audit"],
        "audit requires --spec when specs/ does not contain exactly one spec",
    )
    dotenv_mock.assert_not_called()

    # 8) Unique valid auto-detect ordering:
    #    - --json: config-invalid leaves stderr empty (auto-detect runs AFTER ConfigManager)
    #    - plain: auto-detect prints on stdout BEFORE ConfigManager error
    (tmp_path / "specs" / "US-048-second.spec.md").unlink()
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *a, **kw: False)

    rj_cfg = cli.invoke(app, ["audit", "--json"])
    assert rj_cfg.exit_code == 2
    assert rj_cfg.stderr == ""
    assert _assert_canonical_json(rj_cfg.stdout)["error"] == "config-invalid"

    rp_cfg = cli.invoke(app, ["audit"])
    assert rp_cfg.exit_code == 1
    assert "Auto-detected spec: specs/US-048-sym.spec.md" in rp_cfg.stdout
    assert "Configuration error" in rp_cfg.stderr

    # With valid config: --json auto-detect notice goes to stderr; plain goes to stdout
    _write_config(tmp_path, "api")
    rep = make_report(spec_id="US-048-sym", spec_version="0.1.0", audit_round=1)
    with patch("poseidon.core.litellm.completion", return_value=_api_response(rep)):
        rj_ok = cli.invoke(app, ["audit", "--model", "m", "--json"])
    assert rj_ok.exit_code == 0, rj_ok.stderr
    assert "Auto-detected spec" in rj_ok.stderr
    assert "Auto-detected spec" not in rj_ok.stdout
    assert _assert_canonical_json(rj_ok.stdout)["spec"] == "specs/US-048-sym.spec.md"


# --- T-3 (AC-3): engine reuse, zero-config bundled audit, flag forwarding ----


def test_t3_zero_config_bundled_audit_and_flag_forwarding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    # No config.yaml and no local .meta-skills/ -> works via US-046 bundled fallback!
    spec = _write_spec(tmp_path, name="US-048-zero")
    report = make_report(spec_id="US-048-zero", spec_version="0.1.0", audit_round=1)

    with patch("poseidon.delegator.LocalCLIDelegator.execute", return_value=report):
        res = cli.invoke(
            app,
            ["audit", "--spec", str(spec), "--executor", "claude-code", "--json"],
        )
    assert res.exit_code == 0, res.stderr
    p = _assert_canonical_json(res.stdout)
    assert p["ok"] is True
    assert p["executor"] == "claude-code"
    assert p["verdict"] == "audited"
    assert p["spec_status"] == "audited"
    assert p["artifacts"] == ["specs/US-048-zero.audit.1.md"]

    # Forwarding of --role, --model, --herdr-agent, --debug, --force/--approved-by/--override-reason
    # and hardcoded phase="1b", context_path=None, resume_session=None
    spec2 = _write_spec(tmp_path, name="US-048-fwd")
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  auditor:\n"
        "    executor: herdr\n"
        "    model: role-model\n"
        "  tester:\n"
        "    executor: api\n",
        encoding="utf-8",
    )
    fake_herdr = Mock()
    fake_herdr.console = None
    fake_herdr.last_artifact_path = None
    captured_run: list[dict] = []

    class CapturingRunner:
        def __init__(self, console=None, delegator=None, herdr_delegator=None, model_routing=None):
            self.console = console
            self.last_run_result = {
                "run_id": "rid-1",
                "phase": "1b",
                "executor": "herdr",
                "model": "explicit-model",
                "spec_path": str(spec2),
                "artifact_path": None,
                "tdd_evidence_path": None,
                "verdict": "audited",
                "duration_seconds": 0.1,
                "usage": None,
            }

        def run(self, **kwargs):
            captured_run.append(kwargs)
            if self.console is not None:
                self.console.print("debug trace line")
            return "ok"

    with (
        patch("poseidon.main.HerdrDelegator.from_settings", return_value=fake_herdr) as fs,
        patch("poseidon.core.PhaseRunner", CapturingRunner),
    ):
        r_fwd = cli.invoke(
            app,
            [
                "audit",
                "--spec",
                str(spec2),
                "--role",
                "auditor",
                "--model",
                "explicit-model",
                "--herdr-agent",
                "codex",
                "--debug",
                "--force",
                "--approved-by",
                "Navigator",
                "--override-reason",
                "R4 approved",
                "--json",
            ],
        )
    assert r_fwd.exit_code == 0, r_fwd.stderr
    p_fwd = _assert_canonical_json(r_fwd.stdout)
    assert p_fwd["model"] == "explicit-model"
    assert fs.call_args.kwargs["debug"] is True
    assert fake_herdr.console is not None and fake_herdr.console.stderr is True
    assert "debug trace line" in r_fwd.stderr
    assert "debug trace line" not in r_fwd.stdout
    assert len(captured_run) == 1
    kw = captured_run[0]
    assert kw["phase"] == "1b"
    assert kw["context_path"] is None
    assert kw.get("resume_session") is None
    assert kw["model_name"] == "explicit-model"
    assert kw["herdr_agent"] == "codex"
    assert kw["force"] is True
    assert kw["approved_by"] == "Navigator"
    assert kw["override_reason"] == "R4 approved"
    assert kw["scope_gate"] is None
    assert kw["test_command"] is None
    assert kw["allow_unverified_tdd"] is False

    # Round-4 real override provenance via poseidon audit --force --approved-by
    spec_ov = _write_spec(tmp_path, name="US-048-r4")
    for idx in (1, 2, 3):
        (tmp_path / "specs" / f"US-048-r4.audit.{idx}.md").write_text("old", encoding="utf-8")
    r4_rep = make_report(spec_id="US-048-r4", spec_version="0.1.0", audit_round=4)
    with patch("poseidon.core.litellm.completion", return_value=_api_response(r4_rep)):
        r4_res = cli.invoke(
            app,
            [
                "audit",
                "--spec",
                str(spec_ov),
                "--executor",
                "api",
                "--model",
                "m",
                "--force",
                "--approved-by",
                "Navigator",
                "--override-reason",
                "extra round",
                "--json",
            ],
        )
    assert r4_res.exit_code == 0, r4_res.stderr
    p4 = _assert_canonical_json(r4_res.stdout)
    assert p4["verdict"] == "audited"
    assert p4["spec_status"] == "audited"
    assert p4["artifacts"] == ["specs/US-048-r4.audit.4.md"]


# --- T-4 (AC-4): canonical 19-key success & post-precheck error matrix -------


def test_t4_audit_json_verdicts_fallback_and_post_precheck_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_config(tmp_path, "api")

    # 1) effective_verdict: audited overrides verdict: rejected
    spec_ov = _write_spec(tmp_path, name="US-048-eff")
    ov_report = make_report(
        spec_id="US-048-eff",
        spec_version="0.1.0",
        audit_round=1,
        verdict="rejected",
        effective_verdict="audited",
    )
    with patch("poseidon.core.litellm.completion", return_value=_api_response(ov_report)):
        r_eff = cli.invoke(
            app, ["audit", "--spec", str(spec_ov), "--model", "m", "--json"]
        )
    assert r_eff.exit_code == 0, r_eff.stderr
    p_eff = _assert_canonical_json(r_eff.stdout)
    assert p_eff["verdict"] == "audited"
    assert p_eff["spec_status"] == "audited"
    expected_entry = spec_status_entry(collect_spec_info(spec_ov, tmp_path.resolve()))
    assert p_eff["gate"] == expected_entry["gate"]
    assert p_eff["next_action"] == expected_entry["next_action"]
    assert p_eff["blockers"] == expected_entry["blockers"]
    assert p_eff["requires_navigator_approval"] == expected_entry["requires_navigator_approval"]

    # 2) Round-3 rejected -> exit 0, audit-limit-reached, gate blocked, approval required
    spec_r3 = _write_spec(tmp_path, name="US-048-r3")
    for idx in (1, 2):
        (tmp_path / "specs" / f"US-048-r3.audit.{idx}.md").write_text("old", encoding="utf-8")
    rej3 = make_report(
        spec_id="US-048-r3", spec_version="0.1.0", audit_round=3, verdict="rejected"
    )
    with patch("poseidon.core.litellm.completion", return_value=_api_response(rej3)):
        r_r3 = cli.invoke(
            app, ["audit", "--spec", str(spec_r3), "--model", "m", "--json"]
        )
    assert r_r3.exit_code == 0, r_r3.stderr
    p_r3 = _assert_canonical_json(r_r3.stdout)
    assert p_r3["ok"] is True
    assert p_r3["exit_code"] == 0
    assert p_r3["verdict"] == "rejected"
    assert p_r3["blockers"] == ["audit-limit-reached"]
    assert p_r3["gate"] == "blocked"
    assert p_r3["requires_navigator_approval"] is True

    # 3) Audit-limit reached without --force, and --force without --approved-by (rounds >= 3)
    r_lim = cli.invoke(
        app, ["audit", "--spec", str(spec_r3), "--model", "m", "--json"]
    )
    assert r_lim.exit_code == 1
    assert _assert_canonical_json(r_lim.stdout)["error"] == "invalid-input"

    r_no_actor = cli.invoke(
        app, ["audit", "--spec", str(spec_r3), "--model", "m", "--force", "--json"]
    )
    assert r_no_actor.exit_code == 1
    assert _assert_canonical_json(r_no_actor.stdout)["error"] == "invalid-input"

    # 4) Post-run absent spec -> spec-less fallback defaults
    spec_vanish = _write_spec(tmp_path, name="US-048-vanish")

    class VanishingRunner:
        def __init__(self, console=None, **kwargs):
            self.console = console
            self.last_run_result = {
                "run_id": "rid-v",
                "phase": "1b",
                "executor": "api",
                "model": "m",
                "spec_path": str(spec_vanish),
                "artifact_path": None,
                "tdd_evidence_path": None,
                "verdict": "audited",
                "duration_seconds": 0.05,
                "usage": None,
            }

        def run(self, **kwargs):
            spec_vanish.unlink()
            return "ok"

    with patch("poseidon.core.PhaseRunner", VanishingRunner):
        r_van = cli.invoke(
            app, ["audit", "--spec", str(spec_vanish), "--model", "m", "--json"]
        )
    assert r_van.exit_code == 0, r_van.stderr
    p_van = _assert_canonical_json(r_van.stdout)
    assert p_van["spec"] is None
    assert p_van["spec_status"] is None
    assert p_van["gate"] == "pass"
    assert p_van["next_action"] == "none"
    assert p_van["blockers"] == []
    assert p_van["requires_navigator_approval"] is False

    # 5) Missing/blank API --model -> invalid-input, exit 1
    spec_err = _write_spec(tmp_path, name="US-048-err")
    r_nomodel = cli.invoke(
        app, ["audit", "--spec", str(spec_err), "--model", "   ", "--json"]
    )
    assert r_nomodel.exit_code == 1
    p_nomodel = _assert_canonical_json(r_nomodel.stdout)
    assert p_nomodel["error"] == "invalid-input"
    assert p_nomodel["model"] is None

    # 6) validate_spec_for_goldfish preflight failure -> invalid-input, exit 1
    bad_spec = tmp_path / "specs" / "US-048-badspec.spec.md"
    bad_spec.write_text("---\nstatus: draft\n---\n# Invalid spec\n", encoding="utf-8")
    r_pre = cli.invoke(
        app, ["audit", "--spec", str(bad_spec), "--model", "m", "--json"]
    )
    assert r_pre.exit_code == 1
    assert _assert_canonical_json(r_pre.stdout)["error"] == "invalid-input"

    # 7) ArtifactValidationError -> artifact-invalid, exit 1
    with patch(
        "poseidon.core.litellm.completion", return_value=_api_response("invalid audit")
    ):
        r_art = cli.invoke(
            app, ["audit", "--spec", str(spec_err), "--model", "m", "--json"]
        )
    assert r_art.exit_code == 1
    assert _assert_canonical_json(r_art.stdout)["error"] == "artifact-invalid"

    # 8) executor-failed -> static detail on stdout, raw diagnostic on stderr
    marker = "AUDIT_RAW_CLI_SECRET_MARKER"
    with patch(
        "poseidon.delegator.LocalCLIDelegator.execute",
        side_effect=DelegationError(f"boom {marker}"),
    ):
        r_ex = cli.invoke(
            app, ["audit", "--spec", str(spec_err), "--executor", "claude-code", "--json"]
        )
    assert r_ex.exit_code == 1
    p_ex = _assert_canonical_json(r_ex.stdout)
    assert p_ex["error"] == "executor-failed"
    assert p_ex["detail"] == "executor execution failed"
    assert marker not in r_ex.stdout
    assert marker in r_ex.stderr

    # 9) policy-violation -> exit 1
    (tmp_path / "config.yaml").write_text(
        "version: 2\ndefault_role: tester\npolicy_mode: enforce\n"
        "policies:\n"
        "  - id: deny-1b\n    when: phase == '1b'\n    action: deny\n    stage: preflight\n"
        "roles:\n  tester:\n    executor: api\n",
        encoding="utf-8",
    )
    r_pol = cli.invoke(
        app, ["audit", "--spec", str(spec_err), "--model", "m", "--json"]
    )
    assert r_pol.exit_code == 1
    assert _assert_canonical_json(r_pol.stdout)["error"] == "policy-violation"
    _write_config(tmp_path, "api")

    # 10) internal-error -> static detail "unexpected run failure", exit 1
    with patch("poseidon.core.PhaseRunner.run", side_effect=RuntimeError("secret boom")):
        r_int = cli.invoke(
            app, ["audit", "--spec", str(spec_err), "--model", "m", "--json"]
        )
    assert r_int.exit_code == 1
    p_int = _assert_canonical_json(r_int.stdout)
    assert p_int["error"] == "internal-error"
    assert p_int["detail"] == "unexpected run failure"

    # 11) Missing cold memory (unavailable bundle) -> invalid-input, exit 1
    empty_bundle = tmp_path / "empty-bundle"
    empty_bundle.mkdir()
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty_bundle)
    monkeypatch.setattr(provision, "_source_checkout_skills_dir", lambda: empty_bundle)
    r_cold = cli.invoke(
        app, ["audit", "--spec", str(spec_err), "--model", "m", "--json"]
    )
    assert r_cold.exit_code == 1
    assert _assert_canonical_json(r_cold.stdout)["error"] == "invalid-input"
    monkeypatch.undo()
    monkeypatch.chdir(tmp_path)

    # 12) Local .meta-skills symlink conflict -> invalid-input, exit 1
    skills = tmp_path / ".meta-skills"
    skills.mkdir(exist_ok=True)
    sym_skill = skills / "02-egm-goldfish-audit.md"
    sym_skill.write_text("target", encoding="utf-8")
    orig_lstat = os.lstat

    def _lstat_sym(path):
        if Path(path) == sym_skill:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return orig_lstat(path)

    monkeypatch.setattr(provision.os, "lstat", _lstat_sym)
    monkeypatch.setattr("poseidon.core.os.lstat", _lstat_sym)
    r_sym = cli.invoke(
        app, ["audit", "--spec", str(spec_err), "--model", "m", "--json"]
    )
    assert r_sym.exit_code == 1
    assert _assert_canonical_json(r_sym.stdout)["error"] == "invalid-input"


# --- T-5 (AC-5): _run_phase_plain parity -------------------------------------


def test_t5_run_phase_plain_preserves_non_json_run_wiring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_config(tmp_path, "claude-code")
    seen_kwargs: list[dict] = []

    class StrictFakeRunner:
        def __init__(self, delegator=None, herdr_delegator=None, model_routing=None):
            seen_kwargs.append(
                {
                    "delegator": delegator,
                    "herdr_delegator": herdr_delegator,
                    "model_routing": model_routing,
                }
            )

        def run(self, **kwargs):
            return "ok"

    with patch("poseidon.core.PhaseRunner", StrictFakeRunner):
        res = cli.invoke(app, ["run", "--phase", "0"])
    assert res.exit_code == 0, res.output
    assert len(seen_kwargs) == 1


# --- T-6 (AC-6): documentation contracts -------------------------------------


def test_t6_docs_harness_contract_usage_and_cli_context_updated() -> None:
    contract = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    assert "## `poseidon audit`" in contract
    assert "future `poseidon audit`" not in contract
    assert "--context" in contract and "--resume" in contract

    for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "poseidon audit" in text, f"missing poseidon audit in {rel}"

    cli_ctx = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert "US-048" in cli_ctx
    assert "`poseidon audit" in cli_ctx
