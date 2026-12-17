"""US-025: read-only provisioning plan tests (TDD seed)."""

import json
import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

import poseidon.provision as provision
from poseidon.main import app
from poseidon.provision import (
    ProvisionError,
    build_plan,
    plan_to_dict,
    render_plan,
    render_plan_json,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS = (
    "00-context-bootstrap.md",
    "01-sdd-spec-writer.md",
    "02-egm-goldfish-audit.md",
    "03-tdd-cycle.md",
    "04-odd-vertical-slice.md",
    "05-drift-control.md",
)
cli = CliRunner()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _clean_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _write(root / "config.yaml", "version: 2\n")
    _write(root / "opencode.json", "{}\n")
    skills = root / ".meta-skills"
    skills.mkdir()
    for name in SKILLS:
        (skills / name).write_bytes((REPO_ROOT / ".meta-skills" / name).read_bytes())
    return root


def _which_present(_: str) -> str:
    return "/very/secret/bin/opencode"


def _which_missing(_: str) -> None:
    return None


def _item(plan, path: str):
    return next(item for item in plan.items if item.path == path)


def test_t1_build_plan_has_no_side_effects_and_does_not_leak_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    outside = tmp_path / "outside.yaml"
    outside.write_text("secret: OUTSIDE_SECRET\n", encoding="utf-8")
    _write(root / "opencode.json", '{"token": "OPENCODE_SECRET"}\n')
    fake_home = tmp_path / "home"
    _write(
        fake_home / ".config" / "opencode" / "opencode.jsonc",
        '{"token": "GLOBAL_SECRET"}\n',
    )
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))

    def _no_network(*args, **kwargs):
        raise AssertionError("network access is forbidden")

    monkeypatch.setattr("socket.socket", _no_network)
    monkeypatch.setattr("subprocess.run", _no_network)
    monkeypatch.setattr("subprocess.Popen", _no_network)

    before = sorted(path.relative_to(root).as_posix() for path in root.rglob("*"))
    plan = build_plan(root, which=_which_present)
    after = sorted(path.relative_to(root).as_posix() for path in root.rglob("*"))

    assert before == after
    assert plan.binary == "present"
    rendered = render_plan(plan) + render_plan_json(plan)
    for secret in ("OUTSIDE_SECRET", "OPENCODE_SECRET", "GLOBAL_SECRET", "very/secret"):
        assert secret not in rendered
    assert "opencode binary: present" in render_plan(plan)


def test_t1_symlinks_are_conflicts_and_never_followed(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    outside = tmp_path / "outside.yaml"
    outside.write_text("version: 2\n", encoding="utf-8")
    target = root / "config.yaml"
    target.unlink()
    try:
        os.symlink(outside, target)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not available")

    plan = build_plan(root, which=_which_missing)

    item = _item(plan, "config.yaml")
    assert (item.status, item.action, item.reason) == (
        "conflict",
        "unsupported",
        "conflict: not a regular file",
    )
    assert item.source_sha256 is None
    assert "OUTSIDE" not in render_plan(plan)


def test_t1_fresh_interpreter_does_not_import_llm_or_otel() -> None:
    code = (
        "import sys\n"
        "import poseidon.main\n"
        "assert 'litellm' not in sys.modules, 'litellm imported'\n"
        "assert not any(m == 'opentelemetry' or m.startswith('opentelemetry.') "
        "for m in sys.modules), 'opentelemetry imported'\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr


def test_t2_plan_is_deterministic_and_ordered(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    first = build_plan(root, which=_which_present)
    second = build_plan(root, which=_which_present)

    assert first == second
    assert render_plan(first) == render_plan(second)
    assert render_plan_json(first) == render_plan_json(second)
    assert [item.path for item in first.items] == [
        "config.yaml",
        "opencode.json",
        *(f".meta-skills/{name}" for name in SKILLS),
    ]
    assert all(item.action == "unchanged" for item in first.items)


def test_t2_json_payload_and_human_format_are_exact(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    plan = build_plan(root, which=_which_present)

    payload = plan_to_dict(plan)
    assert list(payload) == ["binary", "client", "items", "schema_version"]
    assert payload["schema_version"] == 1
    assert payload["client"] == "opencode"
    assert payload["binary"] == "present"
    assert set(payload["items"][0]) == {
        "action",
        "path",
        "reason",
        "source_sha256",
        "status",
    }
    assert render_plan_json(plan) == (
        json.dumps(payload, indent=2, sort_keys=True) + "\n"
    )

    human = render_plan(plan)
    lines = human.splitlines()
    assert lines[0] == "Provision plan (read-only) for opencode"
    assert lines[1] == "opencode binary: present"
    assert lines[2].startswith("UNCHANGED config.yaml: valid")
    assert " (sha256=" in lines[2]
    assert lines[3].startswith("UNCHANGED opencode.json: valid (sha256=")
    assert lines[-1].startswith("UNCHANGED .meta-skills/05-drift-control.md: up to date")


def test_t3_config_yaml_states(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    (root / "config.yaml").unlink()
    assert _item(build_plan(root, which=_which_missing), "config.yaml").action == "create"

    _write(root / "config.yaml", "")
    item = _item(build_plan(root, which=_which_missing), "config.yaml")
    assert (item.status, item.action, item.reason) == ("valid", "unchanged", "valid")
    assert item.source_sha256

    _write(root / "config.yaml", "version: [\n")
    item = _item(build_plan(root, which=_which_missing), "config.yaml")
    assert (item.status, item.action, item.reason) == (
        "malformed",
        "unsupported",
        "malformed: invalid config.yaml",
    )
    assert item.source_sha256


def test_t3_opencode_states_and_jsonc_subset(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    opencode = root / "opencode.jsonc"
    opencode.write_text(
        '// comment\n{\n  "url": "http://example.test/*not-a-comment*/",\n'
        '  "nested": [1, 2,],\n  "quote": "say \\"hi\\",",\n}\n',
        encoding="utf-8",
    )
    (root / "opencode.json").unlink()
    item = _item(build_plan(root, which=_which_missing), "opencode.jsonc")
    assert (item.status, item.action, item.reason) == ("valid", "unchanged", "valid")
    assert item.source_sha256

    opencode.write_text("/* unterminated\n{}", encoding="utf-8")
    item = _item(build_plan(root, which=_which_missing), "opencode.jsonc")
    assert (item.status, item.action, item.reason) == (
        "malformed",
        "unsupported",
        "malformed: invalid opencode config",
    )

    opencode.write_text('[1, 2]', encoding="utf-8")
    item = _item(build_plan(root, which=_which_missing), "opencode.jsonc")
    assert item.status == "malformed"

    opencode.unlink()
    (root / "opencode.json").write_text('{"a": "unterminated}', encoding="utf-8")
    item = _item(build_plan(root, which=_which_missing), "opencode.json")
    assert item.status == "malformed"


def test_t3_both_opencode_configs_are_a_conflict(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    _write(root / "opencode.jsonc", "{}\n")
    plan = build_plan(root, which=_which_missing)
    items = [_item(plan, "opencode.json"), _item(plan, "opencode.jsonc")]
    assert [item.status for item in items] == ["conflict", "conflict"]
    assert [item.action for item in items] == ["unsupported", "unsupported"]
    assert all(
        item.reason == "conflict: both opencode.json and opencode.jsonc exist"
        for item in items
    )
    assert all(item.source_sha256 is None for item in items)


def test_t3_skill_states_and_meta_skills_conflict(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    (root / ".meta-skills" / "03-tdd-cycle.md").write_text("outdated", encoding="utf-8")
    (root / ".meta-skills" / "04-odd-vertical-slice.md").unlink()
    plan = build_plan(root, which=_which_missing)
    assert _item(plan, ".meta-skills/03-tdd-cycle.md").action == "update"
    assert _item(plan, ".meta-skills/04-odd-vertical-slice.md").action == "create"
    assert _item(plan, ".meta-skills/00-context-bootstrap.md").action == "unchanged"

    (root / ".meta-skills").rename(root / "skills-backup")
    _write(root / ".meta-skills", "not a directory\n")
    plan = build_plan(root, which=_which_missing)
    assert [item.path for item in plan.items] == ["config.yaml", "opencode.json", ".meta-skills"]
    item = _item(plan, ".meta-skills")
    assert (item.status, item.action, item.reason) == (
        "conflict",
        "unsupported",
        "conflict: not a directory",
    )


def test_t3_symlinked_skill_and_meta_skills_dir_are_conflicts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    original_lstat = os.lstat
    skill = root / ".meta-skills" / "00-context-bootstrap.md"

    def _lstat_skill(path):
        if Path(path) == skill:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return original_lstat(path)

    monkeypatch.setattr(provision.os, "lstat", _lstat_skill)
    item = _item(build_plan(root, which=_which_missing), ".meta-skills/00-context-bootstrap.md")
    assert (item.status, item.action, item.reason) == (
        "conflict",
        "unsupported",
        "conflict: not a regular file",
    )
    assert item.source_sha256 is None
    monkeypatch.undo()

    original_lstat = os.lstat
    skills_dir = root / ".meta-skills"

    def _lstat_dir(path):
        if Path(path) == skills_dir:
            return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
        return original_lstat(path)

    monkeypatch.setattr(provision.os, "lstat", _lstat_dir)
    plan = build_plan(root, which=_which_missing)
    assert [item.path for item in plan.items] == ["config.yaml", "opencode.json", ".meta-skills"]
    item = _item(plan, ".meta-skills")
    assert (item.status, item.action, item.reason) == (
        "conflict",
        "unsupported",
        "conflict: not a directory",
    )


def test_t3_unreadable_target_and_missing_canonical_skill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    original = provision._read_bytes

    def _fail_for_opencode(path: Path) -> bytes:
        if path.name == "opencode.json":
            raise OSError("denied")
        return original(path)

    monkeypatch.setattr(provision, "_read_bytes", _fail_for_opencode)
    item = _item(build_plan(root, which=_which_missing), "opencode.json")
    assert (item.status, item.action, item.reason) == (
        "unsupported",
        "unsupported",
        "unsupported: could not read file",
    )
    assert item.source_sha256 is None

    monkeypatch.undo()
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty)
    monkeypatch.setattr(provision, "_source_checkout_skills_dir", lambda: empty)
    with pytest.raises(ProvisionError, match="canonical skills unavailable"):
        build_plan(root, which=_which_missing)


def test_t3_canonical_resolution_prefers_package_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    package_skills = tmp_path / "package-skills"
    package_skills.mkdir()
    for name in SKILLS:
        (package_skills / name).write_text("package version", encoding="utf-8")
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: package_skills)
    plan = build_plan(root, which=_which_missing)
    assert all(
        _item(plan, f".meta-skills/{name}").action == "update" for name in SKILLS
    )


def test_t4_never_echoes_escalation_tokens_or_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    _write(
        root / "opencode.json",
        '{"permission": "bypassPermissions", "auto_approve": true, '
        '"danger-full-access": true, "dangerously-skip-permissions": true, '
        '"token": "SECRET_VALUE"}\n',
    )
    monkeypatch.setenv("POSEIDON_TEST_SECRET", "ENV_SECRET_VALUE")
    plan = build_plan(root, which=_which_present)
    rendered = render_plan(plan) + render_plan_json(plan)
    for forbidden in (
        "bypassPermissions",
        "auto_approve",
        "autoApprove",
        "danger-full-access",
        "dangerously-skip-permissions",
        "SECRET_VALUE",
        "ENV_SECRET_VALUE",
    ):
        assert forbidden not in rendered


def test_t5_cli_human_and_json_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _clean_repo(tmp_path)
    monkeypatch.chdir(root)
    monkeypatch.setattr(provision.shutil, "which", lambda _: None)

    human = cli.invoke(app, ["provision", "plan"])
    assert human.exit_code == 0, human.stderr
    assert human.stderr == ""
    assert human.stdout.startswith("Provision plan (read-only) for opencode\n")
    assert "opencode binary: missing\n" in human.stdout

    machine = cli.invoke(app, ["provision", "plan", "--json"])
    assert machine.exit_code == 0, machine.stderr
    assert machine.stderr == ""
    payload = json.loads(machine.stdout)
    assert payload["schema_version"] == 1
    assert payload["client"] == "opencode"
    assert machine.stdout == json.dumps(payload, indent=2, sort_keys=True) + "\n"

    unknown = cli.invoke(app, ["provision", "plan", "--unknown"])
    assert unknown.exit_code == 2


def test_t5_cli_failure_details(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _clean_repo(tmp_path)
    monkeypatch.chdir(root)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty)
    monkeypatch.setattr(provision, "_source_checkout_skills_dir", lambda: empty)
    result = cli.invoke(app, ["provision", "plan"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: provision plan: canonical skills unavailable\n"

    def _unexpected() -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("poseidon.main.build_plan", _unexpected)
    result = cli.invoke(app, ["provision", "plan"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: provision plan: unexpected failure\n"


def test_t6_wheel_contains_canonical_skills(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    result = subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(dist)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stderr
    wheels = list(dist.glob("*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as archive:
        names = archive.namelist()
        for name in SKILLS:
            member = f"poseidon/.meta-skills/{name}"
            assert member in names
            assert archive.read(member) == (REPO_ROOT / ".meta-skills" / name).read_bytes()
