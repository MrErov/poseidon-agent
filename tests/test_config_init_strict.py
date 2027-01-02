"""US-057: poseidon config init --strict preset & trilingual README/docs sync tests."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
from typer.testing import CliRunner

from poseidon.config_manager import (
    MINIMAL_EXECUTORS,
    ConfigManager,
    create_minimal_config,
    save_config,
)
from poseidon.main import app

REPO_ROOT = Path(__file__).resolve().parents[1]
cli = CliRunner()

STRICT_CONFIRM = "Strict gates enabled: scope_gate=enforce, evidence_mode=enforce."
IDEA_GATEKEEPER_URL = "https://github.com/MrErov/idea-gatekeeper"

README_SECTIONS = {
    "README.md": ("## Quickstart", "## Where it fits", "## Features", "## Limits and safety"),
    "README.es.md": (
        "## Inicio rápido",
        "## Dónde encaja",
        "## Características",
        "## Límites y seguridad",
    ),
    "README.pt.md": (
        "## Início rápido",
        "## Onde ele se encaixa",
        "## Funcionalidades",
        "## Limites e segurança",
    ),
}


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _slice_section(text: str, start_heading: str, end_heading: str) -> str:
    assert start_heading in text, f"missing heading {start_heading!r}"
    assert end_heading in text, f"missing heading {end_heading!r}"
    return text.split(start_heading, 1)[1].split(end_heading, 1)[0]


# --- T-1 (AC-1): create_minimal_config(executor, *, strict=False/True) ---


@pytest.mark.parametrize("executor", MINIMAL_EXECUTORS)
def test_t1_create_minimal_config_strict_toggle_and_validation(
    executor: str, tmp_path: Path
) -> None:
    cfg_default = create_minimal_config(executor)
    assert "scope_gate" not in cfg_default
    assert "evidence_mode" not in cfg_default

    cfg_false = create_minimal_config(executor, strict=False)
    assert "scope_gate" not in cfg_false
    assert "evidence_mode" not in cfg_false

    cfg_strict = create_minimal_config(executor, strict=True)
    assert cfg_strict["scope_gate"] == "enforce"
    assert cfg_strict["evidence_mode"] == "enforce"

    saved = save_config(cfg_strict, tmp_path / f"{executor}.yaml")
    loaded = ConfigManager(saved).load()
    assert loaded["scope_gate"] == "enforce"
    assert loaded["evidence_mode"] == "enforce"


# --- T-2 (AC-2): poseidon config init --strict (minimal, --path, --global, wizard, guards) ---


def test_t2_cli_config_init_strict_modes_and_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    help_text = _strip_ansi(cli.invoke(app, ["config", "init", "--help"]).stdout)
    assert "--strict" in help_text

    # 1. Repo-local --minimal without --strict -> omits strict keys
    r_plain = cli.invoke(app, ["config", "init", "--minimal", "--executor", "claude-code"])
    assert r_plain.exit_code == 0, r_plain.stderr
    assert STRICT_CONFIRM not in r_plain.stdout
    data_plain = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert "scope_gate" not in data_plain
    assert "evidence_mode" not in data_plain

    # 2. Overwrite guard without --force still exits 1 and never prints STRICT_CONFIRM
    r_exists = cli.invoke(
        app, ["config", "init", "--minimal", "--executor", "claude-code", "--strict"]
    )
    assert r_exists.exit_code == 1
    assert STRICT_CONFIRM not in r_exists.stdout

    # 3. Repo-local --minimal --strict --force -> writes strict keys & prints confirmation
    r_strict = cli.invoke(
        app,
        ["config", "init", "--minimal", "--executor", "claude-code", "--strict", "--force"],
    )
    assert r_strict.exit_code == 0, r_strict.stderr
    assert STRICT_CONFIRM in r_strict.stdout
    data_strict = ConfigManager(tmp_path / "config.yaml").load()
    assert data_strict["scope_gate"] == "enforce"
    assert data_strict["evidence_mode"] == "enforce"

    # 4. --path custom filename with --strict
    custom_path = tmp_path / "custom.yaml"
    r_path = cli.invoke(
        app,
        [
            "config",
            "init",
            "--minimal",
            "--executor",
            "antigravity",
            "--path",
            str(custom_path),
            "--strict",
        ],
    )
    assert r_path.exit_code == 0, r_path.stderr
    assert STRICT_CONFIRM in r_path.stdout
    data_custom = ConfigManager(custom_path).load()
    assert data_custom["scope_gate"] == "enforce"
    assert data_custom["evidence_mode"] == "enforce"

    # 5. --global with --strict
    global_cfg = tmp_path / "home_poseidon" / "config.yaml"
    monkeypatch.setenv("POSEIDON_GLOBAL_CONFIG", str(global_cfg))
    r_global = cli.invoke(
        app,
        ["config", "init", "--global", "--minimal", "--executor", "antigravity", "--strict"],
    )
    assert r_global.exit_code == 0, r_global.stderr
    assert STRICT_CONFIRM in r_global.stdout
    data_global = ConfigManager(global_cfg).load()
    assert data_global["scope_gate"] == "enforce"
    assert data_global["evidence_mode"] == "enforce"

    # 6. Symlink target & non-regular directory target fail closed without printing STRICT_CONFIRM
    real_lstat = os.lstat
    sym_target = tmp_path / "sym.yaml"
    sym_target.write_text("version: 2\n", encoding="utf-8")

    def _fake_lstat(p, *args, **kwargs):
        st = real_lstat(p, *args, **kwargs)
        if os.path.basename(os.fspath(p)) == "sym.yaml":
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return st

    with patch("os.lstat", side_effect=_fake_lstat):
        r_sym = cli.invoke(
            app,
            [
                "config",
                "init",
                "--minimal",
                "--executor",
                "claude-code",
                "--path",
                str(sym_target),
                "--strict",
                "--force",
            ],
        )
    assert r_sym.exit_code == 1
    assert STRICT_CONFIRM not in r_sym.stdout

    dir_target = tmp_path / "not_a_file"
    dir_target.mkdir()
    r_dir = cli.invoke(
        app,
        [
            "config",
            "init",
            "--minimal",
            "--executor",
            "claude-code",
            "--path",
            str(dir_target),
            "--strict",
            "--force",
        ],
    )
    assert r_dir.exit_code == 1
    assert STRICT_CONFIRM not in r_dir.stdout

    # 7. save_config OSError must exit 1 and NEVER print STRICT_CONFIRM
    with patch("poseidon.main.save_config", side_effect=OSError("disk full")):
        r_io = cli.invoke(
            app,
            [
                "config",
                "init",
                "--minimal",
                "--executor",
                "claude-code",
                "--path",
                str(tmp_path / "fail.yaml"),
                "--strict",
            ],
        )
    assert r_io.exit_code == 1
    assert STRICT_CONFIRM not in r_io.stdout

    # 8. Interactive wizard mode: without --strict vs with --strict
    wiz_plain = tmp_path / "wiz_plain.yaml"
    wiz_strict = tmp_path / "wiz_strict.yaml"
    with patch("poseidon.main._prompt_executor", return_value="claude-code"):
        r_wp = cli.invoke(app, ["config", "init", "--path", str(wiz_plain), "--force"])
        r_ws = cli.invoke(
            app, ["config", "init", "--path", str(wiz_strict), "--strict", "--force"]
        )
    assert r_wp.exit_code == 0, r_wp.stderr
    assert STRICT_CONFIRM not in r_wp.stdout
    wp_data = yaml.safe_load(wiz_plain.read_text(encoding="utf-8"))
    assert "scope_gate" not in wp_data and "evidence_mode" not in wp_data

    assert r_ws.exit_code == 0, r_ws.stderr
    assert STRICT_CONFIRM in r_ws.stdout
    ws_data = ConfigManager(wiz_strict).load()
    assert ws_data["scope_gate"] == "enforce"
    assert ws_data["evidence_mode"] == "enforce"


# --- T-3 (AC-3): Trilingual READMEs (Quickstart, Features, Idea Gatekeeper companion) ---


@pytest.mark.parametrize("filename", ("README.md", "README.es.md", "README.pt.md"))
def test_t3_trilingual_readmes_document_strict_fast_flow_and_idea_gatekeeper(
    filename: str,
) -> None:
    text = (REPO_ROOT / filename).read_text(encoding="utf-8")
    qs_h, qs_end, feat_h, feat_end = README_SECTIONS[filename]

    quickstart = _slice_section(text, qs_h, qs_end)
    assert "--strict" in quickstart, f"--strict missing from {filename} Quickstart"

    features = _slice_section(text, feat_h, feat_end)
    for token in ("--preflight", "--verify-only", "run:4"):
        assert token in features, f"{token!r} missing from {filename} Features"
    feat_lower = features.lower()
    assert any(p in feat_lower for p in ("section 6", "sección 6", "seção 6")), (
        f"Section 6 skip wording missing from {filename} Features"
    )
    assert any(p in feat_lower for p in ("phase 3", "fase 3")), (
        f"Phase 3 skip wording missing from {filename} Features"
    )

    ig_lines = [line for line in text.splitlines() if IDEA_GATEKEEPER_URL in line]
    assert ig_lines, f"Idea Gatekeeper URL missing from {filename}"
    ig_line_lower = ig_lines[0].lower()
    assert any(word in ig_line_lower for word in ("optional", "opcional")), (
        f"{filename} Idea Gatekeeper entry must state it is optional"
    )
    assert any(
        word in ig_line_lower for word in ("independent", "independiente", "independente")
    ), f"{filename} Idea Gatekeeper entry must state it is independent"
    assert "specs/idea-eval.md" not in text


# --- T-4 (AC-4): Trilingual usage guides & docs/context/cli.md budget ---


def test_t4_usage_docs_and_cli_context_document_strict_within_budget() -> None:
    for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert any(
            "poseidon config init" in line and "--strict" in line
            for line in text.splitlines()
        ), f"missing 'poseidon config init ... --strict' line in {rel}"
        assert "scope_gate: enforce" in text or "scope_gate=enforce" in text
        assert "evidence_mode: enforce" in text or "evidence_mode=enforce" in text

    cli_ctx = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert len(cli_ctx) <= 5500, f"cli.md exceeded 5500 chars: {len(cli_ctx)}"
    assert "--strict" in cli_ctx
    assert "US-057" in cli_ctx
