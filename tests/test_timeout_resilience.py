"""US-040: Antigravity flags, configurable CLI timeouts, and timeout adoption."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec
from typer.testing import CliRunner

from poseidon import utils
from poseidon.config_manager import ConfigManager
from poseidon.core import PhaseRunner
from poseidon.delegator import DelegationError, LocalCLIDelegator
from poseidon.exceptions import ArtifactValidationError, ConfigValidationError
from poseidon.main import app

REPO_ROOT = Path(__file__).resolve().parents[1]


def _cli_process(
    stdout: str = "",
    stderr: str = "",
    returncode: int = 0,
    side_effect: Exception | None = None,
) -> Mock:
    process = Mock()
    process.pid = 4242
    process.poll.return_value = returncode if side_effect is None else None
    if side_effect is not None:
        process.communicate.side_effect = side_effect
    else:
        process.communicate.return_value = (stdout, stderr)
    process.returncode = returncode
    process.wait.return_value = returncode
    return process


def _agy_ok(response: str = "ok") -> str:
    return (
        json.dumps(
            {"event": "result", "result": {"status": "SUCCESS", "response": response}},
            ensure_ascii=False,
        )
        + "\n"
    )


def _write_config(tmp_path: Path, data: dict[str, object]) -> Path:
    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return cfg


# --- T-1 (AC-1): --disable-slash-commands default-on for antigravity --------


def test_t1_antigravity_always_passes_disable_slash_commands() -> None:
    delegator = LocalCLIDelegator(executables={"antigravity": "agy"})

    with patch(
        "poseidon.delegator.subprocess.Popen",
        return_value=_cli_process(stdout=_agy_ok()),
    ) as popen:
        assert (
            delegator.execute("hello", "antigravity", model="gemini-4-neon-high") == "ok"
        )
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
    assert "--dangerously-skip-permissions" not in popen.call_args.args[0]

    with patch(
        "poseidon.delegator.subprocess.Popen",
        return_value=_cli_process(stdout=_agy_ok()),
    ) as popen2:
        assert delegator.execute("hello", "antigravity", model=None) == "ok"
    assert popen2.call_args.args[0] == [
        "agy",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--disable-slash-commands",
    ]


# --- T-2 (AC-2): ConfigManager timeout validation, precedence, CLI wiring ---


def test_t2_config_manager_validates_and_resolves_timeout_precedence(
    tmp_path: Path,
) -> None:
    cfg = _write_config(
        tmp_path,
        {
            "version": 2,
            "cli_timeout_seconds": 420,
            "roles": {
                "auditor": {
                    "executor": "antigravity",
                    "model": "gemini-4-neon-high",
                    "timeout_seconds": 600,
                },
                "tester": {
                    "executor": "antigravity",
                    "model": "claude-sonnet-5-5-medium",
                },
                "null_role": {
                    "executor": "antigravity",
                    "model": "gemini-helium-high",
                    "timeout_seconds": None,
                },
            },
            "phase_roles": {"4": "auditor", "2": "tester", "0": "null_role"},
        },
    )
    cm = ConfigManager(cfg)
    loaded = cm.load()
    assert loaded["cli_timeout_seconds"] == 420

    # role.timeout_seconds > cli_timeout_seconds > None (including via phase_roles)
    assert cm.resolve("4").timeout_seconds == 600.0
    assert isinstance(cm.resolve("4").timeout_seconds, float)
    assert cm.resolve("2").timeout_seconds == 420.0
    assert cm.resolve("0").timeout_seconds == 420.0

    # No roles defined -> role-less resolution still falls back to cli_timeout_seconds
    roleless = _write_config(tmp_path, {"version": 2, "cli_timeout_seconds": 180.5})
    assert ConfigManager(roleless).resolve("0").timeout_seconds == 180.5

    # Absent or null -> None
    empty = _write_config(tmp_path, {"version": 2, "cli_timeout_seconds": None})
    assert ConfigManager(empty).resolve("0").timeout_seconds is None

    # Invalid values rejected in both load() and resolve()
    for bad in (True, False, 0, -5, "300", float("nan"), float("inf"), [300], {"t": 1}):
        bad_top = _write_config(tmp_path, {"version": 2, "cli_timeout_seconds": bad})
        with pytest.raises(ConfigValidationError, match="cli_timeout_seconds"):
            ConfigManager(bad_top).load()
        with pytest.raises(ConfigValidationError, match="cli_timeout_seconds"):
            ConfigManager(bad_top).resolve("0")

        bad_role = _write_config(
            tmp_path,
            {
                "version": 2,
                "roles": {"tester": {"executor": "antigravity", "timeout_seconds": bad}},
            },
        )
        with pytest.raises(ConfigValidationError, match="timeout_seconds"):
            ConfigManager(bad_role).load()
        with pytest.raises(ConfigValidationError, match="timeout_seconds"):
            ConfigManager(bad_role).resolve("2", role="tester")


def test_t2_cli_run_wires_resolved_timeout_to_local_delegator(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_config(
        tmp_path,
        {
            "version": 2,
            "cli_timeout_seconds": 450,
            "roles": {
                "auditor": {
                    "executor": "antigravity",
                    "model": "gemini-4-neon-high",
                    "timeout_seconds": 540,
                }
            },
            "phase_roles": {"0": "auditor"},
        },
    )
    captured: list[LocalCLIDelegator | None] = []

    class FakeRunner:
        def __init__(self, delegator=None, herdr_delegator=None, model_routing=None):
            captured.append(delegator)

        def run(self, **kwargs):
            return "done"

    with patch("poseidon.core.PhaseRunner", FakeRunner):
        result = CliRunner().invoke(app, ["run", "--phase", "0"])
    assert result.exit_code == 0, result.output
    assert len(captured) == 1
    assert isinstance(captured[0], LocalCLIDelegator)
    assert captured[0].timeout_seconds == 540.0


# --- T-3 (AC-3): LocalCLIDelegator timeout adoption & validation ------------


def test_t3_delegator_timeout_adopts_newly_written_valid_artifact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("POSEIDON_TRACE", "1")
    artifact = tmp_path / "specs" / "US-040.drift.1.md"
    artifact.parent.mkdir(parents=True)
    valid_drift = "---\neffective_verdict: no-drift\n---\n# Drift\n"
    partial_stdout = (
        b'{"event":"step_update","step_update":{"step_index":0,"state":"DONE"}}\n'
    )
    order: list[str] = []

    def fake_communicate(input=None, timeout=None):
        artifact.write_text(valid_drift, encoding="utf-8")
        raise subprocess.TimeoutExpired(
            cmd=["agy"], timeout=timeout, output=partial_stdout, stderr=b""
        )

    process = _cli_process()
    process.communicate.side_effect = fake_communicate
    delegator = LocalCLIDelegator(timeout_seconds=15.0, executables={"antigravity": "agy"})

    def spy_kill(proc):
        order.append("kill")

    from poseidon.delegator import read_owned_artifact as real_read

    def spy_read(*args, **kwargs):
        order.append("read")
        return real_read(*args, **kwargs)

    with (
        patch("poseidon.delegator.subprocess.Popen", return_value=process),
        patch.object(delegator, "_kill_process_tree", side_effect=spy_kill),
        patch("poseidon.delegator.read_owned_artifact", side_effect=spy_read),
    ):
        result = delegator.execute(
            "prompt",
            "antigravity",
            artifact_path=artifact,
            phase_kind="drift",
            trace_root=tmp_path,
            run_id="run-adopt",
            timeout_seconds=20,
        )

    assert result == valid_drift
    assert order == ["kill", "read"]
    assert delegator.last_artifact_path == artifact
    assert delegator.adopted_after_timeout is True
    assert delegator.last_step_count == 1
    assert (tmp_path / ".poseidon" / "traces" / "run-adopt.jsonl").is_file()

    # Next execute() resets adopted_after_timeout to False even on early failure
    with pytest.raises(DelegationError):
        delegator.execute("   ", "antigravity")
    assert delegator.adopted_after_timeout is False
    assert delegator.last_artifact_path is None


def test_t3_delegator_timeout_rejects_missing_stale_or_invalid_artifact_and_validates_timeout_arg(
    tmp_path: Path,
) -> None:
    delegator = LocalCLIDelegator(timeout_seconds=10.0, executables={"antigravity": "agy"})

    # Invalid per-call timeout_seconds raises ValueError
    for bad in (True, 0, -1.0, float("nan"), float("inf"), "10"):
        with pytest.raises(ValueError, match="timeout_seconds"):
            delegator.execute("hello", "antigravity", timeout_seconds=bad)  # type: ignore[arg-type]

    # Missing artifact -> DelegationError
    missing = tmp_path / "specs" / "US-040.drift.1.md"
    timeout_exc = subprocess.TimeoutExpired(cmd=["agy"], timeout=10.0)
    expected_msg = r"^antigravity exceeded the 10\.0-second timeout\.$"
    with (
        patch(
            "poseidon.delegator.subprocess.Popen",
            return_value=_cli_process(side_effect=timeout_exc),
        ),
        patch.object(delegator, "_kill_process_tree"),
    ):
        with pytest.raises(DelegationError, match=expected_msg):
            delegator.execute(
                "hello", "antigravity", artifact_path=missing, phase_kind="drift"
            )
    assert delegator.adopted_after_timeout is False
    assert delegator.last_artifact_path is None

    # Stale artifact (mtime older than started_at - tolerance) -> DelegationError
    missing.parent.mkdir(parents=True, exist_ok=True)
    missing.write_text("---\neffective_verdict: no-drift\n---\n# Old\n", encoding="utf-8")
    os.utime(missing, (1_000_000, 1_000_000))
    with (
        patch(
            "poseidon.delegator.subprocess.Popen",
            return_value=_cli_process(side_effect=timeout_exc),
        ),
        patch.object(delegator, "_kill_process_tree"),
    ):
        with pytest.raises(DelegationError, match=expected_msg):
            delegator.execute(
                "hello", "antigravity", artifact_path=missing, phase_kind="drift"
            )
    assert delegator.adopted_after_timeout is False
    assert delegator.last_artifact_path is None

    # Newly written but structurally invalid artifact -> DelegationError
    def write_broken(input=None, timeout=None):
        missing.write_text("no frontmatter at all\n", encoding="utf-8")
        raise subprocess.TimeoutExpired(cmd=["agy"], timeout=timeout)

    proc_broken = _cli_process()
    proc_broken.communicate.side_effect = write_broken
    with (
        patch("poseidon.delegator.subprocess.Popen", return_value=proc_broken),
        patch.object(delegator, "_kill_process_tree"),
    ):
        with pytest.raises(DelegationError, match=expected_msg):
            delegator.execute(
                "hello", "antigravity", artifact_path=missing, phase_kind="drift"
            )
    assert delegator.adopted_after_timeout is False
    assert delegator.last_artifact_path is None


# --- T-4 (AC-4): PhaseRunner fail-closed validation, notice & event ---------


def test_t4_phase_runner_adopts_valid_post_timeout_artifact_with_warning_and_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    utils._LOG_FILE = None
    utils.clear_run_context()

    skill = tmp_path / ".meta-skills" / "02-egm-goldfish-audit.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("Goldfish instructions.\n", encoding="utf-8")
    spec = tmp_path / "specs" / "US-040.spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(
        make_spec(us_id="US-040", spec_version="0.1.0", status="draft"),
        encoding="utf-8",
    )
    artifact = tmp_path / "specs" / "US-040.audit.1.md"
    valid_report = make_report(
        spec_id="US-040",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )

    def write_and_timeout(input=None, timeout=None):
        artifact.write_text(valid_report, encoding="utf-8")
        raise subprocess.TimeoutExpired(cmd=["agy"], timeout=timeout)

    proc = _cli_process()
    proc.communicate.side_effect = write_and_timeout
    output = StringIO()
    delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
    runner = PhaseRunner(
        console=Console(file=output, force_terminal=False, color_system=None, width=120),
        delegator=delegator,
    )

    with (
        patch("poseidon.delegator.subprocess.Popen", return_value=proc),
        patch.object(delegator, "_kill_process_tree"),
    ):
        result = runner.run(
            "1b", str(spec), model_name="gemini-4-neon-high", executor="antigravity"
        )

    assert result == valid_report
    assert "status: audited" in spec.read_text(encoding="utf-8")
    assert "timed out after writing a valid artifact" in output.getvalue()

    log_lines = (tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    adopted_events = []
    for raw in log_lines:
        assert utils.validate_event(raw) is True
        parsed = json.loads(raw)
        if parsed["event"] == "artifact_adopted_after_timeout":
            adopted_events.append(parsed)
    assert len(adopted_events) == 1
    assert adopted_events[0]["phase"] == "1b"
    assert adopted_events[0]["executor"] == "antigravity"
    assert adopted_events[0]["artifact_path"] == "specs/US-040.audit.1.md"


def test_t4_phase_runner_rejects_semantically_invalid_post_timeout_artifact_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    utils._LOG_FILE = None
    utils.clear_run_context()

    skill = tmp_path / ".meta-skills" / "02-egm-goldfish-audit.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("Goldfish instructions.\n", encoding="utf-8")
    spec = tmp_path / "specs" / "US-040.spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(
        make_spec(us_id="US-040", spec_version="0.1.0", status="draft"),
        encoding="utf-8",
    )
    before = spec.read_bytes()
    artifact = tmp_path / "specs" / "US-040.audit.1.md"
    wrong_spec_report = make_report(
        spec_id="US-999",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )

    def write_and_timeout(input=None, timeout=None):
        artifact.write_text(wrong_spec_report, encoding="utf-8")
        raise subprocess.TimeoutExpired(cmd=["agy"], timeout=timeout)

    proc = _cli_process()
    proc.communicate.side_effect = write_and_timeout
    output = StringIO()
    delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
    runner = PhaseRunner(
        console=Console(file=output, force_terminal=False, color_system=None, width=120),
        delegator=delegator,
    )

    with (
        patch("poseidon.delegator.subprocess.Popen", return_value=proc),
        patch.object(delegator, "_kill_process_tree"),
    ):
        with pytest.raises(ArtifactValidationError, match="spec_id mismatch"):
            runner.run("1b", str(spec), model_name="gemini-4-neon-high", executor="antigravity")

    assert spec.read_bytes() == before
    assert "timed out after writing a valid artifact" not in output.getvalue()
    log_lines = (tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl").read_text(
        encoding="utf-8"
    ).splitlines()
    assert not any(
        json.loads(line)["event"] == "artifact_adopted_after_timeout" for line in log_lines
    )


# --- T-5 (AC-5): context docs reflect US-040 --------------------------------


def test_t5_context_docs_document_us040_flags_timeout_and_adoption() -> None:
    config_doc = (REPO_ROOT / "docs" / "context" / "config.md").read_text(encoding="utf-8")
    exec_doc = (REPO_ROOT / "docs" / "context" / "execution.md").read_text(encoding="utf-8")
    orch_doc = (REPO_ROOT / "docs" / "context" / "orchestrator.md").read_text(encoding="utf-8")

    for text in (config_doc, exec_doc, orch_doc):
        assert "US-040" in text
    assert "cli_timeout_seconds" in config_doc
    assert "roles.<r>.model" in config_doc or "model" in config_doc
    assert "--disable-slash-commands" in exec_doc
    assert "artifact_adopted_after_timeout" in orch_doc
