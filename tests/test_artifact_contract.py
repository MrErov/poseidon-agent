"""US-019: artifact integrity for the API executor — TDD seed."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec, write_audit_report
from typer.testing import CliRunner

from poseidon import utils
from poseidon.artifact_contract import validate_api_artifact
from poseidon.core import PhaseRunner
from poseidon.exceptions import ArtifactValidationError, CompletionError
from poseidon.main import app
from poseidon.types import _split_frontmatter

_PHASE_FILENAMES = {
    "1a": "01-sdd-spec-writer.md",
    "1b": "02-egm-goldfish-audit.md",
    "2": "03-tdd-cycle.md",
    "3": "04-odd-vertical-slice.md",
    "4": "05-drift-control.md",
}

VALID_SPEC = (
    "---\n"
    "status: draft\n"
    "goldfish_audit: pending\n"
    "drift_report: pending\n"
    "---\n"
    "# US-019\n\nBody.\n"
)
DRAFT_SPEC = VALID_SPEC
AUDITED_SPEC = (
    "---\n"
    "us_id: US-019\n"
    "spec_version: 0.3.0\n"
    "status: audited\n"
    "goldfish_audit: specs/US-019.audit.1.md\n"
    "drift_report: pending\n"
    "---\n"
    "# US-019\n"
)
IMPLEMENTED_SPEC = (
    "---\n"
    "us_id: US-019\n"
    "spec_version: 0.3.0\n"
    "status: implemented\n"
    "goldfish_audit: specs/US-019.audit.1.md\n"
    "drift_report: pending\n"
    "---\n"
    "# US-019\n"
)
AUDITED_REPORT = make_report(spec_id="US-019", audit_round=1)
REJECTED_REPORT = make_report(
    spec_id="US-019", audit_round=1, verdict="rejected"
)
GF_DRAFT_SPEC = make_spec(us_id="US-019", status="draft")
GF_AUDITED_SPEC = make_spec(
    us_id="US-019",
    status="audited",
    goldfish_audit="specs/US-019.audit.1.md",
)
NO_DRIFT_REPORT = "---\neffective_verdict: no-drift\n---\n# Drift\n"
DRIFTED_REPORT = "---\neffective_verdict: drifted\n---\n# Drift\n"


@pytest.fixture(autouse=True)
def _reset_observability(monkeypatch: pytest.MonkeyPatch):
    for name in (
        "POSEIDON_LOG_JSON",
        "POSEIDON_OTLP_ENDPOINT",
        "POSEIDON_OTLP_METRICS_ENDPOINT",
        "TRACEPARENT",
    ):
        monkeypatch.delenv(name, raising=False)
    utils._LOG_FILE = None
    utils.clear_run_context()
    yield
    utils.clear_run_context()
    utils._LOG_FILE = None


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _console(output: StringIO) -> Console:
    return Console(file=output, force_terminal=False, color_system=None, width=120)


def _phase_file(tmp_path: Path, phase: str) -> None:
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir(exist_ok=True)
    (skills_dir / _PHASE_FILENAMES[phase]).write_text(
        "Instrucciones inmutables de la fase.", encoding="utf-8"
    )


def _runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    return PhaseRunner(console=_console(StringIO()))


def _spec(tmp_path: Path, content: str) -> Path:
    spec = tmp_path / "specs" / "US-019.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(content, encoding="utf-8")
    return spec


def _run(runner: PhaseRunner, phase: str, spec: Path, content: str) -> str:
    with patch(
        "poseidon.core.litellm.completion", return_value=_response(content)
    ):
        return runner.run(phase, str(spec), "modelo")


def _frontmatter(path: Path) -> dict:
    parts = _split_frontmatter(path.read_text(encoding="utf-8"))
    assert parts is not None
    return yaml.safe_load(parts[1])


# --- T-1: validator unit rules (AC-1) ---------------------------------------


@pytest.mark.parametrize("content", ["", "   ", "\n\t \n"])
def test_validator_rejects_empty(content: str) -> None:
    with pytest.raises(ArtifactValidationError, match="^empty response$"):
        validate_api_artifact("spec", content)


@pytest.mark.parametrize(
    "content",
    [
        '{"tool": "read", "args": {"path": "a.md"}}',
        '{\n  "tool": "write",\n  "args": {"content": "---\\n"}\n}',
        '{"tool": "read"}\n{"tool": "glob"}',
        'Voy a leer el archivo:\n{"tool": "read", "args": {"path": "a.md"}}',
    ],
)
def test_validator_rejects_tool_call_envelopes(content: str) -> None:
    with pytest.raises(ArtifactValidationError, match="^tool-call envelope$"):
        validate_api_artifact("goldfish", content)


@pytest.mark.parametrize(
    "content",
    [
        "# Spec sin frontmatter",
        "[1, 2, 3]",
        '"solo un string JSON"',
        '{"path": "a.md"}',
        'llamada {"tool": "read"} embebida',
        "---\nstatus: draft\n",
    ],
)
def test_validator_rejects_missing_frontmatter(content: str) -> None:
    with pytest.raises(ArtifactValidationError, match="^missing frontmatter$"):
        validate_api_artifact("spec", content)


@pytest.mark.parametrize(
    "content",
    [
        "---\nstatus: [unclosed\n---\nbody\n",
        "---\n- a\n- b\n---\nbody\n",
        "---\nsolo texto\n---\nbody\n",
    ],
)
def test_validator_rejects_invalid_frontmatter(content: str) -> None:
    with pytest.raises(ArtifactValidationError, match="^invalid frontmatter$"):
        validate_api_artifact("spec", content)


@pytest.mark.parametrize(
    "body",
    [
        "goldfish_audit: pending\ndrift_report: pending",
        "status: 1\ngoldfish_audit: pending\ndrift_report: pending",
    ],
)
def test_validator_spec_missing_status(body: str) -> None:
    with pytest.raises(ArtifactValidationError, match="^missing status$"):
        validate_api_artifact("spec", f"---\n{body}\n---\n# S\n")


@pytest.mark.parametrize("status", ["audited", "Draft", "certified"])
def test_validator_spec_status_must_be_draft(status: str) -> None:
    content = (
        f"---\nstatus: {status}\ngoldfish_audit: pending\n"
        "drift_report: pending\n---\n# S\n"
    )
    with pytest.raises(ArtifactValidationError, match="^spec status must be draft$"):
        validate_api_artifact("spec", content)


@pytest.mark.parametrize(
    "body",
    [
        "status: draft\ndrift_report: pending",
        "status: draft\ngoldfish_audit: pending",
        "status: draft\ngoldfish_audit: specs/old.audit.1.md\ndrift_report: pending",
        "status: draft\ngoldfish_audit: pending\ndrift_report: specs/old.drift.1.md",
        "status: draft\ngoldfish_audit: Pending\ndrift_report: pending",
        "status: draft\ngoldfish_audit: null\ndrift_report: pending",
    ],
)
def test_validator_spec_invalid_reset_metadata(body: str) -> None:
    with pytest.raises(ArtifactValidationError, match="^invalid reset metadata$"):
        validate_api_artifact("spec", f"---\n{body}\n---\n# S\n")


@pytest.mark.parametrize(
    "body",
    [
        "audit: goldfish",
        'effective_verdict: ""',
        "effective_verdict: 5",
        'effective_verdict: "  "',
    ],
)
def test_validator_goldfish_missing_verdict(body: str) -> None:
    with pytest.raises(ArtifactValidationError, match="^missing verdict$"):
        validate_api_artifact("goldfish", f"---\n{body}\n---\n# A\n")


@pytest.mark.parametrize(
    ("phase_kind", "body", "value"),
    [
        ("goldfish", "effective_verdict: maybe", "maybe"),
        ("goldfish", "verdict: approved", "approved"),
        ("drift", "effective_verdict: audited", "audited"),
        ("goldfish", "effective_verdict: maybe\nverdict: audited", "maybe"),
    ],
)
def test_validator_invalid_verdict(phase_kind: str, body: str, value: str) -> None:
    with pytest.raises(
        ArtifactValidationError, match=f"^invalid verdict: {value}$"
    ):
        validate_api_artifact(phase_kind, f"---\n{body}\n---\n# R\n")


@pytest.mark.parametrize(
    ("phase_kind", "content"),
    [
        ("spec", VALID_SPEC),
        ("goldfish", AUDITED_REPORT),
        ("goldfish", REJECTED_REPORT),
        ("goldfish", "---\neffective_verdict: AUDITED\n---\n# A\n"),
        ("goldfish", '---\neffective_verdict: ""\nverdict: audited\n---\n# A\n'),
        ("goldfish", "---\neffective_verdict: 5\nverdict: rejected\n---\n# A\n"),
        ("drift", NO_DRIFT_REPORT),
        ("drift", DRIFTED_REPORT),
        ("drift", "---\neffective_verdict: drifted-accepted\n---\n# D\n"),
        ("drift", "---\neffective_verdict: No-Drift\n---\n# D\n"),
        (
            "goldfish",
            "---\neffective_verdict: audited\naudit_round: no-es-numero\n"
            "findings_blocking: muchos\n---\n# A\n\nCuerpo libre.\n",
        ),
        (
            "goldfish",
            "---\neffective_verdict: audited\n---\n"
            '# A\n\n```json\n{"tool": "read"}\n```\n',
        ),
    ],
)
def test_validator_accepts_valid_artifacts(phase_kind: str, content: str) -> None:
    assert validate_api_artifact(phase_kind, content) is None


@pytest.mark.parametrize("phase_kind", ["odd", "2", "context", "unknown"])
def test_validator_passes_through_other_phase_kinds(phase_kind: str) -> None:
    assert validate_api_artifact(phase_kind, "") is None
    assert validate_api_artifact(phase_kind, '{"tool": "read"}') is None


# --- T-2: phase 1a integration (AC-2, AC-5) ---------------------------------


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        ('{"tool": "read", "args": {"path": "a.md"}}', "tool-call envelope"),
        ("# Spec sin frontmatter", "missing frontmatter"),
        (
            "---\nstatus: audited\ngoldfish_audit: pending\n"
            "drift_report: pending\n---\n# S\n",
            "spec status must be draft",
        ),
        (
            "---\nstatus: draft\ngoldfish_audit: specs/old.md\n"
            "drift_report: pending\n---\n# S\n",
            "invalid reset metadata",
        ),
        ("---\nstatus: draft\ndrift_report: pending\n---\n# S\n", "invalid reset metadata"),
    ],
)
def test_phase_1a_invalid_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str, detail: str
) -> None:
    _phase_file(tmp_path, "1a")
    spec = tmp_path / "specs" / "US-019.spec.md"
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError) as excinfo:
        _run(runner, "1a", spec, content)

    assert str(excinfo.value) == f"artifact invalid: {detail}"
    assert not spec.exists()
    assert not list((tmp_path / "specs").glob("*")) if (tmp_path / "specs").exists() else True


def test_phase_1a_empty_response_keeps_completion_error_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1a")
    spec = tmp_path / "specs" / "US-019.spec.md"
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(CompletionError, match="Empty response"):
        _run(runner, "1a", spec, "   ")

    assert not spec.exists()


def test_save_artifact_empty_content_raises_validation_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = tmp_path / "specs" / "US-019.spec.md"
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(
        ArtifactValidationError, match="^artifact invalid: empty response$"
    ):
        runner._save_artifact("spec", "   ", spec, None)

    assert not spec.exists()


def test_phase_1a_invalid_leaves_existing_spec_byte_identical(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1a")
    spec = _spec(tmp_path, IMPLEMENTED_SPEC)
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError):
        _run(runner, "1a", spec, '{"tool": "write", "args": {"content": "x"}}')

    assert spec.read_bytes() == before
    assert _frontmatter(spec)["status"] == "implemented"


def test_phase_1a_invalid_cli_error_and_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1a")
    monkeypatch.chdir(tmp_path)

    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response('{"tool": "read", "args": {"path": "a.md"}}'),
    ):
        result = CliRunner().invoke(
            app, ["run", "--phase", "1a", "--spec", "specs/US-019.spec.md"]
        )

    assert result.exit_code == 1
    assert "Error: artifact invalid: tool-call envelope" in result.stderr
    assert not (tmp_path / "specs" / "US-019.spec.md").exists()


def test_phase_1a_invalid_manifest_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1a")
    spec = tmp_path / "specs" / "US-019.spec.md"
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError):
        _run(runner, "1a", spec, "# Sin frontmatter")

    manifests = list((tmp_path / ".poseidon" / "evidence").glob("*.json"))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "ArtifactValidationError"
    assert manifest["artifact_path"] is None
    assert manifest["artifact_hash"] is None


def test_phase_1a_valid_resets_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1a")
    spec = _spec(
        tmp_path,
        IMPLEMENTED_SPEC.replace("drift_report: pending", "drift_report: specs/old.md"),
    )
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "1a", spec, VALID_SPEC)

    assert spec.read_text(encoding="utf-8") == VALID_SPEC
    frontmatter = _frontmatter(spec)
    assert frontmatter["status"] == "draft"
    assert frontmatter["goldfish_audit"] == "pending"
    assert frontmatter["drift_report"] == "pending"


@pytest.mark.parametrize("info", ["", "md", "markdown"])
def test_phase_1a_valid_fenced_spec_saves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, info: str
) -> None:
    _phase_file(tmp_path, "1a")
    spec = tmp_path / "specs" / "US-019.spec.md"
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "1a", spec, f"```{info}\n{VALID_SPEC}\n```\n")

    assert spec.read_text(encoding="utf-8") == VALID_SPEC


@pytest.mark.parametrize("info", ["yaml", "markdown content"])
def test_phase_1a_unrecognized_fence_info_is_not_stripped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, info: str
) -> None:
    _phase_file(tmp_path, "1a")
    spec = tmp_path / "specs" / "US-019.spec.md"
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError) as excinfo:
        _run(runner, "1a", spec, f"```{info}\n{VALID_SPEC}\n```\n")

    assert str(excinfo.value) == "artifact invalid: missing frontmatter"
    assert not spec.exists()


# --- T-3: phase 1b integration (AC-3) ---------------------------------------


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        ("---\naudit: goldfish\n---\n# A\n", "missing verdict"),
        (
            '{"tool": "write", "args": {"path": "specs/US-019.audit.1.md", '
            '"content": "---\\neffective_verdict: audited\\n---\\n"}}',
            "tool-call envelope",
        ),
    ],
)
def test_phase_1b_invalid_writes_no_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str, detail: str
) -> None:
    _phase_file(tmp_path, "1b")
    spec = _spec(tmp_path, GF_DRAFT_SPEC)
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError) as excinfo:
        _run(runner, "1b", spec, content)

    assert str(excinfo.value) == f"artifact invalid: {detail}"
    assert spec.read_bytes() == before
    assert not list(spec.parent.glob("*.audit.*.md"))


def test_phase_1b_valid_audited_transitions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1b")
    spec = _spec(tmp_path, GF_DRAFT_SPEC)
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "1b", spec, AUDITED_REPORT)

    frontmatter = _frontmatter(spec)
    assert frontmatter["status"] == "audited"
    assert frontmatter["goldfish_audit"] == "specs/US-019.audit.1.md"
    assert (spec.parent / "US-019.audit.1.md").exists()


def test_phase_1b_reaudit_sets_audited_and_numbers_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1b")
    spec = _spec(tmp_path, GF_AUDITED_SPEC)
    (spec.parent / "US-019.audit.1.md").write_text(AUDITED_REPORT, encoding="utf-8")
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "1b", spec, make_report(spec_id="US-019", audit_round=2))

    frontmatter = _frontmatter(spec)
    assert frontmatter["status"] == "audited"
    assert frontmatter["goldfish_audit"] == "specs/US-019.audit.2.md"
    assert (spec.parent / "US-019.audit.2.md").exists()


def test_phase_1b_valid_rejected_keeps_draft_and_records_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1b")
    spec = _spec(tmp_path, GF_DRAFT_SPEC)
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "1b", spec, REJECTED_REPORT)

    frontmatter = _frontmatter(spec)
    assert frontmatter["status"] == "draft"
    assert frontmatter["goldfish_audit"] == "specs/US-019.audit.1.md"


def test_phase_1b_valid_rejected_keeps_audited_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1b")
    spec = _spec(tmp_path, GF_AUDITED_SPEC)
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "1b", spec, REJECTED_REPORT)

    assert _frontmatter(spec)["status"] == "audited"


def test_phase_1b_effective_verdict_mismatch_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1b")
    spec = _spec(tmp_path, GF_DRAFT_SPEC)
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)
    report = make_report(
        spec_id="US-019",
        audit_round=1,
        verdict="audited",
        effective_verdict="rejected",
    )

    with pytest.raises(ArtifactValidationError) as excinfo:
        _run(runner, "1b", spec, report)

    assert str(excinfo.value) == "artifact invalid: incoherent effective_verdict"
    assert spec.read_bytes() == before
    assert not list(spec.parent.glob("*.audit.*.md"))


def test_phase_1b_effective_audited_overrides_verdict_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "1b")
    spec = _spec(tmp_path, GF_DRAFT_SPEC)
    runner = _runner(tmp_path, monkeypatch)
    report = make_report(
        spec_id="US-019",
        audit_round=1,
        verdict="rejected",
        effective_verdict="audited",
        blocking=1,
    )

    _run(runner, "1b", spec, report)

    assert _frontmatter(spec)["status"] == "audited"


# --- T-4: drift integration (AC-4) ------------------------------------------


def test_drift_invalid_verdict_writes_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "4")
    spec = _spec(tmp_path, IMPLEMENTED_SPEC)
    write_audit_report(
        spec.parent / "US-019.audit.1.md",
        spec_id="US-019",
        spec_version="0.3.0",
        audit_round=1,
    )
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError) as excinfo:
        _run(runner, "4", spec, "---\neffective_verdict: maybe\n---\n# D\n")

    assert str(excinfo.value) == "artifact invalid: invalid verdict: maybe"
    assert spec.read_bytes() == before
    assert not list(spec.parent.glob("*.drift.*.md"))


def test_drift_valid_drifted_saves_without_certifying(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "4")
    spec = _spec(tmp_path, IMPLEMENTED_SPEC)
    write_audit_report(
        spec.parent / "US-019.audit.1.md",
        spec_id="US-019",
        spec_version="0.3.0",
        audit_round=1,
    )
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "4", spec, DRIFTED_REPORT)

    assert (spec.parent / "US-019.drift.1.md").exists()
    frontmatter = _frontmatter(spec)
    assert frontmatter["status"] == "implemented"
    assert frontmatter["drift_report"] == "pending"


@pytest.mark.parametrize("verdict", ["no-drift", "drifted-accepted"])
def test_drift_valid_certifies_and_records_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verdict: str
) -> None:
    _phase_file(tmp_path, "4")
    spec = _spec(tmp_path, IMPLEMENTED_SPEC)
    write_audit_report(
        spec.parent / "US-019.audit.1.md",
        spec_id="US-019",
        spec_version="0.3.0",
        audit_round=1,
    )
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "4", spec, f"---\neffective_verdict: {verdict}\n---\n# D\n")

    frontmatter = _frontmatter(spec)
    assert frontmatter["status"] == "certified"
    assert frontmatter["drift_report"] == "specs/US-019.drift.1.md"
    assert (spec.parent / "US-019.drift.1.md").exists()


# --- T-5: odd and phase 2 unchanged (AC-5) ----------------------------------


def test_odd_plain_observation_still_saves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "3")
    spec = _spec(tmp_path, IMPLEMENTED_SPEC)
    write_audit_report(
        spec.parent / "US-019.audit.1.md",
        spec_id="US-019",
        spec_version="0.3.0",
        audit_round=1,
    )
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "3", spec, "Observación sin frontmatter.")

    assert (spec.parent / "US-019.observation.md").exists()
    assert _frontmatter(spec)["status"] == "implemented"


def test_phase_2_valid_evidence_marks_implemented(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path, "2")
    spec = _spec(tmp_path, AUDITED_SPEC)
    write_audit_report(
        spec.parent / "US-019.audit.1.md",
        spec_id="US-019",
        spec_version="0.3.0",
        audit_round=1,
    )
    runner = _runner(tmp_path, monkeypatch)
    evidence = (
        "---\n"
        "phase: tdd\n"
        "test_plan: Verify Phase 2 evidence gate\n"
        "tests:\n"
        "  - name: test_phase_2_valid_evidence_marks_implemented\n"
        "    path: tests/test_artifact_contract.py\n"
        "passed: true\n"
        'timestamp: "2026-12-16T10:00:00Z"\n'
        "---\n"
        "# TDD evidence\n"
    )

    _run(runner, "2", spec, evidence)

    assert _frontmatter(spec)["status"] == "implemented"
    assert (spec.parent / "US-019.tdd.1.md").read_text(encoding="utf-8") == evidence
