"""Tests for ``poseidon config init`` (interactive wizard and US-046 --minimal)."""

import os
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from typer.testing import CliRunner

from poseidon.config_manager import (
    ConfigManager,
    ConfigValidationError,
    create_default_config,
    save_config,
)
from poseidon.main import _CUSTOM_MODEL, app
from poseidon.model_router import DEFAULT_MODEL_ROUTING

REPO_ROOT = Path(__file__).resolve().parents[1]

cli = CliRunner()

PLANNER = "nvidia_nim/moonshotai/kimi-k2-instruct"
CODER = "nvidia_nim/nemotron-3-ultra-550b-a55b"
REVIEWER = "nvidia_nim/mistralai/mistral-large-4-1t-a52b"


def _select_answers(values: list[str]):
    """Return a questionary.select replacement that yields ``values`` in order."""
    answers = iter(values)

    def fake_select(*args, **kwargs):
        return SimpleNamespace(ask=lambda: next(answers))

    return fake_select


def test_config_init_creates_complete_config(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "poseidon.main.questionary.select",
        _select_answers(["api", PLANNER, CODER, REVIEWER]),
    )

    result = cli.invoke(app, ["config", "init"])

    assert result.exit_code == 0, result.output
    config_path = tmp_path / "config.yaml"
    assert config_path.is_file()

    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert data["model_routing"] == {
        "planner": PLANNER,
        "coder": CODER,
        "reviewer": REVIEWER,
        "default": CODER,
    }
    assert data["default_role"] == "tester"
    assert data["roles"]["architect"] == {"executor": "api"}
    assert data["roles"]["tester"] == {"executor": "api"}
    assert "herdr" in data

    # The generated file must be accepted by the real validator.
    assert ConfigManager(config_path).get_model_routing().planner == PLANNER
    assert "config.yaml created successfully" in result.output
    assert "poseidon doctor" in result.output


def test_config_init_claude_code_uses_subscription(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "poseidon.main.questionary.select",
        _select_answers(["claude-code"]),
    )

    result = cli.invoke(app, ["config", "init"])

    assert result.exit_code == 0, result.output
    data = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert data["roles"]["architect"]["executor"] == "claude-code"
    assert data["roles"]["tester"]["executor"] == "claude-code"
    # The wizard must not ask for LiteLLM models when a local CLI runs the phases.
    assert "model" not in data["roles"]["architect"]
    resolved = ConfigManager(tmp_path / "config.yaml").resolve("2")
    assert resolved.executor == "claude-code"
    assert resolved.model is None
    normalized = " ".join(result.output.split())
    assert "Claude subscription" in normalized
    assert "NVIDIA NIM" not in normalized


def test_config_init_codex_uses_chatgpt_subscription(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "poseidon.main.questionary.select",
        _select_answers(["codex"]),
    )

    result = cli.invoke(app, ["config", "init"])

    assert result.exit_code == 0, result.output
    data = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert data["roles"]["tester"]["executor"] == "codex"
    assert "ChatGPT subscription" in " ".join(result.output.split())


def test_config_init_remembers_existing_local_executor(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  tester:\n"
        "    executor: codex\n",
        encoding="utf-8",
    )
    seen_defaults: list[str] = []

    def fake_select(prompt, choices=None, default=None):
        seen_defaults.append(default)
        return SimpleNamespace(ask=lambda: default)

    monkeypatch.setattr("poseidon.main.questionary.select", fake_select)

    result = cli.invoke(app, ["config", "init", "--force"])

    assert result.exit_code == 0, result.output
    assert seen_defaults == ["codex"]
    data = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert data["roles"]["tester"]["executor"] == "codex"


def test_config_init_seeds_defaults_from_existing_config(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """version: 2
default_role: tester
roles:
  tester:
    executor: api
phase_roles:
  0: tester
herdr:
  executable: hc
  wait_timeout_seconds: 123
model_routing:
  planner: custom/planner
  coder: custom/coder
  reviewer: custom/reviewer
  default: custom/default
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
    assert seen_defaults == ["api", "custom/planner", "custom/coder", "custom/reviewer"]

    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert data["roles"]["tester"]["executor"] == "api"
    assert data["phase_roles"] == {0: "tester"}
    assert data["herdr"]["wait_timeout_seconds"] == 123
    assert data["model_routing"]["default"] == "custom/default"


def test_config_init_switching_to_local_executor_drops_api_models(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  architect:\n"
        "    executor: api\n"
        "    model: nvidia_nim/some-model\n"
        "  tester:\n"
        "    executor: api\n"
        "    model: nvidia_nim/another-model\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "poseidon.main.questionary.select",
        _select_answers(["claude-code"]),
    )

    result = cli.invoke(app, ["config", "init", "--force"])

    assert result.exit_code == 0, result.output
    data = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert data["roles"]["architect"] == {"executor": "claude-code"}
    assert data["roles"]["tester"] == {"executor": "claude-code"}


def test_config_init_switching_to_api_drops_herdr_runtime(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  tester:\n"
        "    executor: opencode\n"
        "    runtime: herdr\n"
        "    name_prefix: poseidon-tester\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "poseidon.main.questionary.select",
        _select_answers(["api", PLANNER, CODER, REVIEWER]),
    )

    result = cli.invoke(app, ["config", "init", "--force"])

    assert result.exit_code == 0, result.output
    data = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert data["roles"]["tester"]["executor"] == "api"
    assert "runtime" not in data["roles"]["tester"]
    assert data["roles"]["tester"]["name_prefix"] == "poseidon-tester"


def test_config_init_accepts_custom_model(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "poseidon.main.questionary.select",
        _select_answers(["api", _CUSTOM_MODEL, CODER, REVIEWER]),
    )
    monkeypatch.setattr(
        "poseidon.main.questionary.text",
        lambda *args, **kwargs: SimpleNamespace(ask=lambda: "ollama/llama3"),
    )

    result = cli.invoke(app, ["config", "init"])

    assert result.exit_code == 0, result.output
    data = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert data["model_routing"]["planner"] == "ollama/llama3"


def test_config_init_cancel_keeps_existing_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    config_path = tmp_path / "config.yaml"
    original = "version: 2\nroles:\n  tester:\n    executor: api\n"
    config_path.write_text(original, encoding="utf-8")
    monkeypatch.setattr(
        "poseidon.main.questionary.confirm",
        lambda *args, **kwargs: SimpleNamespace(ask=lambda: False),
    )

    result = cli.invoke(app, ["config", "init"])

    assert result.exit_code == 0, result.output
    assert "Cancelled" in result.output
    assert config_path.read_text(encoding="utf-8") == original


def test_config_init_rejects_invalid_existing_config(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text("unknown_key: true\n", encoding="utf-8")

    result = cli.invoke(app, ["config", "init"])

    assert result.exit_code == 1
    assert "Configuration error" in result.output


def test_create_and_save_default_config(tmp_path: Path) -> None:
    target = save_config(create_default_config(), tmp_path / "nested" / "config.yaml")

    assert target.is_file()
    data = yaml.safe_load(target.read_text(encoding="utf-8"))
    assert data["model_routing"]["planner"] == DEFAULT_MODEL_ROUTING.planner
    assert data["model_routing"]["coder"] == DEFAULT_MODEL_ROUTING.coder
    assert data["model_routing"]["reviewer"] == DEFAULT_MODEL_ROUTING.reviewer
    assert data["model_routing"]["default"] == DEFAULT_MODEL_ROUTING.default


# --- US-046 T-3, T-4, T-6: create_minimal_config, --minimal --executor, docs ---


@pytest.mark.parametrize(
    "executor",
    ["claude-code", "codex", "opencode", "antigravity", "api"],
)
def test_us046_t3_create_minimal_config_and_cli_happy_path(
    executor: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.config_manager import MINIMAL_EXECUTORS, create_minimal_config

    assert tuple(MINIMAL_EXECUTORS) == (
        "claude-code",
        "codex",
        "opencode",
        "antigravity",
        "api",
    )

    cfg = create_minimal_config(f"  {executor.upper()}  ")
    assert set(cfg.keys()) == {"version", "default_role", "roles", "phase_roles"}
    assert cfg["version"] == 2
    assert cfg["default_role"] == "tester"
    assert cfg["roles"] == {
        "architect": {"executor": executor},
        "tester": {"executor": executor},
    }
    assert cfg["phase_roles"] == {
        0: "architect",
        "1a": "architect",
        "1b": "tester",
        2: "tester",
        3: "tester",
        4: "architect",
    }

    # Forbid any questionary prompts in --minimal mode
    for fn in ("select", "confirm", "text"):
        monkeypatch.setattr(
            f"poseidon.main.questionary.{fn}",
            lambda *a, **kw: (_ for _ in ()).throw(AssertionError("interactive prompt")),
        )

    monkeypatch.chdir(tmp_path)
    result = cli.invoke(app, ["config", "init", "--minimal", "--executor", executor])
    assert result.exit_code == 0, result.output
    config_path = tmp_path / "config.yaml"
    specs_dir = tmp_path / "specs"
    assert config_path.is_file()
    assert specs_dir.is_dir()

    loaded_raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert set(loaded_raw.keys()) == {"version", "default_role", "roles", "phase_roles"}
    for forbidden in (
        "herdr",
        "model_routing",
        "scope_gate",
        "evidence_mode",
        "policies",
        "workspace",
        "cli_timeout_seconds",
    ):
        assert forbidden not in loaded_raw

    cm = ConfigManager(config_path)
    assert cm.load() == loaded_raw
    for phase in ("0", "1a", "1b", "2", "3", "4"):
        assert cm.resolve(phase).executor == executor
    assert cm.get_model_routing() == DEFAULT_MODEL_ROUTING


def test_us046_t3_minimal_init_custom_path_and_idempotent_specs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    nested_cfg = tmp_path / "sub" / "config.yaml"
    existing_specs = tmp_path / "sub" / "specs"
    existing_specs.mkdir(parents=True)
    keep = existing_specs / "keep.txt"
    keep.write_text("stay", encoding="utf-8")

    result = cli.invoke(
        app,
        [
            "config",
            "init",
            "--minimal",
            "--executor",
            "codex",
            "--path",
            str(nested_cfg),
        ],
    )
    assert result.exit_code == 0, result.output
    assert nested_cfg.is_file()
    assert existing_specs.is_dir()
    assert keep.read_text(encoding="utf-8") == "stay"
    assert not (tmp_path / "specs").exists()


def test_us046_t4_minimal_init_fail_closed_guards_and_force_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.config_manager import create_minimal_config

    for bad in ("herdr", "unknown", "", "   "):
        with pytest.raises(ConfigValidationError):
            create_minimal_config(bad)

    for fn in ("select", "confirm", "text"):
        monkeypatch.setattr(
            f"poseidon.main.questionary.{fn}",
            lambda *a, **kw: (_ for _ in ()).throw(AssertionError("interactive prompt")),
        )

    monkeypatch.chdir(tmp_path)

    # --minimal without --executor
    r1 = cli.invoke(app, ["config", "init", "--minimal"])
    assert r1.exit_code == 1
    assert r1.stderr.strip() != ""
    assert not (tmp_path / "config.yaml").exists()
    assert not (tmp_path / "specs").exists()

    # --executor without --minimal
    r2 = cli.invoke(app, ["config", "init", "--executor", "claude-code"])
    assert r2.exit_code == 1
    assert r2.stderr.strip() != ""
    assert not (tmp_path / "config.yaml").exists()

    # Unsupported executor (herdr / blank / unknown)
    for bad in ("herdr", "unknown", "   "):
        r_bad = cli.invoke(app, ["config", "init", "--minimal", "--executor", bad])
        assert r_bad.exit_code == 1
        assert r_bad.stderr.strip() != ""
        assert not (tmp_path / "config.yaml").exists()
        assert not (tmp_path / "specs").exists()

    # Existing config.yaml without --force -> exit 1 untouched
    cfg_path = tmp_path / "config.yaml"
    original = "version: 2\nherdr:\n  executable: hc\n"
    cfg_path.write_text(original, encoding="utf-8")
    r_exists = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "claude-code"]
    )
    assert r_exists.exit_code == 1
    assert "--force" in r_exists.stderr
    assert cfg_path.read_text(encoding="utf-8") == original
    assert not (tmp_path / "specs").exists()

    # With --force -> clean overwrite dropping herdr & creating specs/
    r_force = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "opencode", "--force"]
    )
    assert r_force.exit_code == 0, r_force.output
    overwritten = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    assert "herdr" not in overwritten
    assert overwritten["roles"]["tester"] == {"executor": "opencode"}
    assert (tmp_path / "specs").is_dir()

    # Symlink target (even with --force) -> exit 1 before writing
    sym_ws = tmp_path / "sym-target"
    sym_ws.mkdir()
    monkeypatch.chdir(sym_ws)
    sym_cfg = sym_ws / "config.yaml"
    sym_cfg.write_text("keep", encoding="utf-8")
    original_lstat = os.lstat

    def _lstat_target_symlink(path):
        if Path(path) == sym_cfg:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return original_lstat(path)

    monkeypatch.setattr("poseidon.main.os.lstat", _lstat_target_symlink)
    r_sym = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "codex", "--force"]
    )
    assert r_sym.exit_code == 1
    assert sym_cfg.read_text(encoding="utf-8") == "keep"
    assert not (sym_ws / "specs").exists()

    # Non-regular target (directory named config.yaml) -> exit 1
    monkeypatch.setattr("poseidon.main.os.lstat", original_lstat)
    dir_ws = tmp_path / "dir-target"
    dir_ws.mkdir()
    (dir_ws / "config.yaml").mkdir()
    monkeypatch.chdir(dir_ws)
    r_dir = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "codex", "--force"]
    )
    assert r_dir.exit_code == 1
    assert not (dir_ws / "specs").exists()

    # Non-directory specs (regular file named specs) -> exit 1 before writing config.yaml
    file_specs_ws = tmp_path / "file-specs"
    file_specs_ws.mkdir()
    (file_specs_ws / "specs").write_text("not a dir", encoding="utf-8")
    monkeypatch.chdir(file_specs_ws)
    r_fspecs = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "codex"]
    )
    assert r_fspecs.exit_code == 1
    assert not (file_specs_ws / "config.yaml").exists()

    # Symlinked specs dir -> exit 1 before writing config.yaml
    sym_specs_ws = tmp_path / "sym-specs"
    sym_specs_ws.mkdir()
    sym_specs = sym_specs_ws / "specs"
    sym_specs.mkdir()
    monkeypatch.chdir(sym_specs_ws)

    def _lstat_specs_symlink(path):
        if Path(path) == sym_specs:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return original_lstat(path)

    monkeypatch.setattr("poseidon.main.os.lstat", _lstat_specs_symlink)
    r_sspecs = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "codex"]
    )
    assert r_sspecs.exit_code == 1
    assert not (sym_specs_ws / "config.yaml").exists()


def test_us046_t6_docs_and_harness_contract_updated() -> None:
    doc_paths = (
        "README.md",
        "README.es.md",
        "README.pt.md",
        "docs/installation.md",
        "docs/es/installation.md",
        "docs/pt/installation.md",
        "docs/quickstart.md",
        "docs/es/quickstart.md",
        "docs/pt/quickstart.md",
        "docs/usage.md",
        "docs/es/usage.md",
        "docs/pt/usage.md",
    )
    for rel in doc_paths:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "--minimal --executor" in text, f"missing --minimal --executor in {rel}"

    for rel in (
        "docs/quickstart.md",
        "docs/es/quickstart.md",
        "docs/pt/quickstart.md",
        "docs/usage.md",
        "docs/es/usage.md",
        "docs/pt/usage.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert ".meta-skills" in text, f"missing .meta-skills guidance in {rel}"

    contract = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    assert "bundled canonical skills" in contract.lower()
    assert "symlink" in contract.lower()

    for rel in (
        "docs/context/cli.md",
        "docs/context/config.md",
        "docs/context/orchestrator.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "US-046" in text, f"missing US-046 in {rel}"
