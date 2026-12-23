"""US-039: opt-in scrubbed CLI traces (POSEIDON_TRACE=1) and Antigravity step_count."""

from __future__ import annotations

import inspect
import json
import subprocess
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console

from poseidon import utils
from poseidon.core import PhaseRunner
from poseidon.delegator import DelegationError, LocalCLIDelegator
from poseidon.exceptions import CompletionError
from poseidon.execution_engine import ExecutionEngine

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


def _agy_stream(*extra_events: dict[str, object], response: str = "ok") -> str:
    lines = [json.dumps(ev, ensure_ascii=False) for ev in extra_events]
    lines.append(
        json.dumps(
            {"event": "result", "result": {"status": "SUCCESS", "response": response}},
            ensure_ascii=False,
        )
    )
    return "\n".join(lines) + "\n"


# --- T-1 (AC-1): POSEIDON_TRACE gating, precedence, atomic confinement ------


def test_t1_is_trace_enabled_independent_of_log_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("POSEIDON_TRACE", raising=False)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    assert utils.is_trace_enabled() is False

    monkeypatch.setenv("POSEIDON_TRACE", "0")
    assert utils.is_trace_enabled() is False

    monkeypatch.setenv("POSEIDON_TRACE", "true")
    assert utils.is_trace_enabled() is False

    # POSEIDON_LOG_JSON=1 alone must not create .poseidon/traces during execute
    delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
    process = _cli_process(stdout=_agy_stream())
    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        delegator.execute("hello", "antigravity", trace_root=tmp_path, run_id="run-1")
    assert not (tmp_path / ".poseidon" / "traces").exists()

    monkeypatch.setenv("POSEIDON_TRACE", " 1 ")
    assert utils.is_trace_enabled() is True


def test_t1_current_run_id_and_execute_override_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("POSEIDON_TRACE", "1")
    utils.clear_run_context()
    assert utils.current_run_id() is None

    delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
    process = _cli_process(stdout=_agy_stream())

    # No run_id and no active context -> skips silently
    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        delegator.execute("hello", "antigravity", trace_root=tmp_path)
    assert not (tmp_path / ".poseidon" / "traces").exists()

    # Active run context provides default run_id
    utils.set_run_context(
        run_id="ctx-run-1",
        phase_id="0",
        attempt=1,
        spec_hash="0" * 12,
        executor="antigravity",
        model="gemini-4-neon-high",
        policy_version="2",
        parent_span_id="",
    )
    try:
        assert utils.current_run_id() == "ctx-run-1"
        # Default trace_root falls back to get_working_dir()
        monkeypatch.chdir(tmp_path)
        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            delegator.execute("hello", "antigravity")
        assert (tmp_path / ".poseidon" / "traces" / "ctx-run-1.jsonl").is_file()

        # Explicit run_id="" skips silently without falling back to current_run_id()
        other_root = tmp_path / "other"
        other_root.mkdir()
        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            delegator.execute("hello", "antigravity", trace_root=other_root, run_id="")
        assert not (other_root / ".poseidon" / "traces").exists()

        # Explicit trace_root and run_id override get_working_dir() and current_run_id()
        with patch("poseidon.delegator.subprocess.Popen", return_value=process):
            delegator.execute(
                "hello", "antigravity", trace_root=other_root, run_id="explicit-2"
            )
        assert (other_root / ".poseidon" / "traces" / "explicit-2.jsonl").is_file()
        assert not (other_root / ".poseidon" / "traces" / "ctx-run-1.jsonl").exists()
    finally:
        utils.clear_run_context()


def test_t1_write_cli_trace_atomic_overwrite_and_confinement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Pure writer: works even when POSEIDON_TRACE is unset
    monkeypatch.delenv("POSEIDON_TRACE", raising=False)
    first = utils.write_cli_trace(tmp_path, "run-1", '{"event":"init"}\n')
    assert first == tmp_path / ".poseidon" / "traces" / "run-1.jsonl"
    assert first.read_text(encoding="utf-8") == '{"event": "init"}\n'

    # Repeated call overwrites atomically and leaves no .tmp files
    second = utils.write_cli_trace(tmp_path, "run-1", '{"event":"result"}\n')
    assert second == first
    assert first.read_text(encoding="utf-8") == '{"event": "result"}\n'
    assert list(first.parent.glob("*.tmp")) == []

    # Invalid run_ids rejected without raising
    for bad_id in ("", ".", "..", "../escape", "a/b", "a\\b", "ok\n", "bad id"):
        assert utils.write_cli_trace(tmp_path, bad_id, '{"a":1}\n') is None

    # Tiny or non-positive max_bytes rejected without raising
    assert utils.write_cli_trace(tmp_path, "run-small", '{"a":1}\n', max_bytes=0) is None
    assert utils.write_cli_trace(tmp_path, "run-small", '{"a":1}\n', max_bytes=5) is None
    assert not (tmp_path / ".poseidon" / "traces" / "run-small.jsonl").exists()

    # Symlink escape rejected when platform permits symlinks
    outside = tmp_path / "outside"
    outside.mkdir()
    link_root = tmp_path / "symroot"
    (link_root / ".poseidon").mkdir(parents=True)
    link_traces = link_root / ".poseidon" / "traces"
    try:
        link_traces.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    assert utils.write_cli_trace(link_root, "run-sym", '{"a":1}\n') is None
    assert list(outside.iterdir()) == []


# --- T-2 (AC-2): scrubbing, multi-line PEM, raw lines, timeout/truncation ---


def test_t2_scrub_text_secrets_redacts_all_patterns() -> None:
    pem = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEpAIBAAKCAQEA1234567890SECRETBODY\n"
        "-----END RSA PRIVATE KEY-----"
    )
    sample = (
        f"Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc_123\n"
        f"openai=sk-proj1234567890abcdef1234\n"
        f"google=AIzaSyA1234567890abcdef12345\n"
        f"github=ghp_1234567890abcdefghij123456\n"
        f"gitlab=glpat-1234567890abcdef1234\n"
        f"slack=xoxb-1234567890-abcdef123456\n"
        f"MY_API_KEY=super_secret_val\n"
        f"DB_PASSWORD: 'quoted_pass'\n"
        f"{pem}\n"
    )
    scrubbed = utils.scrub_text_secrets(sample)
    assert "Bearer [REDACTED]" in scrubbed
    assert "MY_API_KEY=[REDACTED]" in scrubbed
    assert "DB_PASSWORD: [REDACTED]" in scrubbed
    for secret in (
        "eyJhbGciOiJIUzI1NiJ9",
        "sk-proj1234567890abcdef1234",
        "AIzaSyA1234567890abcdef12345",
        "ghp_1234567890abcdefghij123456",
        "glpat-1234567890abcdef1234",
        "xoxb-1234567890-abcdef123456",
        "super_secret_val",
        "quoted_pass",
        "SECRETBODY",
    ):
        assert secret not in scrubbed


def test_t2_write_cli_trace_multiline_pem_json_raw_timeout_and_truncation(
    tmp_path: Path,
) -> None:
    raw = (
        "\n"
        '{"event": "init", "token": "secret-tok", "msg": "Bearer abc123xyz"}\n'
        '[{"api_key": "k1", "note": "sk-1234567890abcdefghij"}]\n'
        "42\n"
        "plain line with MY_SECRET=topsecret\n"
        "-----BEGIN PRIVATE KEY-----\n"
        "LINE_ONE_KEY_BODY_LEAK_CHECK\n"
        "LINE_TWO_KEY_BODY_LEAK_CHECK\n"
        "-----END PRIVATE KEY-----\n"
    )
    path = utils.write_cli_trace(tmp_path, "run-scrub", raw, timed_out=True)
    assert path is not None
    text = path.read_text(encoding="utf-8")
    for leaked in (
        "secret-tok",
        "abc123xyz",
        "k1",
        "sk-1234567890abcdefghij",
        "topsecret",
        "LINE_ONE_KEY_BODY_LEAK_CHECK",
        "LINE_TWO_KEY_BODY_LEAK_CHECK",
    ):
        assert leaked not in text

    records = [json.loads(line) for line in text.splitlines()]
    assert records[0]["token"] == "[REDACTED]"
    assert "Bearer [REDACTED]" in records[0]["msg"]
    assert records[1] == [{"api_key": "[REDACTED]", "note": "[REDACTED]"}]
    assert records[2] == {"event": "raw_line", "line": "42"}
    assert records[3]["event"] == "raw_line"
    assert "MY_SECRET=[REDACTED]" in records[3]["line"]
    assert records[-1] == {"event": "trace_timeout", "timed_out": True}

    # Truncation enforces <= max_bytes and ends with trace_truncated
    big = "\n".join(json.dumps({"event": "step_update", "i": i}) for i in range(50)) + "\n"
    trunc_path = utils.write_cli_trace(
        tmp_path, "run-trunc", big, timed_out=True, max_bytes=180
    )
    assert trunc_path is not None
    raw_bytes = trunc_path.read_bytes()
    assert len(raw_bytes) <= 180
    trunc_records = [json.loads(line) for line in raw_bytes.decode("utf-8").splitlines()]
    assert trunc_records[-1] == {"event": "trace_truncated", "timed_out": True}


# --- T-3 (AC-3): TimeoutExpired partial stdout, nonzero exit, isolation -----


@pytest.mark.parametrize(
    ("partial_out", "expected_steps"),
    [
        (
            b'{"event":"step_update","step_update":{"step_index":0,"state":"DONE"}}\n'
            b'{"event":"step_update","step_update":{"step_index":1,"state":"RUNNING"}}\n',
            2,
        ),
        (
            '{"event":"step_update","step_update":{"step_index":0,"state":"DONE"}}\n',
            1,
        ),
        (None, 0),
    ],
)
def test_t3_delegator_timeout_preserves_partial_stdout_and_writes_trace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    partial_out: bytes | str | None,
    expected_steps: int,
) -> None:
    monkeypatch.setenv("POSEIDON_TRACE", "1")
    delegator = LocalCLIDelegator(timeout_seconds=12.0, executables={"antigravity": "agy"})
    timeout_exc = subprocess.TimeoutExpired(
        cmd=["agy"], timeout=12.0, output=partial_out, stderr=b"partial err"
    )
    process = _cli_process(side_effect=timeout_exc)

    with (
        patch("poseidon.delegator.subprocess.Popen", return_value=process),
        patch.object(delegator, "_kill_process_tree") as kill_mock,
    ):
        with pytest.raises(
            DelegationError, match="^antigravity exceeded the 12.0-second timeout\\.$"
        ):
            delegator.execute(
                "hello", "antigravity", trace_root=tmp_path, run_id="run-timeout"
            )

    kill_mock.assert_called_once_with(process)
    assert delegator.last_step_count == expected_steps
    trace_file = tmp_path / ".poseidon" / "traces" / "run-timeout.jsonl"
    assert trace_file.is_file()
    records = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines()]
    assert records[-1] == {"event": "trace_timeout", "timed_out": True}


def test_t3_delegator_writes_trace_on_nonzero_exit_and_isolates_trace_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("POSEIDON_TRACE", "1")
    delegator = LocalCLIDelegator(executables={"antigravity": "agy"})
    err_stream = (
        '{"event":"step_update","step_update":{"step_index":0,"state":"DONE"}}\n'
        '{"event":"result","result":{"status":"ERROR","error":"boom"}}\n'
    )
    process = _cli_process(stdout=err_stream, returncode=3)

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        with pytest.raises(DelegationError, match="exited with code 3"):
            delegator.execute(
                "hello", "antigravity", trace_root=tmp_path, run_id="run-err"
            )
    assert (tmp_path / ".poseidon" / "traces" / "run-err.jsonl").is_file()
    assert delegator.last_step_count == 1

    # Trace write failure must never alter execution outcome
    ok_proc = _cli_process(stdout=_agy_stream(response="clean"))
    with (
        patch("poseidon.delegator.subprocess.Popen", return_value=ok_proc),
        patch("poseidon.delegator.write_cli_trace", side_effect=RuntimeError("disk boom")),
    ):
        assert (
            delegator.execute(
                "hello", "antigravity", trace_root=tmp_path, run_id="run-ok"
            )
            == "clean"
        )


# --- T-4 (AC-4): step_count calculation, ExecutionEngine, PhaseRunner -------


def test_t4_antigravity_step_count_and_engine_mirror() -> None:
    # Distinct non-bool int step_index values
    stream = _agy_stream(
        {"event": "step_update", "step_update": {"step_index": 0, "state": "RUNNING"}},
        {"event": "step_update", "step_update": {"step_index": 0, "state": "DONE"}},
        {"event": "step_update", "step_update": {"step_index": True, "state": "DONE"}},
        {"event": "step_update", "step_update": {"step_index": 1, "state": "DONE"}},
    )
    delegator = LocalCLIDelegator(executables={"antigravity": "agy", "codex": "codex"})
    engine = ExecutionEngine(delegator=delegator)

    # Signature unchanged
    params = list(inspect.signature(ExecutionEngine.execute).parameters)
    assert params == [
        "self",
        "messages",
        "executor",
        "model_name",
        "herdr_agent",
        "phase_kind",
        "artifact_path",
        "cancel_event",
    ]

    with patch("poseidon.delegator.subprocess.Popen", return_value=_cli_process(stdout=stream)):
        assert (
            engine.execute(
                [{"role": "user", "content": "hi"}],
                "antigravity",
                model_name="gemini-4-neon-high",
            )
            == "ok"
        )
    assert delegator.last_step_count == 2
    assert engine.last_step_count == 2
    assert engine.last_usage is None

    # Fallback to state == "DONE" when no non-bool int step_index exists
    fallback_stream = _agy_stream(
        {"event": "step_update", "step_update": {"step_index": True, "state": "DONE"}},
        {"event": "step_update", "step_update": {"state": "RUNNING"}},
        {"event": "step_update", "step_update": {"state": "DONE"}},
    )
    with patch(
        "poseidon.delegator.subprocess.Popen",
        return_value=_cli_process(stdout=fallback_stream),
    ):
        engine.execute([{"role": "user", "content": "hi"}], "antigravity")
    assert engine.last_step_count == 2

    # Non-antigravity local CLI sets last_step_count to None
    with patch(
        "poseidon.delegator.subprocess.Popen",
        return_value=_cli_process(stdout="plain codex output"),
    ):
        engine.execute([{"role": "user", "content": "hi"}], "codex")
    assert delegator.last_step_count is None
    assert engine.last_step_count is None

    # Preserved on DelegationError -> CompletionError
    err_stream = '{"event":"step_update","step_update":{"step_index":0,"state":"DONE"}}\n'
    with patch(
        "poseidon.delegator.subprocess.Popen",
        return_value=_cli_process(stdout=err_stream, returncode=2),
    ):
        with pytest.raises(CompletionError):
            engine.execute([{"role": "user", "content": "hi"}], "antigravity")
    assert engine.last_step_count == 1
    assert engine.last_usage is None

    # Early DelegationError (before subprocess) resets stale last_step_count to None
    with pytest.raises(CompletionError):
        engine.execute([{"role": "user", "content": "   "}], "antigravity")
    assert delegator.last_step_count is None
    assert engine.last_step_count is None


def test_t4_phase_runner_logs_step_count_on_llm_response_only_when_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    monkeypatch.delenv("POSEIDON_TRACE", raising=False)
    utils._LOG_FILE = None
    utils.clear_run_context()

    skill = tmp_path / ".meta-skills" / "00-context-bootstrap.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("Bootstrap instructions.\n", encoding="utf-8")

    runner = PhaseRunner(
        console=Console(file=StringIO(), force_terminal=False, color_system=None, width=120),
        delegator=LocalCLIDelegator(executables={"antigravity": "agy"}),
    )
    stream = _agy_stream(
        {"event": "step_update", "step_update": {"step_index": 0, "state": "DONE"}},
        {"event": "step_update", "step_update": {"step_index": 1, "state": "DONE"}},
        {"event": "step_update", "step_update": {"step_index": 2, "state": "DONE"}},
        response="context ok",
    )
    with patch("poseidon.delegator.subprocess.Popen", return_value=_cli_process(stdout=stream)):
        runner.run("0", None, model_name="gemini-4-neon-high", executor="antigravity")

    api_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="api ok"))]
    )
    with patch("poseidon.core.litellm.completion", return_value=api_resp):
        runner.run("0", None, model_name="m", executor="api")

    log_path = tmp_path / ".poseidon" / "logs" / "poseidon.log.jsonl"
    raw_lines = log_path.read_text(encoding="utf-8").splitlines()
    responses = []
    for raw_line in raw_lines:
        assert utils.validate_event(raw_line) is True
        parsed = json.loads(raw_line)
        if parsed["event"] == "llm_response":
            responses.append(parsed)
    assert len(responses) == 2
    assert responses[0]["executor"] == "antigravity"
    assert responses[0]["step_count"] == 3
    assert responses[1]["executor"] == "api"
    assert "step_count" not in responses[1]


# --- T-5 (AC-5): context docs reflect US-039 --------------------------------


def test_t5_context_docs_document_us039_trace_and_step_count() -> None:
    for rel in (
        "docs/context/shared_kernel.md",
        "docs/context/execution.md",
        "docs/context/orchestrator.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "US-039" in text
        assert "POSEIDON_TRACE" in text
        assert "step_count" in text
