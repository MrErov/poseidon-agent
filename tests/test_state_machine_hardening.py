"""US-035: SpecStateMachine hardening tests."""

from __future__ import annotations

import inspect
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from tests.goldfish_fixtures import make_spec, write_audit_report

from poseidon.exceptions import ArtifactSaveError
from poseidon.spec_state_machine import SpecStateMachine, verify_audit_evidence
from poseidon.types import SpecStatus

REPO_ROOT = Path(__file__).resolve().parents[1]


# T-1: _atomic_write uses mkstemp instead of fixed <path>.tmp
def test_t1_atomic_write_uses_mkstemp_and_leaves_no_temp(tmp_path: Path) -> None:
    target = tmp_path / "US-035.spec.md"
    target.write_text("old\n", encoding="utf-8")
    stale_tmp = target.with_suffix(target.suffix + ".tmp")
    stale_tmp.write_text("keep me\n", encoding="utf-8")

    observed_temps: list[Path] = []
    real_replace = os.replace

    def spy_replace(src, dst):
        observed_temps.append(Path(src))
        return real_replace(src, dst)

    with patch("poseidon.spec_state_machine.os.replace", side_effect=spy_replace):
        SpecStateMachine()._atomic_write(target, "new utf-8 \u2713\n")

    assert target.read_text(encoding="utf-8") == "new utf-8 \u2713\n"
    assert stale_tmp.read_text(encoding="utf-8") == "keep me\n"
    assert len(observed_temps) == 1
    assert observed_temps[0] != stale_tmp
    assert observed_temps[0].parent == tmp_path
    assert observed_temps[0].name.startswith(".US-035.spec.md.")
    assert observed_temps[0].name.endswith(".tmp")
    assert not observed_temps[0].exists()


# T-2: _atomic_write cleans up temp file, closes fd, and wraps OSError
def test_t2_atomic_write_cleans_up_on_replace_error(tmp_path: Path) -> None:
    target = tmp_path / "US-035.spec.md"
    target.write_text("original\n", encoding="utf-8")
    fixed_tmp = target.with_suffix(target.suffix + ".tmp")
    fixed_tmp.write_text("untouched\n", encoding="utf-8")

    with patch(
        "poseidon.spec_state_machine.os.replace",
        side_effect=OSError("replace boom"),
    ):
        with pytest.raises(ArtifactSaveError, match="replace boom"):
            SpecStateMachine()._atomic_write(target, "updated\n")

    assert target.read_text(encoding="utf-8") == "original\n"
    assert fixed_tmp.read_text(encoding="utf-8") == "untouched\n"
    assert [p.name for p in tmp_path.glob(".US-035.spec.md.*.tmp")] == []


def test_t2_atomic_write_closes_fd_if_fdopen_fails(tmp_path: Path) -> None:
    target = tmp_path / "US-035.spec.md"
    closed: list[int] = []
    real_close = os.close

    def spy_close(fd: int) -> None:
        closed.append(fd)
        real_close(fd)

    with (
        patch(
            "poseidon.spec_state_machine.os.fdopen",
            side_effect=OSError("fdopen failed"),
        ),
        patch("poseidon.spec_state_machine.os.close", side_effect=spy_close),
    ):
        with pytest.raises(ArtifactSaveError, match="fdopen failed"):
            SpecStateMachine()._atomic_write(target, "data\n")

    assert len(closed) == 1
    assert [p.name for p in tmp_path.glob(".US-035.spec.md.*.tmp")] == []


# T-3: _set_frontmatter_field matches top-level column-0 keys only
def test_t3_set_frontmatter_field_ignores_nested_indented_keys() -> None:
    content = (
        "---\n"
        "nested:\n"
        "  status: inner\n"
        "status: draft\n"
        "---\n"
        "# Body\n"
    )
    updated = SpecStateMachine._set_frontmatter_field(
        content, "status", "audited", only_if="draft"
    )
    assert "  status: inner\n" in updated
    assert "\nstatus: audited\n" in updated

    only_nested = "---\nnested:\n  status: inner\n---\n# Body\n"
    appended = SpecStateMachine._set_frontmatter_field(
        only_nested, "status", "audited"
    )
    assert "  status: inner\n" in appended
    assert appended.endswith("\nstatus: audited\n---\n# Body\n")


# T-4: quote-safe inline comment handling
def test_t4_set_frontmatter_field_preserves_hash_in_quotes_and_comments() -> None:
    double = '---\ntitle: "a # b \\"c\\" \\\\" # trailing\n---\n# Body\n'
    out_double = SpecStateMachine._set_frontmatter_field(
        double, "title", "updated", only_if='a # b \\"c\\" \\\\'
    )
    assert out_double == "---\ntitle: updated # trailing\n---\n# Body\n"

    single = "---\ntitle: 'it''s # fine' # keep\n---\n# Body\n"
    out_single = SpecStateMachine._set_frontmatter_field(
        single, "title", "next", only_if="it''s # fine"
    )
    assert out_single == "---\ntitle: next # keep\n---\n# Body\n"

    apostrophe = "---\ntitle: don't # note\n---\n# Body\n"
    out_apos = SpecStateMachine._set_frontmatter_field(apostrophe, "title", "ok")
    assert out_apos == "---\ntitle: ok # note\n---\n# Body\n"

    no_comment = '---\ntitle: "keep # inside"\n---\n# Body\n'
    out_no_comment = SpecStateMachine._set_frontmatter_field(
        no_comment, "title", "replaced"
    )
    assert out_no_comment == "---\ntitle: replaced\n---\n# Body\n"


# T-5: validate_gate and _display_path use get_working_dir(); verify_audit_evidence unchanged
def test_t5_validate_gate_and_display_path_use_get_working_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other_cwd = tmp_path / "other"
    ws_root = tmp_path / "ws"
    other_cwd.mkdir()
    ws_root.mkdir()
    monkeypatch.chdir(other_cwd)
    spec = ws_root / "specs" / "US-035.spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(
        make_spec(
            us_id="US-035",
            spec_version="0.1.0",
            status="audited",
            goldfish_audit="specs/US-035.audit.1.md",
        ),
        encoding="utf-8",
    )
    write_audit_report(
        ws_root / "specs" / "US-035.audit.1.md",
        spec_id="US-035",
        spec_version="0.1.0",
        audit_round=1,
    )

    monkeypatch.setattr("poseidon.spec_state_machine.get_working_dir", lambda: ws_root)
    assert SpecStateMachine().validate_gate(str(spec), {"audited"}) == SpecStatus.AUDITED
    assert SpecStateMachine._display_path(spec) == "specs/US-035.spec.md"

    # verify_audit_evidence keeps keyword-only root/today defaults (Path.cwd()/date.today()).
    params = inspect.signature(verify_audit_evidence).parameters
    assert params["root"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["today"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["root"].default is None
    assert params["today"].default is None
    monkeypatch.chdir(ws_root)
    assert verify_audit_evidence(spec) is None
    monkeypatch.chdir(other_cwd)
    with pytest.raises(Exception, match="goldfish audit report not found"):
        verify_audit_evidence(spec)
    monkeypatch.chdir(ws_root)
    with patch("poseidon.spec_state_machine.date") as mock_date:
        from datetime import date as real_date

        mock_date.today.return_value = real_date(2030, 1, 2)
        assert verify_audit_evidence(spec) is None
        mock_date.today.assert_called_once_with()


# T-6: transition to AUDITED resets stale drift_report when current != DRAFT
def test_t6_reaudit_resets_stale_drift_report_and_preserves_other_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    sm = SpecStateMachine()

    certified = tmp_path / "specs" / "US-035-a.spec.md"
    certified.parent.mkdir(parents=True)
    certified.write_text(
        make_spec(
            us_id="US-035",
            spec_version="0.1.0",
            status="certified",
            goldfish_audit="specs/US-035-a.audit.1.md",
            drift_report="specs/US-035-a.drift.1.md",
        ),
        encoding="utf-8",
    )
    sm.transition(
        certified,
        SpecStatus.AUDITED,
        tmp_path / "specs" / "US-035-a.audit.2.md",
        "goldfish_audit",
    )
    fields = sm.read_frontmatter_fields(certified)
    assert fields["status"] == "audited"
    assert fields["goldfish_audit"] == "specs/US-035-a.audit.2.md"
    assert fields["drift_report"] == "pending"

    # Single atomic write on re-audit reset
    certified.write_text(
        make_spec(
            us_id="US-035",
            spec_version="0.1.0",
            status="implemented",
            goldfish_audit="specs/US-035-a.audit.1.md",
            drift_report="specs/US-035-a.drift.1.md",
        ),
        encoding="utf-8",
    )
    with patch.object(sm, "_atomic_write", wraps=sm._atomic_write) as write_spy:
        sm.transition(
            certified,
            SpecStatus.AUDITED,
            tmp_path / "specs" / "US-035-a.audit.2.md",
            "goldfish_audit",
        )
    assert write_spy.call_count == 1
    assert sm.read_frontmatter_fields(certified)["drift_report"] == "pending"

    # Already PENDING (case-insensitive): preserve original value untouched
    already_pending = tmp_path / "specs" / "US-035-e.spec.md"
    already_pending.write_text(
        make_spec(
            us_id="US-035",
            spec_version="0.1.0",
            status="implemented",
            drift_report="PENDING",
        ),
        encoding="utf-8",
    )
    sm.transition(already_pending, SpecStatus.AUDITED)
    assert sm.read_frontmatter_fields(already_pending)["drift_report"] == "PENDING"

    # From DRAFT: do not reset even if drift_report was set
    draft = tmp_path / "specs" / "US-035-b.spec.md"
    draft.write_text(
        make_spec(
            us_id="US-035",
            spec_version="0.1.0",
            status="draft",
            drift_report="specs/US-035-b.drift.1.md",
        ),
        encoding="utf-8",
    )
    sm.transition(
        draft,
        SpecStatus.AUDITED,
        tmp_path / "specs" / "US-035-b.audit.1.md",
        "goldfish_audit",
    )
    assert sm.read_frontmatter_fields(draft)["drift_report"] == "specs/US-035-b.drift.1.md"

    # Absent drift_report: do not inject it
    minimal = tmp_path / "specs" / "US-035-c.spec.md"
    minimal.write_text("---\nstatus: implemented\n---\n# Minimal\n", encoding="utf-8")
    sm.transition(minimal, SpecStatus.AUDITED)
    assert "drift_report" not in sm.read_frontmatter_fields(minimal)

    # report_field == "drift_report": do not overwrite with pending
    explicit = tmp_path / "specs" / "US-035-d.spec.md"
    explicit.write_text(
        make_spec(
            us_id="US-035",
            spec_version="0.1.0",
            status="implemented",
            drift_report="specs/old.drift.1.md",
        ),
        encoding="utf-8",
    )
    sm.transition(
        explicit,
        SpecStatus.AUDITED,
        tmp_path / "specs" / "US-035-d.drift.2.md",
        "drift_report",
    )
    assert sm.read_frontmatter_fields(explicit)["drift_report"] == "specs/US-035-d.drift.2.md"


def test_t6_state_machine_doc_reflects_us035() -> None:
    doc = (REPO_ROOT / "docs" / "context" / "state_machine.md").read_text(
        encoding="utf-8"
    )
    assert "US-035" in doc
    assert "mkstemp" in doc
    assert "get_working_dir" in doc
    assert "US-031" in doc
    assert "verify_audit_evidence" in doc
    assert "historical" in doc
