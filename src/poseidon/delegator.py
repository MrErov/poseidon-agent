"""Delegate prompts to local CLIs through isolated subprocesses."""

from __future__ import annotations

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


class LocalCLIDelegator:
    """Invoke CLIs without a shell, with explicit timeout and output capture."""

    _COMMANDS = {
        "claude-code": "claude",
        "codex": "codex",
        "opencode": "opencode",
    }
    _EXECUTABLE_ENV_VARS = {
        "claude-code": "POSEIDON_CLAUDE_CODE_BIN",
        "codex": "POSEIDON_CODEX_BIN",
        "opencode": "POSEIDON_OPENCODE_BIN",
    }
    _MAX_ERROR_OUTPUT = 2000
    _KILL_GRACE_SECONDS = 5.0

    def __init__(
        self,
        timeout_seconds: float = 300.0,
        executables: Mapping[str, str] | None = None,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        self.timeout_seconds = timeout_seconds
        self._executables = dict(executables or {})
        self.last_artifact_path: Path | None = None

    def execute(
        self,
        prompt: str,
        cli_type: str,
        model: str | None = None,
        artifact_path: Path | None = None,
        phase_kind: str | None = None,
    ) -> str:
        """Send a prompt to the selected CLI and return its textual stdout.

        When ``artifact_path`` is given, the report written by the CLI is
        adopted as-is; Poseidon never overwrites an artifact it does not own.
        """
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
        else:
            command = [executable, "run"]

        if model and model.strip():
            command.extend(["--model", model.strip()])

        self.last_artifact_path = None
        started_at = time.time()
        stdout, stderr, returncode = self._run(command, prompt, normalized_cli)

        if returncode != 0:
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

        output = (stdout or "").strip()
        if not output:
            details = self._error_details(stderr, "")
            raise DelegationError(
                f"{normalized_cli} returned empty output. {details}"
            )

        return output

    def _run(
        self, command: list[str], prompt: str, normalized_cli: str
    ) -> tuple[str, str, int]:
        """Run the CLI, killing its whole process tree when it times out."""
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
                input=prompt, timeout=self.timeout_seconds
            )
        except subprocess.TimeoutExpired as exc:
            self._kill_process_tree(process)
            raise DelegationError(
                f"{normalized_cli} exceeded the {self.timeout_seconds}-second timeout."
            ) from exc

        return stdout or "", stderr or "", process.returncode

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
        if executable is None:
            env_var = self._EXECUTABLE_ENV_VARS[cli_type]
            raise DelegationError(
                f"Could not find '{self._COMMANDS[cli_type]}' in PATH. "
                f"Install it or set {env_var}."
            )
        return executable

    @classmethod
    def _error_details(cls, stderr: str | None, stdout: str | None) -> str:
        details = (stderr or stdout or "No additional details.").strip()
        if len(details) > cls._MAX_ERROR_OUTPUT:
            return "…" + details[-cls._MAX_ERROR_OUTPUT :]
        return details
