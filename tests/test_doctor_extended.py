"""US-007: extended offline Doctor checks (TDD seed)."""

from __future__ import annotations

import os
import subprocess
import sys
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from typer.testing import CliRunner

from poseidon.doctor import DoctorCheck, extended_checks
from poseidon.main import app

cli = CliRunner()


@pytest.fixture(autouse=True)
def _clear_otel_env(monkeypatch: pytest.MonkeyPatch):
    for name in (
        "POSEIDON_OTLP_ENDPOINT",
        "POSEIDON_OTLP_METRICS_ENDPOINT",
        "POSEIDON_CLAUDE_CODE_BIN",
        "POSEIDON_CODEX_BIN",
        "POSEIDON_OPENCODE_BIN",
    ):
        monkeypatch.delenv(name, raising=False)


def _run(
    root: Path,
    executors: set[str] | None = None,
    environ: dict[str, str] | None = None,
    which=None,
) -> list[DoctorCheck]:
    return extended_checks(
        root,
        executors or set(),
        environ or {},
        which=which or (lambda name: None),
    )


def _one(checks: list[DoctorCheck], name: str) -> DoctorCheck:
    matches = [check for check in checks if check.name == name]
    assert len(matches) == 1, [(check.name, check.status) for check in checks]
    return matches[0]


def _ready_workspace(root: Path) -> None:
    skills = root / ".meta-skills"
    skills.mkdir()
    (skills / "00-context-bootstrap.md").write_text("Bootstrap", encoding="utf-8")
    (root / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  tester:\n"
        "    executor: claude-code\n",
        encoding="utf-8",
    )


class TestExecutorOverrides:
    def test_existing_executable_override_passes_without_execution(
        self, tmp_path: Path
    ) -> None:
        binary = tmp_path / "claude.exe"
        binary.write_text("not executed")
        environ = {"POSEIDON_CLAUDE_CODE_BIN": str(binary)}

        with (
            patch("poseidon.doctor.os.access", return_value=True),
            patch("subprocess.Popen", side_effect=AssertionError("executed")),
        ):
            checks = _run(tmp_path, {"claude-code"}, environ)

        result = _one(checks, "Claude Code CLI")
        assert result.status == "pass"
        assert "POSEIDON_CLAUDE_CODE_BIN" in result.detail

    def test_missing_override_fails_with_variable_and_reason(
        self, tmp_path: Path
    ) -> None:
        environ = {"POSEIDON_CODEX_BIN": str(tmp_path / "missing.exe")}

        result = _one(
            _run(tmp_path, {"codex"}, environ),
            "Codex CLI",
        )

        assert result.status == "fail"
        assert "POSEIDON_CODEX_BIN" in result.detail
        assert "not found" in result.detail

    def test_non_executable_override_fails(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        binary = tmp_path / "codex.exe"
        binary.write_text("not executable")
        monkeypatch.setattr(
            "poseidon.doctor.os.access",
            lambda path, mode: mode != os.X_OK,
        )

        result = _one(
            _run(
                tmp_path,
                {"codex"},
                {"POSEIDON_CODEX_BIN": str(binary)},
            ),
            "Codex CLI",
        )

        assert result.status == "fail"
        assert "POSEIDON_CODEX_BIN" in result.detail
        assert "not executable" in result.detail

    def test_path_fallback_uses_injected_resolver(self, tmp_path: Path) -> None:
        which = Mock(return_value="C:/tools/claude.exe")

        result = _one(
            _run(tmp_path, {"claude-code"}, which=which),
            "Claude Code CLI",
        )

        assert result.status == "pass"
        assert "C:/tools/claude.exe" in result.detail
        which.assert_called_once_with("claude")


class TestDependencyDiscovery:
    def test_api_litellm_probe_matrix(self, tmp_path: Path) -> None:
        with patch("poseidon.doctor.find_spec", return_value=None):
            missing = _one(_run(tmp_path, {"api"}), "LiteLLM")
        with patch("poseidon.doctor.find_spec", return_value=object()):
            present = _one(_run(tmp_path, {"api"}), "LiteLLM")

        assert missing.status == "fail"
        assert "litellm" in missing.detail
        assert present.status == "pass"

    @pytest.mark.parametrize(
        ("variable", "path", "row"),
        [
            ("POSEIDON_OTLP_ENDPOINT", "/v1/traces", "OTLP traces packages"),
            ("POSEIDON_OTLP_METRICS_ENDPOINT", "/v1/metrics", "OTLP metrics packages"),
        ],
    )
    def test_otel_distribution_matrix(
        self, tmp_path: Path, variable: str, path: str, row: str
    ) -> None:
        environ = {variable: f"http://localhost:4318{path}"}
        with patch(
            "poseidon.doctor.distribution",
            side_effect=PackageNotFoundError("opentelemetry-sdk"),
        ):
            missing = _one(_run(tmp_path, environ=environ), row)
        with patch("poseidon.doctor.distribution", return_value=SimpleNamespace()):
            present = _one(_run(tmp_path, environ=environ), row)

        assert missing.status == "fail"
        assert "opentelemetry" in missing.detail
        assert present.status == "pass"

    def test_only_declared_probes_are_used_and_unused_integrations_are_silent(
        self, tmp_path: Path
    ) -> None:
        find_spec = Mock(return_value=object())
        distribution = Mock(return_value=SimpleNamespace())
        environ = {"POSEIDON_OTLP_ENDPOINT": "http://localhost/v1/traces"}

        with (
            patch("poseidon.doctor.find_spec", find_spec),
            patch("poseidon.doctor.distribution", distribution),
        ):
            checks = _run(tmp_path, {"api"}, environ)

        find_spec.assert_called_once_with("litellm")
        assert distribution.call_args_list == [
            (("opentelemetry-sdk",),),
            (("opentelemetry-exporter-otlp-proto-http",),),
        ]
        assert not any("metrics" in check.name for check in checks)

        local = _run(tmp_path, {"claude-code"})
        assert not any(
            check.name in {"LiteLLM", "OTLP traces packages", "OTLP metrics packages"}
            for check in local
        )


class TestEndpointValidation:
    @pytest.mark.parametrize(
        "url",
        [
            "http://localhost/v1/traces",
            "https://user:pass@example.test:443/v1/traces",
            "http://localhost:1/v1/traces",
            "http://localhost:65535/v1/traces",
        ],
    )
    def test_valid_trace_urls(self, tmp_path: Path, url: str) -> None:
        with patch("poseidon.doctor.distribution", return_value=SimpleNamespace()):
            result = _one(
                _run(tmp_path, environ={"POSEIDON_OTLP_ENDPOINT": url}),
                "OTLP traces endpoint",
            )

        assert result.status == "pass"
        assert "POSEIDON_OTLP_ENDPOINT" in result.detail
        assert url not in result.detail
        assert "user:pass" not in result.detail
        assert "example.test" not in result.detail

    @pytest.mark.parametrize(
        "url",
        [
            "ftp://localhost/v1/traces",
            "http:///v1/traces",
            "http://localhost:0/v1/traces",
            "http://localhost:65536/v1/traces",
            "http://localhost:abc/v1/traces",
            "http://localhost/v1/metrics",
            "http://localhost/v1/traces?x=1",
            "http://localhost/v1/traces#fragment",
        ],
    )
    def test_invalid_trace_urls_fail(self, tmp_path: Path, url: str) -> None:
        with patch("poseidon.doctor.distribution", return_value=SimpleNamespace()):
            result = _one(
                _run(tmp_path, environ={"POSEIDON_OTLP_ENDPOINT": url}),
                "OTLP traces endpoint",
            )

        assert result.status == "fail"
        assert "POSEIDON_OTLP_ENDPOINT" in result.detail
        assert url not in result.detail

    def test_metrics_requires_exact_metrics_path(self, tmp_path: Path) -> None:
        with patch("poseidon.doctor.distribution", return_value=SimpleNamespace()):
            valid = _one(
                _run(
                    tmp_path,
                    environ={
                        "POSEIDON_OTLP_METRICS_ENDPOINT": "http://localhost/v1/metrics"
                    },
                ),
                "OTLP metrics endpoint",
            )
            invalid = _one(
                _run(
                    tmp_path,
                    environ={
                        "POSEIDON_OTLP_METRICS_ENDPOINT": "http://localhost/v1/traces"
                    },
                ),
                "OTLP metrics endpoint",
            )

        assert valid.status == "pass"
        assert invalid.status == "fail"

    def test_cli_never_renders_endpoint_secrets(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _ready_workspace(tmp_path)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
        monkeypatch.setattr(
            "poseidon.main.shutil.which",
            lambda name: "C:/tools/claude.exe" if name == "claude" else None,
        )
        monkeypatch.setattr("poseidon.doctor.distribution", lambda name: SimpleNamespace())
        monkeypatch.setenv(
            "POSEIDON_OTLP_ENDPOINT",
            "https://trace-user:trace-secret@trace.example.test:4318/v1/traces",
        )
        monkeypatch.setenv(
            "POSEIDON_OTLP_METRICS_ENDPOINT",
            "https://metric-user:metric-secret@metric.example.test:4318/v1/metrics",
        )

        result = cli.invoke(app, ["doctor"])

        assert result.exit_code == 0, result.output
        assert "POSEIDON_OTLP_ENDPOINT" in result.output
        assert "POSEIDON_OTLP_METRICS_ENDPOINT" in result.output
        for secret in (
            "trace-user",
            "trace-secret",
            "metric-user",
            "metric-secret",
            "trace.example.test",
            "metric.example.test",
        ):
            assert secret not in result.output


class TestPermissions:
    def test_missing_root_fails(self, tmp_path: Path) -> None:
        root = tmp_path / "missing"

        result = _one(_run(root), "Workspace permissions")

        assert result.status == "fail"
        assert str(root) in result.detail

    def test_non_writable_root_fails_without_write_probe(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "poseidon.doctor.os.access",
            lambda path, mode: mode != os.W_OK,
        )
        before = set(tmp_path.iterdir())

        result = _one(_run(tmp_path), "Workspace permissions")

        assert result.status == "fail"
        assert str(tmp_path) in result.detail
        assert set(tmp_path.iterdir()) == before

    def test_unreadable_skills_fails_independently(self, tmp_path: Path) -> None:
        skills = tmp_path / ".meta-skills"
        skills.mkdir()
        original_access = os.access

        def fake_access(path, mode):
            if Path(path) == skills and mode == os.R_OK:
                return False
            return original_access(path, mode)

        with patch("poseidon.doctor.os.access", side_effect=fake_access):
            checks = _run(tmp_path)

        assert _one(checks, "Workspace permissions").status == "pass"
        result = _one(checks, ".meta-skills permissions")
        assert result.status == "fail"
        assert str(skills) in result.detail


class TestOfflineReadOnly:
    def test_cli_preserves_files_and_never_uses_runtime_services(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _ready_workspace(tmp_path)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
        monkeypatch.setattr(
            "poseidon.main.shutil.which",
            lambda name: "C:/tools/claude.exe" if name == "claude" else None,
        )
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://localhost/v1/traces")
        monkeypatch.setattr(
            "poseidon.doctor.distribution", lambda name: SimpleNamespace()
        )
        before = {
            path.relative_to(tmp_path): path.read_bytes()
            for path in tmp_path.rglob("*")
            if path.is_file()
        }

        with (
            patch("socket.socket", side_effect=AssertionError("network")),
            patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
            patch(
                "poseidon.core.PhaseRunner",
                side_effect=AssertionError("PhaseRunner"),
            ),
        ):
            result = cli.invoke(app, ["doctor"])

        assert result.exit_code == 0, result.output
        after = {
            path.relative_to(tmp_path): path.read_bytes()
            for path in tmp_path.rglob("*")
            if path.is_file()
        }
        assert after == before

    def test_fresh_subprocess_has_no_runtime_imports_after_checks(
        self, tmp_path: Path
    ) -> None:
        source = Path(__file__).resolve().parents[1] / "src" / "poseidon"
        code = (
            "import sys, types\n"
            f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
            "sys.modules['poseidon'] = pkg\n"
            "from pathlib import Path\n"
            "from poseidon.doctor import extended_checks\n"
            f"root = Path({str(tmp_path)!r})\n"
            "env = {'POSEIDON_OTLP_ENDPOINT': 'http://localhost/v1/traces', "
            "'POSEIDON_OTLP_METRICS_ENDPOINT': 'http://localhost/v1/metrics'}\n"
            "extended_checks(root, {'api'}, env, which=lambda name: None)\n"
            "bad = [name for name in sys.modules if name == 'poseidon.core' "
            "or name == 'litellm' or name.startswith('opentelemetry')]\n"
            "print(','.join(bad))\n"
        )

        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == ""
