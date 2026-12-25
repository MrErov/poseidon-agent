import json
import os
import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from tests.goldfish_fixtures import make_report, make_spec
from typer.testing import CliRunner

import poseidon.provision as provision
from poseidon.core import PhaseRunner
from poseidon.main import app
from poseidon.model_router import DEFAULT_MODEL_ROUTING
from poseidon.version import get_version

cli = CliRunner()


def test_cli_version_flag() -> None:
    result = cli.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert get_version() in result.output


def _response(content: str = "---\nverdict: rejected\n---\n## Respuesta") -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def test_run_command_executes_requested_phase(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text(
        "Instrucciones Goldfish", encoding="utf-8"
    )
    spec = tmp_path / "spec.md"
    spec.write_text(
        make_spec(us_id="US-001", contracts="Especificación de prueba"),
        encoding="utf-8",
    )
    report = make_report(
        spec_id="US-001", audit_round=1, verdict="rejected", note="Respuesta"
    )

    with patch(
        "poseidon.core.litellm.completion", return_value=_response(report)
    ) as completion:
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "1b",
                "--spec",
                str(spec),
                "--model",
                "deepseek/deepseek-chat",
            ],
        )

    assert result.exit_code == 0, result.output
    assert "Isolating memory for Goldfish" in result.output
    assert "Respuesta" in result.output
    assert completion.call_args.kwargs["model"] == "deepseek/deepseek-chat"


def test_run_command_injects_context_before_spec(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text(
        "Instrucciones Goldfish", encoding="utf-8"
    )
    spec = tmp_path / "US-001.md"
    spec.write_text(
        make_spec(us_id="US-001", contracts="Especificación de prueba"),
        encoding="utf-8",
    )
    context = tmp_path / "api.md"
    context.write_text("Contexto de API", encoding="utf-8")
    report = make_report(spec_id="US-001", audit_round=1, verdict="rejected")

    with patch(
        "poseidon.core.litellm.completion", return_value=_response(report)
    ) as completion:
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "1b",
                "--spec",
                str(spec),
                "--context",
                str(context),
                "--model",
                "modelo",
            ],
        )

    assert result.exit_code == 0, result.output
    user_content = completion.call_args.kwargs["messages"][1]["content"]
    assert "Contexto de API" in user_content
    assert user_content.index("Contexto de API") < user_content.index("Especificación de prueba")
    assert (tmp_path / "specs" / "US-001.audit.1.md").is_file()


def test_cli_reports_missing_phase_in_red_error_flow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    empty = tmp_path / "empty-bundle"
    empty.mkdir()
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty)
    monkeypatch.setattr(provision, "_source_checkout_skills_dir", lambda: empty)
    spec = tmp_path / "spec.md"
    spec.write_text("Especificación", encoding="utf-8")

    with patch("poseidon.core.litellm.completion") as completion:
        result = cli.invoke(
            app,
            ["run", "--phase", "1b", "--spec", str(spec), "--model", "modelo"],
        )

    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "Cold memory" in result.output
    completion.assert_not_called()


def test_cli_reports_missing_spec_and_does_not_call_litellm(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text(
        "Instrucciones Goldfish", encoding="utf-8"
    )

    with patch("poseidon.core.litellm.completion") as completion:
        result = cli.invoke(
            app,
            [
                "run",
                "--phase",
                "1b",
                "--spec",
                str(tmp_path / "missing.md"),
                "--model",
                "modelo",
            ],
        )

    assert result.exit_code == 1
    assert "Error:" in result.output
    assert "Specification file" in result.output
    completion.assert_not_called()


def test_cli_local_executor_does_not_require_model(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text("Mapea el repositorio", encoding="utf-8")
    process = Mock()
    process.pid = 4242
    process.poll.return_value = 0
    process.returncode = 0
    process.wait.return_value = 0
    process.communicate.return_value = ("# Mapa", "")

    with (
        patch("poseidon.delegator.shutil.which", return_value="claude"),
        patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen,
        patch("poseidon.core.litellm.completion") as completion,
    ):
        result = cli.invoke(
            app,
            ["run", "--phase", "0", "--executor", "claude-code"],
        )

    assert result.exit_code == 0, result.output
    popen.assert_called_once()
    completion.assert_not_called()


def test_cli_api_executor_uses_routing_default(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text(
        "Mapea el repositorio", encoding="utf-8"
    )

    with patch("poseidon.core.litellm.completion", return_value=_response()) as completion:
        result = cli.invoke(app, ["run", "--phase", "0"])

    assert result.exit_code == 0, result.output
    assert completion.call_args.kwargs["model"] == DEFAULT_MODEL_ROUTING.planner


def test_cli_role_selects_herdr(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text("Goldfish", encoding="utf-8")
    spec = tmp_path / "spec.md"
    spec.write_text("Spec under test", encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        """version: 2
roles:
  tester:
    executor: claude-code
    model: null
    runtime: herdr
    name_prefix: poseidon-tester
phase_roles:
  1b: tester
herdr:
  executable: hc
  wait_timeout_seconds: 180
""",
        encoding="utf-8",
    )
    herdr = Mock()
    herdr.execute.return_value = "verdict: rejected"

    with (
        patch("poseidon.main.HerdrDelegator.from_settings", return_value=herdr) as from_settings,
        patch("poseidon.core.litellm.completion") as completion,
    ):
        result = cli.invoke(app, ["run", "--phase", "1b", "--role", "tester"])

    assert result.exit_code == 0, result.output
    from_settings.assert_called_once()
    assert herdr.execute.call_args.args[1] == "claude-code"
    completion.assert_not_called()


def test_cli_debug_flag_reaches_herdr_delegator(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text("Map repository", encoding="utf-8")
    herdr = Mock()
    herdr.execute.return_value = "## Context map"

    with (
        patch("poseidon.main.HerdrDelegator.from_settings", return_value=herdr) as from_settings,
        patch("poseidon.core.litellm.completion") as completion,
    ):
        result = cli.invoke(app, ["run", "--phase", "0", "--executor", "herdr", "--debug"])

    assert result.exit_code == 0, result.output
    from_settings.assert_called_once()
    assert from_settings.call_args.kwargs["debug"] is True
    completion.assert_not_called()


def test_cli_resume_does_not_launch_new_execution(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text(
        "Map repository", encoding="utf-8"
    )
    herdr = Mock()
    herdr.resume.return_value = "Final context map"

    with patch("poseidon.main.HerdrDelegator.from_settings", return_value=herdr) as from_settings:
        result = cli.invoke(
            app, ["run", "--phase", "0", "--executor", "herdr", "--resume", "t19"]
        )

    assert result.exit_code == 0, result.output
    from_settings.assert_called_once()
    herdr.resume.assert_called_once_with("t19")
    herdr.execute.assert_not_called()


def test_cli_auto_detects_single_spec(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text(
        "Goldfish instructions", encoding="utf-8"
    )
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    spec = specs_dir / "US-002.spec.md"
    spec.write_text(make_spec(us_id="US-002"), encoding="utf-8")
    report = make_report(spec_id="US-002", audit_round=1, verdict="audited")

    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response(report),
    ) as completion:
        result = cli.invoke(app, ["run", "--phase", "1b", "--model", "modelo"])

    assert result.exit_code == 0, result.output
    assert "ℹ️ Auto-detected spec: specs/US-002.spec.md" in result.output
    prompt = completion.call_args.kwargs["messages"][1]["content"]
    assert "# US-002" in prompt


@pytest.mark.parametrize("args", [["run"], ["run", "-i"]])
def test_cli_wizard_runs_selected_phase(
    args: list[str], tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text(
        "Goldfish instructions", encoding="utf-8"
    )
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    (specs_dir / "US-002.spec.md").write_text(
        make_spec(us_id="US-002"), encoding="utf-8"
    )
    (tmp_path / "config.yaml").write_text(
        """version: 2
default_role: tester
roles:
  tester:
    executor: api
    model: test-model
""",
        encoding="utf-8",
    )
    answers = iter(["1b", "specs/US-002.spec.md", "tester"])
    questions: list[str] = []
    report = make_report(spec_id="US-002", audit_round=1, verdict="audited")

    def fake_select(message, choices=None, default=None):
        questions.append(message)
        return SimpleNamespace(ask=lambda: next(answers))

    with (
        patch("poseidon.main.questionary.select", side_effect=fake_select),
        patch(
            "poseidon.core.litellm.completion",
            return_value=_response(report),
        ) as completion,
    ):
        result = cli.invoke(app, args)

    assert result.exit_code == 0, result.output
    assert questions == ["Phase:", "Spec:", "Role:"]
    completion.assert_called_once()


def test_status_shows_phases_specs_and_default_role(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text(
        "Goldfish instructions", encoding="utf-8"
    )
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    (specs_dir / "US-002.spec.md").write_text(
        "---\nstatus: certified\n---\n# US-002\n", encoding="utf-8"
    )
    (tmp_path / "config.yaml").write_text(
        """version: 2
default_role: tester
roles:
  tester:
    executor: api
    model: test-model
""",
        encoding="utf-8",
    )

    result = cli.invoke(app, ["status"])

    assert result.exit_code == 0, result.output
    assert "Default role" in result.output
    assert "tester" in result.output
    assert "1b" in result.output
    assert "specs/US-002.spec.md" in result.output
    assert "certified" in result.output


def test_doctor_command_reports_ready(tmp_path: Path, monkeypatch) -> None:
    """Test doctor command when environment is ready."""
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text("Bootstrap", encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  tester:\n"
        "    executor: api\n"
        "    model: test-model\n",
        encoding="utf-8",
    )

    with (
        patch("shutil.which", return_value="/usr/bin/hc"),
        patch("poseidon.doctor.find_spec", return_value=object()),
    ):
        result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "✅" in result.output
    assert "ready for Poseidon" in result.output


def test_doctor_command_reports_missing_meta_skills(tmp_path: Path, monkeypatch) -> None:
    """Test doctor command when neither local .meta-skills nor bundled skills exist."""
    monkeypatch.chdir(tmp_path)
    empty = tmp_path / "empty-bundle"
    empty.mkdir()
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty)
    monkeypatch.setattr(provision, "_source_checkout_skills_dir", lambda: empty)

    with (
        patch("shutil.which", return_value="/usr/bin/hc"),
        patch("poseidon.doctor.find_spec", return_value=object()),
    ):
        result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 1, result.output
    assert "❌" in result.output
    assert "Missing at" in result.output
    assert "(6 missing)" in result.output


def test_doctor_command_reports_invalid_config(tmp_path: Path, monkeypatch) -> None:
    """Test doctor command when config.yaml is invalid."""
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text("Bootstrap", encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        "invalid: yaml: [",
        encoding="utf-8",
    )

    with (
        patch("shutil.which", return_value="/usr/bin/hc"),
        patch("poseidon.doctor.find_spec", return_value=object()),
    ):
        result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 1, result.output
    assert "❌" in result.output
    assert "Invalid:" in result.output


def _doctor_workspace(tmp_path: Path, executor: str) -> None:
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text("Bootstrap", encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  tester:\n"
        f"    executor: {executor}\n",
        encoding="utf-8",
    )


def test_doctor_local_executor_ready_without_api_key(
    tmp_path: Path, monkeypatch
) -> None:
    """A configured subscription CLI satisfies doctor without any API key."""
    monkeypatch.chdir(tmp_path)
    _doctor_workspace(tmp_path, "claude-code")
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # The repository has a local .env; keep this check hermetic.
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)

    def fake_which(name: str) -> str | None:
        return "C:/tools/claude.exe" if name == "claude" else None

    monkeypatch.setattr("poseidon.main.shutil.which", fake_which)

    result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "Claude Code" in result.output
    assert "ready for Poseidon" in result.output
    assert "NVIDIA NIM API Key" in result.output
    assert "not needed" in result.output


def test_doctor_runtime_herdr_requires_hc(tmp_path: Path, monkeypatch) -> None:
    """`runtime: herdr` overrides `executor`, so doctor must check hc."""
    monkeypatch.chdir(tmp_path)
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "00-context-bootstrap.md").write_text("Bootstrap", encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  tester:\n"
        "    executor: opencode\n"
        "    runtime: herdr\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("poseidon.main.shutil.which", lambda name: None)

    result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 1, result.output
    assert "hc (Herdr CLI)" in result.output
    assert "executor=herdr" in result.output
    assert "OpenCode CLI" not in result.output


def test_doctor_missing_local_executor_fails(tmp_path: Path, monkeypatch) -> None:
    """A configured CLI that is not installed must fail doctor."""
    monkeypatch.chdir(tmp_path)
    _doctor_workspace(tmp_path, "codex")
    monkeypatch.setattr("poseidon.main.shutil.which", lambda name: None)

    result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 1, result.output
    assert "Codex CLI" in result.output
    assert "not found" in result.output
    assert "POSEIDON_CODEX_BIN" in result.output


def test_clean_dry_run_lists_moves_without_touching_files(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    old = specs_dir / "US-001.audit.1.md"
    old.write_text("old", encoding="utf-8")
    latest = specs_dir / "US-001.audit.2.md"
    latest.write_text("latest", encoding="utf-8")
    scratch = tmp_path / "test_debug.py"
    scratch.write_text("print('debug')", encoding="utf-8")

    result = cli.invoke(app, ["clean"])

    assert result.exit_code == 0, result.output
    assert "Dry run: 2 file(s)" in result.output
    assert old.exists()
    assert latest.exists()
    assert scratch.exists()


def test_clean_apply_archives_files(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    old = specs_dir / "US-001.audit.1.md"
    old.write_text("old", encoding="utf-8")
    latest = specs_dir / "US-001.audit.2.md"
    latest.write_text("latest", encoding="utf-8")
    scratch = tmp_path / "test_debug.py"
    scratch.write_text("print('debug')", encoding="utf-8")

    result = cli.invoke(app, ["clean", "--apply"])

    assert result.exit_code == 0, result.output
    archive = tmp_path / ".poseidon" / "archive"
    assert (archive / "specs" / "US-001.audit.1.md").read_text(encoding="utf-8") == "old"
    assert (archive / "scratch" / "test_debug.py").is_file()
    assert not old.exists()
    assert not scratch.exists()
    assert latest.exists()


def _ready_doctor(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    _doctor_workspace(tmp_path, "claude-code")
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        "poseidon.main.shutil.which",
        lambda name: "C:/tools/claude.exe" if name == "claude" else None,
    )


def test_doctor_strict_fails_on_hygiene_residue(tmp_path: Path, monkeypatch) -> None:
    _ready_doctor(tmp_path, monkeypatch)
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    (specs_dir / "US-001.audit.1.md").write_text("old", encoding="utf-8")
    (specs_dir / "US-001.audit.2.md").write_text("latest", encoding="utf-8")

    result = cli.invoke(app, ["doctor", "--strict"])

    assert result.exit_code == 1, result.output
    assert "Hygiene" in result.output
    assert "poseidon clean" in result.output


def test_doctor_without_strict_warns_about_hygiene(tmp_path: Path, monkeypatch) -> None:
    _ready_doctor(tmp_path, monkeypatch)
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir()
    (specs_dir / "US-001.audit.1.md").write_text("old", encoding="utf-8")
    (specs_dir / "US-001.audit.2.md").write_text("latest", encoding="utf-8")

    result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "Hygiene" in result.output
    assert "poseidon clean" in result.output


@pytest.mark.parametrize("phase", ["1b", "goldfish", "02-egm-goldfish-audit"])
@pytest.mark.parametrize("resume_value", ["t19", "", "   "])
def test_cli_herdr_resume_rejected_for_phase_1b(
    tmp_path: Path, monkeypatch, phase: str, resume_value: str
) -> None:
    """US-044 T-5: Herdr --resume fails closed on Phase 1b before calling herdr.resume."""
    monkeypatch.chdir(tmp_path)
    herdr = Mock()

    with patch("poseidon.main.HerdrDelegator.from_settings", return_value=herdr):
        result = cli.invoke(
            app,
            ["run", "--phase", phase, "--executor", "herdr", "--resume", resume_value],
        )

    assert result.exit_code == 1
    assert result.stderr.strip() != ""
    herdr.resume.assert_not_called()
    herdr.execute.assert_not_called()


# --- US-046 T-2 & T-5: doctor unified skill resolution + minimal onboarding E2E ---


def _setup_claude_doctor_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(
        "version: 2\ndefault_role: tester\nroles:\n  tester:\n    executor: claude-code\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        "poseidon.main.shutil.which",
        lambda name: "C:/tools/claude.exe" if name == "claude" else None,
    )


def _flat_table(output: str) -> str:
    return " ".join(output.replace("│", " ").split())


def test_us046_t2_doctor_unified_skill_resolution_matrix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1) Absent local .meta-skills -> bundled pass (exit 0)
    ws_absent = tmp_path / "absent"
    ws_absent.mkdir()
    _setup_claude_doctor_env(ws_absent, monkeypatch)
    r_absent = cli.invoke(app, ["doctor"])
    assert r_absent.exit_code == 0, r_absent.output
    assert "Using 6 bundled canonical skill(s)" in _flat_table(r_absent.output)
    assert "0 canonical skills" not in _flat_table(r_absent.output)

    # 2) Empty regular local .meta-skills/ -> informative bundled pass (exit 0)
    ws_empty = tmp_path / "empty"
    ws_empty.mkdir()
    (ws_empty / ".meta-skills").mkdir()
    _setup_claude_doctor_env(ws_empty, monkeypatch)
    r_empty = cli.invoke(app, ["doctor"])
    assert r_empty.exit_code == 0, r_empty.output
    assert (
        "Using 6 bundled canonical skill(s) (local .meta-skills/ has 0 canonical skills)"
        in _flat_table(r_empty.output)
    )

    # 3) Partial local .meta-skills/ (2 canonical + 1 custom) -> L+B=6 pass (exit 0)
    ws_partial = tmp_path / "partial"
    ws_partial.mkdir()
    partial_skills = ws_partial / ".meta-skills"
    partial_skills.mkdir()
    (partial_skills / "00-context-bootstrap.md").write_text("# 0", encoding="utf-8")
    (partial_skills / "02-egm-goldfish-audit.md").write_text("# 1b", encoding="utf-8")
    (partial_skills / "99-custom.md").write_text("# extra", encoding="utf-8")
    _setup_claude_doctor_env(ws_partial, monkeypatch)
    r_partial = cli.invoke(app, ["doctor"])
    assert r_partial.exit_code == 0, r_partial.output
    assert "Found 2 local + 4 bundled skill file(s)" in _flat_table(r_partial.output)

    # 4) All 6 canonical local -> Found 6 local skill file(s) (exit 0)
    ws_full = tmp_path / "full"
    ws_full.mkdir()
    full_skills = ws_full / ".meta-skills"
    full_skills.mkdir()
    for name in provision.SKILL_FILES:
        (full_skills / name).write_text(f"# {name}", encoding="utf-8")
    _setup_claude_doctor_env(ws_full, monkeypatch)
    r_full = cli.invoke(app, ["doctor"])
    assert r_full.exit_code == 0, r_full.output
    assert "Found 6 local skill file(s)" in _flat_table(r_full.output)

    # 5) Local symlink conflict on 1 skill -> fail closed (exit 1, M=1 missing)
    conflict_file = partial_skills / "02-egm-goldfish-audit.md"
    _setup_claude_doctor_env(ws_partial, monkeypatch)
    original_lstat = os.lstat

    def _lstat_conflict(path):
        if Path(path) == conflict_file:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return original_lstat(path)

    monkeypatch.setattr(provision.os, "lstat", _lstat_conflict)
    r_conflict = cli.invoke(app, ["doctor"])
    assert r_conflict.exit_code == 1, r_conflict.output
    assert "Missing at" in _flat_table(r_conflict.output)
    assert "(1 missing)" in _flat_table(r_conflict.output)


def test_us046_t5_minimal_onboarding_e2e_empty_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("NVIDIA_NIM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        "poseidon.main.shutil.which",
        lambda name: "C:/tools/claude.exe" if name == "claude" else None,
    )

    init_res = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "claude-code"]
    )
    assert init_res.exit_code == 0, init_res.output
    assert (tmp_path / "config.yaml").is_file()
    assert (tmp_path / "specs").is_dir()
    cfg_text = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert "herdr" not in cfg_text
    assert "model_routing" not in cfg_text

    status_res = cli.invoke(app, ["status", "--json"])
    assert status_res.exit_code == 0, status_res.stderr
    assert status_res.stderr == ""
    payload = json.loads(status_res.stdout)
    assert payload["schema_version"] == 1
    assert all(p["ready"] is True for p in payload["phases"])
    assert len(payload["phases"]) == 6

    doc_res = cli.invoke(app, ["doctor"])
    assert doc_res.exit_code == 0, doc_res.output

    delegator = Mock()
    delegator.execute.return_value = "---\nstatus: draft\n---\n# Generated Spec"
    runner = PhaseRunner(delegator=delegator)
    out = runner.run("1a", None, executor="claude-code")
    assert "Generated Spec" in out
    bundled_1a = (
        Path(__file__).resolve().parents[1] / ".meta-skills" / "01-sdd-spec-writer.md"
    ).read_text(encoding="utf-8")
    assert bundled_1a.splitlines()[0] in delegator.execute.call_args.args[0]
