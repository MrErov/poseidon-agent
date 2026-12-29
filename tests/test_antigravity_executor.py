"""US-033: Antigravity local executor tests."""

from __future__ import annotations

import json
import os
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec
from typer.testing import CliRunner

from poseidon.config_manager import ConfigManager
from poseidon.core import PhaseRunner
from poseidon.delegator import DelegationError, LocalCLIDelegator
from poseidon.doctor import extended_checks
from poseidon.exceptions import CompletionError
from poseidon.execution_engine import ExecutionEngine
from poseidon.main import _EXECUTOR_CHOICES, app

ROOT = Path(__file__).resolve().parents[1]
cli = CliRunner()


@pytest.fixture(autouse=True)
def _clear_executor_env(monkeypatch: pytest.MonkeyPatch):
    for name in (
        "POSEIDON_ANTIGRAVITY_BIN",
        "POSEIDON_CLAUDE_CODE_BIN",
        "POSEIDON_CODEX_BIN",
        "POSEIDON_OPENCODE_BIN",
    ):
        monkeypatch.delenv(name, raising=False)


def _cli_process(
    stdout: str = "",
    stderr: str = "",
    returncode: int = 0,
) -> Mock:
    process = Mock()
    process.pid = 4242
    process.poll.return_value = returncode
    process.communicate.return_value = (stdout, stderr)
    process.returncode = returncode
    process.wait.return_value = returncode
    return process


def _result_payload(
    response: str | None = "resultado",
    *,
    status: str = "SUCCESS",
    error: str | None = None,
    omit_response: bool = False,
) -> dict[str, object]:
    payload: dict[str, object] = {"status": status, "response": response}
    if omit_response:
        payload.pop("response")
    if error is not None:
        payload["error"] = error
    return payload


def _stream(*payloads: dict[str, object]) -> str:
    lines = [
        json.dumps(
            {
                "event": "init",
                "conversation_id": "conv-1",
                "init": {"model": "gemini-4-neon-high"},
            }
        ),
        json.dumps(
            {
                "event": "step_update",
                "step_update": {"step_index": 0, "state": "DONE"},
            }
        ),
    ]
    lines.extend(
        json.dumps({"event": "result", "result": payload}, ensure_ascii=False)
        for payload in payloads
    )
    return "\n".join(lines) + "\n"


def _ok_stream(response: str = "resultado") -> str:
    return _stream(_result_payload(response))


def _home_agy(tmp_path: Path) -> Path:
    bin_dir = tmp_path / ".gemini" / "bin"
    bin_dir.mkdir(parents=True)
    name = "agy.exe" if os.name == "nt" else "agy"
    candidate = bin_dir / name
    candidate.write_text("stub", encoding="utf-8")
    return candidate


def _one(checks, name: str):
    matches = [check for check in checks if check.name == name]
    assert len(matches) == 1, [(check.name, check.status) for check in checks]
    return matches[0]


def _write_goldfish_inputs(tmp_path: Path) -> Path:
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir()
    (skills_dir / "02-egm-goldfish-audit.md").write_text(
        "Instrucciones inmutables de la fase.", encoding="utf-8"
    )
    spec_file = tmp_path / "US-001.md"
    spec_file.write_text(
        make_spec(us_id="US-001", contracts="Contenido de prueba."),
        encoding="utf-8",
    )
    return spec_file


def _console(output: StringIO) -> Console:
    return Console(file=output, force_terminal=False, color_system=None, width=120)


class TestAntigravityDelegator:
    def test_uses_stream_json_stdin_and_model_argv(self) -> None:
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=_ok_stream("OK\n"))

        with patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen:
            assert (
                delegator.execute(
                    "prompt de prueba",
                    "antigravity",
                    model="gemini-4-neon-high",
                )
                == "OK"
            )

        command = popen.call_args.args[0]
        assert command == [
            "agy",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--disable-slash-commands",
            "--model",
            "gemini-4-neon-high",
        ]
        assert "prompt de prueba" not in command
        assert "--dangerously-skip-permissions" not in command
        assert popen.call_args.kwargs["shell"] is False
        assert popen.call_args.kwargs["stdin"] is not None
        assert process.communicate.call_args.kwargs["input"] == (
            json.dumps(
                {"event": "user", "message": {"content": "prompt de prueba"}},
                ensure_ascii=False,
            )
            + "\n"
        )

    @pytest.mark.parametrize("model", [None, "", "   "])
    def test_omits_model_flag_when_model_is_absent_or_blank(
        self, model: str | None
    ) -> None:
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=_ok_stream())

        with patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen:
            delegator.execute("prompt", "antigravity", model=model)

        assert popen.call_args.args[0] == [
            "agy",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--disable-slash-commands",
        ]

    def test_resolves_antigravity_from_env_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        executable = tmp_path / "custom" / "agy.exe"
        monkeypatch.setenv("POSEIDON_ANTIGRAVITY_BIN", str(executable))
        delegator = LocalCLIDelegator()
        process = _cli_process(stdout=_ok_stream())

        with (
            patch(
                "poseidon.delegator.shutil.which",
                side_effect=AssertionError("PATH should not be queried"),
            ),
            patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen,
        ):
            delegator.execute("prompt", "antigravity")

        assert popen.call_args.args[0][0] == str(executable)

    def test_resolves_antigravity_from_path(self) -> None:
        delegator = LocalCLIDelegator()
        process = _cli_process(stdout=_ok_stream())

        with (
            patch(
                "poseidon.delegator.shutil.which",
                return_value="C:/tools/agy.exe",
            ) as which,
            patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen,
        ):
            delegator.execute("prompt", "antigravity")

        which.assert_called_once_with("agy")
        assert popen.call_args.args[0][0] == "C:/tools/agy.exe"

    def test_resolves_antigravity_from_home_fallback(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        candidate = _home_agy(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        delegator = LocalCLIDelegator()
        process = _cli_process(stdout=_ok_stream())

        with (
            patch("poseidon.delegator.shutil.which", return_value=None),
            patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen,
        ):
            delegator.execute("prompt", "antigravity")

        assert popen.call_args.args[0][0] == str(candidate)

    def test_missing_antigravity_binary_names_env_var(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        with patch("poseidon.delegator.shutil.which", return_value=None):
            with pytest.raises(DelegationError) as exc_info:
                LocalCLIDelegator().execute("prompt", "antigravity")

        message = str(exc_info.value)
        assert "agy" in message
        assert "POSEIDON_ANTIGRAVITY_BIN" in message

    def test_uses_last_result_event_and_ignores_malformed_lines(self) -> None:
        stdout = "\n".join(
            [
                "not-json",
                json.dumps(
                    {
                        "event": "result",
                        "result": _result_payload(status="ERROR", error="old error"),
                    }
                ),
                json.dumps({"event": "step_update", "step_update": {"state": "DONE"}}),
                json.dumps(
                    {
                        "event": "result",
                        "result": _result_payload("respuesta final\n"),
                    }
                ),
            ]
        )
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=stdout)

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            assert (
                delegator.execute("prompt", "antigravity")
                == "respuesta final"
            )

    def test_nonzero_exit_surfaces_result_error(self) -> None:
        stdout = _stream(
            _result_payload(
                status="ERROR",
                response="",
                error="invalid model selection: model not recognized",
            )
        )
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=stdout, stderr="stderr fallback", returncode=1)

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            with pytest.raises(DelegationError) as exc_info:
                delegator.execute("prompt", "antigravity", model="bad-model")

        message = str(exc_info.value)
        assert "code 1" in message
        assert "invalid model selection" in message

    def test_non_success_result_with_zero_exit_fails(self) -> None:
        stdout = _stream(
            _result_payload(
                status="ERROR",
                response="",
                error="quota exhausted",
            )
        )
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=stdout)

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            with pytest.raises(DelegationError) as exc_info:
                delegator.execute("prompt", "antigravity")

        message = str(exc_info.value)
        assert "ERROR" in message
        assert "quota exhausted" in message

    def test_missing_result_event_fails_with_actionable_error(self) -> None:
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout="plain text without result\n")

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            with pytest.raises(DelegationError, match="no result"):
                delegator.execute("prompt", "antigravity")

    @pytest.mark.parametrize(
        "payload",
        [
            {"status": "SUCCESS"},
            {"status": "SUCCESS", "response": 123},
            {"status": "SUCCESS", "response": ["text"]},
        ],
    )
    def test_invalid_response_shape_fails(self, payload: dict[str, object]) -> None:
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=_stream(payload))

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            with pytest.raises(DelegationError, match="response"):
                delegator.execute("prompt", "antigravity")

    def test_empty_response_fails(self) -> None:
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=_ok_stream("  \n"), stderr="warning")

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            with pytest.raises(DelegationError, match="empty output"):
                delegator.execute("prompt", "antigravity")

    def test_adopts_artifact_written_by_antigravity(self, tmp_path: Path) -> None:
        artifact = tmp_path / "specs" / "US-001.audit.1.md"
        artifact.parent.mkdir(parents=True)
        report = make_report(spec_id="US-001", audit_round=1, verdict="audited")
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process()

        def fake_communicate(input=None, timeout=None):
            artifact.write_text(report, encoding="utf-8")
            return _ok_stream("transcript que no debe guardarse"), ""

        process.communicate.side_effect = fake_communicate

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            result = delegator.execute(
                "prompt",
                "antigravity",
                artifact_path=artifact,
                phase_kind="goldfish",
            )

        assert result == report
        assert delegator.last_artifact_path == artifact
        assert artifact.read_text(encoding="utf-8") == report

    def test_invalid_artifact_written_by_antigravity_is_not_overwritten(
        self, tmp_path: Path
    ) -> None:
        artifact = tmp_path / "specs" / "US-001.audit.1.md"
        artifact.parent.mkdir(parents=True)
        broken = "report without frontmatter"
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process()

        def fake_communicate(input=None, timeout=None):
            artifact.write_text(broken, encoding="utf-8")
            return _ok_stream("raw transcript"), ""

        process.communicate.side_effect = fake_communicate

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            with pytest.raises(DelegationError, match="not a valid artifact"):
                delegator.execute(
                    "prompt",
                    "antigravity",
                    artifact_path=artifact,
                    phase_kind="goldfish",
                )

        assert artifact.read_text(encoding="utf-8") == broken
        assert delegator.last_artifact_path is None

    def test_falls_back_to_parsed_response_without_artifact(
        self, tmp_path: Path
    ) -> None:
        artifact = tmp_path / "specs" / "US-001.audit.1.md"
        artifact.parent.mkdir(parents=True)
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(stdout=_ok_stream("respuesta por stdout"))

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            result = delegator.execute(
                "prompt",
                "antigravity",
                artifact_path=artifact,
                phase_kind="goldfish",
            )

        assert result == "respuesta por stdout"
        assert delegator.last_artifact_path is None
        assert not artifact.exists()

    def test_fatal_marker_without_artifact_fails(self, tmp_path: Path) -> None:
        artifact = tmp_path / "specs" / "US-001.audit.1.md"
        artifact.parent.mkdir(parents=True)
        delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
        process = _cli_process(
            stdout=_ok_stream("AI_APICallError: Free usage limit\nstream left open")
        )

        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            with pytest.raises(DelegationError, match="Free usage limit"):
                delegator.execute(
                    "prompt",
                    "antigravity",
                    artifact_path=artifact,
                    phase_kind="goldfish",
                )

        assert not artifact.exists()
        assert delegator.last_artifact_path is None


class TestAntigravityConfig:
    def test_config_resolves_antigravity_roles_and_cli_overrides(
        self, tmp_path: Path
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(
            """version: 2
default_role: tester
roles:
  architect:
    executor: antigravity
    model: gemini-4-neon-high
  tester:
    executor: antigravity
    model: claude-sonnet-5-5-medium
phase_roles:
  1b: architect
  2: tester
""",
            encoding="utf-8",
        )
        manager = ConfigManager(config)

        architect = manager.resolve("1b")
        assert architect.role == "architect"
        assert architect.executor == "antigravity"
        assert architect.model == "gemini-4-neon-high"

        tester = manager.resolve("2")
        assert tester.role == "tester"
        assert tester.executor == "antigravity"
        assert tester.model == "claude-sonnet-5-5-medium"

        model_override = manager.resolve("2", cli_model="gemini-4-neon-low")
        assert model_override.executor == "antigravity"
        assert model_override.model == "gemini-4-neon-low"

        api_override = manager.resolve(
            "1b", cli_executor="api", cli_model="nvidia_nim/custom"
        )
        assert api_override.executor == "api"
        assert api_override.model == "nvidia_nim/custom"

    def test_config_init_offers_antigravity_and_drops_api_models(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        (tmp_path / "config.yaml").write_text(
            """version: 2
default_role: tester
roles:
  architect:
    executor: api
    model: nvidia_nim/architect-model
  tester:
    executor: opencode
    model: nvidia_nim/tester-model
    runtime: herdr
    name_prefix: poseidon-tester
""",
            encoding="utf-8",
        )
        offered: list[str] = []

        def fake_select(prompt, choices=None, default=None):
            assert prompt.startswith("How should Poseidon run")
            offered.extend(choice.value for choice in choices)
            return SimpleNamespace(ask=lambda: "antigravity")

        monkeypatch.setattr("poseidon.main.questionary.select", fake_select)

        result = cli.invoke(app, ["config", "init", "--force"])

        assert result.exit_code == 0, result.output
        assert "antigravity" in offered
        assert any(
            value == "antigravity" and "Antigravity" in label
            for label, value in _EXECUTOR_CHOICES
        )
        data = yaml.safe_load(
            (tmp_path / "config.yaml").read_text(encoding="utf-8")
        )
        assert data["roles"]["architect"] == {"executor": "antigravity"}
        assert data["roles"]["tester"]["executor"] == "antigravity"
        assert "model" not in data["roles"]["tester"]
        assert "runtime" not in data["roles"]["tester"]
        resolved = ConfigManager(tmp_path / "config.yaml").resolve("2")
        assert resolved.executor == "antigravity"
        assert resolved.model is None

        normalized = " ".join(result.output.split())
        assert "Antigravity" in normalized
        assert "Google AI Pro" in normalized
        assert "agy" in normalized
        assert "POSEIDON_ANTIGRAVITY_BIN" in normalized

    def test_config_init_remembers_existing_antigravity(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        (tmp_path / "config.yaml").write_text(
            """version: 2
default_role: tester
roles:
  tester:
    executor: antigravity
    model: gemini-4-neon-high
""",
            encoding="utf-8",
        )
        seen_defaults: list[str] = []

        def fake_select(prompt, choices=None, default=None):
            seen_defaults.append(default)
            return SimpleNamespace(ask=lambda: default)

        monkeypatch.setattr("poseidon.main.questionary.select", fake_select)

        result = cli.invoke(app, ["config", "init", "--force"])

        assert result.exit_code == 0, result.output
        assert seen_defaults == ["antigravity"]
        data = yaml.safe_load(
            (tmp_path / "config.yaml").read_text(encoding="utf-8")
        )
        assert data["roles"]["tester"]["executor"] == "antigravity"

    def test_reference_config_routes_phases_to_antigravity_models(
        self, tmp_path: Path
    ) -> None:
        config = tmp_path / "config.yaml"
        config.write_text(
            """version: 2
default_role: tester
roles:
  scout:
    executor: antigravity
    model: gemini-helium-high
    name_prefix: poseidon-scout
  architect:
    executor: antigravity
    model: gemini-4-neon-xhigh
    name_prefix: poseidon-architect
  auditor:
    executor: antigravity
    model: claude-opus-5-5-high
    name_prefix: poseidon-auditor
  tester:
    executor: antigravity
    model: claude-sonnet-5-5-medium
    name_prefix: poseidon-tester
phase_roles:
  0: scout
  1a: architect
  1b: auditor
  2: tester
  3: tester
  4: auditor
""",
            encoding="utf-8",
        )
        manager = ConfigManager(config)
        expected = {
            "0": ("scout", "gemini-helium-high"),
            "1a": ("architect", "gemini-4-neon-xhigh"),
            "1b": ("auditor", "claude-opus-5-5-high"),
            "2": ("tester", "claude-sonnet-5-5-medium"),
            "3": ("tester", "claude-sonnet-5-5-medium"),
            "4": ("auditor", "claude-opus-5-5-high"),
        }
        for phase, (role, model) in expected.items():
            resolved = manager.resolve(phase)
            assert resolved.role == role
            assert resolved.executor == "antigravity"
            assert resolved.model == model
            assert resolved.herdr["name_prefix"] == f"poseidon-{role}"


class TestAntigravityExecution:
    def test_execution_engine_routes_antigravity_to_local_delegator(self) -> None:
        delegator = Mock()
        delegator.execute.return_value = "respuesta antigravity"
        engine = ExecutionEngine(delegator=delegator)
        messages = [{"role": "user", "content": "hola"}]
        artifact = Path("specs/US-001.audit.1.md")

        with patch(
            "poseidon.execution_engine.litellm.completion"
        ) as completion:
            result = engine.execute(
                messages,
                "antigravity",
                "gemini-4-neon-high",
                phase_kind="goldfish",
                artifact_path=artifact,
            )

        assert result == "respuesta antigravity"
        assert engine.last_usage is None
        completion.assert_not_called()
        delegator.execute.assert_called_once()
        args, kwargs = delegator.execute.call_args
        assert "hola" in args[0]
        assert args[1] == "antigravity"
        assert kwargs == {
            "model": "gemini-4-neon-high",
            "artifact_path": artifact,
            "phase_kind": "goldfish",
        }

    def test_execution_engine_wraps_antigravity_delegation_error(self) -> None:
        delegator = Mock()
        delegator.execute.side_effect = DelegationError("fallo agy")
        engine = ExecutionEngine(delegator=delegator)

        with patch("poseidon.execution_engine.litellm.completion") as completion:
            with pytest.raises(
                CompletionError,
                match="Could not execute with 'antigravity': fallo agy",
            ):
                engine.execute(
                    [{"role": "user", "content": "hola"}],
                    "antigravity",
                    "gemini-4-neon-high",
                )

        completion.assert_not_called()

    def test_phase_runner_antigravity_saves_parsed_response_when_no_artifact(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _write_goldfish_inputs(tmp_path)
        monkeypatch.chdir(tmp_path)
        output = StringIO()
        runner = PhaseRunner(console=_console(output))
        report = make_report(
            spec_id="US-001",
            audit_round=1,
            verdict="audited",
            note="Reporte",
        ).strip()
        process = _cli_process(stdout=_ok_stream(report))

        with (
            patch("poseidon.delegator.shutil.which", return_value="agy"),
            patch(
                "poseidon.delegator.subprocess.Popen", return_value=process
            ) as popen,
            patch("poseidon.core.litellm.completion") as completion,
        ):
            result = runner.run(
                "1b",
                str(spec_file),
                "gemini-4-neon-high",
                executor="antigravity",
            )

        artifact = tmp_path / "specs" / "US-001.audit.1.md"
        assert result == report
        assert artifact.read_text(encoding="utf-8") == report
        assert "Saved to specs/US-001.audit.1.md" in output.getvalue()
        popen.assert_called_once()
        assert popen.call_args.args[0] == [
            "agy",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--disable-slash-commands",
            "--model",
            "gemini-4-neon-high",
        ]
        stdin_payload = json.loads(
            process.communicate.call_args.kwargs["input"]
        )
        assert stdin_payload["event"] == "user"
        assert (
            "Instrucciones inmutables de la fase."
            in stdin_payload["message"]["content"]
        )
        assert "specs/US-001.audit.1.md" in stdin_payload["message"]["content"]
        completion.assert_not_called()

    def test_phase_runner_antigravity_keeps_written_artifact(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec_file = _write_goldfish_inputs(tmp_path)
        specs_dir = tmp_path / "specs"
        specs_dir.mkdir()
        artifact = specs_dir / "US-001.audit.1.md"
        report = make_report(
            spec_id="US-001",
            audit_round=1,
            verdict="audited",
            note="Reporte",
        ).strip()
        process = _cli_process()

        def fake_communicate(input=None, timeout=None):
            artifact.write_text(report, encoding="utf-8")
            return _ok_stream("transcript que no debe guardarse"), ""

        process.communicate.side_effect = fake_communicate
        monkeypatch.chdir(tmp_path)
        output = StringIO()
        runner = PhaseRunner(console=_console(output))

        with (
            patch("poseidon.delegator.shutil.which", return_value="agy"),
            patch("poseidon.delegator.subprocess.Popen", return_value=process),
            patch("poseidon.core.litellm.completion") as completion,
        ):
            result = runner.run(
                "1b",
                str(spec_file),
                "claude-sonnet-5-5-medium",
                executor="antigravity",
            )

        assert result == report
        assert artifact.read_text(encoding="utf-8") == report
        assert "Kept the artifact written by antigravity" in output.getvalue()
        completion.assert_not_called()


class TestAntigravityDoctor:
    def test_override_passes_without_execution(self, tmp_path: Path) -> None:
        binary = tmp_path / "agy.exe"
        binary.write_text("stub", encoding="utf-8")

        with patch("poseidon.doctor.os.access", return_value=True):
            checks = extended_checks(
                tmp_path,
                {"antigravity"},
                {"POSEIDON_ANTIGRAVITY_BIN": str(binary)},
                which=lambda name: None,
            )

        check = _one(checks, "Antigravity CLI")
        assert check.status == "pass"
        assert "POSEIDON_ANTIGRAVITY_BIN" in check.detail

    def test_path_discovery_uses_agy_binary(self, tmp_path: Path) -> None:
        which = Mock(return_value="C:/tools/agy.exe")

        checks = extended_checks(
            tmp_path,
            {"antigravity"},
            {},
            which=which,
        )

        check = _one(checks, "Antigravity CLI")
        assert check.status == "pass"
        assert "C:/tools/agy.exe" in check.detail
        which.assert_called_once_with("agy")

    def test_home_fallback_is_accepted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        candidate = _home_agy(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path)

        checks = extended_checks(
            tmp_path,
            {"antigravity"},
            {},
            which=lambda name: None,
        )

        check = _one(checks, "Antigravity CLI")
        assert check.status == "pass"
        assert str(candidate) in check.detail

    def test_missing_binary_fails_with_env_var(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "empty-home")

        checks = extended_checks(
            tmp_path,
            {"antigravity"},
            {},
            which=lambda name: None,
        )

        check = _one(checks, "Antigravity CLI")
        assert check.status == "fail"
        assert "agy" in check.detail
        assert "POSEIDON_ANTIGRAVITY_BIN" in check.detail

    def test_cli_doctor_ready_without_api_key(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        skills = tmp_path / ".meta-skills"
        skills.mkdir()
        (skills / "00-context-bootstrap.md").write_text(
            "Bootstrap", encoding="utf-8"
        )
        (tmp_path / "config.yaml").write_text(
            """version: 2
default_role: tester
roles:
  tester:
    executor: antigravity
    model: gemini-4-neon-high
""",
            encoding="utf-8",
        )
        for name in (
            "NVIDIA_NIM_API_KEY",
            "OPENAI_API_KEY",
            "ANTHROPIC_API_KEY",
        ):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setattr(
            "poseidon.main.load_dotenv", lambda *args, **kwargs: False
        )
        monkeypatch.setattr(
            "poseidon.main.shutil.which",
            lambda name: "C:/tools/agy.exe" if name == "agy" else None,
        )

        result = cli.invoke(app, ["doctor", "--security"])

        assert result.exit_code == 0, result.output
        normalized = " ".join(result.output.split())
        assert "Antigravity CLI" in normalized
        assert "not needed" in normalized
        assert "NVIDIA NIM API Key" in normalized
        assert "antigravity uses" in normalized
        assert "executor-native approvals" in normalized


class TestAntigravityDocs:
    @pytest.mark.parametrize(
        "relative_path",
        [
            "docs/executors.md",
            "docs/es/executors.md",
            "docs/pt/executors.md",
        ],
    )
    def test_executor_docs_document_antigravity(self, relative_path: str) -> None:
        text = (ROOT / relative_path).read_text(encoding="utf-8")
        lowered = text.lower()
        assert "antigravity" in lowered
        assert "agy" in lowered
        assert "POSEIDON_ANTIGRAVITY_BIN" in text
        assert "stream-json" in lowered

    @pytest.mark.parametrize(
        "relative_path",
        ["README.md", "README.es.md", "README.pt.md"],
    )
    def test_readmes_mention_antigravity(self, relative_path: str) -> None:
        text = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "antigravity" in text.lower()


def test_antigravity_opt_in_auto_approve_flag_and_config_validation(tmp_path: Path) -> None:
    from poseidon.config_manager import ConfigValidationError

    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "version: 2\n"
        "roles:\n"
        "  tester:\n"
        "    executor: antigravity\n"
        "    model: gemini-4-neon-medium\n"
        "    auto_approve: true\n"
        "  auditor:\n"
        "    executor: antigravity\n"
        "    model: gemini-helium-high\n",
        encoding="utf-8",
    )
    resolved_yes = ConfigManager(cfg).resolve("2", role="tester")
    assert resolved_yes.auto_approve is True
    resolved_no = ConfigManager(cfg).resolve("1b", role="auditor")
    assert resolved_no.auto_approve is False

    bad_cfg = tmp_path / "bad.yaml"
    bad_cfg.write_text(
        "version: 2\nroles:\n  tester:\n    executor: antigravity\n    auto_approve: 'yes'\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigValidationError, match="auto_approve"):
        ConfigManager(bad_cfg).resolve("2", role="tester")

    captured: list[list[str]] = []

    def _fake_run(self, command, *_args, **_kwargs):
        captured.append(list(command))
        return _ok_stream("ok"), "", 0, False

    with patch.object(LocalCLIDelegator, "_run", _fake_run):
        LocalCLIDelegator(executables={"antigravity": "agy"}, auto_approve=False).execute(
            "hello", "antigravity"
        )
        LocalCLIDelegator(executables={"antigravity": "agy"}, auto_approve=True).execute(
            "hello", "antigravity"
        )

    assert "--dangerously-skip-permissions" not in captured[0]
    assert "--dangerously-skip-permissions" in captured[1]


def test_goldfish_prompt_allows_direct_response_without_write_file() -> None:
    from poseidon.prompt_builder import PromptBuilder

    msgs = PromptBuilder().build_messages(
        phase="1b",
        spec_path=Path("specs/US-002.spec.md"),
        cold_memory="audit rules",
        artifact_path=Path("specs/US-002.audit.1.md"),
        phase_kind="goldfish",
    )
    user_msg = msgs[-1]["content"]
    assert "--- POSEIDON ARTIFACT OWNERSHIP ---" in user_msg
    assert "Return the complete audit report directly in your response" in user_msg
    assert "do not fail if file-writing tools are unavailable" in user_msg
