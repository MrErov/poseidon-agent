"""US-026: apply the repo-local OpenCode provisioning plan (TDD seed)."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

import poseidon.provision as provision
from poseidon.config_manager import ConfigManager, create_default_config, save_config
from poseidon.main import app
from poseidon.provision import (
    ProvisionError,
    apply_plan,
    apply_to_dict,
    build_plan,
    preview_apply,
    render_apply,
    render_apply_json,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS = provision.SKILL_FILES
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


def _snapshot(root: Path) -> dict[str, tuple[bool, bytes | None]]:
    return {
        path.relative_to(root).as_posix(): (
            path.is_dir(),
            None if path.is_dir() else path.read_bytes(),
        )
        for path in root.rglob("*")
    }


def _item(result, path: str):
    return next(item for item in result.items if item.path == path)


def _make_actionable(root: Path) -> bytes:
    (root / "opencode.json").unlink()
    old = b"outdated skill bytes\n"
    (root / ".meta-skills" / "03-tdd-cycle.md").write_bytes(old)
    return old


def _backup_relative(path: str, old: bytes) -> str:
    digest = hashlib.sha256(old).hexdigest()
    return f".poseidon/provision-backups/{digest}/{path}"


def test_t1_preview_has_no_side_effects_and_does_not_leak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    _write(
        root / "opencode.json",
        '{"token": "OPENCODE_SECRET", "permission": "bypassPermissions",'
        ' "auto_approve": true, "danger-full-access": true}\n',
    )
    (root / ".meta-skills" / "03-tdd-cycle.md").write_bytes(b"FILE_SECRET\n")
    fake_home = tmp_path / "home"
    _write(fake_home / ".config" / "opencode" / "opencode.jsonc", '{"token": "HOME_SECRET"}')
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.setenv("POSEIDON_TEST_SECRET", "ENV_SECRET")

    def _forbidden(*args, **kwargs):
        raise AssertionError("network/subprocess access is forbidden")

    monkeypatch.setattr("socket.socket", _forbidden)
    monkeypatch.setattr("subprocess.run", _forbidden)
    monkeypatch.setattr("subprocess.Popen", _forbidden)
    before = _snapshot(root)

    result = preview_apply(build_plan(root, which=_which_present))
    rendered = render_apply(result) + render_apply_json(result)

    assert _snapshot(root) == before
    assert not (root / ".poseidon").exists()
    assert result.mode == "preview"
    assert result.changed == 1
    assert all(item.backup_path is None for item in result.items)
    assert render_apply(result).splitlines()[0] == (
        "Provision apply preview (read-only) for opencode"
    )
    assert render_apply(result).splitlines()[-1] == "planned=1"
    for forbidden in (
        "OPENCODE_SECRET",
        "FILE_SECRET",
        "HOME_SECRET",
        "ENV_SECRET",
        "very/secret",
        "bypassPermissions",
        "auto_approve",
        "autoApprove",
        "danger-full-access",
        "dangerously-skip-permissions",
    ):
        assert forbidden not in rendered


def test_t1_fresh_interpreter_does_not_import_llm_or_otel() -> None:
    code = (
        "import sys\n"
        "import poseidon.main\n"
        "assert 'litellm' not in sys.modules\n"
        "assert not any(m == 'opentelemetry' or m.startswith('opentelemetry.') "
        "for m in sys.modules)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr


def test_t2_apply_creates_all_missing_targets_and_is_idempotent(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()

    result = apply_plan(root, which=_which_missing)

    assert result.mode == "applied"
    assert result.changed == 8
    expected_config = tmp_path / "expected-config.yaml"
    save_config(create_default_config(), expected_config)
    assert (root / "config.yaml").read_bytes() == expected_config.read_bytes()
    assert ConfigManager(root / "config.yaml").load()["version"] == 2
    assert (root / "opencode.json").read_bytes() == b"{}\n"
    for name in SKILLS:
        assert (root / ".meta-skills" / name).read_bytes() == (
            REPO_ROOT / ".meta-skills" / name
        ).read_bytes()
    assert not (root / ".poseidon").exists()
    assert all(item.backup_path is None for item in result.items)
    assert render_apply(result).splitlines()[-1] == "applied=8"

    before = _snapshot(root)
    second = apply_plan(root, which=_which_missing)
    assert second.changed == 0
    assert all(item.action == "unchanged" for item in second.items)
    assert _snapshot(root) == before
    assert not (root / ".poseidon").exists()
    assert render_apply(second).splitlines()[-1] == "applied=0"


def test_t2_update_preserves_unchanged_files_and_writes_backup(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    (root / "opencode.json").unlink()
    _write(root / "opencode.jsonc", '// valid\n{"nested": [1, 2,],}\n')
    old = b"previous skill bytes\n"
    target = root / ".meta-skills" / "03-tdd-cycle.md"
    target.write_bytes(old)
    untouched = [root / "config.yaml", root / "opencode.jsonc"]
    untouched.extend(root / ".meta-skills" / name for name in SKILLS if name != target.name)
    mtimes = {path: path.stat().st_mtime_ns for path in untouched}

    result = apply_plan(root, which=_which_missing)

    assert result.changed == 1
    assert target.read_bytes() == (REPO_ROOT / ".meta-skills" / target.name).read_bytes()
    backup_rel = _backup_relative(".meta-skills/03-tdd-cycle.md", old)
    assert (root / backup_rel).read_bytes() == old
    update = _item(result, ".meta-skills/03-tdd-cycle.md")
    assert update.backup_path == backup_rel
    assert all(
        item.backup_path is None for item in result.items if item.path != update.path
    )
    for path in untouched:
        assert path.stat().st_mtime_ns == mtimes[path]
    assert render_apply(result).splitlines()[0] == "Provision apply for opencode"
    assert f" backup={backup_rel}" in render_apply(result)

    backup_mtime = (root / backup_rel).stat().st_mtime_ns
    second = apply_plan(root, which=_which_missing)
    assert second.changed == 0
    assert (root / backup_rel).stat().st_mtime_ns == backup_mtime


def test_t2_apply_result_json_schema_is_exact(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    old = _make_actionable(root)
    result = apply_plan(root, which=_which_present)

    payload = apply_to_dict(result)
    assert list(payload) == ["binary", "changed", "client", "items", "mode", "schema_version"]
    assert payload["schema_version"] == 1
    assert payload["client"] == "opencode"
    assert payload["binary"] == "present"
    assert payload["mode"] == "applied"
    assert payload["changed"] == 2
    assert set(payload["items"][0]) == {
        "action",
        "backup_path",
        "path",
        "reason",
        "source_sha256",
        "status",
    }
    assert _item(result, "opencode.json").backup_path is None
    assert _item(result, ".meta-skills/03-tdd-cycle.md").backup_path == _backup_relative(
        ".meta-skills/03-tdd-cycle.md", old
    )
    assert render_apply_json(result) == json.dumps(payload, indent=2, sort_keys=True) + "\n"


def test_t3_stale_create_aborts_before_any_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    stale_plan = build_plan(root, which=_which_missing)
    (root / "opencode.json").write_bytes(b"{}\n")
    monkeypatch.setattr(provision, "build_plan", lambda *args, **kwargs: stale_plan)

    with pytest.raises(ProvisionError, match="^stale plan: opencode.json$"):
        apply_plan(root, which=_which_missing)

    assert not (root / "config.yaml").exists()
    assert not (root / ".meta-skills").exists()
    assert not (root / ".poseidon").exists()
    assert (root / "opencode.json").read_bytes() == b"{}\n"


def test_t3_stale_update_hash_aborts_before_any_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    target = root / ".meta-skills" / "03-tdd-cycle.md"
    target.write_bytes(b"outdated\n")
    stale_plan = build_plan(root, which=_which_missing)
    target.write_bytes(b"changed after planning\n")
    before = _snapshot(root)
    monkeypatch.setattr(provision, "build_plan", lambda *args, **kwargs: stale_plan)

    with pytest.raises(
        ProvisionError, match="^stale plan: .meta-skills/03-tdd-cycle.md$"
    ):
        apply_plan(root, which=_which_missing)

    assert _snapshot(root) == before
    assert not (root / ".poseidon").exists()


@pytest.mark.parametrize("mutation", ["type", "parent"])
def test_t3_stale_update_type_or_parent_aborts_before_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    root = _clean_repo(tmp_path)
    target = root / ".meta-skills" / "03-tdd-cycle.md"
    target.write_bytes(b"outdated\n")
    stale_plan = build_plan(root, which=_which_missing)
    if mutation == "type":
        target.unlink()
        target.mkdir()
    else:
        (root / ".meta-skills").rename(root / "skills-backup")
        _write(root / ".meta-skills", "not a directory\n")
    before = _snapshot(root)
    monkeypatch.setattr(provision, "build_plan", lambda *args, **kwargs: stale_plan)

    with pytest.raises(
        ProvisionError, match="^stale plan: .meta-skills/03-tdd-cycle.md$"
    ):
        apply_plan(root, which=_which_missing)

    assert _snapshot(root) == before
    assert not (root / ".poseidon").exists()


def test_t3_write_failure_cleans_temp_and_aborts_remaining(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    original_replace = provision.os.replace

    def _fail_opencode(source, destination) -> None:
        if Path(destination) == root / "opencode.json":
            raise OSError("injected write failure")
        original_replace(source, destination)

    monkeypatch.setattr(provision.os, "replace", _fail_opencode)
    with pytest.raises(ProvisionError, match="^write failed: opencode.json$"):
        apply_plan(root, which=_which_missing)

    assert (root / "config.yaml").is_file()
    assert not (root / "opencode.json").exists()
    assert not (root / ".meta-skills").exists()
    assert list(root.rglob("*.tmp")) == []


def test_t3_invalid_root_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ProvisionError, match="^invalid root$"):
        apply_plan(tmp_path / "missing", which=_which_missing)
    file_root = tmp_path / "file"
    file_root.write_text("not a directory", encoding="utf-8")
    with pytest.raises(ProvisionError, match="^invalid root$"):
        apply_plan(file_root, which=_which_missing)


@pytest.mark.parametrize(
    "case", ["malformed-config", "malformed-opencode", "both-opencode", "skills-file"]
)
def test_t4_unsupported_apply_fails_closed_but_preview_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    root = _clean_repo(tmp_path)
    if case == "malformed-config":
        _write(root / "config.yaml", "version: [\n")
    elif case == "malformed-opencode":
        _write(root / "opencode.json", "not json\n")
    elif case == "both-opencode":
        _write(root / "opencode.jsonc", "{}\n")
    else:
        (root / ".meta-skills").rename(root / "skills-backup")
        _write(root / ".meta-skills", "not a directory\n")
    before = _snapshot(root)

    with pytest.raises(ProvisionError, match="^unsupported items present$"):
        apply_plan(root, which=_which_missing)
    assert _snapshot(root) == before

    monkeypatch.chdir(root)
    monkeypatch.setattr(provision.shutil, "which", lambda _: None)
    failure = cli.invoke(app, ["provision", "apply", "--apply"])
    assert failure.exit_code == 1
    assert failure.stdout == ""
    assert failure.stderr == "Error: provision apply: unsupported items present\n"
    assert _snapshot(root) == before

    preview = cli.invoke(app, ["provision", "apply", "--json"])
    assert preview.exit_code == 0, preview.stderr
    assert preview.stderr == ""
    payload = json.loads(preview.stdout)
    assert payload["mode"] == "preview"
    assert any(item["action"] == "unsupported" for item in payload["items"])
    assert _snapshot(root) == before


def test_t4_cli_canonical_and_unexpected_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    monkeypatch.chdir(root)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty)
    monkeypatch.setattr(provision, "_source_checkout_skills_dir", lambda: empty)
    result = cli.invoke(app, ["provision", "apply"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: provision apply: canonical skills unavailable\n"


def test_t4_cli_unexpected_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    monkeypatch.chdir(root)

    def _unexpected() -> None:
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("poseidon.main.apply_plan", _unexpected)
    result = cli.invoke(app, ["provision", "apply", "--apply"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: provision apply: unexpected failure\n"
    assert "secret internal detail" not in result.stderr


def test_t5_existing_identical_backup_is_not_rewritten(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    target = root / ".meta-skills" / "03-tdd-cycle.md"
    old = b"old skill\n"
    target.write_bytes(old)
    backup_rel = _backup_relative(".meta-skills/03-tdd-cycle.md", old)
    backup = root / backup_rel
    backup.parent.mkdir(parents=True)
    backup.write_bytes(old)
    backup_mtime = backup.stat().st_mtime_ns

    result = apply_plan(root, which=_which_missing)

    assert result.changed == 1
    assert backup.read_bytes() == old
    assert backup.stat().st_mtime_ns == backup_mtime
    assert target.read_bytes() == (REPO_ROOT / ".meta-skills" / target.name).read_bytes()


def test_t5_backup_conflict_fails_closed(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    target = root / ".meta-skills" / "03-tdd-cycle.md"
    old = b"old skill\n"
    target.write_bytes(old)
    backup_rel = _backup_relative(".meta-skills/03-tdd-cycle.md", old)
    _write(root / backup_rel, "tampered backup\n")
    before = _snapshot(root)

    with pytest.raises(ProvisionError, match=f"^backup conflict: {backup_rel}$"):
        apply_plan(root, which=_which_missing)

    assert _snapshot(root) == before


def test_t5_unsafe_backup_root_fails_closed(tmp_path: Path) -> None:
    root = _clean_repo(tmp_path)
    target = root / ".meta-skills" / "03-tdd-cycle.md"
    target.write_bytes(b"old skill\n")
    _write(root / ".poseidon", "not a directory\n")
    before = _snapshot(root)

    with pytest.raises(ProvisionError, match="^unsafe backup root$"):
        apply_plan(root, which=_which_missing)

    assert _snapshot(root) == before


def test_t5_backup_write_failure_preserves_target_and_cleans_temp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    target = root / ".meta-skills" / "03-tdd-cycle.md"
    old = b"old skill\n"
    target.write_bytes(old)
    backup = root / _backup_relative(".meta-skills/03-tdd-cycle.md", old)
    original_replace = provision.os.replace

    def _fail_backup(source, destination) -> None:
        if Path(destination) == backup:
            raise OSError("injected backup failure")
        original_replace(source, destination)

    monkeypatch.setattr(provision.os, "replace", _fail_backup)
    with pytest.raises(
        ProvisionError, match="^backup failed: .meta-skills/03-tdd-cycle.md$"
    ):
        apply_plan(root, which=_which_missing)

    assert target.read_bytes() == old
    assert not backup.exists()
    assert list(root.rglob("*.tmp")) == []


def test_t6_cli_preview_and_apply_human_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    old = _make_actionable(root)
    monkeypatch.chdir(root)
    monkeypatch.setattr(provision.shutil, "which", lambda _: None)
    expected_preview = preview_apply(build_plan(root, which=_which_missing))

    preview = cli.invoke(app, ["provision", "apply"])
    assert preview.exit_code == 0, preview.stderr
    assert preview.stderr == ""
    assert preview.stdout == render_apply(expected_preview) + "\n"
    assert not (root / ".poseidon").exists()

    preview_json = cli.invoke(app, ["provision", "apply", "--json"])
    assert preview_json.exit_code == 0, preview_json.stderr
    assert preview_json.stdout == render_apply_json(expected_preview)

    applied = cli.invoke(app, ["provision", "apply", "--apply"])
    assert applied.exit_code == 0, applied.stderr
    assert applied.stderr == ""
    assert applied.stdout.startswith("Provision apply for opencode\n")
    assert "opencode binary: missing\n" in applied.stdout
    assert applied.stdout.endswith("applied=2\n")
    backup_rel = _backup_relative(".meta-skills/03-tdd-cycle.md", old)
    assert f" backup={backup_rel}\n" in applied.stdout
    assert (root / "opencode.json").read_bytes() == b"{}\n"
    assert (root / backup_rel).read_bytes() == old

    unknown = cli.invoke(app, ["provision", "apply", "--unknown"])
    assert unknown.exit_code == 2


def test_t6_cli_apply_json_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _clean_repo(tmp_path)
    _make_actionable(root)
    monkeypatch.chdir(root)
    monkeypatch.setattr(provision.shutil, "which", lambda _: None)

    applied = cli.invoke(app, ["provision", "apply", "--apply", "--json"])
    assert applied.exit_code == 0, applied.stderr
    assert applied.stderr == ""
    payload = json.loads(applied.stdout)
    assert applied.stdout == json.dumps(payload, indent=2, sort_keys=True) + "\n"
    assert payload["mode"] == "applied"
    assert payload["changed"] == 2
    update = next(
        item for item in payload["items"] if item["path"] == ".meta-skills/03-tdd-cycle.md"
    )
    assert update["backup_path"] is not None
    assert (root / update["backup_path"]).is_file()
    assert all(
        item["backup_path"] is None
        for item in payload["items"]
        if item["action"] != "update"
    )
