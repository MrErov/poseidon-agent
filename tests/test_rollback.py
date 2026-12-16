"""US-017: selective rollback from verified workspace snapshots (TDD seed)."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from poseidon import snapshots
from poseidon.exceptions import PoseidonError
from poseidon.main import app

cli = CliRunner()


def _write(root: Path, rel: str, data: str | bytes) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8", newline="\n")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _tree_bytes(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.fixture
def changed_repo(tmp_path: Path) -> tuple[Path, str]:
    _write(tmp_path, "src/modify.txt", "old\n")
    _write(tmp_path, "src/delete.txt", "restore me\n")
    _write(tmp_path, "src/unchanged.txt", "same\n")
    _write(tmp_path, "src/other.txt", "other old\n")
    _write(tmp_path, "src/newdir/.keep", "keep\n")
    ref = snapshots.create_snapshot(tmp_path, ["src"])

    _write(tmp_path, "src/modify.txt", "new\n")
    (tmp_path / "src" / "delete.txt").unlink()
    _write(tmp_path, "src/added.txt", "added\n")
    _write(tmp_path, "src/other.txt", "other new\n")
    _write(tmp_path, "src/newdir/only.txt", "only\n")
    return tmp_path, ref.snapshot_id


def _select_all() -> list[str]:
    return ["src/modify.txt", "src/delete.txt", "src/added.txt"]


# T-1
def test_t1_plan_matrix_hashes_order_dedup_and_zero_writes(
    changed_repo: tuple[Path, str],
) -> None:
    root, snapshot_id = changed_repo
    before = _tree_bytes(root)

    plan = snapshots.plan_rollback(
        root,
        snapshot_id,
        ["src/modify.txt", "src/added.txt", "src/delete.txt", "src/modify.txt"],
    )

    assert plan.applied is False
    assert plan.snapshot_id == snapshot_id
    assert [op.path for op in plan.operations] == [
        "src/added.txt",
        "src/delete.txt",
        "src/modify.txt",
    ]
    assert [op.action for op in plan.operations] == [
        "delete",
        "recreate",
        "restore",
    ]
    delete, recreate, restore = plan.operations
    assert delete.current_sha256 == _sha(b"added\n")
    assert delete.target_sha256 is None
    assert recreate.current_sha256 is None
    assert recreate.target_sha256 == _sha(b"restore me\n")
    assert restore.current_sha256 == _sha(b"new\n")
    assert restore.target_sha256 == _sha(b"old\n")
    assert _tree_bytes(root) == before


# T-2
def test_t2_apply_all_actions_preserves_unrelated_and_empty_parent(
    changed_repo: tuple[Path, str],
) -> None:
    root, snapshot_id = changed_repo
    snapshot_before = _tree_bytes(root / ".poseidon")
    paths = [*_select_all(), "src/newdir/only.txt"]
    plan = snapshots.plan_rollback(root, snapshot_id, paths)

    applied = snapshots.apply_rollback(root, plan)

    assert applied.applied is True
    assert applied.snapshot_id == plan.snapshot_id
    assert applied.operations == plan.operations
    assert (root / "src" / "modify.txt").read_bytes() == b"old\n"
    assert (root / "src" / "delete.txt").read_bytes() == b"restore me\n"
    assert not (root / "src" / "added.txt").exists()
    assert not (root / "src" / "newdir" / "only.txt").exists()
    assert (root / "src" / "newdir").is_dir()  # empty parent is never removed
    assert (root / "src" / "other.txt").read_bytes() == b"other new\n"
    assert (root / "src" / "unchanged.txt").read_bytes() == b"same\n"
    assert _tree_bytes(root / ".poseidon") == snapshot_before


# T-3
def test_t3_cli_dry_run_then_apply_exact_output(
    changed_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, snapshot_id = changed_repo
    monkeypatch.chdir(root)
    args = ["snapshot", "restore", snapshot_id, *_select_all()]
    before = _tree_bytes(root)

    dry = cli.invoke(app, args)
    assert dry.exit_code == 0, dry.output
    assert dry.output.splitlines() == [
        "DELETE src/added.txt",
        "RECREATE src/delete.txt",
        "RESTORE src/modify.txt",
        "planned=3",
    ]
    assert _tree_bytes(root) == before

    applied = cli.invoke(app, [*args, "--apply"])
    assert applied.exit_code == 0, applied.output
    assert applied.output.splitlines() == [
        "DELETE src/added.txt",
        "RECREATE src/delete.txt",
        "RESTORE src/modify.txt",
        "applied=3",
    ]
    assert (root / "src" / "modify.txt").read_bytes() == b"old\n"
    assert (root / "src" / "delete.txt").read_bytes() == b"restore me\n"
    assert not (root / "src" / "added.txt").exists()

    bad_content = cli.invoke(app, [*args, "--content"])
    assert bad_content.exit_code == 1
    assert "snapshot: invalid flag: --content" in bad_content.output
    bad_apply = cli.invoke(app, ["snapshot", "diff", snapshot_id, "--apply"])
    assert bad_apply.exit_code == 1
    assert "snapshot: invalid flag: --apply" in bad_apply.output


# T-4
def test_t4_empty_sequence_and_invalid_root(changed_repo: tuple[Path, str]) -> None:
    root, snapshot_id = changed_repo
    with pytest.raises(PoseidonError, match="^invalid rollback paths$"):
        snapshots.plan_rollback(root, snapshot_id, [])
    with pytest.raises(PoseidonError, match="^invalid root$"):
        snapshots.plan_rollback(root / "missing", snapshot_id, ["src/added.txt"])


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/absolute.txt",
        "../escape.txt",
        "src/../escape.txt",
        "src\\windows.txt",
        ".",
        "src",
        "src/*.txt",
        "src/[abc].txt",
        ".git/config",
        ".env",
        ".env.local",
        ".poseidon/snapshots/anything",
    ],
)
def test_t4_invalid_paths_fail_before_writes(
    changed_repo: tuple[Path, str], path: str
) -> None:
    root, snapshot_id = changed_repo
    before = _tree_bytes(root)
    with pytest.raises(PoseidonError, match="^invalid path:"):
        snapshots.plan_rollback(root, snapshot_id, [path])
    assert _tree_bytes(root) == before


@pytest.mark.parametrize("path", ["src/missing.txt", "src/unchanged.txt", "src/add"])
def test_t4_unknown_unchanged_and_prefix_are_not_changed(
    changed_repo: tuple[Path, str], path: str
) -> None:
    root, snapshot_id = changed_repo
    with pytest.raises(PoseidonError, match=f"^not changed: {path}$"):
        snapshots.plan_rollback(root, snapshot_id, [path])


def test_t4_cli_wrong_arity(changed_repo: tuple[Path, str], monkeypatch) -> None:
    root, snapshot_id = changed_repo
    monkeypatch.chdir(root)
    missing_paths = cli.invoke(app, ["snapshot", "restore", snapshot_id])
    assert missing_paths.exit_code == 1
    assert "snapshot: invalid arguments" in missing_paths.output
    missing_id = cli.invoke(app, ["snapshot", "restore"])
    assert missing_id.exit_code == 1
    assert "snapshot: invalid arguments" in missing_id.output


# T-5
def test_t5_stale_plan_and_reapplication_never_write(
    changed_repo: tuple[Path, str],
) -> None:
    root, snapshot_id = changed_repo
    plan = snapshots.plan_rollback(root, snapshot_id, ["src/modify.txt"])
    _write(root, "src/modify.txt", "newer\n")
    with pytest.raises(PoseidonError, match="^stale rollback: src/modify.txt$"):
        snapshots.apply_rollback(root, plan)
    assert (root / "src" / "modify.txt").read_bytes() == b"newer\n"

    fresh = snapshots.plan_rollback(root, snapshot_id, ["src/delete.txt"])
    applied = snapshots.apply_rollback(root, fresh)
    with pytest.raises(PoseidonError, match="^already applied$"):
        snapshots.apply_rollback(root, applied)
    empty = snapshots.RollbackPlan(snapshot_id, (), False)
    with pytest.raises(PoseidonError, match="^invalid rollback paths$"):
        snapshots.apply_rollback(root, empty)


def test_t5_existing_parent_file_is_stale(tmp_path: Path) -> None:
    _write(tmp_path, "src/nested/deleted.txt", "old\n")
    ref = snapshots.create_snapshot(tmp_path, ["src"])
    (tmp_path / "src" / "nested" / "deleted.txt").unlink()
    (tmp_path / "src" / "nested").rmdir()
    plan = snapshots.plan_rollback(tmp_path, ref.snapshot_id, ["src/nested/deleted.txt"])
    _write(tmp_path, "src/nested", "not a directory\n")

    with pytest.raises(PoseidonError, match="^stale rollback: src/nested/deleted.txt$"):
        snapshots.apply_rollback(tmp_path, plan)
    assert (tmp_path / "src" / "nested").read_bytes() == b"not a directory\n"


# T-6
def test_t6_corrupt_storage_and_exdev_abort(changed_repo: tuple[Path, str]) -> None:
    root, snapshot_id = changed_repo
    stored = (
        root / ".poseidon" / "snapshots" / snapshot_id / "files" / "src" / "modify.txt"
    )
    original = stored.read_bytes()
    plan = snapshots.plan_rollback(root, snapshot_id, ["src/modify.txt"])
    stored.write_bytes(b"tampered\n")
    with pytest.raises(PoseidonError, match="^snapshot corrupt: src/modify.txt$"):
        snapshots.apply_rollback(root, plan)
    assert (root / "src" / "modify.txt").read_bytes() == b"new\n"
    stored.write_bytes(original)

    restore = snapshots.plan_rollback(root, snapshot_id, ["src/modify.txt"])
    before = _tree_bytes(root)
    with patch("poseidon.snapshots.os.replace", side_effect=OSError("EXDEV")):
        with pytest.raises(PoseidonError, match="^rollback failed: src/modify.txt$"):
            snapshots.apply_rollback(root, restore)
    assert _tree_bytes(root) == before

    plan = snapshots.plan_rollback(root, snapshot_id, _select_all())
    with patch("poseidon.snapshots.os.unlink", side_effect=OSError("denied")):
        with pytest.raises(PoseidonError, match="^rollback failed: src/added.txt$"):
            snapshots.apply_rollback(root, plan)
    assert _tree_bytes(root) == before


def test_t6_planning_time_symlink_propagates(changed_repo: tuple[Path, str]) -> None:
    root, snapshot_id = changed_repo
    if os.name == "nt":
        pytest.skip("symlink creation requires privileges on Windows")
    (root / "src" / "modify.txt").unlink()
    (root / "src" / "modify.txt").symlink_to("unchanged.txt")
    with pytest.raises(PoseidonError, match="^symlink: src/modify.txt$"):
        snapshots.plan_rollback(root, snapshot_id, ["src/modify.txt"])


# T-7
def test_t7_e2e_selective_restore_preserves_other_change(
    changed_repo: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, snapshot_id = changed_repo
    monkeypatch.chdir(root)

    planned = cli.invoke(
        app, ["snapshot", "restore", snapshot_id, "src/modify.txt"]
    )
    assert planned.exit_code == 0, planned.output
    assert planned.output == "RESTORE src/modify.txt\nplanned=1\n"
    assert (root / "src" / "modify.txt").read_bytes() == b"new\n"

    applied = cli.invoke(
        app, ["snapshot", "restore", snapshot_id, "src/modify.txt", "--apply"]
    )
    assert applied.exit_code == 0, applied.output
    assert applied.output == "RESTORE src/modify.txt\napplied=1\n"
    assert (root / "src" / "modify.txt").read_bytes() == b"old\n"
    assert (root / "src" / "other.txt").read_bytes() == b"other new\n"

    remaining = snapshots.diff_snapshot(root, snapshot_id)
    assert "src/other.txt" in [change.path for change in remaining]
    assert "src/modify.txt" not in [change.path for change in remaining]

    # Restoring the remaining changed files makes the diff clean.
    paths = [change.path for change in remaining]
    final = cli.invoke(app, ["snapshot", "restore", snapshot_id, *paths, "--apply"])
    assert final.exit_code == 0, final.output
    assert snapshots.diff_snapshot(root, snapshot_id) == []


# T-8
def test_t8_offline_readonly_and_import_isolation(
    changed_repo: tuple[Path, str],
) -> None:
    root, snapshot_id = changed_repo
    before = _tree_bytes(root)
    with (
        patch("socket.socket", side_effect=AssertionError("network")),
        patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
    ):
        plan = snapshots.plan_rollback(root, snapshot_id, ["src/modify.txt"])
    assert plan.applied is False
    assert _tree_bytes(root) == before

    source = Path(__file__).resolve().parents[1] / "src" / "poseidon"
    code = (
        "import sys, types\n"
        f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
        "sys.modules['poseidon'] = pkg\n"
        "from pathlib import Path\n"
        "from poseidon.snapshots import plan_rollback\n"
        f"plan = plan_rollback(Path({str(root)!r}), {snapshot_id!r}, ['src/modify.txt'])\n"
        "assert not plan.applied\n"
        "bad = [name for name in sys.modules if name == 'poseidon.core' "
        "or name == 'litellm' or name.startswith('opentelemetry')]\n"
        "print(','.join(bad))\n"
    )
    imported = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert imported.returncode == 0, imported.stderr
    assert imported.stdout.strip() == ""
