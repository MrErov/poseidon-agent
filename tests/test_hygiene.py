from pathlib import Path

from poseidon.hygiene import (
    Move,
    apply_moves,
    audit_groups,
    latest_audit,
    plan_audit_archive,
    plan_retention,
    plan_scratch_archive,
    scratch_files,
)


def _write(path: Path, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_audit_groups_and_latest_round(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    first = _write(specs / "US-001.audit.1.md")
    second = _write(specs / "US-001.audit.2.md")
    tenth = _write(specs / "US-001.audit.10.md")
    other = _write(specs / "US-002.audit.1.md")

    groups = audit_groups(specs)

    assert groups["US-001"] == [first, second, tenth]
    assert groups["US-002"] == [other]
    assert latest_audit(groups["US-001"]) == tenth


def test_plan_audit_archive_keeps_only_the_latest_per_spec(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    first = _write(specs / "US-001.audit.1.md")
    second = _write(specs / "US-001.audit.2.md")
    tenth = _write(specs / "US-001.audit.10.md")
    other = _write(specs / "US-002.audit.1.md")

    moves = plan_audit_archive(specs)

    assert {move.source for move in moves} == {first, second}
    assert all(
        move.destination.parent == tmp_path / ".poseidon" / "archive" / "specs"
        for move in moves
    )
    assert other.exists()
    assert tenth.exists()


def test_plan_retention_moves_rounds_older_than_the_new_audit(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    first = _write(specs / "US-001.audit.1.md")
    second = _write(specs / "US-001.audit.2.md")
    third = _write(specs / "US-001.audit.3.md")

    moves = plan_retention(specs, "US-001", keep=third)

    assert {move.source for move in moves} == {first, second}
    assert third.exists()


def test_plan_retention_is_a_no_op_without_older_rounds(tmp_path: Path) -> None:
    specs = tmp_path / "specs"
    only = _write(specs / "US-001.audit.1.md")

    assert plan_retention(specs, "US-001", keep=only) == []


def test_scratch_files_detects_only_root_scratch(tmp_path: Path) -> None:
    debug = _write(tmp_path / "test_debug.py")
    context = _write(tmp_path / ".audit-context-us004.md")
    _write(tmp_path / "tests" / "test_real.py")
    _write(tmp_path / "test_data" / "fixture.py")

    assert scratch_files(tmp_path) == [context, debug]


def test_plan_scratch_archive_targets_the_local_archive(tmp_path: Path) -> None:
    debug = _write(tmp_path / "test_debug.py")

    moves = plan_scratch_archive(tmp_path)

    assert moves == [
        Move(
            source=debug,
            destination=tmp_path / ".poseidon" / "archive" / "scratch" / "test_debug.py",
            reason="scratch file",
        )
    ]


def test_apply_moves_creates_directories_and_avoids_overwrite(tmp_path: Path) -> None:
    source = _write(tmp_path / "specs" / "US-001.audit.1.md", "old")
    destination = _write(tmp_path / ".poseidon" / "archive" / "specs" / "US-001.audit.1.md", "kept")

    applied = apply_moves(
        [
            Move(
                source=source,
                destination=destination,
                reason="superseded",
            )
        ]
    )

    assert not source.exists()
    assert destination.read_text(encoding="utf-8") == "kept"
    assert applied[0].destination.name == "US-001.audit.1.1.md"
    assert applied[0].destination.read_text(encoding="utf-8") == "old"
