"""US-028: single state owner and unified phase artifact validation."""

from __future__ import annotations

from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec, write_audit_report

from poseidon import artifact_contract
from poseidon.artifact_contract import (
    validate_api_artifact,
    validate_artifact,
    validate_phase_artifact,
)
from poseidon.artifacts import validate_artifact_content
from poseidon.core import PhaseRunner
from poseidon.delegator import DelegationError, LocalCLIDelegator
from poseidon.exceptions import ArtifactValidationError
from poseidon.prompt_builder import PromptBuilder

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SKILLS = (
    ".meta-skills/02-egm-goldfish-audit.md",
    ".meta-skills/03-tdd-cycle.md",
    ".meta-skills/04-odd-vertical-slice.md",
    ".meta-skills/05-drift-control.md",
)
_OWNERSHIP_SENTENCE = (
    "Poseidon validates this artifact and applies the spec state transition "
    "itself; do not edit the spec frontmatter."
)
_FORBIDDEN_SKILL_PHRASES = (
    "two metadata fields updated in the spec",
    "update exactly two spec metadata fields",
    "Update exactly two spec fields",
    "update exactly two spec fields",
    "Update exactly three metadata fields",
    "Update the spec's Section 8 metadata",
    "Metadata updated correctly",
    "Spec metadata: status=implemented",
    "Spec metadata: status=observed",
    "Document this skip in the spec metadata",
    "Document in the spec metadata that",
    "observed_at",
    "Mark status: observed yourself",
    "Mark `status: observed` yourself",
    "Update exactly two fields",
    "Verdict, report, metadata",
    "Write report + metadata",
)
_VALID_TDD = (
    "---\n"
    "phase: tdd\n"
    "test_plan: Verify US-028 unified validation\n"
    "tests:\n"
    "  - name: test_phase_2\n"
    "    path: tests/test_phase_state_validation.py\n"
    "passed: true\n"
    'timestamp: "2026-12-20T10:00:00Z"\n'
    "---\n"
    "# TDD evidence\n"
)


def _build_user_content(
    *,
    phase_kind: str | None,
    artifact_path: Path | None = None,
    preserve_spec_state: bool = False,
    specification: str | None = None,
    graph_context: str | None = None,
) -> str:
    messages = PromptBuilder().build_messages(
        phase="4",
        spec_path=Path("specs/US-002.spec.md"),
        cold_memory="cold memory",
        specification=specification,
        graph_context=graph_context,
        artifact_path=artifact_path,
        preserve_spec_state=preserve_spec_state,
        phase_kind=phase_kind,
    )
    return messages[-1]["content"]


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _console(output: StringIO) -> Console:
    return Console(file=output, force_terminal=False, color_system=None, width=120)


def _phase_file(tmp_path: Path) -> None:
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir(exist_ok=True)
    names = {
        "1a": "01-sdd-spec-writer.md",
        "1b": "02-egm-goldfish-audit.md",
        "2": "03-tdd-cycle.md",
        "3": "04-odd-vertical-slice.md",
        "4": "05-drift-control.md",
    }
    for filename in names.values():
        (skills_dir / filename).write_text("Phase instructions.", encoding="utf-8")


def _runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: StringIO) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    return PhaseRunner(console=_console(output))


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


# --- T-1: skills ownership prose and prompt ownership blocks (AC-1) ---------


@pytest.mark.parametrize("relative_path", _SKILLS)
@pytest.mark.parametrize("phrase", _FORBIDDEN_SKILL_PHRASES)
def test_skill_prose_removes_agent_spec_metadata_updates(
    relative_path: str, phrase: str
) -> None:
    content = (_REPO_ROOT / relative_path).read_text(encoding="utf-8")
    assert phrase not in content


@pytest.mark.parametrize("relative_path", _SKILLS)
def test_skill_prose_declares_poseidon_owns_spec_transitions(
    relative_path: str,
) -> None:
    content = (_REPO_ROOT / relative_path).read_text(encoding="utf-8")
    assert _OWNERSHIP_SENTENCE in content


def test_api_prompts_include_ownership_for_goldfish_odd_and_drift() -> None:
    for phase_kind in ("goldfish", "odd", "drift"):
        content = _build_user_content(phase_kind=phase_kind)
        assert "--- POSEIDON SPEC OWNERSHIP ---" in content
        assert "Do not change 'status', 'goldfish_audit', or 'drift_report'" in content
        assert "Poseidon will apply the state transition itself." in content

    spec_content = _build_user_content(phase_kind="spec")
    assert "--- POSEIDON SPEC OWNERSHIP ---" not in spec_content

    tdd_content = _build_user_content(
        phase_kind="tdd", preserve_spec_state=True
    )
    assert "--- POSEIDON SPEC OWNERSHIP ---" in tdd_content
    assert "phase: tdd" in tdd_content


# --- T-2: validator rename, alias and phase orchestrator (AC-2) ------------


def test_validate_artifact_alias_is_identical() -> None:
    assert validate_api_artifact is validate_artifact
    assert artifact_contract.validate_api_artifact is artifact_contract.validate_artifact


@pytest.mark.parametrize("phase_kind", ["odd", "context", "unknown"])
def test_validate_phase_artifact_passes_through_unvalidated_kinds(
    phase_kind: str,
) -> None:
    assert validate_phase_artifact(phase_kind, "") is None
    assert validate_phase_artifact(phase_kind, '{"tool": "read"}') is None


def test_validate_phase_artifact_applies_base_contracts() -> None:
    valid_spec = (
        "---\ndraft: true\nstatus: draft\n"
        "goldfish_audit: pending\ndrift_report: pending\n---\n# S\n"
    )
    assert validate_phase_artifact("spec", valid_spec) is None
    assert (
        validate_phase_artifact(
            "drift", "---\neffective_verdict: no-drift\n---\n# D\n"
        )
        is None
    )
    assert validate_phase_artifact("tdd", _VALID_TDD) is None

    with pytest.raises(ArtifactValidationError, match="^spec status must be draft$"):
        validate_phase_artifact(
            "spec",
            "---\nstatus: audited\ngoldfish_audit: pending\n"
            "drift_report: pending\n---\n# S\n",
        )
    with pytest.raises(ArtifactValidationError, match="^invalid verdict: maybe$"):
        validate_phase_artifact(
            "drift", "---\neffective_verdict: maybe\n---\n# D\n"
        )
    with pytest.raises(ArtifactValidationError, match="^missing test_plan$"):
        validate_phase_artifact("tdd", "---\nphase: tdd\n---\n# T\n")


def test_validate_phase_artifact_goldfish_reports_base_errors_first() -> None:
    with pytest.raises(ArtifactValidationError, match="^missing verdict$"):
        validate_phase_artifact(
            "goldfish",
            "---\naudit: goldfish\nversion: 0.1.0\n---\n# GOLDFISH AUDIT: US-001\n",
            spec_id="US-001",
            spec_version="0.3.0",
            audit_round=1,
            today=date(2026, 12, 20),
        )


def test_validate_phase_artifact_goldfish_runs_full_report_contract() -> None:
    today = date(2026, 12, 20)
    valid = make_report(
        spec_id="US-001",
        spec_version="0.3.0",
        audit_round=1,
        audited_at="2026-12-20",
    )
    assert (
        validate_phase_artifact(
            "goldfish",
            valid,
            spec_id="US-001",
            spec_version="0.3.0",
            audit_round=1,
            today=today,
        )
        is None
    )

    cases = (
        (
            make_report(
                spec_id="US-999",
                spec_version="0.3.0",
                audit_round=1,
                audited_at="2026-12-20",
            ),
            "spec_id mismatch",
        ),
        (
            make_report(
                spec_id="US-001",
                spec_version="9.9.9",
                audit_round=1,
                audited_at="2026-12-20",
            ),
            "spec_version mismatch",
        ),
        (
            make_report(
                spec_id="US-001",
                spec_version="0.3.0",
                audit_round=1,
                audited_at=(today - timedelta(days=1)).isoformat(),
            ),
            "stale audited_at",
        ),
        (
            make_report(
                spec_id="US-001",
                spec_version="0.3.0",
                audit_round=1,
                audited_at="2026-12-20",
                audited_by="someone-else",
            ),
            "invalid audited_by",
        ),
        (
            make_report(
                spec_id="US-001",
                spec_version="0.3.0",
                audit_round=2,
                audited_at="2026-12-20",
            ),
            "incoherent audit_round",
        ),
        (
            make_report(
                spec_id="US-001",
                spec_version="0.3.0",
                audit_round=1,
                audited_at="2026-12-20",
            ).replace("## Auditor's note", "## Note"),
            "missing section: note",
        ),
    )
    for content, detail in cases:
        with pytest.raises(ArtifactValidationError) as excinfo:
            validate_phase_artifact(
                "goldfish",
                content,
                spec_id="US-001",
                spec_version="0.3.0",
                audit_round=1,
                today=today,
            )
        assert detail in str(excinfo.value)


# --- T-3: strict validation for owned artifacts and delegators (AC-3) ------


def test_validate_artifact_content_rejects_invalid_spec(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "specs" / "US-001.spec.md",
        "---\nstatus: audited\ngoldfish_audit: pending\n"
        "drift_report: pending\n---\n# Spec\n",
    )
    with pytest.raises(DelegationError) as excinfo:
        validate_artifact_content(path, path.read_text(encoding="utf-8"), "spec")
    message = str(excinfo.value)
    assert str(path) in message
    assert "spec status must be draft" in message


@pytest.mark.parametrize(
    ("phase_kind", "filename", "content", "detail"),
    [
        (
            "goldfish",
            "US-001.audit.1.md",
            "---\neffective_verdict: maybe\n---\n# Audit\n",
            "invalid verdict: maybe",
        ),
        (
            "drift",
            "US-001.drift.1.md",
            "---\neffective_verdict: maybe\n---\n# Drift\n",
            "invalid verdict: maybe",
        ),
        (
            "tdd",
            "US-001.tdd.1.md",
            "---\nphase: tdd\n---\n# TDD\n",
            "missing test_plan",
        ),
    ],
)
def test_validate_artifact_content_rejects_invalid_contracts(
    tmp_path: Path, phase_kind: str, filename: str, content: str, detail: str
) -> None:
    path = _write(tmp_path / "specs" / filename, content)
    with pytest.raises(DelegationError) as excinfo:
        validate_artifact_content(path, content, phase_kind)
    message = str(excinfo.value)
    assert str(path) in message
    assert detail in message


def test_validate_artifact_content_keeps_odd_frontmatter_requirement(
    tmp_path: Path,
) -> None:
    path = tmp_path / "specs" / "US-001.observation.md"
    with pytest.raises(DelegationError, match="has no frontmatter"):
        validate_artifact_content(path, "# Observation\n", "odd")
    assert validate_artifact_content(
        path, "---\nnote: ok\n---\n# Observation\n", "odd"
    ) == {}


def test_validate_artifact_content_keeps_goldfish_round_and_findings(
    tmp_path: Path,
) -> None:
    report = make_report(spec_id="US-001", audit_round=1, warning=1)
    path = _write(tmp_path / "specs" / "US-001.audit.1.md", report)
    info = validate_artifact_content(path, report, "goldfish")
    assert info["audit_round"] == 1
    assert info["findings"] == {
        "findings_blocking": 0,
        "findings_warning": 1,
        "findings_info": 0,
    }

    incoherent = make_report(spec_id="US-001", audit_round=2)
    other = _write(tmp_path / "specs" / "US-001.audit.1.md", incoherent)
    with pytest.raises(DelegationError, match="incoherent audit_round"):
        validate_artifact_content(other, incoherent, "goldfish")


def test_local_cli_rejects_invalid_owned_spec_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "specs" / "US-001.spec.md"
    broken = (
        "---\nstatus: audited\ngoldfish_audit: pending\n"
        "drift_report: pending\n---\n# Spec\n"
    )
    process = Mock()
    process.pid = 4242
    process.poll.return_value = 0
    process.returncode = 0
    process.wait.return_value = 0

    def communicate(input=None, timeout=None):
        _write(artifact, broken)
        return "raw transcript", ""

    process.communicate.side_effect = communicate
    delegator = LocalCLIDelegator(executables={"opencode": "opencode"})

    with patch("poseidon.delegator.subprocess.Popen", return_value=process):
        with pytest.raises(DelegationError, match="not a valid artifact"):
            delegator.execute(
                "prompt",
                "opencode",
                artifact_path=artifact,
                phase_kind="spec",
            )

    assert artifact.read_text(encoding="utf-8") == broken
    assert delegator.last_artifact_path is None


# --- T-4: PhaseRunner validates owned artifacts before transitions (AC-4) --


def test_phase_runner_accepts_valid_owned_goldfish_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _write(
        tmp_path / "specs" / "US-001.spec.md",
        make_spec(us_id="US-001", spec_version="0.3.0", status="draft"),
    )
    report = make_report(
        spec_id="US-001",
        spec_version="0.3.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )
    artifact = tmp_path / "specs" / "US-001.audit.1.md"
    process = Mock()
    process.pid = 4242
    process.poll.return_value = 0
    process.returncode = 0
    process.wait.return_value = 0

    def communicate(input=None, timeout=None):
        _write(artifact, report)
        return "raw transcript", ""

    process.communicate.side_effect = communicate
    output = StringIO()
    runner = _runner(tmp_path, monkeypatch, output)

    with (
        patch("poseidon.delegator.shutil.which", return_value="opencode"),
        patch("poseidon.delegator.subprocess.Popen", return_value=process),
    ):
        result = runner.run("1b", str(spec), executor="opencode")

    assert result == report
    assert "status: audited" in spec.read_text(encoding="utf-8")
    assert "goldfish_audit: specs/US-001.audit.1.md" in spec.read_text(encoding="utf-8")
    assert "Kept the artifact written by opencode" in output.getvalue()


def test_phase_runner_rejects_owned_goldfish_failing_full_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _write(
        tmp_path / "specs" / "US-001.spec.md",
        make_spec(us_id="US-001", spec_version="0.3.0", status="draft"),
    )
    spec_before = spec.read_bytes()
    report = make_report(
        spec_id="US-999",
        spec_version="0.3.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )
    artifact = _write(tmp_path / "specs" / "US-001.audit.1.md", report)
    herdr = Mock()
    herdr.execute.return_value = report
    herdr.last_artifact_path = artifact
    output = StringIO()
    monkeypatch.chdir(tmp_path)
    runner = PhaseRunner(herdr_delegator=herdr, console=_console(output))

    with pytest.raises(
        ArtifactValidationError, match="^artifact invalid: spec_id mismatch$"
    ):
        runner.run("1b", str(spec), "modelo", executor="herdr")

    assert spec.read_bytes() == spec_before
    assert artifact.read_text(encoding="utf-8") == report
    assert "Saved to" not in output.getvalue()
    assert runner._last_artifact_path is None


def test_phase_runner_rejects_owned_invalid_drift_without_transition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _write(
        tmp_path / "specs" / "US-001.spec.md",
        make_spec(
            us_id="US-001",
            spec_version="0.3.0",
            status="implemented",
            goldfish_audit="specs/US-001.audit.1.md",
        ),
    )
    write_audit_report(
        tmp_path / "specs" / "US-001.audit.1.md",
        spec_id="US-001",
        spec_version="0.3.0",
        audit_round=1,
    )
    spec_before = spec.read_bytes()
    invalid_report = "---\neffective_verdict: maybe\n---\n# Drift\n"
    artifact = tmp_path / "specs" / "US-001.drift.1.md"
    herdr = Mock()
    herdr.execute.return_value = invalid_report
    herdr.last_artifact_path = artifact
    monkeypatch.chdir(tmp_path)
    runner = PhaseRunner(
        herdr_delegator=herdr, console=_console(StringIO())
    )

    with pytest.raises(ArtifactValidationError, match="artifact invalid:"):
        runner.run("4", str(spec), "modelo", executor="herdr")

    assert spec.read_bytes() == spec_before
    assert not artifact.exists()


def test_phase_runner_api_goldfish_invalid_full_report_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _write(
        tmp_path / "specs" / "US-001.spec.md",
        make_spec(us_id="US-001", spec_version="0.3.0", status="draft"),
    )
    report = make_report(
        spec_id="US-999",
        spec_version="0.3.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )
    output = StringIO()
    runner = _runner(tmp_path, monkeypatch, output)

    with patch(
        "poseidon.core.litellm.completion", return_value=_response(report)
    ):
        with pytest.raises(
            ArtifactValidationError, match="^artifact invalid: spec_id mismatch$"
        ):
            runner.run("1b", str(spec), "modelo")

    assert not (tmp_path / "specs" / "US-001.audit.1.md").exists()
    assert "status: draft" in spec.read_text(encoding="utf-8")


def test_phase_runner_api_odd_observation_still_saves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _write(
        tmp_path / "specs" / "US-001.spec.md",
        make_spec(
            us_id="US-001",
            spec_version="0.3.0",
            status="implemented",
            goldfish_audit="specs/US-001.audit.1.md",
        ),
    )
    write_audit_report(
        tmp_path / "specs" / "US-001.audit.1.md",
        spec_id="US-001",
        spec_version="0.3.0",
        audit_round=1,
    )
    runner = _runner(tmp_path, monkeypatch, StringIO())

    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response("Observation without frontmatter."),
    ):
        runner.run("3", str(spec), "modelo")

    assert (tmp_path / "specs" / "US-001.observation.md").is_file()


# --- T-5: prompt frontmatter contracts (AC-5) -------------------------------


@pytest.mark.parametrize(
    ("phase_kind", "required_line"),
    [
        ("spec", "status: draft"),
        ("goldfish", "audit: goldfish"),
        (
            "drift",
            "effective_verdict: <no-drift | drifted | drifted-accepted | observation-blocked>",
        ),
    ],
)
def test_artifact_ownership_prompt_includes_contract(
    phase_kind: str, required_line: str
) -> None:
    content = _build_user_content(
        artifact_path=Path("specs/US-002.out.md"), phase_kind=phase_kind
    )
    assert "--- POSEIDON ARTIFACT OWNERSHIP ---" in content
    assert "Your artifact must begin with YAML frontmatter containing at least:" in content
    assert required_line in content
    assert "Use exactly these field names; Poseidon validates them." in content


@pytest.mark.parametrize("phase_kind", ["spec", "goldfish", "drift"])
def test_api_prompt_emits_contract_block_before_graph_and_spec(
    phase_kind: str,
) -> None:
    content = _build_user_content(
        phase_kind=phase_kind,
        specification="---\n# spec\n",
        graph_context="core -> cli",
    )
    assert "--- POSEIDON FRONTMATTER CONTRACT ---" in content
    assert (
        "Your response must begin with YAML frontmatter containing at least:"
        in content
    )
    assert "Use exactly these field names; Poseidon validates them." in content
    contract_index = content.index("POSEIDON FRONTMATTER CONTRACT")
    assert contract_index < content.index("CODE GRAPH START")
    assert contract_index < content.index("SPECIFICATION START")


def test_api_goldfish_prompt_lists_full_report_contract_and_ownership() -> None:
    content = _build_user_content(phase_kind="goldfish")
    expected_lines = (
        "audit: goldfish",
        "version: <non-empty string>",
        "spec_id: <spec us_id>",
        "spec_version_audited: <spec spec_version>",
        "verdict: audited | rejected",
        "effective_verdict: audited | rejected",
        "findings_blocking: <non-negative int>",
        "findings_warning: <non-negative int>",
        "findings_info: <non-negative int>",
        "audited_at: <YYYY-MM-DD>",
        "audited_by: 02-egm-goldfish-audit",
        "audit_round: <N>",
        ".meta-skills/02-egm-goldfish-audit.md",
        "--- POSEIDON SPEC OWNERSHIP ---",
        "Do not change 'status', 'goldfish_audit', or 'drift_report'",
        "Poseidon will apply the state transition itself.",
    )
    for line in expected_lines:
        assert line in content


def test_api_spec_prompt_has_contract_without_ownership_block() -> None:
    content = _build_user_content(phase_kind="spec")
    assert "status: draft" in content
    assert "goldfish_audit: pending" in content
    assert "drift_report: pending" in content
    assert "--- POSEIDON SPEC OWNERSHIP ---" not in content


def test_api_odd_prompt_has_ownership_but_no_contract_block() -> None:
    content = _build_user_content(phase_kind="odd")
    assert "--- POSEIDON SPEC OWNERSHIP ---" in content
    assert "--- POSEIDON FRONTMATTER CONTRACT ---" not in content


def test_tdd_prompt_block_is_unchanged() -> None:
    content = _build_user_content(
        phase_kind="tdd", preserve_spec_state=True, artifact_path=None
    )
    assert "--- POSEIDON SPEC OWNERSHIP ---" in content
    assert "phase: tdd" in content
    assert "test_plan: <non-empty string>" in content
    assert "--- POSEIDON FRONTMATTER CONTRACT ---" not in content
