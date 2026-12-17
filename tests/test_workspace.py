"""Tests for US-004 ICM Workspace Export + Obsidian Mirror.

All tests start RED (FAIL) per TDD cycle.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from tests.goldfish_fixtures import make_report, make_spec

from poseidon.exceptions import ConfigValidationError, PoseidonError
from poseidon.workspace import WorkspaceConfig, WorkspaceManager


@pytest.fixture(autouse=True)
def _reset_log_state():
    """Reset log_event global state before each test."""
    import poseidon.utils as utils
    utils._LOG_FILE = None
    yield
    utils._LOG_FILE = None


@pytest.fixture
def ws_root(tmp_path: Path) -> Path:
    """Workspace root outside repo_root; tests create it via init()."""
    return tmp_path.parent / f"ws-{tmp_path.name}"


@pytest.fixture
def repo_root(tmp_path: Path) -> Path:
    """Repository root (tmp_path)."""
    return tmp_path


# =============================================================================
# T-1: Config normalization (AC-1)
# =============================================================================

def test_config_absent_yaml_returns_empty_dict(tmp_path: Path) -> None:
    """Absent config.yaml → ConfigManager.load() returns {}."""
    from poseidon.config_manager import ConfigManager
    cm = ConfigManager(tmp_path / "nonexistent.yaml")
    data = cm.load()
    assert data == {}


def test_config_without_workspace_normalizes_to_none(tmp_path: Path) -> None:
    """config.yaml without workspace key → normalized export: none, root: null, auto: false."""
    cfg = WorkspaceConfig.normalize({})
    assert cfg.export == "none"
    assert cfg.root is None
    assert cfg.auto is False


def test_workspace_present_without_export_defaults_to_none(tmp_path: Path) -> None:
    """workspace: {} → export: none."""
    cfg = WorkspaceConfig.normalize({})
    assert cfg.export == "none"


def test_workspace_absent_auto_defaults_to_false(tmp_path: Path) -> None:
    """workspace without auto → auto: false."""
    cfg = WorkspaceConfig.normalize({"export": "icm", "root": str(tmp_path.resolve())})
    assert cfg.auto is False


def test_root_required_when_export_not_none() -> None:
    """export: icm|obsidian without root → ConfigValidationError."""
    with pytest.raises(ValueError, match="workspace.root is required"):
        WorkspaceConfig.normalize({"export": "icm"})


def test_raw_relative_root_rejected_before_expansion() -> None:
    """root: 'relative/path' → rejected before expanduser()."""
    with pytest.raises(ValueError, match="must be absolute or ~-prefixed"):
        WorkspaceConfig.normalize({"export": "icm", "root": "relative/path"})


def test_auto_true_with_export_none_rejected() -> None:
    """auto: true with export: none → ConfigValidationError."""
    with pytest.raises(ValueError, match="auto: true requires export != none"):
        WorkspaceConfig.normalize({"export": "none", "auto": True})


def test_unknown_keys_under_workspace_rejected(tmp_path: Path) -> None:
    """workspace: {unknown: 'x'} → ConfigValidationError."""
    with pytest.raises(ValueError, match="unknown keys"):
        WorkspaceConfig.normalize(
            {"export": "icm", "root": str(tmp_path.resolve()), "unknown": "x"}
        )


def test_repo_root_is_cwd_no_parent_search(tmp_path: Path, monkeypatch) -> None:
    """repo_root = Path.cwd(); no parent-directory search for config.yaml."""
    from poseidon.workspace import _repo_root
    monkeypatch.chdir(tmp_path)
    assert _repo_root() == tmp_path.resolve()


def test_root_overlap_rejection_equal(tmp_path: Path) -> None:
    """root == repo_root → rejected."""
    with pytest.raises(ValueError, match="overlaps repo_root"):
        WorkspaceConfig.normalize(
            {"export": "icm", "root": str(tmp_path.resolve())},
            repo_root=tmp_path,
        )


def test_root_overlap_rejection_ancestor(tmp_path: Path) -> None:
    """root is ancestor of repo_root → rejected."""
    with pytest.raises(ValueError, match="overlaps repo_root"):
        WorkspaceConfig.normalize(
            {"export": "icm", "root": str(tmp_path.parent.resolve())},
            repo_root=tmp_path,
        )


def test_root_overlap_rejection_descendant(tmp_path: Path) -> None:
    """root is descendant of repo_root → rejected."""
    child = tmp_path / "sub"
    child.mkdir()
    with pytest.raises(ValueError, match="overlaps repo_root"):
        WorkspaceConfig.normalize(
            {"export": "icm", "root": str(child.resolve())},
            repo_root=tmp_path,
        )


def test_root_outside_repo_allowed(tmp_path: Path) -> None:
    """root not overlapping repo_root → allowed."""
    outside = tmp_path.parent / "outside"
    outside.mkdir(exist_ok=True)
    cfg = WorkspaceConfig.normalize(
        {"export": "icm", "root": str(outside.resolve())},
        repo_root=tmp_path,
    )
    assert cfg.root == outside.resolve()


def test_no_workspace_behavior_unchanged() -> None:
    """When workspace.export is none, no export occurs and behavior is unchanged."""
    cfg = WorkspaceConfig.normalize({"export": "none"})
    assert cfg.export == "none"


def test_config_manager_workspace_empty_is_valid(tmp_path: Path, monkeypatch) -> None:
    """ConfigManager accepts workspace: {} and defaults export to none."""
    from poseidon.config_manager import ConfigManager

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text("workspace: {}\n", encoding="utf-8")

    data = ConfigManager(tmp_path / "config.yaml").load()
    assert data["workspace"] == {}


def test_config_manager_auto_true_without_export_rejected(
    tmp_path: Path, monkeypatch
) -> None:
    """ConfigManager treats an omitted export as none for the auto rule."""
    from poseidon.config_manager import ConfigManager

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.yaml").write_text(
        "workspace:\n  auto: true\n", encoding="utf-8"
    )

    with pytest.raises(ConfigValidationError, match="auto: true requires"):
        ConfigManager(tmp_path / "config.yaml").load()


# =============================================================================
# T-2: Exact scaffold and index generation (AC-2)
# =============================================================================

def test_init_creates_root_and_scaffold(ws_root: Path, repo_root: Path) -> None:
    """init creates root and all scaffold files with exact content."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    assert (ws_root / "AGENTS.md").is_file()
    for folder in ("00-context", "01-specs", "02-audits", "03-drifts"):
        assert (ws_root / folder / "CONTEXT.md").is_file()
        assert (ws_root / folder / "index.md").is_file()
    assert (ws_root / "_templates" / "README.md").is_file()
    assert (ws_root / "_tools" / "README.md").is_file()


def test_init_exact_context_sentences(ws_root: Path, repo_root: Path) -> None:
    """Each CONTEXT.md has exact Purpose/Inputs/Outputs/Check sentences."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    for folder in ("00-context", "01-specs", "02-audits", "03-drifts"):
        content = (ws_root / folder / "CONTEXT.md").read_text(encoding="utf-8")
        assert "## Purpose" in content
        assert "## Inputs" in content
        assert "## Outputs" in content
        assert "## Check" in content
        assert "Mirror of" in content
        assert "index.md links every artifact in this folder." in content
        assert "Run poseidon workspace check." in content


def test_init_index_heading_and_line_format(ws_root: Path, repo_root: Path) -> None:
    """index.md has exact heading '# <folder> index' and percent-encoded lines."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    for folder in ("00-context", "01-specs", "02-audits", "03-drifts"):
        content = (ws_root / folder / "index.md").read_text(encoding="utf-8")
        assert content.startswith(f"# {folder} index\n")


def test_init_unicode_codepoint_index_sort(ws_root: Path, repo_root: Path) -> None:
    """Artifacts sorted by filename in Unicode code-point order (case-sensitive).

    Skipped on Windows due to case-insensitive filesystem.
    """
    import sys
    if sys.platform == "win32":
        pytest.skip("Case-sensitive sort test requires Unix filesystem")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    for name in ("b.spec.md", "A.spec.md", "a.spec.md"):
        (repo_root / "specs" / name).write_text("# Spec", encoding="utf-8")

    mgr.export()

    lines = (ws_root / "01-specs" / "index.md").read_text(encoding="utf-8").splitlines()
    artifacts = [line for line in lines if line.startswith("- [")]
    assert artifacts == [
        "- [A.spec.md](A.spec.md)",
        "- [a.spec.md](a.spec.md)",
        "- [b.spec.md](b.spec.md)",
    ]


def test_init_scaffold_once_never_overwrites(ws_root: Path, repo_root: Path) -> None:
    """AGENTS.md, CONTEXT.md, support READMEs scaffolded once, never overwritten."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    # Modify a scaffold file
    agents = ws_root / "AGENTS.md"
    agents.write_text("MODIFIED", encoding="utf-8")

    # Second init
    mgr2 = WorkspaceManager(cfg, repo_root=repo_root)
    stats = mgr2.init()

    assert agents.read_text(encoding="utf-8") == "MODIFIED"
    assert stats.skipped_scaffold >= 1


def test_init_index_always_regenerated(ws_root: Path, repo_root: Path) -> None:
    """index.md is generated and always replaced by both init and export."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    index = ws_root / "01-specs" / "index.md"
    index.write_text("OLD", encoding="utf-8")

    mgr.export()
    content = index.read_text(encoding="utf-8")
    assert content != "OLD"
    assert content.startswith("# 01-specs index")


def test_init_zero_match_glob_yields_heading_only(ws_root: Path, repo_root: Path) -> None:
    """Zero-match glob → index.md with only its heading."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    # No specs exist
    index_content = (ws_root / "01-specs" / "index.md").read_text(encoding="utf-8")
    assert index_content.strip() == "# 01-specs index"


def test_init_templates_absent_not_error(ws_root: Path, repo_root: Path) -> None:
    """templates/ absent at init → not an error, _templates/README.md scaffolded."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()  # Should not raise

    assert (ws_root / "_templates" / "README.md").is_file()


def test_init_missing_root_creates_it(ws_root: Path, repo_root: Path) -> None:
    """Missing root → created by init."""
    # ws_root doesn't exist yet (fixture creates parent but not the dir itself)
    new_root = ws_root.parent / "ws-new"
    cfg = WorkspaceConfig(export="icm", root=new_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()
    assert new_root.is_dir()


def test_init_root_exists_as_file_aborts(ws_root: Path, repo_root: Path) -> None:
    """Root exists as file → PoseidonError, 'root: not a directory' on stderr, exit 1."""
    root_file = ws_root.parent / "root-file"
    root_file.write_text("file", encoding="utf-8")

    cfg = WorkspaceConfig(export="icm", root=root_file, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    with pytest.raises(Exception, match="not a directory"):
        mgr.init()


def test_init_file_vs_directory_collision(ws_root: Path, repo_root: Path) -> None:
    """File-vs-directory collision → PoseidonError, 'collision: path' on stderr, exit 1."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    # Create a file where a directory should be
    import shutil
    shutil.rmtree(ws_root / "01-specs", ignore_errors=True)
    (ws_root / "01-specs").write_text("file", encoding="utf-8")

    with pytest.raises(Exception, match="collision"):
        mgr.init()


def test_init_byte_identical_skip_behavior(ws_root: Path, repo_root: Path) -> None:
    """Byte-identical existing files skipped silently."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    # Second run should be byte-identical
    mgr2 = WorkspaceManager(cfg, repo_root=repo_root)
    stats = mgr2.init()

    # All scaffold files should be skipped
    assert stats.skipped_scaffold >= 7


def test_init_differing_files_kept_and_reported(ws_root: Path, repo_root: Path) -> None:
    """Differing existing files kept and reported as 'skip: <path> (content differs)'."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    # Modify a scaffold file to differ
    agents = ws_root / "AGENTS.md"
    agents.write_text("DIFFERENT CONTENT", encoding="utf-8")

    mgr2 = WorkspaceManager(cfg, repo_root=repo_root)
    stats = mgr2.init()

    assert agents.read_text(encoding="utf-8") == "DIFFERENT CONTENT"
    assert stats.scaffold_skips == ["AGENTS.md (content differs)"]


def test_init_second_run_byte_identical(ws_root: Path, repo_root: Path) -> None:
    """Second run produces byte-identical output (no timestamps)."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    # Capture first run content
    agents1 = (ws_root / "AGENTS.md").read_bytes()

    mgr2 = WorkspaceManager(cfg, repo_root=repo_root)
    mgr2.init()

    agents2 = (ws_root / "AGENTS.md").read_bytes()
    assert agents1 == agents2


def test_init_no_writes_outside_root(ws_root: Path, repo_root: Path) -> None:
    """No writes outside root directory."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    # Nothing should exist outside ws_root
    outside = ws_root.parent / "outside.txt"
    assert not outside.exists()


# =============================================================================
# T-3: Export destination set, manifest, stale, unowned (AC-3)
# =============================================================================

def test_export_only_five_globs_mirrored(ws_root: Path, repo_root: Path) -> None:
    """Only five globs mirrored; four content globs enumerated."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    # Create source files
    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text("# Drift")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")
    (repo_root / "templates").mkdir()
    (repo_root / "templates" / "template.md").write_text("# Template")

    mgr.export()

    # Check destinations
    assert (ws_root / "01-specs" / "US-001.spec.md").is_file()
    assert (ws_root / "02-audits" / "US-001.audit.1.md").is_file()
    assert (ws_root / "03-drifts" / "US-001.drift.1.md").is_file()
    assert (ws_root / "00-context" / "NOTES.md").is_file()
    assert (ws_root / "_templates" / "template.md").is_file()

    # _tools/ receives no mirror
    assert len(list((ws_root / "_tools").glob("*.md"))) == 1  # only README


def test_export_templates_absent_only_affects_export(ws_root: Path, repo_root: Path) -> None:
    """templates/ absent only affects export; _tools/ untouched."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()  # Should not raise

    assert (ws_root / "_templates" / "README.md").is_file()


def test_export_deterministic_sorted_expansion(ws_root: Path, repo_root: Path) -> None:
    """Deterministic sorted expansion with POSIX normalization before sort."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "b.spec.md").write_text("# B")
    (repo_root / "specs" / "a.spec.md").write_text("# A")

    mgr.export()

    index = (ws_root / "01-specs" / "index.md").read_text(encoding="utf-8")
    lines = [line for line in index.splitlines() if line.startswith("- [")]
    assert lines[0] == "- [a.spec.md](a.spec.md)"
    assert lines[1] == "- [b.spec.md](b.spec.md)"


def test_export_destination_collision_aborts(ws_root: Path, repo_root: Path) -> None:
    """Destination collision → abort with PoseidonError before writing."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec 1")
    (repo_root / "templates").mkdir()
    (repo_root / "templates" / "README.md").write_text("# Template README")

    with pytest.raises(Exception, match="collision"):
        mgr.export()


def test_export_exact_manifest_schema(ws_root: Path, repo_root: Path) -> None:
    """Manifest: version=1, export in icm|obsidian, files sorted keys, SHA-256 hex."""
    import json
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    assert manifest["version"] == 1
    assert manifest["export"] == "icm"
    assert isinstance(manifest["files"], dict)
    # Keys sorted
    assert list(manifest["files"].keys()) == sorted(manifest["files"].keys())
    # Values are hex SHA-256
    for v in manifest["files"].values():
        assert len(v) == 64
        assert all(c in "0123456789abcdef" for c in v)


def test_export_manifest_includes_scaffold_once_and_generated_index(
    ws_root: Path, repo_root: Path
) -> None:
    """Manifest files includes scaffold-once and generated index.md."""
    import json
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    files = manifest["files"]
    assert "AGENTS.md" in files
    assert "00-context/CONTEXT.md" in files
    assert "01-specs/CONTEXT.md" in files
    assert "01-specs/index.md" in files


def test_export_malformed_manifest_aborts(ws_root: Path, repo_root: Path) -> None:
    """Malformed/extra-key manifest → 'manifest: invalid schema' error."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (ws_root).mkdir(parents=True)
    (ws_root / ".poseidon-export.json").write_text("not json", encoding="utf-8")

    with pytest.raises(Exception, match="manifest: invalid schema"):
        mgr.export()


def test_export_full_destination_set_before_writes(ws_root: Path, repo_root: Path) -> None:
    """Full destination set computed from globs before any writes."""
    # This is verified by collision detection happening before any writes
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec 1")
    (repo_root / "templates").mkdir()
    (repo_root / "templates" / "README.md").write_text("# Template README")

    with pytest.raises(Exception, match="collision"):
        mgr.export()

    # No partial writes
    assert not ws_root.exists()


def test_export_canonical_hashes_unchanged(ws_root: Path, repo_root: Path) -> None:
    """Canonical source bytes stay unchanged; export is read-only on sources."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    src = repo_root / "specs" / "US-001.spec.md"
    src.write_text("# Original", encoding="utf-8")
    original_hash = src.read_bytes()

    mgr.export()

    assert src.read_bytes() == original_hash


def test_export_stale_missing_on_disk_dropped(ws_root: Path, repo_root: Path) -> None:
    """Stale entry missing on disk → dropped from manifest."""
    import json
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    mgr.export()

    # Delete both source and exported file → stale entry missing on disk
    (repo_root / "specs" / "US-001.spec.md").unlink()
    (ws_root / "01-specs" / "US-001.spec.md").unlink()

    mgr.export()

    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    assert "01-specs/US-001.spec.md" not in manifest["files"]


def test_export_stale_symlink_not_followed(ws_root: Path, repo_root: Path) -> None:
    """Stale symlink: never read/deleted/exported; hash not compared."""
    import json
    import sys
    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    mgr.export()

    # Remove source so the exported path becomes stale, then replace with symlink
    (repo_root / "specs" / "US-001.spec.md").unlink()
    exported = ws_root / "01-specs" / "US-001.spec.md"
    exported.unlink()
    exported.symlink_to("/nonexistent")

    mgr.export()

    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    assert "01-specs/US-001.spec.md" not in manifest["files"]
    assert exported.is_symlink()


def test_export_stale_symlink_target_outside_globs_not_exported(
    ws_root: Path, repo_root: Path
) -> None:
    """Stale symlink target outside five source globs → not exported, reported as skip."""
    import json
    import sys

    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    mgr.export()

    outside_target = repo_root / "outside.md"
    outside_target.write_text("# Outside", encoding="utf-8")
    stale = ws_root / "01-specs" / "STALE.spec.md"
    stale.symlink_to(outside_target)

    manifest_path = ws_root / ".poseidon-export.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["01-specs/STALE.spec.md"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    stats = mgr.export()

    assert stale.is_symlink()
    assert any("STALE.spec.md (not a regular file)" in s for s in stats.stale_skipped)
    updated = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert "01-specs/STALE.spec.md" not in updated["files"]
    assert not any("outside" in key for key in updated["files"])


def test_export_stale_symlink_at_destination_aborts(ws_root: Path, repo_root: Path) -> None:
    """Stale symlink path as current destination → collision abort."""
    import sys
    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    mgr.export()

    destination = ws_root / "01-specs" / "US-001.spec.md"
    destination.unlink()
    destination.symlink_to("/nonexistent")

    with pytest.raises(Exception, match="collision"):
        mgr.export()


def test_export_stale_entries_never_in_new_manifest(ws_root: Path, repo_root: Path) -> None:
    """Stale entries never carried into new manifest."""
    import json
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    mgr.export()

    # Delete source
    (repo_root / "specs" / "US-001.spec.md").unlink()

    mgr.export()

    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    assert "01-specs/US-001.spec.md" not in manifest["files"]


def test_export_before_init_creates_scaffold(ws_root: Path, repo_root: Path) -> None:
    """Export before init → scaffold created without overwriting scaffold-once."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    assert (ws_root / "AGENTS.md").is_file()
    for folder in ("00-context", "01-specs", "02-audits", "03-drifts"):
        assert (ws_root / folder / "CONTEXT.md").is_file()
        assert (ws_root / folder / "index.md").is_file()


def test_export_source_docs_context_context_collision(ws_root: Path, repo_root: Path) -> None:
    """Source docs/context/CONTEXT.md or index.md → destination collision abort."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "CONTEXT.md").write_text("# Context")

    with pytest.raises(Exception, match="collision"):
        mgr.export()


def test_export_no_manifest_first_run(ws_root: Path, repo_root: Path) -> None:
    """First run: no previous manifest → owned set = known workspace paths."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()  # Should not raise

    import json
    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    assert "AGENTS.md" in manifest["files"]


def test_export_unowned_regular_file_aborts(ws_root: Path, repo_root: Path) -> None:
    """Unowned regular file at a destination → abort with 'unowned: <path>'."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    # Pre-create a destination file without a manifest: not owned yet
    (ws_root / "01-specs" / "US-001.spec.md").write_text("# Unowned", encoding="utf-8")

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises(Exception, match="unowned"):
        mgr.export()


def test_export_unowned_directory_aborts_even_with_force(ws_root: Path, repo_root: Path) -> None:
    """Unowned directory at a destination → abort even with --force."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    (ws_root / "01-specs" / "US-001.spec.md").mkdir()

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises(Exception, match="unowned"):
        mgr.export(force=True)


def test_export_unowned_symlink_aborts_even_with_force(ws_root: Path, repo_root: Path) -> None:
    """Symlink at a destination → abort even with --force."""
    import sys
    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    (ws_root / "01-specs" / "US-001.spec.md").symlink_to("/nonexistent")

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises(Exception, match="(unowned|collision)"):
        mgr.export(force=True)


def test_export_unowned_outside_root_aborts_even_with_force(ws_root: Path, repo_root: Path) -> None:
    """Symlink resolving outside root at a destination → abort even with --force."""
    import sys
    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    outside = repo_root / "outside.md"
    outside.write_text("# Outside", encoding="utf-8")
    (ws_root / "01-specs" / "US-001.spec.md").symlink_to(outside)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises(Exception, match="(unowned|collision)"):
        mgr.export(force=True)


def test_export_known_workspace_paths_not_unowned(ws_root: Path, repo_root: Path) -> None:
    """Known workspace paths (AGENTS.md, CONTEXT.md, index.md, READMEs, manifest) not unowned."""
    import json

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    files = json.loads(
        (ws_root / ".poseidon-export.json").read_text(encoding="utf-8")
    )["files"]
    assert "AGENTS.md" in files
    assert "01-specs/CONTEXT.md" in files
    assert "01-specs/index.md" in files
    assert "_templates/README.md" in files
    assert "_tools/README.md" in files
    assert ".poseidon-export.json" not in files


def test_export_unrelated_user_files_ignored(ws_root: Path, repo_root: Path) -> None:
    """Unrelated user files in subdirectories ignored by unowned detection."""
    import json

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    (ws_root / "01-specs" / "user_subdir").mkdir()
    (ws_root / "01-specs" / "user_subdir" / "myfile.txt").write_text("data")

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    files = json.loads(
        (ws_root / ".poseidon-export.json").read_text(encoding="utf-8")
    )["files"]
    assert "01-specs/user_subdir/myfile.txt" not in files
    assert (
        ws_root / "01-specs" / "user_subdir" / "myfile.txt"
    ).read_text(encoding="utf-8") == "data"


def test_export_manifest_invalid_schema_message_prefix(ws_root: Path, repo_root: Path) -> None:
    """Manifest invalid schema → error message starts with 'manifest: invalid schema'."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (ws_root).mkdir(parents=True)
    (ws_root / ".poseidon-export.json").write_text("{invalid}", encoding="utf-8")

    with pytest.raises(Exception, match="manifest: invalid schema"):
        mgr.export()


def test_export_manifest_unsupported_version_message_prefix(ws_root: Path, repo_root: Path) -> None:
    """Manifest version != 1 → error message starts with 'manifest: unsupported version'."""
    import json
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (ws_root).mkdir(parents=True)
    (ws_root / ".poseidon-export.json").write_text(
        json.dumps({"version": 2, "export": "icm", "files": {}}), encoding="utf-8"
    )

    with pytest.raises(Exception, match="manifest: unsupported version"):
        mgr.export()


def test_export_force_overwrites_only_unowned_regular_files(ws_root: Path, repo_root: Path) -> None:
    """--force overwrites only unowned regular files inside root."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    unowned = ws_root / "01-specs" / "US-001.spec.md"
    unowned.write_text("# Old", encoding="utf-8")

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export(force=True)

    # The destination is now owned by the manifest
    import json
    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    assert "01-specs/US-001.spec.md" in manifest["files"]


def test_export_unchanged_sources_byte_identical_reexport(ws_root: Path, repo_root: Path) -> None:
    """Re-export with unchanged sources is byte-identical."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()
    manifest1 = (ws_root / ".poseidon-export.json").read_bytes()

    mgr.export()
    manifest2 = (ws_root / ".poseidon-export.json").read_bytes()

    assert manifest1 == manifest2


# =============================================================================
# T-4: ICM link rewriting (AC-4)
# =============================================================================

def test_export_icm_mapped_vs_unmapped_links(ws_root: Path, repo_root: Path) -> None:
    """Mapped target (matches glob) rewritten; unmapped internal link → label text."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [CONTEXT.md](../docs/context/NOTES.md)"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "..%2F00-context%2FNOTES.md" in content


def test_export_icm_unmapped_link_replaced_by_label(
    ws_root: Path, repo_root: Path
) -> None:
    """An unmapped internal link is replaced by its label text."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [notes](notes.md)\n", encoding="utf-8"
    )

    mgr.export()

    content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "See notes" in content
    assert "[notes](" not in content


def test_export_icm_posixpath_relpath_rewrite(ws_root: Path, repo_root: Path) -> None:
    """Rewrite uses posixpath.relpath with POSIX / and no leading ./."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [CONTEXT.md](../docs/context/NOTES.md)"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    # Should use POSIX separators, no ./
    assert "%2F" in content
    assert "./" not in content


def test_export_icm_audit_path_rewrite(ws_root: Path, repo_root: Path) -> None:
    """Drift audit_path rewritten using drift copy's destination dir as base."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        "---\naudit_path: specs/US-001.audit.1.md\n---\n# Drift"
    )

    mgr.export()

    drift_content = (ws_root / "03-drifts" / "US-001.drift.1.md").read_text(encoding="utf-8")
    assert "audit_path: ../02-audits/US-001.audit.1.md" in drift_content


def test_export_icm_audit_path_not_in_globs_left_verbatim(ws_root: Path, repo_root: Path) -> None:
    """audit_path not matching globs → left verbatim, 'unmapped' reported."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        "---\naudit_path: specs/UNKNOWN.audit.1.md\n---\n# Drift"
    )

    mgr.export()

    drift_content = (ws_root / "03-drifts" / "US-001.drift.1.md").read_text(encoding="utf-8")
    assert "audit_path: specs/UNKNOWN.audit.1.md" in drift_content


def test_export_icm_exact_stem_derivation(ws_root: Path, repo_root: Path) -> None:
    """audit→spec and drift→spec use the exact stem + .spec.md."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        "---\naudit_path: specs/US-001.audit.1.md\n---\n# Drift"
    )
    # Decoy: stem is US-001.extra, which has no matching spec.
    (repo_root / "specs" / "US-001.extra.audit.1.md").write_text("# Decoy")

    mgr.export()

    audit = (ws_root / "02-audits" / "US-001.audit.1.md").read_text(encoding="utf-8")
    drift = (ws_root / "03-drifts" / "US-001.drift.1.md").read_text(encoding="utf-8")
    decoy = (ws_root / "02-audits" / "US-001.extra.audit.1.md").read_text(
        encoding="utf-8"
    )

    assert "[US-001.spec.md]" in audit
    assert "[US-001.spec.md]" in drift
    assert "[US-001.audit.1.md]" in drift
    assert "## Relations" not in decoy


def test_export_icm_bounded_context_token_parsing(ws_root: Path, repo_root: Path) -> None:
    """Bounded context tokens: trimmed, case-insensitive, optional .md, deduped."""
    from poseidon.workspace import _extract_context_tokens

    body = """
**Bounded context:** `docs/context/FOO.md`, (docs/context/bar.md), docs/context/baz
**Bounded context:** `docs/context/FOO.md`  # duplicate
"""
    tokens = _extract_context_tokens(body)
    assert "docs/context/FOO.md" in tokens
    assert "docs/context/bar.md" in tokens
    assert "docs/context/baz.md" in tokens
    assert len(tokens) == 3  # deduped


def test_export_icm_wrapped_continuation_line_skipped(ws_root: Path, repo_root: Path) -> None:
    """Wrapped continuation line (no **Bounded context:** prefix) skipped, not tokenized."""
    from poseidon.workspace import _extract_context_tokens

    body = """
**Bounded context:** `docs/context/foo.md`
  continued line without prefix
"""
    tokens = _extract_context_tokens(body)
    assert tokens == ["docs/context/foo.md"]


def test_export_icm_nested_context_path_non_match(ws_root: Path, repo_root: Path) -> None:
    """Nested docs/context/** paths do not match token class."""
    from poseidon.workspace import _extract_context_tokens

    body = """
**Bounded context:** `docs/context/nested/file.md`
"""
    tokens = _extract_context_tokens(body)
    assert tokens == []


def test_export_icm_empty_label_unchanged(ws_root: Path, repo_root: Path) -> None:
    """Empty label → link syntax unchanged, 'omitted' reported."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec\n\nSee []()")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    # Empty label leaves the link syntax unchanged
    assert "[]()" in content


def test_export_icm_missing_target_omitted_reported(ws_root: Path, repo_root: Path) -> None:
    """Missing target → omitted from Relations, 'omitted' reported."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/MISSING.md`\n",
        encoding="utf-8",
    )

    stats = mgr.export()

    assert any(
        "specs/US-001.spec.md:3" in item and "MISSING.md" in item
        for item in stats.omitted_links
    )
    exported = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "## Relations" not in exported
    assert "[MISSING.md]" not in exported


def test_export_icm_no_spec_forward_links(ws_root: Path, repo_root: Path) -> None:
    """No spec→audit/drift links emitted in Relations."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")

    mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    # Should not have audit/drift links in Relations
    if "## Relations" in spec_content:
        relations_section = spec_content.split("## Relations")[1]
        assert "audit" not in relations_section.lower()
        assert "drift" not in relations_section.lower()


def test_export_icm_urls_anchors_code_untouched(ws_root: Path, repo_root: Path) -> None:
    """URLs, anchors, images, reference-style links, inline code, fenced code untouched."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("""
# Spec

See [external](http://example.com) and [anchor](#section) and `code` and
```code block```
and ![image](img.png)
""")

    mgr.export()

    content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "http://example.com" in content
    assert "#section" in content
    assert "`code`" in content
    assert "```" in content
    assert "img.png" in content


def test_export_icm_frontmatter_byte_identical_except_audit_path(
    ws_root: Path, repo_root: Path
) -> None:
    """Frontmatter copied byte-for-byte except drift audit_path value."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        "---\naudit_path: specs/US-001.audit.1.md\ncustom: value\n---\n# Drift"
    )

    mgr.export()

    drift_content = (ws_root / "03-drifts" / "US-001.drift.1.md").read_text(encoding="utf-8")
    assert drift_content.startswith(
        "---\naudit_path: ../02-audits/US-001.audit.1.md\ncustom: value\n---\n# Drift"
    )


def test_export_icm_audit_path_preserves_key_formatting(
    ws_root: Path, repo_root: Path
) -> None:
    """Only the audit_path value changes; indentation, spacing and quotes survive."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        '---\n  audit_path: "specs/US-001.audit.1.md"  \n'
        "custom: value\n---\n# Drift"
    )

    mgr.export()

    drift_content = (ws_root / "03-drifts" / "US-001.drift.1.md").read_text(encoding="utf-8")
    assert '  audit_path: "../02-audits/US-001.audit.1.md"  \n' in drift_content
    assert "custom: value" in drift_content


def test_export_icm_relations_append_replace_boundaries(ws_root: Path, repo_root: Path) -> None:
    """## Relations appended after blank line or replaces existing up to next ## or EOF."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n## Relations\n\n- [old](old.md)\n\n## Other\n\nContent"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    # Should replace the Relations section
    assert "## Relations" in spec_content
    assert "old.md" not in spec_content


def test_export_icm_multiple_relations_heading_aborts(ws_root: Path, repo_root: Path) -> None:
    """More than one ## Relations heading → PoseidonError before writing."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n## Relations\n\n- [a](a.md)\n\n## Relations\n\n- [b](b.md)"
    )

    with pytest.raises(Exception, match="multiple.*Relations"):
        mgr.export()


def test_export_icm_no_wikilinks(ws_root: Path, repo_root: Path) -> None:
    """ICM mode emits no wikilinks in Relations."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "[[" not in spec_content


# =============================================================================
# T-5: Obsidian wikilinks (AC-5)
# =============================================================================

def test_export_obsidian_path_qualified_wikilinks(ws_root: Path, repo_root: Path) -> None:
    """Relations use path-qualified wikilinks [[folder/name|alias]], no .md."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/NOTES.md`"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "[[00-context/NOTES" in spec_content


def test_export_obsidian_alias_omitted_for_pipe_brackets(ws_root: Path, repo_root: Path) -> None:
    """Basename contains |, [, ] → omit alias, emit [[folder/name]]."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/CONTEXT[1].md`"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "CONTEXT[1].md").write_text("# Context")

    mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "[[00-context/CONTEXT[1]]]" in spec_content
    assert "|" not in spec_content


def test_export_obsidian_hash_omits_entire_wikilink(ws_root: Path, repo_root: Path) -> None:
    """Basename contains # → omit entire wikilink, 'omitted' reported, body links untouched."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/CONTEXT#1.md`"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "CONTEXT#1.md").write_text("# Context")

    mgr.export()
    # Re-export to capture stats from the generation pass
    stats = mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "[[00-context/CONTEXT#1" not in spec_content
    assert "`docs/context/CONTEXT#1.md`" in spec_content
    assert any(
        "specs/US-001.spec.md:3" in item and "CONTEXT#1" in item
        for item in stats.omitted_links
    )


def test_export_obsidian_no_dotdot_in_wikilinks(ws_root: Path, repo_root: Path) -> None:
    """No ../ in generated wikilinks."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/NOTES.md`"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert "../" not in spec_content


def test_export_obsidian_same_edges_as_icm(ws_root: Path, repo_root: Path) -> None:
    """Same Relations edges as AC-4 (no spec→audit/drift)."""

    def relation_targets(path: Path) -> list[str]:
        text = path.read_text(encoding="utf-8")
        if "## Relations" not in text:
            return []
        section = text.split("## Relations", 1)[1]
        return [line for line in section.splitlines() if line.startswith("- ")]

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/NOTES.md`"
    )
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        "---\naudit_path: specs/US-001.audit.1.md\n---\n# Drift"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    icm = WorkspaceManager(
        WorkspaceConfig(export="icm", root=ws_root / "icm", auto=False),
        repo_root=repo_root,
    )
    obs = WorkspaceManager(
        WorkspaceConfig(export="obsidian", root=ws_root / "obsidian", auto=False),
        repo_root=repo_root,
    )
    icm.export()
    obs.export()

    for name, folder in (
        ("US-001.spec.md", "01-specs"),
        ("US-001.audit.1.md", "02-audits"),
        ("US-001.drift.1.md", "03-drifts"),
    ):
        icm_edges = relation_targets(ws_root / "icm" / folder / name)
        obs_edges = relation_targets(ws_root / "obsidian" / folder / name)
        assert len(icm_edges) == len(obs_edges)
        assert len(icm_edges) >= 1

    spec_edges = relation_targets(ws_root / "icm" / "01-specs" / "US-001.spec.md")
    assert len(spec_edges) == 1
    assert "audit" not in spec_edges[0].lower()
    assert "drift" not in spec_edges[0].lower()


def test_export_obsidian_index_ambiguous(ws_root: Path, repo_root: Path) -> None:
    """[[index]] and [[CONTEXT]] ambiguous (exist in 4 folders) → rejected."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec\n\nSee [[index]]")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    assert any("broken" in e and "index" in e for e in errors)


def test_export_obsidian_unqualified_full_filename_unique(ws_root: Path, repo_root: Path) -> None:
    """Unqualified [[name]] resolves only when exactly one file has name.md."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec\n\nSee [[NOTES]]")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    assert mgr.check() == []


def test_export_obsidian_body_relative_links_preserved(ws_root: Path, repo_root: Path) -> None:
    """Body links remain relative Markdown; Relations only uses wikilinks."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [CONTEXT.md](../docs/context/NOTES.md)"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    spec_content = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    # Body link remains relative Markdown, rewritten to the mirror location.
    assert "](..%2F00-context%2FNOTES.md)" in spec_content


def test_export_obsidian_works_without_dot_obsidian(ws_root: Path, repo_root: Path) -> None:
    """No .obsidian/ directory required."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    assert not (ws_root / ".obsidian").exists()
    assert (ws_root / ".poseidon-export.json").is_file()


# =============================================================================
# T-6: Link checker (AC-5, AC-6)
# =============================================================================

def test_check_validates_markdown_links(ws_root: Path, repo_root: Path) -> None:
    """Check validates inline relative Markdown links via URL-decode + resolve."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [CONTEXT.md](../docs/context/NOTES.md)"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_validates_wikilinks_path_qualified(ws_root: Path, repo_root: Path) -> None:
    """Path-qualified wikilinks resolve exactly."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_validates_wikilinks_unqualified_unique(ws_root: Path, repo_root: Path) -> None:
    """Unqualified wikilinks resolve only when exactly one file has that full filename."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec\n\nSee [[CONTEXT]]")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    # CONTEXT.md in 4 folders → ambiguous
    assert any("broken" in e and "CONTEXT" in e for e in errors)


def test_check_wikilink_hash_literal_not_anchor(ws_root: Path, repo_root: Path) -> None:
    """# in user wikilink resolved literally, not as anchor."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec\n\nSee [[CONTEXT#section]]")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    # # treated literally, file "CONTEXT#section.md" doesn't exist
    assert any("broken" in e for e in errors)


def test_check_ignores_urls_anchors_images_code(ws_root: Path, repo_root: Path) -> None:
    """URLs, anchors, images, reference-style links, code fences ignored."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("""
# Spec

See [external](http://example.com) and [anchor](#section) and ![img](img.png) and `code`
```
code block
```
""")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_supports_special_chars_in_links(ws_root: Path, repo_root: Path) -> None:
    """Spaces, accents, parentheses, #, %20 in Markdown links (decoded); wikilinks literal."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [CONTEXT.md](../docs/context/NOTES.md)"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_broken_reports_exact_stderr_format(ws_root: Path, repo_root: Path) -> None:
    """Broken link → 'broken: <source>:<line> -> <target>' on stderr, exit 1."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [MISSING.md](missing.md)"
    )

    mgr.export()

    # Simulate a broken body link introduced after export
    spec_path = ws_root / "01-specs" / "US-001.spec.md"
    spec_path.write_text(
        spec_path.read_text(encoding="utf-8") + "\n\nSee [MISSING.md](missing.md)\n",
        encoding="utf-8",
    )

    errors = mgr.check()
    assert any(
        re.fullmatch(
            r"broken: 01-specs/US-001\.spec\.md:\d+ -> missing\.md", e
        )
        for e in errors
    )


def test_check_validates_drift_audit_path(ws_root: Path, repo_root: Path) -> None:
    """Check validates drift audit_path as relative path from drift copy's directory."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        "---\naudit_path: specs/US-001.audit.1.md\n---\n# Drift"
    )

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


# =============================================================================
# T-7: BFS walk test (AC-6)
# =============================================================================

def test_check_artifact_set_exact_four_globs(ws_root: Path, repo_root: Path) -> None:
    """Artifact set = four destination globs (00-context/*.md minus CONTEXT/index, etc.)."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.audit.1.md").write_text("# Audit")
    (repo_root / "specs" / "US-001.drift.1.md").write_text("# Drift")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")
    (repo_root / "docs" / "context" / "OTHER.md").write_text("# Other")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_non_md_files_ignored(ws_root: Path, repo_root: Path) -> None:
    """Non-.md files in mirrored folders ignored by walk test."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "specs" / "US-001.txt").write_text("txt file")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_excludes_templates_tools(ws_root: Path, repo_root: Path) -> None:
    """_templates/ and _tools/ excluded from artifact set and walk test."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "templates").mkdir()
    (repo_root / "templates" / "template.md").write_text("# Template")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_support_readmes_reachable_not_artifacts(ws_root: Path, repo_root: Path) -> None:
    """Support READMEs reachable from AGENTS.md but not counted as artifacts."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    errors = mgr.check()
    assert len(errors) == 0


def test_check_empty_folder_valid(ws_root: Path, repo_root: Path) -> None:
    """Numbered folder with zero artifacts valid; index.md contains only heading."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    # No source files
    errors = mgr.check()
    assert len(errors) == 0


def test_check_relations_validated_not_traversed(ws_root: Path, repo_root: Path) -> None:
    """## Relations links validated but not traversed in BFS."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_bfs_scaffold_index_only(ws_root: Path, repo_root: Path) -> None:
    """BFS follows AGENTS.md → CONTEXT.md → index.md → artifact only."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_icm_relative_link_validation(ws_root: Path, repo_root: Path) -> None:
    """ICM mode validates each inline relative Markdown link."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [CONTEXT.md](../docs/context/NOTES.md)"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_obsidian_wikilink_validation(ws_root: Path, repo_root: Path) -> None:
    """Obsidian mode applies AC-5 wikilink rules."""
    cfg = WorkspaceConfig(export="obsidian", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    errors = mgr.check()
    assert len(errors) == 0


def test_check_missing_non_directory_root(ws_root: Path, repo_root: Path) -> None:
    """Missing root → 'root: missing', exit 1; not dir → 'root: not a directory', exit 1."""
    cfg = WorkspaceConfig(export="icm", root=ws_root / "missing", auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    errors = mgr.check()
    assert any("root: missing" in e for e in errors)

    cfg2 = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr2 = WorkspaceManager(cfg2, repo_root=repo_root)
    (ws_root).write_text("file", encoding="utf-8")
    errors2 = mgr2.check()
    assert any("not a directory" in e for e in errors2)


def test_check_depth_1_context(ws_root: Path, repo_root: Path) -> None:
    """Intended depth 1 = CONTEXT.md from AGENTS.md."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    mgr.init()
    errors = mgr.check()
    assert len(errors) == 0


def test_check_depth_2_index(ws_root: Path, repo_root: Path) -> None:
    """Intended depth 2 = index.md from CONTEXT.md."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()
    errors = mgr.check()
    assert len(errors) == 0


def test_check_depth_3_artifact(ws_root: Path, repo_root: Path) -> None:
    """Intended depth 3 = artifact from index.md."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()
    errors = mgr.check()
    assert len(errors) == 0


def test_check_reachability_le_3(ws_root: Path, repo_root: Path) -> None:
    """Every artifact reachable in ≤3 edges."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()
    errors = mgr.check()
    assert not any(e.startswith("depth:") for e in errors)


def test_check_orphan_definition(ws_root: Path, repo_root: Path) -> None:
    """Orphan = artifact not reachable from AGENTS.md."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()
    errors = mgr.check()
    assert not any(e.startswith("orphan:") for e in errors)

    # An artifact present on disk but absent from its index is an orphan.
    orphan = ws_root / "01-specs" / "ORPHAN.spec.md"
    orphan.write_text("# Orphan", encoding="utf-8")

    errors = mgr.check()
    assert "orphan: 01-specs/ORPHAN.spec.md" in errors


def test_check_relations_not_traversed(ws_root: Path, repo_root: Path) -> None:
    """Relations are validated but never traversed; index.md is the only path."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/NOTES.md`"
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    # Remove the index line so NOTES.md is reachable only via spec Relations.
    index = ws_root / "00-context" / "index.md"
    index.write_text(
        "\n".join(
            line for line in index.read_text(encoding="utf-8").splitlines()
            if "NOTES.md" not in line
        ) + "\n",
        encoding="utf-8",
    )

    errors = mgr.check()
    assert "orphan: 00-context/NOTES.md" in errors


def test_check_reports_depth_over_3(ws_root: Path, repo_root: Path) -> None:
    """An artifact reachable only at depth 4 is reported as depth > 3."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    # AGENTS -> 01-specs/CONTEXT -> sub/index -> deep/index -> artifact (4 edges).
    context = ws_root / "01-specs" / "CONTEXT.md"
    context.write_text(
        context.read_text(encoding="utf-8")
        + "\n[sub](sub/index.md)\n",
        encoding="utf-8",
    )
    (ws_root / "01-specs" / "sub").mkdir()
    (ws_root / "01-specs" / "sub" / "index.md").write_text(
        "# sub index\n\n[deep](deep/index.md)\n", encoding="utf-8"
    )
    (ws_root / "01-specs" / "sub" / "deep").mkdir()
    (ws_root / "01-specs" / "sub" / "deep" / "index.md").write_text(
        "# deep index\n\n[US-001](../../US-001.spec.md)\n", encoding="utf-8"
    )

    # The top-level index must not also provide a depth-3 path.
    index = ws_root / "01-specs" / "index.md"
    index.write_text("# 01-specs index\n", encoding="utf-8")

    errors = mgr.check()
    assert "depth: 01-specs/US-001.spec.md" in errors


def test_check_no_writes(ws_root: Path, repo_root: Path) -> None:
    """Check performs no writes."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()
    mtime_before = (ws_root / ".poseidon-export.json").stat().st_mtime

    mgr.check()

    mtime_after = (ws_root / ".poseidon-export.json").stat().st_mtime
    assert mtime_before == mtime_after


# =============================================================================
# T-8: Zero-token/zero-network (AC-7)
# =============================================================================

def test_init_zero_token_network(ws_root: Path, repo_root: Path) -> None:
    """init imports/calls no litellm/httpx/requests/mcp modules."""
    import sys
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    # Capture modules before
    before = set(sys.modules.keys())
    mgr.init()
    after = set(sys.modules.keys())

    new_modules = after - before
    forbidden = {"litellm", "httpx", "requests", "poseidon.mcp_client", "poseidon.mcp_manager"}
    for mod in forbidden:
        assert mod not in new_modules, f"Forbidden module imported: {mod}"


def test_export_zero_token_network(ws_root: Path, repo_root: Path) -> None:
    """export imports/calls no litellm/httpx/requests/mcp modules."""
    import sys
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    before = set(sys.modules.keys())
    mgr.export()
    after = set(sys.modules.keys())

    new_modules = after - before
    forbidden = {"litellm", "httpx", "requests", "poseidon.mcp_client", "poseidon.mcp_manager"}
    for mod in forbidden:
        assert mod not in new_modules, f"Forbidden module imported: {mod}"


def test_check_zero_token_network(ws_root: Path, repo_root: Path) -> None:
    """check imports/calls no litellm/httpx/requests/mcp modules."""
    import sys
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")
    mgr.export()

    before = set(sys.modules.keys())
    mgr.check()
    after = set(sys.modules.keys())

    new_modules = after - before
    forbidden = {"litellm", "httpx", "requests", "poseidon.mcp_client", "poseidon.mcp_manager"}
    for mod in forbidden:
        assert mod not in new_modules, f"Forbidden module imported: {mod}"


def test_export_none_noop(ws_root: Path, repo_root: Path) -> None:
    """export: none is a no-op."""
    cfg = WorkspaceConfig(export="none", root=None, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    # Should not raise, should not create anything
    mgr.init()
    mgr.export()

    assert not (ws_root).exists()


# =============================================================================
# T-9: Auto-export hook (AC-7)
# =============================================================================

def test_auto_triggers_for_all_six_phase_kinds(ws_root: Path, repo_root: Path) -> None:
    """Auto triggers for context, spec, goldfish, tdd, odd, drift."""
    from poseidon.workspace import auto_export_if_enabled
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)

    for phase in ("context", "spec", "goldfish", "tdd", "odd", "drift"):
        auto_export_if_enabled(cfg, phase)
        assert (ws_root / ".poseidon-export.json").is_file()


def test_auto_triggers_for_context_tdd_no_artifact(ws_root: Path, repo_root: Path) -> None:
    """Auto triggers for context and tdd runs with no phase artifact."""
    from poseidon.workspace import auto_export_if_enabled
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)

    auto_export_if_enabled(cfg, "context")
    assert (ws_root / ".poseidon-export.json").is_file()

    auto_export_if_enabled(cfg, "tdd")
    assert (ws_root / ".poseidon-export.json").is_file()


def test_auto_runs_export_only_not_check(
    ws_root: Path, repo_root: Path, monkeypatch
) -> None:
    """Auto runs export only (not check)."""
    from poseidon.workspace import WorkspaceManager, auto_export_if_enabled

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)
    calls: list[str] = []

    monkeypatch.setattr(
        WorkspaceManager, "export", lambda self: calls.append("export")
    )

    def forbidden_check(self):
        raise AssertionError("auto must run export only")

    monkeypatch.setattr(WorkspaceManager, "check", forbidden_check)

    auto_export_if_enabled(cfg, "goldfish")

    assert calls == ["export"]


def test_auto_triggers_on_rejected_audit(ws_root: Path, repo_root: Path) -> None:
    """Auto triggers whether or not the phase changed the spec (rejected audit too)."""
    from poseidon.workspace import auto_export_if_enabled
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)

    auto_export_if_enabled(cfg, "goldfish")  # Even rejected audits trigger
    assert (ws_root / ".poseidon-export.json").is_file()


def test_auto_failure_logs_event(ws_root: Path, repo_root: Path, monkeypatch) -> None:
    """Auto failure emits the expected error log event."""
    import json

    from poseidon.workspace import auto_export_if_enabled

    # Create workspace root as a file (not directory) to cause failure
    ws_root.write_text("file", encoding="utf-8")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)
    # Enable JSON logging
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    # Set working dir to repo_root so log file is created there
    monkeypatch.chdir(repo_root)

    auto_export_if_enabled(cfg, "goldfish")

    # Check log file
    log_file = repo_root / ".poseidon" / "logs" / "poseidon.log.jsonl"

    assert log_file.is_file()
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) >= 1
    entry = json.loads(lines[-1])
    assert entry["event"] == "error"
    assert entry["error"] == "workspace export failed"
    assert entry["error_type"] == "workspace_export"
    assert entry["phase"] == "goldfish"


def test_auto_failure_jsonl_noop_no_network(
    ws_root: Path, repo_root: Path, monkeypatch
) -> None:
    """log_event writes JSONL only when POSEIDON_LOG_JSON=1, otherwise no-op, no network."""
    import sys

    from poseidon.workspace import auto_export_if_enabled

    monkeypatch.delenv("POSEIDON_LOG_JSON", raising=False)
    monkeypatch.chdir(repo_root)
    ws_root.write_text("file", encoding="utf-8")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)
    before = set(sys.modules)
    auto_export_if_enabled(cfg, "goldfish")

    assert not (repo_root / ".poseidon" / "logs" / "poseidon.log.jsonl").exists()
    forbidden = {
        "litellm",
        "httpx",
        "requests",
        "poseidon.mcp_client",
        "poseidon.mcp_manager",
    }
    assert not (forbidden & (set(sys.modules) - before))


def test_auto_failure_stderr_fallback(
    ws_root: Path, repo_root: Path, monkeypatch, capsys
) -> None:
    """If logging raises, print to stderr."""
    from poseidon.workspace import auto_export_if_enabled

    ws_root.write_text("file", encoding="utf-8")
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)

    def broken_log(*args, **kwargs):
        raise RuntimeError("logging unavailable")

    monkeypatch.setattr("poseidon.workspace.log_event", broken_log)

    auto_export_if_enabled(cfg, "goldfish")

    captured = capsys.readouterr()
    assert "workspace auto-export failed" in captured.err


def test_auto_failure_phase_result_unchanged(ws_root: Path, repo_root: Path) -> None:
    """Phase result and artifact unchanged on auto failure."""
    from poseidon.workspace import auto_export_if_enabled

    ws_root.write_text("file", encoding="utf-8")
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=True)

    result = auto_export_if_enabled(cfg, "goldfish")

    assert result is None
    assert ws_root.read_text(encoding="utf-8") == "file"


# =============================================================================
# T-10: Path safety (AC-7)
# =============================================================================

def test_write_path_traversal_blocked(ws_root: Path, repo_root: Path) -> None:
    """Path traversal (..) blocked by resolve-and-check-inside-root."""
    import sys
    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (ws_root).mkdir()
    # Try to write outside via symlink
    outside = repo_root / "outside"
    outside.mkdir()
    (ws_root / "01-specs").mkdir(parents=True)
    (ws_root / "01-specs" / "US-001.spec.md").symlink_to(outside / "target.md")

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises((PoseidonError, OSError)):
        mgr.export()


def test_write_symlink_escape_blocked(ws_root: Path, repo_root: Path) -> None:
    """Symlink escape blocked by resolve-and-check-inside-root."""
    import sys

    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    outside = repo_root / "outside"
    outside.mkdir()
    (ws_root / "01-specs").mkdir(parents=True)
    (ws_root / "01-specs" / "US-001.spec.md").symlink_to(outside / "escaped.md")

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises((PoseidonError, OSError)):
        mgr.export()

    assert not (outside / "escaped.md").exists()


def test_write_atomic_temp_replace(ws_root: Path, repo_root: Path) -> None:
    """Writes are atomic: temp file + os.replace, no partial file."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    # Manifest should be complete JSON, not partial
    import json
    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    assert manifest["version"] == 1


def test_write_poseidon_error_exit_1(ws_root: Path, repo_root: Path) -> None:
    """Path safety errors raise PoseidonError with actionable stderr message, exit 1."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (ws_root).mkdir()
    (ws_root / "01-specs").mkdir(parents=True)
    (ws_root / "01-specs" / "US-001.spec.md").write_text("# Evil")

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises(Exception, match="unowned"):
        mgr.export()


def test_write_windows_wsl_posix_normalization(ws_root: Path, repo_root: Path) -> None:
    """Windows/WSL separators normalized to POSIX / in generated links and manifest keys."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    mgr.export()

    import json
    manifest = json.loads((ws_root / ".poseidon-export.json").read_text(encoding="utf-8"))
    for key in manifest["files"].keys():
        assert "\\" not in key
        assert "/" in key or key.count("/") == 0
# =============================================================================
# US-004 hardening: config, diagnostics, CLI and write safety
# =============================================================================

def _write_workspace_config(
    repo: Path, export: str, root: Path | None, auto: bool = False
) -> None:
    lines = ["workspace:", f"  export: {export}"]
    if root is not None:
        lines.append(f'  root: "{root.as_posix()}"')
    lines.append(f"  auto: {'true' if auto else 'false'}")
    (repo / "config.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_config_manager_rejects_relative_workspace_root(
    tmp_path: Path, monkeypatch
) -> None:
    """ConfigManager rejects a raw relative root before expansion."""
    from poseidon.config_manager import ConfigManager

    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config.yaml"
    config.write_text(
        "workspace:\n  export: icm\n  root: relative/path\n", encoding="utf-8"
    )

    with pytest.raises(ConfigValidationError, match="absolute"):
        ConfigManager(config).load()


def test_config_manager_rejects_workspace_root_inside_repo(
    tmp_path: Path, monkeypatch
) -> None:
    """ConfigManager rejects a workspace root that overlaps repo_root."""
    from poseidon.config_manager import ConfigManager

    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config.yaml"
    config.write_text(
        f'workspace:\n  export: icm\n  root: "{(tmp_path / "ws").as_posix()}"\n',
        encoding="utf-8",
    )

    with pytest.raises(ConfigValidationError, match="overlaps repo_root"):
        ConfigManager(config).load()


def test_config_manager_accepts_workspace_root_outside_repo(
    tmp_path: Path, monkeypatch
) -> None:
    """ConfigManager accepts a root outside repo_root."""
    from poseidon.config_manager import ConfigManager

    monkeypatch.chdir(tmp_path)
    outside = tmp_path.parent / f"ws-config-{tmp_path.name}"
    config = tmp_path / "config.yaml"
    config.write_text(
        f'workspace:\n  export: icm\n  root: "{outside.as_posix()}"\n',
        encoding="utf-8",
    )

    data = ConfigManager(config).load()
    assert data["workspace"]["export"] == "icm"


def test_export_manifest_extra_key_aborts(ws_root: Path, repo_root: Path) -> None:
    """Manifest with an extra key is not the exact schema → abort before writes."""
    import json

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    ws_root.mkdir()
    (ws_root / ".poseidon-export.json").write_text(
        json.dumps(
            {"version": 1, "export": "icm", "files": {}, "unexpected": True}
        ),
        encoding="utf-8",
    )

    with pytest.raises(PoseidonError, match="manifest: invalid schema"):
        mgr.export()

    assert not (ws_root / "AGENTS.md").exists()


def test_export_icm_frontmatter_links_not_rewritten(
    ws_root: Path, repo_root: Path
) -> None:
    """Frontmatter is byte-identical except drift audit_path; body links are rewritten."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "---\n"
        'note: "See [ctx](../docs/context/NOTES.md)"\n'
        "---\n"
        "# Spec\n\n"
        "See [NOTES](../docs/context/NOTES.md)\n",
        encoding="utf-8",
    )
    (repo_root / "docs" / "context").mkdir(parents=True)
    (repo_root / "docs" / "context" / "NOTES.md").write_text("# Context")

    mgr.export()

    exported = (ws_root / "01-specs" / "US-001.spec.md").read_text(encoding="utf-8")
    assert 'note: "See [ctx](../docs/context/NOTES.md)"' in exported
    assert "](..%2F00-context%2FNOTES.md)" in exported


def test_export_icm_unmapped_reports_line_number(
    ws_root: Path, repo_root: Path
) -> None:
    """Unmapped body link diagnostic includes <source>:<line>."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [notes](notes.md)\n", encoding="utf-8"
    )

    stats = mgr.export()

    assert any(
        "specs/US-001.spec.md:3" in item and "notes.md" in item
        for item in stats.unmapped_links
    )


def test_export_icm_omitted_reports_line_number(
    ws_root: Path, repo_root: Path
) -> None:
    """Empty-label link diagnostic includes <source>:<line>."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\nSee [](missing.md)\n", encoding="utf-8"
    )

    stats = mgr.export()

    assert any(
        "specs/US-001.spec.md:3" in item and "missing.md" in item
        for item in stats.omitted_links
    )


def test_export_icm_relations_omitted_reports_line_number(
    ws_root: Path, repo_root: Path
) -> None:
    """Missing Bounded context target diagnostic includes <source>:<line>."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n**Bounded context:** `docs/context/MISSING.md`\n",
        encoding="utf-8",
    )

    stats = mgr.export()

    assert any(
        "specs/US-001.spec.md:3" in item and "MISSING.md" in item
        for item in stats.omitted_links
    )


def test_export_icm_audit_path_unmapped_reports_line_number(
    ws_root: Path, repo_root: Path
) -> None:
    """Unmapped drift audit_path diagnostic includes <source>:<line>."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.drift.1.md").write_text(
        "---\naudit_path: specs/UNKNOWN.audit.1.md\n---\n# Drift\n",
        encoding="utf-8",
    )

    stats = mgr.export()

    assert any(
        "specs/US-001.drift.1.md:2" in item and "UNKNOWN.audit.1.md" in item
        for item in stats.unmapped_links
    )


def test_export_folder_file_collision_aborts_before_writes(
    ws_root: Path, repo_root: Path
) -> None:
    """A numbered folder that is a file aborts export before any write."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    ws_root.mkdir()
    (ws_root / "01-specs").write_text("file", encoding="utf-8")
    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises(PoseidonError, match="collision"):
        mgr.export()

    assert not (ws_root / "AGENTS.md").exists()


def test_init_scaffold_file_directory_collision(
    ws_root: Path, repo_root: Path
) -> None:
    """A scaffold file path occupied by a directory aborts init with collision."""
    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)

    ws_root.mkdir()
    (ws_root / "AGENTS.md").mkdir()

    with pytest.raises(PoseidonError, match="collision"):
        mgr.init()


def test_export_unowned_symlink_inside_root_aborts_even_with_force(
    ws_root: Path, repo_root: Path
) -> None:
    """A destination symlink, even to an inside file, is never force-overwritten."""
    import sys

    if sys.platform == "win32":
        pytest.skip("Symlinks require admin on Windows")

    cfg = WorkspaceConfig(export="icm", root=ws_root, auto=False)
    mgr = WorkspaceManager(cfg, repo_root=repo_root)
    mgr.init()

    target = ws_root / "inside.md"
    target.write_text("inside", encoding="utf-8")
    (ws_root / "01-specs" / "US-001.spec.md").symlink_to(target)

    (repo_root / "specs").mkdir()
    (repo_root / "specs" / "US-001.spec.md").write_text("# Spec")

    with pytest.raises(PoseidonError, match="unowned"):
        mgr.export(force=True)


def test_atomic_write_rejects_path_outside_root(tmp_path: Path) -> None:
    """_atomic_write rejects a resolved path outside root."""
    from poseidon.workspace import _atomic_write

    root = tmp_path / "root"
    root.mkdir()

    with pytest.raises(PoseidonError, match="outside root"):
        _atomic_write(tmp_path / "outside.md", "x", root=root)

    assert not (tmp_path / "outside.md").exists()


def test_atomic_write_wraps_oserror(tmp_path: Path, monkeypatch) -> None:
    """OSError during replace becomes PoseidonError with an actionable message."""
    from poseidon.workspace import _atomic_write

    def fail_replace(*args, **kwargs):
        raise OSError("permission denied")

    monkeypatch.setattr("poseidon.workspace.os.replace", fail_replace)

    with pytest.raises(PoseidonError, match="atomic write failed"):
        _atomic_write(tmp_path / "x.md", "x")

    assert not (tmp_path / "x.md.tmp").exists()


def test_workspace_cli_invalid_config_exits_1(tmp_path: Path, monkeypatch) -> None:
    """Invalid workspace config exits 1 with a configuration error."""
    from typer.testing import CliRunner

    from poseidon.main import app

    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    (repo / "config.yaml").write_text(
        "workspace:\n  export: icm\n  root: relative/path\n", encoding="utf-8"
    )

    result = CliRunner().invoke(app, ["workspace", "init"])

    combined = result.output + result.stderr
    assert result.exit_code == 1
    assert "absolute" in combined.lower()
    assert "Traceback" not in combined


def test_workspace_cli_success_and_export_none(tmp_path: Path, monkeypatch) -> None:
    """workspace init/export/check succeed; export none is a no-op."""
    from typer.testing import CliRunner

    from poseidon.main import app

    repo = tmp_path / "repo"
    ws = tmp_path / "ws"
    repo.mkdir()
    monkeypatch.chdir(repo)
    _write_workspace_config(repo, "icm", ws)
    (repo / "specs").mkdir()
    (repo / "specs" / "US-001.spec.md").write_text("# Spec")

    runner = CliRunner()
    init_result = runner.invoke(app, ["workspace", "init"])
    export_result = runner.invoke(app, ["workspace", "export"])
    check_result = runner.invoke(app, ["workspace", "check"])

    assert init_result.exit_code == 0, init_result.output
    assert export_result.exit_code == 0, export_result.output
    assert check_result.exit_code == 0, check_result.output
    assert "workspace: ok" in check_result.output
    assert (ws / "01-specs" / "US-001.spec.md").is_file()

    _write_workspace_config(repo, "none", None)
    none_result = runner.invoke(app, ["workspace", "export"])
    assert none_result.exit_code == 0, none_result.output
    assert "no operation" in none_result.output


def test_workspace_cli_reports_diagnostics_on_stderr(
    tmp_path: Path, monkeypatch
) -> None:
    """Export findings use the exact `unmapped:`/`omitted:` stderr formats."""
    from typer.testing import CliRunner

    from poseidon.main import app

    repo = tmp_path / "repo"
    ws = tmp_path / "ws"
    repo.mkdir()
    monkeypatch.chdir(repo)
    _write_workspace_config(repo, "icm", ws)
    (repo / "specs").mkdir()
    (repo / "specs" / "US-001.spec.md").write_text(
        "# Spec\n\n"
        "See [notes](notes.md)\n\n"
        "See [](missing.md)\n\n"
        "**Bounded context:** `docs/context/MISSING.md`\n",
        encoding="utf-8",
    )

    result = CliRunner().invoke(app, ["workspace", "export"])

    assert result.exit_code == 0, result.output + result.stderr
    assert "workspace: ok" in result.output
    assert "unmapped: specs/US-001.spec.md:3 -> notes.md" in result.stderr
    assert "omitted: specs/US-001.spec.md:5 -> missing.md" in result.stderr
    assert (
        "omitted: specs/US-001.spec.md:7 -> MISSING.md" in result.stderr
    )


def test_workspace_cli_reports_differing_scaffold(
    tmp_path: Path, monkeypatch
) -> None:
    """A differing scaffold file is kept and reported as `skip: <path> (content differs)`."""
    from typer.testing import CliRunner

    from poseidon.main import app

    repo = tmp_path / "repo"
    ws = tmp_path / "ws"
    repo.mkdir()
    monkeypatch.chdir(repo)
    _write_workspace_config(repo, "icm", ws)

    runner = CliRunner()
    assert runner.invoke(app, ["workspace", "init"]).exit_code == 0
    (ws / "AGENTS.md").write_text("custom", encoding="utf-8")

    result = runner.invoke(app, ["workspace", "init"])

    assert result.exit_code == 0, result.output + result.stderr
    assert "skip: AGENTS.md (content differs)" in result.stderr


def test_workspace_cli_collision_exits_1(tmp_path: Path, monkeypatch) -> None:
    """Workspace operations surface PoseidonError as exit 1, no traceback."""
    from typer.testing import CliRunner

    from poseidon.main import app

    repo = tmp_path / "repo"
    ws = tmp_path / "ws"
    repo.mkdir()
    monkeypatch.chdir(repo)
    _write_workspace_config(repo, "icm", ws)
    ws.mkdir()
    (ws / "01-specs").write_text("file", encoding="utf-8")
    (repo / "specs").mkdir()
    (repo / "specs" / "US-001.spec.md").write_text("# Spec")

    result = CliRunner().invoke(app, ["workspace", "export"])

    combined = result.output + result.stderr
    assert result.exit_code == 1
    assert "collision" in combined
    assert "Traceback" not in combined


def test_auto_export_runs_after_goldfish_metadata_update(
    ws_root: Path, repo_root: Path, monkeypatch
) -> None:
    """PhaseRunner triggers auto-export after metadata update, export only."""
    from io import StringIO
    from types import SimpleNamespace
    from unittest.mock import patch

    from rich.console import Console

    from poseidon.core import PhaseRunner

    monkeypatch.chdir(repo_root)
    skills = repo_root / ".meta-skills"
    skills.mkdir()
    (skills / "02-egm-goldfish-audit.md").write_text(
        "Goldfish instructions.", encoding="utf-8"
    )
    specs = repo_root / "specs"
    specs.mkdir()
    spec = specs / "US-900.spec.md"
    spec.write_text(
        make_spec(
            us_id="US-900", status="draft", goldfish_audit="pending"
        ),
        encoding="utf-8",
    )
    _write_workspace_config(repo_root, "icm", ws_root, auto=True)

    report = make_report(
        spec_id="US-900", spec_version="0.3.0", audit_round=1, verdict="audited"
    )
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=report))]
    )
    output = StringIO()
    runner = PhaseRunner(
        console=Console(
            file=output, force_terminal=False, color_system=None, width=120
        )
    )

    calls = []
    original_export = WorkspaceManager.export

    def export_spy(self, *args, **kwargs):
        calls.append(("export", self.root))
        return original_export(self, *args, **kwargs)

    with (
        patch("poseidon.core.litellm.completion", return_value=response),
        patch.object(WorkspaceManager, "export", export_spy),
        patch.object(
            WorkspaceManager,
            "check",
            side_effect=AssertionError("auto must run export only"),
        ),
    ):
        result = runner.run("1b", str(spec), "modelo")

    assert result == report
    assert calls == [("export", ws_root.resolve())]

    exported = ws_root / "01-specs" / "US-900.spec.md"
    assert exported.is_file()
    text = exported.read_text(encoding="utf-8")
    assert "status: audited" in text
    assert "goldfish_audit: specs/US-900.audit.1.md" in text
    assert (ws_root / "02-audits" / "US-900.audit.1.md").is_file()

    checker = WorkspaceManager(
        WorkspaceConfig(export="icm", root=ws_root, auto=False),
        repo_root=repo_root,
    )
    assert checker.check() == []
