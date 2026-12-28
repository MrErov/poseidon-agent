"""US-054: Global user config fallback (~/.poseidon/config.yaml) & LiteLLM stdout isolation."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
from typer.testing import CliRunner

import poseidon.execution_engine as execution_engine_mod
from poseidon.config_manager import ConfigManager
from poseidon.core import PhaseRunner
from poseidon.exceptions import CompletionError, ConfigError
from poseidon.execution_engine import ExecutionEngine
from poseidon.main import app

REPO_ROOT = Path(__file__).resolve().parents[1]
cli = CliRunner()


def _norm(p: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def _write_yaml_config(path: Path, executor: str, *, include_architect: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    roles: dict[str, dict[str, str]] = {"tester": {"executor": executor}}
    if include_architect:
        roles["architect"] = {"executor": executor}
    payload: dict[str, object] = {
        "version": 2,
        "default_role": "tester",
        "roles": roles,
    }
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


# --- T-1 (AC-1): global path, precedence, whole-file fallback & symlink guards ---


def test_t1_global_config_path_resolution_and_symlink_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.config_manager import (
        GLOBAL_CONFIG_ENV_VAR,
        get_global_config_path,
        resolve_effective_config,
    )

    assert GLOBAL_CONFIG_ENV_VAR == "POSEIDON_GLOBAL_CONFIG"

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    # Env unset or blank -> default ~/.poseidon/config.yaml
    monkeypatch.delenv(GLOBAL_CONFIG_ENV_VAR, raising=False)
    assert get_global_config_path() == fake_home / ".poseidon" / "config.yaml"
    monkeypatch.setenv(GLOBAL_CONFIG_ENV_VAR, "   ")
    assert get_global_config_path() == fake_home / ".poseidon" / "config.yaml"

    # Env set -> honored (including expanduser)
    custom_global = tmp_path / "custom_global" / "config.yaml"
    monkeypatch.setenv(GLOBAL_CONFIG_ENV_VAR, str(custom_global))
    assert get_global_config_path() == custom_global

    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    local_cfg = repo / "config.yaml"

    # Neither local nor global -> missing
    assert resolve_effective_config(repo) == (local_cfg, "missing")
    cm_missing = ConfigManager()
    assert cm_missing.config_path == local_cfg
    assert cm_missing.config_source == "missing"
    assert cm_missing.load() == {}

    # Only global exists -> global fallback
    _write_yaml_config(custom_global, "antigravity", include_architect=True)
    assert resolve_effective_config(repo) == (custom_global, "global")
    cm_global = ConfigManager()
    assert cm_global.config_path == custom_global
    assert cm_global.config_source == "global"
    assert cm_global.resolve("2").executor == "antigravity"

    # Explicit ConfigManager(path) keeps config_source == "local"
    cm_explicit = ConfigManager(custom_global)
    assert cm_explicit.config_source == "local"

    # Both local and global -> local wins completely (whole-file fallback, no deep-merge)
    _write_yaml_config(local_cfg, "codex", include_architect=False)
    assert resolve_effective_config(repo) == (local_cfg, "local")
    cm_local = ConfigManager()
    assert cm_local.config_path == local_cfg
    assert cm_local.config_source == "local"
    local_data = cm_local.load()
    assert set(local_data["roles"].keys()) == {"tester"}
    assert cm_local.resolve("2").executor == "codex"

    # Broken local config never falls through to valid global
    local_cfg.write_text("roles: [broken\n", encoding="utf-8")
    assert resolve_effective_config(repo) == (local_cfg, "local")
    with pytest.raises(ConfigError):
        ConfigManager().load()

    # Symlinked local config never falls through to valid global
    real_lstat = os.lstat
    local_norm = _norm(local_cfg)

    def fake_lstat_local_symlink(path: os.PathLike[str] | str):
        if _norm(path) == local_norm:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return real_lstat(path)

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", fake_lstat_local_symlink)
        assert resolve_effective_config(repo) == (local_cfg, "local")
        with pytest.raises(ConfigError):
            ConfigManager().load()

    # Remove local so global is active; symlinked global file -> ConfigError
    local_cfg.unlink()
    global_norm = _norm(custom_global)
    global_parent_norm = _norm(custom_global.parent)

    def fake_lstat_global_file_symlink(path: os.PathLike[str] | str):
        if _norm(path) == global_norm:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return real_lstat(path)

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", fake_lstat_global_file_symlink)
        with pytest.raises(ConfigError):
            ConfigManager().load()

    # Symlinked global parent dir -> ConfigError
    def fake_lstat_global_parent_symlink(path: os.PathLike[str] | str):
        if _norm(path) == global_parent_norm:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return real_lstat(path)

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", fake_lstat_global_parent_symlink)
        with pytest.raises(ConfigError):
            ConfigManager().load()


# --- T-2 (AC-2): CLI config init --global, doctor, models list & manifest ---


def test_t2_cli_global_init_doctor_models_list_and_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    global_cfg = tmp_path / "user_home" / ".poseidon" / "config.yaml"
    monkeypatch.setenv("POSEIDON_GLOBAL_CONFIG", str(global_cfg))

    repo = tmp_path / "empty_repo"
    repo.mkdir()
    monkeypatch.chdir(repo)

    # Reject --global combined with --path
    res_conflict = cli.invoke(
        app,
        [
            "config",
            "init",
            "--global",
            "--path",
            str(repo / "other.yaml"),
            "--minimal",
            "--executor",
            "antigravity",
        ],
    )
    assert res_conflict.exit_code == 1
    assert not global_cfg.exists()

    # Create global config with --global --minimal --executor antigravity
    res_init = cli.invoke(
        app,
        ["config", "init", "--global", "--minimal", "--executor", "antigravity"],
    )
    assert res_init.exit_code == 0, res_init.output
    assert global_cfg.is_file()
    assert not (global_cfg.parent / "specs").exists()
    assert not (repo / "config.yaml").exists()
    assert not (repo / "specs").exists()

    # Existing global without --force exits 1; with --force exits 0
    res_exists = cli.invoke(
        app,
        ["config", "init", "--global", "--minimal", "--executor", "antigravity"],
    )
    assert res_exists.exit_code == 1
    res_force = cli.invoke(
        app,
        [
            "config",
            "init",
            "--global",
            "--minimal",
            "--executor",
            "antigravity",
            "--force",
        ],
    )
    assert res_force.exit_code == 0, res_force.output

    # Reject symlinked target file and symlinked parent dir even with --force
    real_lstat = os.lstat
    global_norm = _norm(global_cfg)
    parent_norm = _norm(global_cfg.parent)

    def fake_lstat_target_link(path: os.PathLike[str] | str):
        if _norm(path) == global_norm:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return real_lstat(path)

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", fake_lstat_target_link)
        res_link = cli.invoke(
            app,
            [
                "config",
                "init",
                "--global",
                "--minimal",
                "--executor",
                "antigravity",
                "--force",
            ],
        )
        assert res_link.exit_code == 1

    def fake_lstat_parent_link(path: os.PathLike[str] | str):
        if _norm(path) == parent_norm:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return real_lstat(path)

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", fake_lstat_parent_link)
        res_parent_link = cli.invoke(
            app,
            [
                "config",
                "init",
                "--global",
                "--minimal",
                "--executor",
                "antigravity",
                "--force",
            ],
        )
        assert res_parent_link.exit_code == 1

    # doctor shows (global) when global config is active
    res_doctor = cli.invoke(app, ["doctor"])
    normalized_doctor = " ".join(res_doctor.stdout.split())
    assert "Valid global configuration loaded" in normalized_doctor
    assert "(global)" in normalized_doctor

    # models list shows (global) on Source line
    res_models = cli.invoke(app, ["models", "list"])
    assert res_models.exit_code == 0, res_models.output
    normalized_models = " ".join(res_models.stdout.split())
    assert "Source:" in normalized_models
    assert "(global)" in normalized_models

    # PhaseRunner records config_hash for global config but keeps config_path = None
    spec_file = repo / "specs" / "US-054-demo.spec.md"
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    spec_file.write_text("# Demo\n", encoding="utf-8")

    runner = PhaseRunner()
    valid_spec_output = (
        "---\n"
        "template: spec\n"
        "us_id: US-054\n"
        "spec_version: 0.1.0\n"
        "status: draft\n"
        "goldfish_audit: pending\n"
        "drift_report: pending\n"
        "---\n"
        "# Body\n"
    )
    with patch.object(
        runner.execution_engine,
        "execute",
        return_value=valid_spec_output,
    ):
        runner.run(phase="1a", spec_path=str(spec_file), executor="antigravity")

    manifests = list((repo / ".poseidon" / "evidence").glob("*.json"))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert manifest["config_hash"] is not None
    assert len(manifest["config_hash"]) == 64
    assert manifest["config_path"] is None

    # doctor reports Invalid (global) when global config is invalid
    global_cfg.write_text("roles: [invalid\n", encoding="utf-8")
    res_bad_doctor = cli.invoke(app, ["doctor"])
    assert "Invalid (global):" in " ".join(res_bad_doctor.stdout.split())


# --- T-3 (AC-3): LiteLLM stdout isolation & pure JSON stdout on run --json ---


def test_t3_litellm_stdout_isolation_and_run_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _fake_completion_ok(**kwargs):
        print("Give Feedback / Get Help: https://github.com/BerriAI/litellm/issues/new")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="ok-content"))],
            usage=None,
        )

    stub_ok = SimpleNamespace(
        suppress_debug_info=False,
        completion=_fake_completion_ok,
    )
    monkeypatch.setattr(execution_engine_mod, "_import_litellm", lambda: stub_ok)

    engine = ExecutionEngine()
    result = engine._execute_api([{"role": "user", "content": "hi"}], "test/model")
    captured = capsys.readouterr()
    assert result == "ok-content"
    assert stub_ok.suppress_debug_info is True
    assert captured.out == ""
    assert "Give Feedback" in captured.err

    # Read-only stub (AttributeError on suppress_debug_info) still works
    class _ReadOnlyStub:
        @property
        def suppress_debug_info(self) -> bool:
            return False

        @staticmethod
        def completion(**kwargs):
            print("LiteLLM debug banner")
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="ro-ok"))],
                usage=None,
            )

    monkeypatch.setattr(execution_engine_mod, "_import_litellm", lambda: _ReadOnlyStub())
    assert engine._execute_api([{"role": "user", "content": "hi"}], "test/model") == "ro-ok"
    captured_ro = capsys.readouterr()
    assert captured_ro.out == ""
    assert "LiteLLM debug banner" in captured_ro.err

    # Error path (410 Gone) also isolates stdout to stderr
    def _fake_completion_410(**kwargs):
        print("Give Feedback / Get Help: 410 Gone banner")
        raise RuntimeError("410 Gone")

    stub_err = SimpleNamespace(
        suppress_debug_info=False,
        completion=_fake_completion_410,
    )
    monkeypatch.setattr(execution_engine_mod, "_import_litellm", lambda: stub_err)
    with pytest.raises(CompletionError, match="410 Gone"):
        engine._execute_api([{"role": "user", "content": "hi"}], "test/model")
    captured_err = capsys.readouterr()
    assert captured_err.out == ""
    assert "410 Gone banner" in captured_err.err

    # End-to-end CLI: poseidon run --phase 1a --json --executor api keeps stdout pure JSON
    repo = tmp_path / "run_repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    spec_file = repo / "specs" / "US-054-api.spec.md"
    spec_file.parent.mkdir(parents=True, exist_ok=True)
    spec_file.write_text("# Seed\n", encoding="utf-8")

    res = cli.invoke(
        app,
        [
            "run",
            "--phase",
            "1a",
            "--spec",
            str(spec_file),
            "--json",
            "--executor",
            "api",
            "--model",
            "test/model",
        ],
    )
    assert res.exit_code == 1
    payload = json.loads(res.stdout)
    assert payload["schema_version"] == 1
    assert payload["ok"] is False
    assert "Give Feedback" not in res.stdout
    assert "410 Gone banner" in res.stderr


# --- T-4 (AC-4): conftest autouse isolation from real ~/.poseidon/config.yaml ---


def test_t4_conftest_isolates_global_config_from_real_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_val = os.environ.get("POSEIDON_GLOBAL_CONFIG")
    assert env_val, "tests/conftest.py must set POSEIDON_GLOBAL_CONFIG by default"
    assert not Path(env_val).exists()

    fake_home = tmp_path / "real_home"
    _write_yaml_config(fake_home / ".poseidon" / "config.yaml", "antigravity")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    repo = tmp_path / "isolated_repo"
    repo.mkdir()
    monkeypatch.chdir(repo)

    cm = ConfigManager()
    assert cm.config_source == "missing"
    assert cm.load() == {}


# --- T-5 (AC-5): documentation markers & context doc budget ---


def test_t5_docs_and_context_cli_updated_within_budget() -> None:
    for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "poseidon config init --global" in text, f"missing --global cmd in {rel}"
        assert "~/.poseidon/config.yaml" in text, f"missing global path in {rel}"

    cli_doc = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert "--global" in cli_doc
    assert "US-054" in cli_doc
    assert len(cli_doc) <= 5500, f"docs/context/cli.md exceeds 5500 chars: {len(cli_doc)}"
