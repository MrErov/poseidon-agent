"""US-015: opt-in security posture checks for Doctor (TDD seed)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from typer.testing import CliRunner

from poseidon import doctor
from poseidon.doctor import DoctorCheck
from poseidon.main import app

cli = CliRunner()
_CREDENTIAL_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET", "_PASSWORD")


@pytest.fixture(autouse=True)
def _clear_security_env(monkeypatch: pytest.MonkeyPatch):
    for name in list(os.environ):
        if name.upper().endswith(_CREDENTIAL_SUFFIXES):
            monkeypatch.delenv(name, raising=False)
    for name in (
        "POSEIDON_OTLP_ENDPOINT",
        "POSEIDON_OTLP_METRICS_ENDPOINT",
        "POSEIDON_CLAUDE_CODE_BIN",
        "POSEIDON_CODEX_BIN",
        "POSEIDON_OPENCODE_BIN",
    ):
        monkeypatch.delenv(name, raising=False)


def _checks(config, environ=None, root: Path | None = None) -> list[DoctorCheck]:
    return doctor.security_checks(
        config,
        environ or {},
        root=root or Path("workspace"),
    )


def _one(checks: list[DoctorCheck], name: str) -> DoctorCheck:
    matches = [check for check in checks if check.name == name]
    assert len(matches) == 1, [(check.name, check.status) for check in checks]
    return matches[0]


def _ready_workspace(root: Path, config: str | None = None) -> None:
    skills = root / ".meta-skills"
    skills.mkdir()
    (skills / "00-context-bootstrap.md").write_text("Bootstrap", encoding="utf-8")
    (root / "config.yaml").write_text(
        config
        or (
            "version: 2\n"
            "default_role: tester\n"
            "roles:\n"
            "  tester:\n"
            "    executor: claude-code\n"
        ),
        encoding="utf-8",
    )


def _normalized_output(result) -> str:
    return " ".join(result.output.split())


# T-1
def test_t1_approval_matrix_and_role_sorting(tmp_path: Path) -> None:
    config = {
        "roles": {
            "z-api": {"executor": "api"},
            "m-manual": {
                "executor": "opencode",
                "runtime": "herdr",
                "herdr": {"auto_approve": False},
            },
            "b-direct": {"executor": "opencode"},
            "c-other": {"executor": "codex", "runtime": "herdr"},
            "a-auto": {"executor": "opencode", "runtime": "herdr"},
        }
    }

    checks = _checks(config, root=tmp_path)

    assert [check.name for check in checks[:5]] == [
        "Executor approval: a-auto",
        "Executor approval: b-direct",
        "Executor approval: c-other",
        "Executor approval: m-manual",
        "Executor approval: z-api",
    ]
    assert checks[0] == DoctorCheck(
        "Executor approval: a-auto",
        "info",
        "Role 'a-auto': Herdr/OpenCode auto_approve=true adds --auto; "
        "permissions not explicitly denied are auto-approved.",
    )
    assert checks[1] == DoctorCheck(
        "Executor approval: b-direct",
        "info",
        "Role 'b-direct': opencode uses executor-native approvals; "
        "Poseidon adds no approval flags.",
    )
    assert checks[2] == DoctorCheck(
        "Executor approval: c-other",
        "info",
        "Role 'c-other': Herdr/codex uses executor-native approvals; "
        "auto_approve only affects OpenCode.",
    )
    assert checks[3] == DoctorCheck(
        "Executor approval: m-manual",
        "pass",
        "Role 'm-manual': Herdr/OpenCode auto_approve=false; "
        "manual permission prompts remain.",
    )
    assert checks[4] == DoctorCheck(
        "Executor approval: z-api",
        "info",
        "Role 'z-api': API executor; no local tool approval mode.",
    )


# T-2
def test_t2_policy_write_scope_and_sandbox_rows(tmp_path: Path) -> None:
    with (
        patch("pathlib.Path.resolve", side_effect=AssertionError("resolved")),
        patch("poseidon.doctor.os.access", side_effect=AssertionError("probed")),
    ):
        observe = _checks({}, root=tmp_path)
        enforced = _checks(
            {
                "policy_mode": "enforce",
                "workspace": {"export": "icm", "root": "~/mirror"},
            },
            root=tmp_path,
        )

    assert _one(observe, "Policy enforcement") == DoctorCheck(
        "Policy enforcement",
        "info",
        "policy_mode=observe; policy denies are advisory and do not block runs.",
    )
    assert _one(enforced, "Policy enforcement") == DoctorCheck(
        "Policy enforcement",
        "pass",
        "policy_mode=enforce; binding deny rules can block preflight/terminal runs.",
    )
    assert _one(observe, "Declared write scope") == DoctorCheck(
        "Declared write scope",
        "info",
        f"Executors inherit user write permissions; workspace root: {tmp_path}; "
        "extra export root: none.",
    )
    assert _one(enforced, "Declared write scope") == DoctorCheck(
        "Declared write scope",
        "info",
        f"Executors inherit user write permissions; workspace root: {tmp_path}; "
        "extra export root: ~/mirror.",
    )
    expected_sandbox = DoctorCheck(
        "Sandbox boundary",
        "info",
        "Poseidon is not a sandbox; executors inherit user permissions. "
        "External sandboxing is neither provided nor probed.",
    )
    assert _one(observe, "Sandbox boundary") == expected_sandbox
    assert _one(enforced, "Sandbox boundary") == expected_sandbox


# T-3
def test_t3_credentials_report_names_only_and_ignore_empty(tmp_path: Path) -> None:
    secrets = {
        "OPENAI_API_KEY": "sk-live-secret",
        "GITHUB_TOKEN": "ghp-secret",
        "MY_SECRET": "secret-value",
        "SERVICE_PASSWORD": "password-value",
    }
    environ = {
        **secrets,
        "EMPTY_TOKEN": "",
        "DATABASE_URL": "postgres://user:db-secret@example.test/db",
        "PASSWORD": "not-a-suffix-match",
    }

    result = _one(_checks({}, environ, tmp_path), "Credentials in environment")

    assert result == DoctorCheck(
        "Credentials in environment",
        "info",
        "4 credential-like environment variable(s) present: GITHUB_TOKEN, "
        "MY_SECRET, OPENAI_API_KEY, SERVICE_PASSWORD; values are not rendered.",
    )
    for secret in [*secrets.values(), "db-secret"]:
        assert secret not in result.detail
    assert "DATABASE_URL" not in result.detail
    assert "EMPTY_TOKEN" not in result.detail
    assert _one(
        _checks({}, {"EMPTY_TOKEN": "", "DATABASE_URL": "secret"}, tmp_path),
        "Credentials in environment",
    ) == DoctorCheck(
        "Credentials in environment",
        "pass",
        "No credential-like environment variables found.",
    )


# T-4
def test_t4_invalid_missing_config_and_full_row_order(tmp_path: Path) -> None:
    assert _checks(None, root=tmp_path) == [
        DoctorCheck(
            "Security configuration",
            "info",
            "Not evaluated: invalid config.yaml; see config.yaml row.",
        )
    ]

    for config in ({}, {"roles": {}}):
        checks = _checks(config, root=tmp_path)
        assert [check.name for check in checks] == [
            "Executor approval",
            "Policy enforcement",
            "Declared write scope",
            "Sandbox boundary",
            "Credentials in environment",
        ]
        assert checks[0] == DoctorCheck(
            "Executor approval",
            "info",
            "No configured roles; API default has no local tool approvals.",
        )
        assert all(check.status in {"pass", "info"} for check in checks)

    checks = _checks(
        {"roles": {"z": {"executor": "api"}, "a": {"executor": "api"}}},
        root=tmp_path,
    )
    assert [check.name for check in checks] == [
        "Executor approval: a",
        "Executor approval: z",
        "Policy enforcement",
        "Declared write scope",
        "Sandbox boundary",
        "Credentials in environment",
    ]


# T-5
def test_t5_cli_security_renders_auto_warning_without_changing_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_workspace(
        tmp_path,
        "version: 2\n"
        "default_role: auto\n"
        "roles:\n"
        "  auto:\n"
        "    executor: opencode\n"
        "    runtime: herdr\n"
        "herdr:\n"
        "  auto_approve: true\n",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        "poseidon.main.shutil.which",
        lambda name: "C:/tools/hc.exe" if name == "hc" else None,
    )

    result = cli.invoke(app, ["doctor", "--security"])
    output = _normalized_output(result)

    assert result.exit_code == 0, result.output
    assert "Executor approval: auto" in output
    assert "auto_approve=true" in output
    assert "--auto" in output
    assert "Policy enforcement" in output
    assert "Declared write scope" in output
    assert "Sandbox boundary" in output
    assert "Credentials in environment" in output


# T-6
def test_t6_cli_without_security_preserves_existing_surface(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_workspace(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        "poseidon.main.shutil.which",
        lambda name: "C:/tools/claude.exe" if name == "claude" else None,
    )
    security = Mock(side_effect=AssertionError("security checks called"))

    with patch("poseidon.main.security_checks", security, create=True):
        result = cli.invoke(app, ["doctor"])

    assert result.exit_code == 0, result.output
    security.assert_not_called()
    assert "Executor approval" not in result.output
    assert "Policy enforcement" not in result.output
    assert "Sandbox boundary" not in result.output


# T-7
def test_t7_invalid_config_does_not_produce_default_security_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_workspace(tmp_path, "version: 2\nroles: []\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)

    result = cli.invoke(app, ["doctor", "--security"])
    output = _normalized_output(result)

    assert result.exit_code == 1
    assert "Security configuration" in output
    assert "Not evaluated: invalid config.yaml;" in output
    assert "config.yaml row." in output
    assert "Policy enforcement" not in output
    assert "Executor approval" not in output
    assert "Declared write scope" not in output


# T-8
def test_t8_cli_is_offline_read_only_and_import_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_workspace(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("poseidon.main.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        "poseidon.main.shutil.which",
        lambda name: "C:/tools/claude.exe" if name == "claude" else None,
    )
    monkeypatch.setenv("TEST_API_KEY", "never-render-this-secret")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:db-secret@example.test/db")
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
        result = cli.invoke(app, ["doctor", "--security"])

    assert result.exit_code == 0, result.output
    assert "TEST_API_KEY" in result.output
    assert "never-render-this-secret" not in result.output
    assert "db-secret" not in result.output
    after = {
        path.relative_to(tmp_path): path.read_bytes()
        for path in tmp_path.rglob("*")
        if path.is_file()
    }
    assert after == before

    source = Path(__file__).resolve().parents[1] / "src" / "poseidon"
    code = (
        "import sys, types\n"
        f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
        "sys.modules['poseidon'] = pkg\n"
        "from pathlib import Path\n"
        "from poseidon.doctor import security_checks\n"
        f"security_checks({{}}, {{}}, root=Path({str(tmp_path)!r}))\n"
        "bad = [name for name in sys.modules if name == 'poseidon.core' "
        "or name == 'litellm' or name.startswith('opentelemetry')]\n"
        "print(','.join(bad))\n"
    )
    imported = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert imported.returncode == 0, imported.stderr
    assert imported.stdout.strip() == ""
