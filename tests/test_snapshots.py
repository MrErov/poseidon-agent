"""US-016: Workspace Snapshots/Diff (TDD seed)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from poseidon import snapshots
from poseidon.main import app

cli = CliRunner()


@pytest.fixture
def repo_root(tmp_path: Path) -> Path:
    """Working directory with a small nested tree including excluded paths."""
    # Regular files
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hello')\n", encoding="utf-8")
    (tmp_path / "src" / "lib.py").write_text("def f(): return 42\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Project\n", encoding="utf-8")

    # Excluded directories
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "foo.cpython-312.pyc").write_bytes(b"\x00\x00\x00\x00")

    # Excluded files
    (tmp_path / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("SECRET=2\n", encoding="utf-8")

    return tmp_path


def _normalized_output(result) -> str:
    return " ".join(result.output.split())


# T-1
def test_t1_nested_create_captures_exact_manifest_id_and_exclusions(repo_root: Path) -> None:
    snapshots_dir = repo_root / ".poseidon" / "snapshots"
    assert not snapshots_dir.exists()

    ref = snapshots.create_snapshot(repo_root, ["src", "README.md"])

    assert len(ref.snapshot_id) == 64 and all(c in "0123456789abcdef" for c in ref.snapshot_id)
    # Manifest exists
    snap_dir = snapshots_dir / ref.snapshot_id
    assert snap_dir.is_dir()
    manifest = json.loads((snap_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == 1
    assert manifest["sources"] == ["README.md", "src"]
    assert set(manifest["files"].keys()) == {"README.md", "src/lib.py", "src/main.py"}
    for info in manifest["files"].values():
        assert len(info["sha256"]) == 64
        assert info["size"] >= 0
    assert ref.file_count == 3
    assert ref.total_bytes == sum(v["size"] for v in manifest["files"].values())
    assert ref.sources == ("README.md", "src")

    # Stored files are byte-identical
    for rel, _info in manifest["files"].items():
        stored = (snap_dir / "files" / rel).read_bytes()
        original = (repo_root / rel).read_bytes()
        assert stored == original

    # Excluded dirs/files are NOT captured
    for excl in [".git", ".venv", "__pycache__", ".env", ".env.local"]:
        assert excl not in manifest["files"], f"excluded {excl} was captured"

    # Canonical sources unchanged
    assert (repo_root / "src" / "main.py").read_text() == "print('hello')\n"


# T-2
def test_t2_repeated_create_is_reused_and_list_is_deterministic(repo_root: Path) -> None:
    ref1 = snapshots.create_snapshot(repo_root, ["src", "README.md"])
    ref2 = snapshots.create_snapshot(repo_root, ["src", "README.md"])
    assert ref1.snapshot_id == ref2.snapshot_id
    assert ref1.file_count == ref2.file_count
    assert ref1.total_bytes == ref2.total_bytes

    # Storage not rewritten (mtime would change; verify only one ID dir)
    snap_dirs = list((repo_root / ".poseidon" / "snapshots").iterdir())
    assert len(snap_dirs) == 1

    # List order and counts
    refs = snapshots.list_snapshots(repo_root)
    assert len(refs) == 1
    assert refs[0].snapshot_id == ref1.snapshot_id
    assert refs[0].file_count == ref1.file_count
    assert refs[0].total_bytes == ref1.total_bytes
    assert refs[0].sources == ref1.sources


def test_t2_empty_list_is_empty(tmp_path: Path) -> None:
    refs = snapshots.list_snapshots(tmp_path)
    assert refs == []


# T-3
def test_t3_status_diff_matrix(repo_root: Path) -> None:
    ref = snapshots.create_snapshot(repo_root, ["src", "README.md"])

    # Modify one file
    (repo_root / "src" / "main.py").write_text("print('world')\n", encoding="utf-8")
    # Add new file
    (repo_root / "src" / "new.py").write_text("pass\n", encoding="utf-8")
    # Delete one file
    (repo_root / "README.md").unlink()

    changes = snapshots.diff_snapshot(repo_root, ref.snapshot_id)
    paths = [c.path for c in changes]
    assert paths == ["README.md", "src/main.py", "src/new.py"]
    for c in changes:
        if c.path == "README.md":
            assert c.status == "deleted"
            assert c.old_sha256 is not None
            assert c.new_sha256 is None
        elif c.path == "src/main.py":
            assert c.status == "modified"
            assert c.old_sha256 != c.new_sha256
        elif c.path == "src/new.py":
            assert c.status == "added"
            assert c.old_sha256 is None
            assert c.new_sha256 is not None

    # No changes
    ref2 = snapshots.create_snapshot(repo_root, ["src"])
    changes2 = snapshots.diff_snapshot(repo_root, ref2.snapshot_id)
    assert changes2 == []


# T-4
def test_t4_content_diff_unified_binary_markers(repo_root: Path) -> None:
    # UTF-8 text file
    (repo_root / "src" / "utf8.txt").write_text("línea 1\nlínea 2\n", encoding="utf-8")
    # Binary file
    (repo_root / "src" / "bin.dat").write_bytes(b"\x00\xff\xfe\xfd")

    ref = snapshots.create_snapshot(repo_root, ["src"])

    # Modify text and binary
    (repo_root / "src" / "utf8.txt").write_text("línea 1\nlínea 2 modificada\n", encoding="utf-8")
    (repo_root / "src" / "bin.dat").write_bytes(b"\x00\xff\xfe")

    report = snapshots.render_snapshot_diff(repo_root, ref.snapshot_id, content=True)

    # Status report present
    assert "MODIFIED src/utf8.txt" in report
    assert "MODIFIED src/bin.dat" in report
    # Binary marker
    assert "BINARY src/bin.dat" in report
    # Unified diff for text
    assert "--- a/src/utf8.txt" in report
    assert "+++ b/src/utf8.txt" in report
    assert "-línea 2" in report
    assert "+línea 2 modificada" in report
    # Final newline
    assert report.endswith("\n")

    # Added file diff
    (repo_root / "src" / "added.txt").write_text("new\n", encoding="utf-8")
    report2 = snapshots.render_snapshot_diff(repo_root, ref.snapshot_id, content=True)
    assert "ADDED src/added.txt" in report2
    assert "--- a/src/added.txt" in report2
    assert "+++ b/src/added.txt" in report2


# T-5
def test_t5_errors_for_invalid_sources(repo_root: Path) -> None:
    with pytest.raises(Exception, match="invalid source: "):
        snapshots.create_snapshot(repo_root, ["/abs/path"])
    with pytest.raises(Exception, match="invalid source: "):
        snapshots.create_snapshot(repo_root, [".."])
    with pytest.raises(Exception, match="invalid source: "):
        snapshots.create_snapshot(repo_root, ["src/../outside"])
    with pytest.raises(Exception, match="invalid source: "):
        snapshots.create_snapshot(repo_root, ["src\\windows"])
    with pytest.raises(Exception, match="invalid source: "):
        snapshots.create_snapshot(repo_root, ["."])
    with pytest.raises(Exception, match="invalid source: "):
        snapshots.create_snapshot(repo_root, [""])

    # Excluded directory requested explicitly
    with pytest.raises(Exception, match="excluded source: .git"):
        snapshots.create_snapshot(repo_root, [".git"])
    # Excluded file requested explicitly
    with pytest.raises(Exception, match="excluded source: .env"):
        snapshots.create_snapshot(repo_root, [".env"])

    # Symlink (skip on Windows without privileges)
    if os.name != "nt" or hasattr(os, "symlink"):
        try:
            link = repo_root / "link.txt"
            link.symlink_to("README.md")
            with pytest.raises(Exception, match="symlink: "):
                snapshots.create_snapshot(repo_root, ["link.txt"])
        except OSError:
            pass  # no symlink privilege


def test_t5_symlink_source_is_rejected_before_resolution(
    repo_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = repo_root / "link.txt"
    original_is_symlink = Path.is_symlink
    original_resolve = Path.resolve

    def fake_is_symlink(self: Path) -> bool:
        return self == link or original_is_symlink(self)

    def fake_resolve(self: Path, *args: object, **kwargs: object) -> Path:
        if self == link:
            return original_resolve(repo_root / "README.md")
        return original_resolve(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "is_symlink", fake_is_symlink)
    monkeypatch.setattr(Path, "resolve", fake_resolve)

    with pytest.raises(Exception, match="symlink: link.txt"):
        snapshots.create_snapshot(repo_root, ["link.txt"])


# T-6
def test_t6_corrupt_storage_errors(repo_root: Path) -> None:
    ref = snapshots.create_snapshot(repo_root, ["src"])

    snap_dir = repo_root / ".poseidon" / "snapshots" / ref.snapshot_id
    # Corrupt manifest
    (snap_dir / "manifest.json").write_text("not json", encoding="utf-8")
    with pytest.raises(Exception, match="manifest: invalid schema"):
        snapshots.list_snapshots(repo_root)
    with pytest.raises(Exception, match="manifest: invalid schema"):
        snapshots.diff_snapshot(repo_root, ref.snapshot_id)

    # Recreate with same sources - should fail because existing ID has corrupt manifest
    with pytest.raises(Exception, match="manifest: invalid schema"):
        snapshots.create_snapshot(repo_root, ["src"])

    # Fix manifest manually with correct file entry, then corrupt stored file
    snap_dir = repo_root / ".poseidon" / "snapshots" / ref.snapshot_id
    original_sha = (snap_dir / "files" / "src" / "main.py").read_bytes()
    orig_hash = hashlib.sha256(original_sha).hexdigest()
    (snap_dir / "manifest.json").write_text(
        json.dumps(
            {
                "version": 1,
                "sources": ["src"],
                "files": {"src/main.py": {"sha256": orig_hash, "size": len(original_sha)}},
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    (snap_dir / "files" / "src" / "main.py").write_text("tampered", encoding="utf-8")
    with pytest.raises(Exception, match="snapshot corrupt: src/main.py"):
        snapshots.diff_snapshot(repo_root, ref.snapshot_id)

    # List doesn't validate hashes
    refs = snapshots.list_snapshots(repo_root)
    assert len(refs) == 1


# T-7
def test_t7_cli_create_list_diff_exact_output(
    repo_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo_root)

    # Create
    result = cli.invoke(app, ["snapshot", "create", "src", "README.md"])
    assert result.exit_code == 0
    assert result.output.startswith("snapshot: ")
    assert " files, " in result.output
    assert result.output.endswith(" bytes)\n")

    snap_id = result.output.split()[1]

    # List
    result = cli.invoke(app, ["snapshot", "list"])
    assert result.exit_code == 0
    assert snap_id in result.output
    assert " files " in result.output
    assert " bytes" in result.output

    # Diff (no changes)
    result = cli.invoke(app, ["snapshot", "diff", snap_id])
    assert result.exit_code == 0
    assert "no changes" in result.output
    assert "added=0 deleted=0 modified=0" in result.output

    # Invalid action
    result = cli.invoke(app, ["snapshot", "foo"])
    assert result.exit_code == 1
    assert "snapshot: invalid action: foo" in result.output

    # Wrong arity
    result = cli.invoke(app, ["snapshot", "create"])
    assert result.exit_code == 1
    assert "snapshot: invalid arguments" in result.output

    # Unknown flag (Typer exits 2 before our code; accept 1 or 2)
    result = cli.invoke(app, ["snapshot", "create", "--unknown", "src"])
    assert result.exit_code in (1, 2)

    # --content on wrong subcommand (same)
    result = cli.invoke(app, ["snapshot", "list", "--content"])
    assert result.exit_code in (1, 2)


# T-8
def test_t8_offline_readonly_and_import_isolation(
    repo_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo_root)
    # Capture source bytes before
    before = {
        p.relative_to(repo_root): p.read_bytes()
        for p in repo_root.rglob("*")
        if p.is_file()
    }

    # Socket/Popen guards
    with (
        patch("socket.socket", side_effect=AssertionError("network")),
        patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
    ):
        ref = snapshots.create_snapshot(repo_root, ["src"])
        snapshots.diff_snapshot(repo_root, ref.snapshot_id)

    # Sources unchanged (exclude .poseidon)
    after = {
        p.relative_to(repo_root): p.read_bytes()
        for p in repo_root.rglob("*")
        if p.is_file() and ".poseidon" not in p.parts
    }
    assert after == before

    # Fresh import isolation
    source = Path(__file__).resolve().parents[1] / "src" / "poseidon"
    code = (
        "import sys, types\n"
        f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
        "sys.modules['poseidon'] = pkg\n"
        "from pathlib import Path\n"
        "from poseidon.snapshots import create_snapshot, list_snapshots\n"
        f"create_snapshot(Path({str(repo_root)!r}), ['src'])\n"
        "bad = [name for name in sys.modules "
        "if name == 'poseidon.core' or name == 'litellm' "
        "or name.startswith('opentelemetry')]\n"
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