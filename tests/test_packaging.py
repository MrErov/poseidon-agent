"""US-027: canonical skills bundled in standalone binaries (TDD seed)."""

import ast
import subprocess
import sys
import types
import zipfile
from pathlib import Path

import pytest

import poseidon.provision as provision
from poseidon.provision import ProvisionError, apply_plan, build_plan

ROOT = Path(__file__).resolve().parents[1]
BUILD_SPEC = ROOT / "build.spec"
PYPROJECT = ROOT / "pyproject.toml"

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib


def _load_build_spec_prefix(
    monkeypatch: pytest.MonkeyPatch, specpath: Path
) -> dict[str, object]:
    source = BUILD_SPEC.read_text(encoding="utf-8")
    prefix, separator, _ = source.partition("a = Analysis(")
    assert separator, "build.spec must define Analysis"

    pyinstaller = types.ModuleType("PyInstaller")
    utils = types.ModuleType("PyInstaller.utils")
    hooks = types.ModuleType("PyInstaller.utils.hooks")
    hooks.collect_data_files = lambda name: []
    hooks.collect_submodules = lambda name: []
    pyinstaller.utils = utils
    utils.hooks = hooks
    monkeypatch.setitem(sys.modules, "PyInstaller", pyinstaller)
    monkeypatch.setitem(sys.modules, "PyInstaller.utils", utils)
    monkeypatch.setitem(sys.modules, "PyInstaller.utils.hooks", hooks)

    namespace: dict[str, object] = {
        "SPECPATH": str(specpath),
        "__name__": "build_spec_under_test",
    }
    exec(compile(prefix, str(BUILD_SPEC), "exec"), namespace)
    return namespace


def _copy_skills(destination: Path, data: bytes | None = None) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for name in provision.SKILL_FILES:
        if data is None:
            payload = (ROOT / ".meta-skills" / name).read_bytes()
        else:
            payload = data
        (destination / name).write_bytes(payload)


def test_t1_build_spec_bundles_exactly_the_canonical_skills(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace = _load_build_spec_prefix(monkeypatch, ROOT)
    skill_datas = namespace["skill_datas"]
    assert isinstance(skill_datas, list)
    assert len(skill_datas) == len(provision.SKILL_FILES)

    names: list[str] = []
    for source, destination in skill_datas:
        path = Path(source)
        assert path.is_file()
        assert path.parent == ROOT / ".meta-skills"
        assert destination == "poseidon/.meta-skills"
        names.append(path.name)
        assert ".poseidon" not in path.parts
        assert "tests" not in path.parts
        assert "docs" not in path.parts

    assert names == list(provision.SKILL_FILES)

    driver_skill_datas = namespace["driver_skill_datas"]
    assert driver_skill_datas == [
        (
            str(ROOT / "skills" / "poseidon-harness-driver" / "SKILL.md"),
            "poseidon/skills/poseidon-harness-driver",
        )
    ]
    assert namespace["datas"] == skill_datas + driver_skill_datas


def test_us051_t1_wheel_and_pyproject_bundle_driver_skill(tmp_path: Path) -> None:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    force = data["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert force[".meta-skills"] == "poseidon/.meta-skills"
    assert (
        force["skills/poseidon-harness-driver/SKILL.md"]
        == "poseidon/skills/poseidon-harness-driver/SKILL.md"
    )

    dist = tmp_path / "dist"
    result = subprocess.run(
        ["uv", "build", "--wheel", "--offline", "--out-dir", str(dist)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stderr
    wheels = list(dist.glob("*.whl"))
    assert len(wheels) == 1
    expected_bytes = (ROOT / "skills" / "poseidon-harness-driver" / "SKILL.md").read_bytes()
    with zipfile.ZipFile(wheels[0]) as archive:
        member = "poseidon/skills/poseidon-harness-driver/SKILL.md"
        assert member in archive.namelist()
        assert archive.read(member) == expected_bytes


def test_t1_wheel_force_include_is_unchanged() -> None:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    force = data["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    assert force[".meta-skills"] == "poseidon/.meta-skills"


def test_t1_build_spec_does_not_strip_binaries() -> None:
    """PyInstaller's PATH strip corrupts PE DLLs on Windows runners."""
    tree = ast.parse(BUILD_SPEC.read_text(encoding="utf-8"))
    exe_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "EXE"
    ]
    assert len(exe_calls) == 1
    kwargs = {keyword.arg: keyword.value for keyword in exe_calls[0].keywords}
    strip = kwargs["strip"]
    assert isinstance(strip, ast.Constant)
    assert strip.value is False


def test_t2_frozen_layout_prefers_bundled_skills(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package_dir = tmp_path / "_MEIPASS" / "poseidon"
    package_dir.mkdir(parents=True)
    frozen_module = package_dir / "provision.py"
    frozen_module.write_text("# frozen module placeholder\n", encoding="utf-8")
    _copy_skills(package_dir / ".meta-skills")
    _copy_skills(tmp_path / ".meta-skills", b"fake source checkout\n")
    monkeypatch.setattr(provision, "__file__", str(frozen_module))

    repo = tmp_path / "repo"
    repo.mkdir()
    plan = build_plan(repo, which=lambda _: None)
    assert [item.action for item in plan.items] == ["create"] * 8

    result = apply_plan(repo, which=lambda _: None)
    assert result.changed == 8
    for name in provision.SKILL_FILES:
        assert (repo / ".meta-skills" / name).read_bytes() == (
            ROOT / ".meta-skills" / name
        ).read_bytes()


def test_t2_missing_bundle_and_source_raises_canonical_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package_dir = tmp_path / "_MEIPASS" / "poseidon"
    package_dir.mkdir(parents=True)
    frozen_module = package_dir / "provision.py"
    frozen_module.write_text("", encoding="utf-8")
    monkeypatch.setattr(provision, "__file__", str(frozen_module))

    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(ProvisionError, match="^canonical skills unavailable$"):
        build_plan(repo, which=lambda _: None)


def test_us046_t1_frozen_layout_resolve_bundled_skill_prefers_meipass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package_dir = tmp_path / "_MEIPASS" / "poseidon"
    package_dir.mkdir(parents=True)
    frozen_module = package_dir / "provision.py"
    frozen_module.write_text("# frozen\n", encoding="utf-8")
    _copy_skills(package_dir / ".meta-skills")
    _copy_skills(tmp_path / ".meta-skills", b"source checkout\n")
    monkeypatch.setattr(provision, "__file__", str(frozen_module))

    resolved = provision.resolve_bundled_skill("02-egm-goldfish-audit.md")
    assert resolved == package_dir / ".meta-skills" / "02-egm-goldfish-audit.md"
