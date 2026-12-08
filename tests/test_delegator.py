import os
import subprocess
from unittest.mock import Mock, patch

import pytest

from poseidon import delegator as delegator_module
from poseidon.delegator import DelegationError, LocalCLIDelegator


def _cli_process(
    stdout: str = "",
    stderr: str = "",
    returncode: int = 0,
    *,
    hang: bool = False,
) -> Mock:
    """Build a Popen stand-in for LocalCLIDelegator."""
    process = Mock()
    process.pid = 4242
    if hang:
        process.poll.return_value = None
        process.communicate.side_effect = subprocess.TimeoutExpired(
            cmd="claude", timeout=1
        )
    else:
        process.poll.return_value = returncode
        process.communicate.return_value = (stdout, stderr)
    process.returncode = returncode
    process.wait.return_value = returncode
    return process


@pytest.mark.parametrize(
    ("cli_type", "expected_command"),
    [
        ("codex", ["codex", "exec", "-"]),
        ("opencode", ["opencode", "run"]),
    ],
)
def test_delegator_passes_prompt_via_stdin(cli_type: str, expected_command: list[str]) -> None:
    delegator = LocalCLIDelegator(executables={cli_type: expected_command[0]})
    process = _cli_process(stdout="resultado")

    with patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen:
        assert delegator.execute("prompt de prueba", cli_type) == "resultado"

    command = popen.call_args.args[0]
    assert command == expected_command
    assert "prompt de prueba" not in command
    assert popen.call_args.kwargs["shell"] is False
    assert popen.call_args.kwargs["stdin"] is subprocess.PIPE
    assert popen.call_args.kwargs["stdout"] is subprocess.PIPE
    assert process.communicate.call_args.kwargs["input"] == "prompt de prueba"


@pytest.mark.parametrize(
    ("cli_type", "expected_command"),
    [
        ("opencode", ["opencode", "run", "--model", "nvidia/test"]),
        (
            "claude-code",
            ["claude", "-p", "--output-format", "text", "--model", "nvidia/test"],
        ),
        ("codex", ["codex", "exec", "-", "--model", "nvidia/test"]),
    ],
)
def test_delegator_propagates_model_to_local_executors(
    cli_type: str, expected_command: list[str]
) -> None:
    delegator = LocalCLIDelegator(executables={cli_type: expected_command[0]})
    process = _cli_process(stdout="resultado")

    with patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen:
        delegator.execute("prompt", cli_type, model="nvidia/test")

    assert popen.call_args.args[0] == expected_command
    assert popen.call_args.kwargs["shell"] is False
    assert process.communicate.call_args.kwargs["input"] == "prompt"


def test_delegator_preserves_executable_path_with_spaces() -> None:
    executable = r"C:\Tools\Open Code\opencode.exe"
    delegator = LocalCLIDelegator(executables={"opencode": executable})
    process = _cli_process(stdout="resultado")

    with patch("poseidon.delegator.subprocess.Popen", return_value=process) as popen:
        delegator.execute("prompt", "opencode")

    assert popen.call_args.args[0][0] == executable


def test_delegator_raises_on_nonzero_return_code() -> None:
    delegator = LocalCLIDelegator(executables={"codex": "codex"})
    process = _cli_process(returncode=2, stderr="authentication failure")

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        with pytest.raises(DelegationError, match="code 2.*authentication"):
            delegator.execute("prompt", "codex")


def test_delegator_raises_on_timeout_and_kills_process_tree(monkeypatch) -> None:
    delegator = LocalCLIDelegator(
        timeout_seconds=1,
        executables={"claude-code": "claude"},
    )
    process = _cli_process(hang=True)
    taskkill = Mock()
    killpg = Mock()
    monkeypatch.setattr(delegator_module.subprocess, "run", taskkill)
    monkeypatch.setattr(delegator_module.os, "killpg", killpg, raising=False)
    # The mocked PID has no real process group, so on POSIX getpgid() would
    # raise and the code would fall back to process.kill().
    monkeypatch.setattr(delegator_module.os, "getpgid", lambda pid: pid, raising=False)

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        with pytest.raises(DelegationError, match="exceeded the 1-second timeout"):
            delegator.execute("prompt", "claude-code")

    assert taskkill.called or killpg.called


def test_delegator_adopts_artifact_written_by_the_cli(tmp_path) -> None:
    artifact = tmp_path / "specs" / "US-001.audit.1.md"
    artifact.parent.mkdir(parents=True)
    report = "---\neffective_verdict: audited\naudit_round: 1\n---\n# Auditoría\n"
    delegator = LocalCLIDelegator(executables={"opencode": "opencode"})
    process = _cli_process(stdout="transcript with tool calls")

    def write_report(input=None, timeout=None):
        artifact.write_text(report, encoding="utf-8")
        return "transcript with tool calls", ""

    process.communicate.side_effect = write_report

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        result = delegator.execute(
            "prompt", "opencode", artifact_path=artifact, phase_kind="goldfish"
        )

    assert result == report
    assert delegator.last_artifact_path == artifact
    assert artifact.read_text(encoding="utf-8") == report


def test_delegator_ignores_artifact_older_than_the_run(tmp_path) -> None:
    artifact = tmp_path / "specs" / "US-001.audit.1.md"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("---\neffective_verdict: audited\naudit_round: 1\n---\nstale\n")
    stale = 1_600_000_000.0
    os.utime(artifact, (stale, stale))
    delegator = LocalCLIDelegator(executables={"opencode": "opencode"})
    process = _cli_process(stdout="respuesta por stdout")

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        result = delegator.execute(
            "prompt", "opencode", artifact_path=artifact, phase_kind="goldfish"
        )

    assert result == "respuesta por stdout"
    assert delegator.last_artifact_path is None


def test_delegator_fails_on_fatal_error_without_artifact(tmp_path) -> None:
    artifact = tmp_path / "specs" / "US-001.audit.1.md"
    artifact.parent.mkdir(parents=True)
    delegator = LocalCLIDelegator(executables={"opencode": "opencode"})
    process = _cli_process(
        stdout="AI_APICallError: Free usage limit\nstream left open"
    )

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        with pytest.raises(DelegationError, match="Free usage limit"):
            delegator.execute(
                "prompt", "opencode", artifact_path=artifact, phase_kind="goldfish"
            )

    assert not artifact.exists()
    assert delegator.last_artifact_path is None


def test_delegator_never_overwrites_an_invalid_artifact(tmp_path) -> None:
    artifact = tmp_path / "specs" / "US-001.audit.1.md"
    artifact.parent.mkdir(parents=True)
    broken = "report without frontmatter"
    delegator = LocalCLIDelegator(executables={"opencode": "opencode"})
    process = _cli_process(stdout="raw transcript")

    def write_broken_report(input=None, timeout=None):
        artifact.write_text(broken, encoding="utf-8")
        return "raw transcript", ""

    process.communicate.side_effect = write_broken_report

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        with pytest.raises(DelegationError, match="not a valid artifact"):
            delegator.execute(
                "prompt", "opencode", artifact_path=artifact, phase_kind="goldfish"
            )

    assert artifact.read_text(encoding="utf-8") == broken
    assert delegator.last_artifact_path is None
