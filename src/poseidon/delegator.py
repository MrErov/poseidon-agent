"""Delegate prompts to local CLIs through isolated subprocesses."""

from __future__ import annotations

import json
import math
import os
import shutil
import signal
import subprocess
import time
from collections.abc import Mapping
from pathlib import Path

from poseidon.artifacts import read_owned_artifact, was_written_since
from poseidon.exceptions import DelegationError
from poseidon.failures import find_fatal_error
from poseidon.utils import (
    current_run_id,
    get_working_dir,
    is_trace_enabled,
    write_cli_trace,
)


class LocalCLIDelegator:
    """Invoke CLIs without a shell, with explicit timeout and output capture."""

    _COMMANDS = {
        "claude-code": "claude",
        "codex": "codex",
        "opencode": "opencode",
        "antigravity": "agy",
    }
    _EXECUTABLE_ENV_VARS = {
        "claude-code": "POSEIDON_CLAUDE_CODE_BIN",
        "codex": "POSEIDON_CODEX_BIN",
        "opencode": "POSEIDON_OPENCODE_BIN",
        "antigravity": "POSEIDON_ANTIGRAVITY_BIN",
    }
    _MAX_ERROR_OUTPUT = 2000
    _KILL_GRACE_SECONDS = 5.0

    @staticmethod
    def _validate_timeout_seconds(value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("timeout_seconds must be greater than zero")
        numeric = float(value)
        if not math.isfinite(numeric) or numeric <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        return numeric

    def __init__(
        self,
        timeout_seconds: float = 300.0,
        executables: Mapping[str, str] | None = None,
        *,
        auto_approve: bool = False,
    ) -> None:
        self._validate_timeout_seconds(timeout_seconds)
        self.timeout_seconds = timeout_seconds
        self.auto_approve = bool(auto_approve)
        self._executables = dict(executables or {})
        self.last_artifact_path: Path | None = None
        self.last_step_count: int | None = None
        self.adopted_after_timeout: bool = False

    def execute(
        self,
        prompt: str,
        cli_type: str,
        model: str | None = None,
        artifact_path: Path | None = None,
        phase_kind: str | None = None,
        *,
        trace_root: Path | None = None,
        run_id: str | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        """Send a prompt to the selected CLI and return its textual stdout.

        When ``artifact_path`` is given, the report written by the CLI is
        adopted as-is; Poseidon never overwrites an artifact it does not own.
        """
        self.last_artifact_path = None
        self.last_step_count = None
        self.adopted_after_timeout = False
        effective_timeout = (
            self.timeout_seconds
            if timeout_seconds is None
            else self._validate_timeout_seconds(timeout_seconds)
        )
        normalized_cli = cli_type.strip().lower()
        if normalized_cli not in self._COMMANDS:
            supported = ", ".join(sorted(self._COMMANDS))
            raise DelegationError(
                f"Unsupported local CLI: '{cli_type}'. Options: {supported}."
            )
        if not prompt.strip():
            raise DelegationError("Cannot delegate an empty prompt.")

        executable = self._resolve_executable(normalized_cli)
        if normalized_cli == "claude-code":
            command = [executable, "-p", "--output-format", "text"]
        elif normalized_cli == "codex":
            command = [executable, "exec", "-"]
        elif normalized_cli == "antigravity":
            command = [
                executable,
                "--input-format",
                "stream-json",
                "--output-format",
                "stream-json",
                "--disable-slash-commands",
            ]
            if self.auto_approve:
                command.append("--dangerously-skip-permissions")
        else:
            command = [executable, "run"]

        if model and model.strip():
            command.extend(["--model", model.strip()])

        stdin_payload = prompt
        if normalized_cli == "antigravity":
            stdin_payload = (
                json.dumps(
                    {"event": "user", "message": {"content": prompt}},
                    ensure_ascii=False,
                )
                + "\n"
            )

        started_at = time.time()
        stdout, stderr, returncode, timed_out = self._run(
            command,
            stdin_payload,
            normalized_cli,
            timeout_seconds=effective_timeout,
        )

        if normalized_cli == "antigravity":
            self.last_step_count = self._antigravity_step_count(stdout)

        if is_trace_enabled():
            effective_run_id = run_id if run_id is not None else current_run_id()
            if isinstance(effective_run_id, str) and effective_run_id.strip():
                effective_root = (
                    Path(trace_root) if trace_root is not None else get_working_dir()
                )
                try:
                    write_cli_trace(
                        effective_root,
                        effective_run_id,
                        stdout,
                        timed_out=timed_out,
                    )
                except Exception:
                    pass

        if timed_out:
            if artifact_path is not None:
                owned = read_owned_artifact(
                    artifact_path, phase_kind, modified_since=started_at
                )
                if owned is not None:
                    path, content, _ = owned
                    self.last_artifact_path = path
                    self.adopted_after_timeout = True
                    return content
            raise DelegationError(
                f"{normalized_cli} exceeded the {effective_timeout}-second timeout."
            )

        if returncode != 0:
            if normalized_cli == "antigravity":
                result = self._antigravity_result(stdout)
                details = self._antigravity_error_details(result, stderr, stdout)
            else:
                details = self._error_details(stderr, stdout)
            raise DelegationError(
                f"{normalized_cli} exited with code {returncode}: {details}"
            )

        if artifact_path is not None:
            owned = read_owned_artifact(
                artifact_path, phase_kind, modified_since=started_at
            )
            if owned is not None:
                path, content, _ = owned
                self.last_artifact_path = path
                return content
            if was_written_since(artifact_path, started_at):
                raise DelegationError(
                    f"{normalized_cli} wrote {artifact_path}, but it is not a valid "
                    "artifact. Poseidon left the file untouched."
                )
            failure = find_fatal_error(f"{stdout}\n{stderr}")
            if failure:
                raise DelegationError(
                    f"{normalized_cli} failed without writing "
                    f"{artifact_path}: {failure}"
                )

        if normalized_cli == "antigravity":
            result = self._antigravity_result(stdout)
            if result is None:
                details = self._error_details(stderr, "")
                raise DelegationError(
                    f"{normalized_cli} returned no result event in stream-json "
                    f"output. {details}"
                )
            status = result.get("status")
            if status != "SUCCESS":
                error = result.get("error")
                if isinstance(error, str) and error.strip():
                    detail = error.strip()
                else:
                    detail = self._error_details(stderr, "")
                raise DelegationError(
                    f"{normalized_cli} returned result status {status!r}: {detail}"
                )
            response = result.get("response")
            if not isinstance(response, str):
                raise DelegationError(
                    f"{normalized_cli} result is missing a string response."
                )
            output = response.strip()
        else:
            output = (stdout or "").strip()

        if not output:
            details = self._error_details(stderr, "")
            raise DelegationError(
                f"{normalized_cli} returned empty output. {details}"
            )

        return output

    @staticmethod
    def _antigravity_result(stdout: str) -> dict[str, object] | None:
        """Return the last stream-json ``result`` payload, if any."""
        last_result: dict[str, object] | None = None
        for raw_line in (stdout or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict) or event.get("event") != "result":
                continue
            payload = event.get("result")
            if isinstance(payload, dict):
                last_result = payload
        return last_result

    @classmethod
    def _antigravity_error_details(
        cls,
        result: dict[str, object] | None,
        stderr: str | None,
        stdout: str | None,
    ) -> str:
        if result is not None:
            error = result.get("error")
            if isinstance(error, str) and error.strip():
                return cls._truncate(error.strip())
            response = result.get("response")
            if isinstance(response, str) and response.strip():
                return cls._truncate(response.strip())
        return cls._error_details(stderr, stdout)

    @staticmethod
    def _antigravity_step_count(stdout: str) -> int:
        """Count distinct non-bool integer step_index values in step_update events."""
        indices: set[int] = set()
        done_count = 0
        for raw_line in (stdout or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict) or event.get("event") != "step_update":
                continue
            payload = event.get("step_update")
            if not isinstance(payload, dict):
                continue
            step_index = payload.get("step_index")
            if isinstance(step_index, int) and not isinstance(step_index, bool):
                indices.add(step_index)
            if payload.get("state") == "DONE":
                done_count += 1
        return len(indices) if indices else done_count

    @staticmethod
    def _decode_stream(value: bytes | str | None) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("utf-8", errors="replace")
        return value

    def _run(
        self,
        command: list[str],
        prompt: str,
        normalized_cli: str,
        timeout_seconds: float | None = None,
    ) -> tuple[str, str, int, bool]:
        """Run the CLI, killing its whole process tree when it times out."""
        effective_timeout = (
            self.timeout_seconds if timeout_seconds is None else timeout_seconds
        )
        popen_options: dict[str, object] = {}
        if os.name == "nt":
            popen_options["creationflags"] = getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            popen_options["start_new_session"] = True

        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                **popen_options,
            )
        except OSError as exc:
            raise DelegationError(
                f"Could not start {normalized_cli} with '{command[0]}': {exc}"
            ) from exc

        try:
            stdout, stderr = process.communicate(
                input=prompt, timeout=effective_timeout
            )
        except subprocess.TimeoutExpired as exc:
            self._kill_process_tree(process)
            return (
                self._decode_stream(exc.stdout),
                self._decode_stream(exc.stderr),
                -1,
                True,
            )

        return stdout or "", stderr or "", process.returncode, False

    @classmethod
    def _kill_process_tree(cls, process: subprocess.Popen[str]) -> None:
        """Kill the CLI and every process it started."""
        if process.poll() is not None:
            return
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                    shell=False,
                )
            except OSError:
                process.kill()
        else:
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGKILL)
            except (OSError, ProcessLookupError, PermissionError):
                process.kill()
        try:
            process.wait(timeout=cls._KILL_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()

    def _resolve_executable(self, cli_type: str) -> str:
        override = self._executables.get(cli_type) or os.getenv(
            self._EXECUTABLE_ENV_VARS[cli_type], ""
        ).strip()
        if override:
            return override

        executable = shutil.which(self._COMMANDS[cli_type])
        if executable is not None:
            return executable

        if cli_type == "antigravity":
            fallback = self._antigravity_home_binary()
            if fallback is not None:
                return str(fallback)

        env_var = self._EXECUTABLE_ENV_VARS[cli_type]
        raise DelegationError(
            f"Could not find '{self._COMMANDS[cli_type]}' in PATH. "
            f"Install it or set {env_var}."
        )

    @staticmethod
    def _antigravity_home_binary() -> Path | None:
        bin_dir = Path.home() / ".gemini" / "bin"
        names = ("agy.exe", "agy") if os.name == "nt" else ("agy", "agy.exe")
        for name in names:
            candidate = bin_dir / name
            if candidate.is_file():
                return candidate
        return None

    @classmethod
    def _error_details(cls, stderr: str | None, stdout: str | None) -> str:
        details = (stderr or stdout or "No additional details.").strip()
        return cls._truncate(details)

    @classmethod
    def _truncate(cls, details: str) -> str:
        if len(details) > cls._MAX_ERROR_OUTPUT:
            return "…" + details[-cls._MAX_ERROR_OUTPUT :]
        return details
