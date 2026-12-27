"""US-051: Bundled harness driver skill & `poseidon skill print` tests (T-2..T-5)."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

import poseidon.main as main_mod
import poseidon.provision as provision
from poseidon.main import app
from poseidon.provision import ProvisionError

REPO_ROOT = Path(__file__).resolve().parents[1]
DRIVER_SKILL_PATH = REPO_ROOT / "skills" / "poseidon-harness-driver" / "SKILL.md"
cli = CliRunner()


def _write_driver_skill(base: Path, content: bytes) -> Path:
    target = base / "skills" / "poseidon-harness-driver" / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return target


# --- T-2 (AC-2): resolve_bundled_driver_skill & read_bundled_driver_skill ---


def test_t2_resolve_and_read_bundled_driver_skill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Frozen layout: _MEIPASS/poseidon/provision.py -> parent is _MEIPASS/poseidon,
    # parents[2] is tmp_path (source checkout fallback).
    pkg_dir = tmp_path / "_MEIPASS" / "poseidon"
    pkg_dir.mkdir(parents=True)
    frozen_module = pkg_dir / "provision.py"
    frozen_module.write_text("# frozen\n", encoding="utf-8")
    pkg_skill = _write_driver_skill(pkg_dir, b"# frozen driver skill\n")
    src_skill = _write_driver_skill(tmp_path, b"# source driver skill\n")
    monkeypatch.setattr(provision, "__file__", str(frozen_module))

    assert provision.resolve_bundled_driver_skill() == pkg_skill
    assert provision.read_bundled_driver_skill() == "# frozen driver skill\n"

    # Symlinked package dirs/file fall through to source checkout
    original_lstat = os.lstat
    for symlinked_path in (
        pkg_dir / "skills",
        pkg_dir / "skills" / "poseidon-harness-driver",
        pkg_skill,
    ):
        def _lstat_symlink(path, target=symlinked_path):
            if Path(path) == target:
                return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
            return original_lstat(path)

        monkeypatch.setattr(provision.os, "lstat", _lstat_symlink)
        assert provision.resolve_bundled_driver_skill() == src_skill
        assert provision.read_bundled_driver_skill() == "# source driver skill\n"

    # Both unavailable (symlinked) -> None / ProvisionError
    def _lstat_both_symlink(path):
        if Path(path) in {pkg_skill, src_skill}:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return original_lstat(path)

    monkeypatch.setattr(provision.os, "lstat", _lstat_both_symlink)
    assert provision.resolve_bundled_driver_skill() is None
    with pytest.raises(ProvisionError, match="^bundled driver skill unavailable$"):
        provision.read_bundled_driver_skill()

    # Restore lstat; read-time OSError fails immediately without probing second base
    monkeypatch.setattr(provision.os, "lstat", original_lstat)
    calls: list[Path] = []

    def _fail_oserror(path: Path) -> bytes:
        calls.append(path)
        raise OSError("permission denied")

    monkeypatch.setattr(provision, "_read_bytes", _fail_oserror)
    with pytest.raises(ProvisionError, match="^bundled driver skill unavailable$"):
        provision.read_bundled_driver_skill()
    assert calls == [pkg_skill]

    # Read-time UnicodeDecodeError fails immediately without probing second base
    calls.clear()

    def _fail_unicode(path: Path) -> bytes:
        calls.append(path)
        return b"\xff\xfeinvalid-utf8"

    monkeypatch.setattr(provision, "_read_bytes", _fail_unicode)
    with pytest.raises(ProvisionError, match="^bundled driver skill unavailable$"):
        provision.read_bundled_driver_skill()
    assert calls == [pkg_skill]


# --- T-3 (AC-3): `poseidon skill print` CLI contract & error path ---


def test_t3_cli_skill_print_success_and_unavailable_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_cwd = tmp_path / "empty"
    empty_cwd.mkdir()
    monkeypatch.chdir(empty_cwd)

    utf8_calls: list[bool] = []
    original_configure = main_mod._configure_utf8_output

    def _spy_configure() -> None:
        utf8_calls.append(True)
        original_configure()

    def _forbid(*args, **kwargs):
        raise AssertionError("network or subprocess access is forbidden")

    monkeypatch.setattr(main_mod, "_configure_utf8_output", _spy_configure)
    monkeypatch.setattr("socket.socket", _forbid)
    monkeypatch.setattr("subprocess.run", _forbid)
    monkeypatch.setattr("subprocess.Popen", _forbid)

    result = cli.invoke(app, ["skill", "print"])
    assert result.exit_code == 0, result.stderr
    assert result.stderr == ""
    assert "\x1b" not in result.stdout
    assert result.stdout == DRIVER_SKILL_PATH.read_text(encoding="utf-8")
    assert utf8_calls == [True]
    assert list(empty_cwd.rglob("*")) == []

    # Unavailable bundle -> exit 1, empty stdout, exact stderr
    monkeypatch.setattr(provision, "resolve_bundled_driver_skill", lambda: None)
    err_result = cli.invoke(app, ["skill", "print"])
    assert err_result.exit_code == 1
    assert err_result.stdout == ""
    assert err_result.stderr == "Error: skill print: bundled driver skill unavailable\n"


# --- T-4 (AC-4): Clean import isolation & SKILL_FILES unchanged ---


def test_t4_provision_import_isolation_and_exports() -> None:
    source = REPO_ROOT / "src" / "poseidon"
    code = (
        "import sys, types\n"
        f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
        "sys.modules['poseidon'] = pkg\n"
        "import poseidon.provision as p\n"
        "assert p.DRIVER_SKILL_RELPATH == ('skills', 'poseidon-harness-driver', 'SKILL.md')\n"
        "assert 'DRIVER_SKILL_RELPATH' in p.__all__\n"
        "assert 'resolve_bundled_driver_skill' in p.__all__\n"
        "assert 'read_bundled_driver_skill' in p.__all__\n"
        "assert len(p.SKILL_FILES) == 6\n"
        "forbidden = [m for m in sys.modules if m == 'poseidon.core' "
        "or m == 'litellm' or m.startswith('litellm.') "
        "or m == 'opentelemetry' or m.startswith('opentelemetry.')]\n"
        "assert not forbidden, f'forbidden imports: {forbidden}'\n"
    )
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


# --- T-5 (AC-5): Documentation markers and budget ---


def test_t5_docs_markers_and_cli_context_budget() -> None:
    skill_text = DRIVER_SKILL_PATH.read_text(encoding="utf-8")
    assert "not packaged in wheel" not in skill_text
    assert "poseidon skill print" in skill_text
    assert len(skill_text.splitlines()) <= 250

    contract_text = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    assert "not packaged in wheel" not in contract_text
    assert "poseidon skill print" in contract_text

    for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        usage_text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "poseidon skill print" in usage_text, f"missing marker in {rel}"

    cli_ctx = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert "skill print" in cli_ctx
    assert "US-051" in cli_ctx
    assert len(cli_ctx) <= 5500
