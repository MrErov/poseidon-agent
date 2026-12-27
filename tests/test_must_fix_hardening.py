"""Regression tests for Must-Fix hardening bugs (#1-#7)."""

from __future__ import annotations

import json
import os
import stat
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from tests.goldfish_fixtures import make_spec, write_audit_report

import poseidon.goldfish_contract as goldfish_contract
import poseidon.spec_state_machine as spec_state_machine
import poseidon.status as status_module
import poseidon.utils as utils_module
from poseidon.core import PhaseRunner
from poseidon.exceptions import GateError, InputValidationError
from poseidon.spec_state_machine import SpecStateMachine, verify_audit_evidence
from poseidon.status import collect_spec_info
from poseidon.types import SpecStatus, _split_frontmatter

TODAY = date(2026, 12, 26)


def test_fix1_get_working_dir_uses_cwd_even_when_frozen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "install-dir" / "poseidon.exe"))
    assert utils_module.get_working_dir() == tmp_path


@pytest.mark.parametrize(
    "bad_resume",
    [
        "../outside.json",
        "..\\outside.json",
        "sub/session.json",
        "/etc/passwd",
        "..",
    ],
)
def test_fix2_api_resume_rejects_path_traversal(
    tmp_path: Path, bad_resume: str
) -> None:
    outside = tmp_path / "outside.json"
    outside.write_text(
        json.dumps({"messages": [{"role": "user", "content": "LEAKED"}]}),
        encoding="utf-8",
    )
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".meta-skills").mkdir()
    (repo / ".meta-skills" / "01-sdd-spec-writer.md").write_text("cold", encoding="utf-8")

    with patch("poseidon.core.get_working_dir", return_value=repo):
        runner = PhaseRunner()
        runner.execution_engine = MagicMock()
        with pytest.raises(InputValidationError, match="resume|session"):
            runner.run(
                phase="1a",
                spec_path=None,
                model_name="test-model",
                executor="api",
                resume_session=bad_resume,
            )
        runner.execution_engine.execute.assert_not_called()


def test_fix2_api_resume_ignores_malformed_messages_without_crashing(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".meta-skills").mkdir()
    (repo / ".meta-skills" / "01-sdd-spec-writer.md").write_text("cold", encoding="utf-8")
    sessions = repo / ".poseidon" / "sessions"
    sessions.mkdir(parents=True)
    (sessions / "bad_msgs.json").write_text(
        json.dumps({"messages": {"not": "a-list"}}), encoding="utf-8"
    )

    with patch("poseidon.core.get_working_dir", return_value=repo):
        runner = PhaseRunner()
        mock_engine = MagicMock()
        mock_engine.execute.return_value = (
            "---\nstatus: draft\ngoldfish_audit: pending\ndrift_report: pending\n---\n# Ok\n"
        )
        runner.execution_engine = mock_engine
        runner.run(
            phase="1a",
            spec_path=None,
            model_name="test-model",
            executor="api",
            resume_session="bad_msgs.json",
        )
        passed_msgs = mock_engine.execute.call_args[0][0]
        assert len(passed_msgs) == 2


def test_fix3_collect_spec_info_preserves_name_without_spec_suffix(
    tmp_path: Path,
) -> None:
    specs = tmp_path / "specs"
    specs.mkdir()
    spec = specs / "US-001.md"
    spec.write_text("---\nstatus: draft\n---\n# Spec\n", encoding="utf-8")
    (specs / "US-001.audit.1.md").write_text("audit 1", encoding="utf-8")
    (specs / "U.audit.1.md").write_text("wrong prefix audit", encoding="utf-8")
    (specs / "U.audit.2.md").write_text("wrong prefix audit 2", encoding="utf-8")

    info = collect_spec_info(spec, tmp_path)
    assert info.audit_rounds == 1

    short = specs / "foo.md"
    short.write_text("---\nstatus: draft\n---\n# Short\n", encoding="utf-8")
    (specs / "foo.audit.1.md").write_text("foo audit", encoding="utf-8")
    (specs / ".audit.1.md").write_text("empty prefix", encoding="utf-8")
    assert collect_spec_info(short, tmp_path).audit_rounds == 1


def test_fix4_confined_symlinks_rejected_in_drift_audit_and_context_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    specs = root / "specs"
    specs.mkdir()
    ctx_dir = root / "docs" / "context"
    ctx_dir.mkdir(parents=True)

    drift_file = specs / "US-040.drift.1.md"
    drift_file.write_text("---\neffective_verdict: no-drift\n---\n", encoding="utf-8")
    audit_file = write_audit_report(
        specs / "US-040.audit.1.md",
        spec_id="US-040",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=TODAY,
    )
    ctx_file = ctx_dir / "cli.md"
    ctx_file.write_text("# CONTEXT: cli\n", encoding="utf-8")
    spec_file = specs / "US-040.spec.md"
    spec_content = make_spec(
        us_id="US-040",
        spec_version="0.1.0",
        created_at=TODAY.isoformat(),
        status="certified",
        goldfish_audit="specs/US-040.audit.1.md",
        drift_report="specs/US-040.drift.1.md",
        extra_body="Reference: `docs/context/cli.md`.\n",
    )
    spec_file.write_text(spec_content, encoding="utf-8")

    original_lstat = os.lstat

    def _lstat_symlink(target: Path):
        target_norms = {
            os.path.normcase(os.path.abspath(str(target))),
            os.path.normcase(os.path.abspath(str(target.resolve()))),
        }

        def _fake(path, *args, **kwargs):
            if os.path.normcase(os.path.abspath(str(path))) in target_norms:
                return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
            return original_lstat(path, *args, **kwargs)

        return _fake

    # 1. Confined symlink on drift_report -> drift == "invalid-path"
    monkeypatch.setattr(status_module.os, "lstat", _lstat_symlink(drift_file))
    info = collect_spec_info(spec_file, root)
    assert info.drift == "invalid-path"
    monkeypatch.undo()

    # 2. Confined symlink on goldfish_audit -> GateError("invalid goldfish_audit path")
    monkeypatch.setattr(spec_state_machine.os, "lstat", _lstat_symlink(audit_file))
    with pytest.raises(GateError, match="invalid goldfish_audit path"):
        verify_audit_evidence(spec_file, root=root, today=TODAY)
    monkeypatch.undo()

    # 3. Confined symlink on docs/context/cli.md -> InputValidationError("missing context doc")
    monkeypatch.setattr(goldfish_contract.os, "lstat", _lstat_symlink(ctx_file))
    with pytest.raises(InputValidationError, match="missing context doc: docs/context/cli.md"):
        goldfish_contract.validate_spec_for_goldfish(spec_content, root=root, today=TODAY)


def test_fix5_goldfish_tables_allow_inline_code_and_escaped_pipes() -> None:
    today_str = TODAY.isoformat()
    report = (
        "---\n"
        "audit: goldfish\n"
        "version: 0.1.0\n"
        "spec_id: US-049\n"
        "spec_version_audited: 0.1.5\n"
        "verdict: audited\n"
        "effective_verdict: audited\n"
        "findings_blocking: 0\n"
        "findings_warning: 0\n"
        "findings_info: 2\n"
        f"audited_at: {today_str}\n"
        "audited_by: 02-egm-goldfish-audit\n"
        "audit_round: 4\n"
        "---\n\n"
        "# GOLDFISH AUDIT: US-049\n\n"
        "## Verdict\n\n**audited**\n\n"
        "## Blocking findings (0)\n\nNone.\n\n"
        "## Warnings (0)\n\nNone.\n\n"
        "## Info (2)\n\n"
        "| # | Category | Location | Finding |\n"
        "|---|----------|----------|---------|\n"
        "| I1 | AMBIGUITY | §3.1 | Check `audit-evidence-missing|invalid` handling. |\n"
        r"| I2 | GAP | §3.1 | Escaped pipe a\|b stays inside the cell. |" + "\n\n"
        "## 8. Navigator overrides\n\nNone.\n\n"
        "## Auditor's note\n\nClean.\n"
    )
    goldfish_contract.validate_goldfish_report(
        report,
        spec_id="US-049",
        spec_version="0.1.5",
        audit_round=4,
        today=TODAY,
    )

    overridden = (
        "---\n"
        "audit: goldfish\n"
        "version: 0.1.0\n"
        "spec_id: US-049\n"
        "spec_version_audited: 0.1.5\n"
        "verdict: rejected\n"
        "effective_verdict: audited\n"
        "findings_blocking: 1\n"
        "findings_warning: 0\n"
        "findings_info: 0\n"
        f"audited_at: {today_str}\n"
        "audited_by: 02-egm-goldfish-audit\n"
        "audit_round: 4\n"
        "---\n\n"
        "# GOLDFISH AUDIT: US-049\n\n"
        "## Verdict\n\n**rejected** (overridden)\n\n"
        "## Blocking findings (1)\n\n"
        "| # | Category | Location | Finding |\n"
        "|---|----------|----------|---------|\n"
        "| B1 | GAP | §3.1 | Missing `pass|blocked` case. |\n\n"
        "## Warnings (0)\n\nNone.\n\n"
        "## Info (0)\n\nNone.\n\n"
        "## 8. Navigator overrides\n\n"
        "| # | Overrides finding | Navigator | Date | Justification | Scope |\n"
        "|---|-------------------|-----------|------|---------------|-------|\n"
        "| O1 | B1 | Navigator | 2026-12-25 | Accept `pass|blocked` deferral. | this spec |\n\n"
        "## Auditor's note\n\nOverridden.\n"
    )
    goldfish_contract.validate_goldfish_report(
        overridden,
        spec_id="US-049",
        spec_version="0.1.5",
        audit_round=4,
        today=TODAY,
    )


def test_fix6_utf8_bom_frontmatter_is_parsed_cleanly(tmp_path: Path) -> None:
    spec_text = "\ufeff" + make_spec(
        us_id="US-099",
        spec_version="0.1.0",
        status="certified",
        goldfish_audit="pending",
    )
    assert _split_frontmatter(spec_text) is not None

    spec_file = tmp_path / "US-099.spec.md"
    spec_file.write_text(spec_text, encoding="utf-8")
    assert SpecStateMachine().read_status(spec_file) == SpecStatus.CERTIFIED

    goldfish_contract.validate_spec_for_goldfish(spec_text, root=tmp_path, today=date.today())


def test_fix7_extract_strict_verdict_skips_null_effective_verdict() -> None:
    report = "---\neffective_verdict: null\nverdict: audited\n---\n# Audit\n"
    assert PhaseRunner._extract_strict_verdict(report, "goldfish") == "audited"

    null_only = "---\neffective_verdict: null\nverdict: null\nstatus: null\n---\n# Report\n"
    assert PhaseRunner._extract_strict_verdict(null_only, "odd") is None
