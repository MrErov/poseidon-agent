"""US-031: Phase 2 audit evidence gate (TDD seed)."""

from __future__ import annotations

import inspect
from datetime import date
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import make_report, write_audit_report
from typer.testing import CliRunner

from poseidon.core import PhaseRunner
from poseidon.exceptions import ArtifactValidationError, GateError
from poseidon.goldfish_contract import validate_goldfish_report
from poseidon.main import app
from poseidon.spec_state_machine import SpecStateMachine, verify_audit_evidence
from poseidon.types import _ALLOWED_GATE_STATUSES, SpecStatus

TODAY = date(2026, 12, 17)
STALE_DATE = "2026-12-16"
PREFIX = "GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: "


def _spec_document(
    *,
    status: str = "audited",
    us_id: str = "US-031",
    spec_version: str = "0.1.0",
    goldfish_audit: str = "specs/US-031.audit.1.md",
    drop: tuple[str, ...] = (),
) -> str:
    data: dict[str, object] = {
        "us_id": us_id,
        "spec_version": spec_version,
        "status": status,
        "goldfish_audit": goldfish_audit,
        "drift_report": "pending",
    }
    for key in drop:
        data.pop(key, None)
    return "---\n" + yaml.safe_dump(data, sort_keys=False) + "---\n# US-031\n"


def _write_spec(root: Path, **kwargs: object) -> Path:
    spec = root / "specs" / "US-031.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(_spec_document(**kwargs), encoding="utf-8")
    return spec


def _setup_skill(root: Path) -> None:
    skill = root / ".meta-skills" / "03-tdd-cycle.md"
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text("Phase instructions.\n", encoding="utf-8")


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _tdd_content() -> str:
    return (
        "---\n"
        "phase: tdd\n"
        'test_plan: "Execute US-031 T-1..T-6 tests-first"\n'
        "tests:\n"
        "  - name: T-1 audit evidence gate\n"
        "    path: tests/test_audit_evidence_gate.py\n"
        "passed: true\n"
        'timestamp: "2026-12-22T10:00:00Z"\n'
        "---\n\n# TDD: US-031\n"
    )


def _console(output: StringIO | None = None) -> Console:
    return Console(
        file=output or StringIO(),
        force_terminal=False,
        color_system=None,
        width=120,
    )


def _assert_gate_error(exc: pytest.ExceptionInfo[GateError], detail: str) -> None:
    assert str(exc.value) == PREFIX + detail


# T-1: historical mode of validate_goldfish_report
def test_t1_historical_mode_skips_only_stale_audited_at() -> None:
    stale = make_report(
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
    )
    with pytest.raises(ArtifactValidationError) as exc:
        validate_goldfish_report(
            stale,
            spec_id="US-031",
            spec_version="0.1.0",
            audit_round=1,
            today=TODAY,
        )
    assert str(exc.value) == "stale audited_at"

    validate_goldfish_report(
        stale,
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        today=TODAY,
        historical=True,
    )

    current = make_report(
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=TODAY.isoformat(),
    )
    validate_goldfish_report(
        current,
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        today=TODAY,
    )


@pytest.mark.parametrize("audited_at", ["not-a-date", "2026-13-40", "2026-1-1"])
def test_t1_historical_rejects_malformed_audited_at(audited_at: str) -> None:
    report = make_report(
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=audited_at,
    )
    with pytest.raises(ArtifactValidationError) as exc:
        validate_goldfish_report(
            report,
            spec_id="US-031",
            spec_version="0.1.0",
            audit_round=1,
            today=TODAY,
            historical=True,
        )
    assert str(exc.value) == "invalid audited_at"


def test_t1_historical_rejects_absent_audited_at() -> None:
    report = make_report(
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
    )
    without_date = "\n".join(
        line
        for line in report.splitlines()
        if not line.startswith("audited_at:")
    )
    with pytest.raises(ArtifactValidationError) as exc:
        validate_goldfish_report(
            without_date,
            spec_id="US-031",
            spec_version="0.1.0",
            audit_round=1,
            today=TODAY,
            historical=True,
        )
    assert str(exc.value) == "invalid audited_at"


def test_t1_historical_still_enforces_other_checks() -> None:
    stale = make_report(
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
    )
    cases = (
        (stale.replace("audit: goldfish", "audit: nope"), "audit marker"),
        (
            make_report(
                spec_id="US-999",
                spec_version="0.1.0",
                audit_round=1,
                audited_at=STALE_DATE,
            ),
            "spec_id mismatch",
        ),
        (
            make_report(
                spec_id="US-031",
                spec_version="9.9.9",
                audit_round=1,
                audited_at=STALE_DATE,
            ),
            "spec_version mismatch",
        ),
        (
            make_report(
                spec_id="US-031",
                spec_version="0.1.0",
                audit_round=2,
                audited_at=STALE_DATE,
            ),
            "incoherent audit_round",
        ),
    )
    for report, detail in cases:
        with pytest.raises(ArtifactValidationError) as exc:
            validate_goldfish_report(
                report,
                spec_id="US-031",
                spec_version="0.1.0",
                audit_round=1,
                today=TODAY,
                historical=True,
            )
        assert str(exc.value) == detail


def test_t1_today_remains_required_keyword_only() -> None:
    report = make_report(
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=TODAY.isoformat(),
    )
    with pytest.raises(TypeError):
        validate_goldfish_report(  # type: ignore[call-arg]
            report,
            spec_id="US-031",
            spec_version="0.1.0",
            audit_round=1,
        )


# T-2: verify_audit_evidence core contract and GateError details
def test_t2_verify_audit_evidence_accepts_valid_historical_report(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    spec = _write_spec(root)
    report = write_audit_report(
        root / "specs" / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
    )
    before = {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }

    assert verify_audit_evidence(spec, root=root, today=TODAY) is None
    after = {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }
    assert after == before
    assert report.read_bytes() == before[Path("specs/US-031.audit.1.md")]


def test_t2_verify_audit_evidence_defaults_root_and_today(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    spec = _write_spec(root)
    write_audit_report(
        root / "specs" / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )

    assert verify_audit_evidence(spec) is None
    with pytest.raises(TypeError):
        verify_audit_evidence(spec, root)  # type: ignore[misc]


@pytest.mark.parametrize(
    "document",
    [
        _spec_document(drop=("us_id",)),
        _spec_document(drop=("spec_version",)),
        _spec_document(drop=("goldfish_audit",)),
        _spec_document(us_id="   "),
        _spec_document(spec_version=""),
        _spec_document(goldfish_audit=" "),
        "no frontmatter here\n",
        "---\nus_id: [unterminated\n---\n# US-031\n",
        "---\n- just\n- a list\n---\n# US-031\n",
    ],
)
def test_t2_verify_audit_evidence_rejects_invalid_spec_metadata(
    tmp_path: Path, document: str
) -> None:
    root = tmp_path.resolve()
    spec = root / "specs" / "US-031.spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(document, encoding="utf-8")
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, "invalid spec metadata")


def test_t2_verify_audit_evidence_rejects_missing_spec_file(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(root / "specs" / "missing.spec.md", root=root)
    _assert_gate_error(exc, "invalid spec metadata")


@pytest.mark.parametrize("kind", ["missing", "directory"])
def test_t2_verify_audit_evidence_requires_regular_file(
    tmp_path: Path, kind: str
) -> None:
    root = tmp_path.resolve()
    spec = _write_spec(root)
    report_path = root / "specs" / "US-031.audit.1.md"
    if kind == "directory":
        report_path.mkdir(parents=True)
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, "goldfish audit report not found")


@pytest.mark.parametrize(
    ("filename", "report_round"),
    [
        ("US-031.audit.0.md", 1),
        ("US-031.drift.1.md", 1),
        ("US-031-report.md", 1),
    ],
)
def test_t2_verify_audit_evidence_rejects_invalid_audit_round(
    tmp_path: Path, filename: str, report_round: int
) -> None:
    root = tmp_path.resolve()
    spec = _write_spec(root, goldfish_audit=f"specs/{filename}")
    write_audit_report(
        root / "specs" / filename,
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=report_round,
        audited_at=STALE_DATE,
    )
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, "invalid audit_round")


def test_t2_verify_audit_evidence_rejects_effective_rejected(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    spec = _write_spec(root)
    write_audit_report(
        root / "specs" / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
        verdict="rejected",
        effective_verdict="rejected",
        blocking=1,
    )
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, "effective_verdict is not audited")


def test_t2_verify_audit_evidence_accepts_rejected_overridden_to_audited(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    spec = _write_spec(root)
    write_audit_report(
        root / "specs" / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
        verdict="rejected",
        effective_verdict="audited",
        blocking=1,
    )
    assert verify_audit_evidence(spec, root=root, today=TODAY) is None


@pytest.mark.parametrize(
    ("spec_id", "spec_version", "report_round", "detail"),
    [
        ("US-999", "0.1.0", 1, "spec_id mismatch"),
        ("US-031", "9.9.9", 1, "spec_version mismatch"),
        ("US-031", "0.1.0", 1, "incoherent audit_round"),
    ],
)
def test_t2_verify_audit_evidence_passes_through_validator_detail(
    tmp_path: Path,
    spec_id: str,
    spec_version: str,
    report_round: int,
    detail: str,
) -> None:
    root = tmp_path.resolve()
    filename = "US-031.audit.2.md" if detail == "incoherent audit_round" else (
        "US-031.audit.1.md"
    )
    spec = _write_spec(root, goldfish_audit=f"specs/{filename}")
    write_audit_report(
        root / "specs" / filename,
        spec_id=spec_id,
        spec_version=spec_version,
        audit_round=report_round,
        audited_at=STALE_DATE,
    )
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, detail)


def test_t2_verify_audit_evidence_passes_through_invalid_frontmatter(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    spec = _write_spec(root)
    (root / "specs" / "US-031.audit.1.md").write_text(
        "not a goldfish report\n", encoding="utf-8"
    )
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, "invalid frontmatter")


# T-3: unsafe paths and symlink escapes
@pytest.mark.parametrize(
    "unsafe_path",
    [
        "specs\\US-031.audit.1.md",
        "/specs/US-031.audit.1.md",
        "C:/specs/US-031.audit.1.md",
        "specs//US-031.audit.1.md",
        "specs/./US-031.audit.1.md",
        "specs/../specs/US-031.audit.1.md",
    ],
)
def test_t3_verify_audit_evidence_rejects_unsafe_paths(
    tmp_path: Path, unsafe_path: str
) -> None:
    root = tmp_path.resolve()
    spec = _write_spec(root, goldfish_audit=unsafe_path)
    write_audit_report(
        root / "specs" / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
    )
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, "invalid goldfish_audit path")


def test_t3_verify_audit_evidence_rejects_symlink_escape(
    tmp_path: Path,
) -> None:
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    outside_report = write_audit_report(
        outside / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=STALE_DATE,
    )
    link = root / "specs" / "US-031.audit.1.md"
    link.parent.mkdir(parents=True)
    try:
        link.symlink_to(outside_report)
    except OSError:
        pytest.skip("symlinks are not available on this platform")
    spec = _write_spec(root)
    with pytest.raises(GateError) as exc:
        verify_audit_evidence(spec, root=root, today=TODAY)
    _assert_gate_error(exc, "invalid goldfish_audit path")


# T-4: Phase 2 gate integration
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("audited", SpecStatus.AUDITED),
        ("approved", SpecStatus.APPROVED),
        ("implemented", SpecStatus.IMPLEMENTED),
    ],
)
def test_t4_validate_gate_accepts_valid_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status: str,
    expected: SpecStatus,
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    spec = _write_spec(root, status=status)
    write_audit_report(
        root / "specs" / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
    )
    assert (
        SpecStateMachine().validate_gate(str(spec), _ALLOWED_GATE_STATUSES)
        == expected
    )


def test_t4_phase2_blocks_invalid_evidence_before_model_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    spec = _write_spec(root, status="audited")
    original = spec.read_text(encoding="utf-8")
    runner = PhaseRunner(console=_console())

    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(GateError) as exc:
            runner.run("2", str(spec), model_name="m", executor="api")

    completion.assert_not_called()
    _assert_gate_error(exc, "goldfish audit report not found")
    assert spec.read_text(encoding="utf-8") == original
    assert not (root / "specs" / "US-031.tdd.1.md").exists()


def test_t4_phase2_with_valid_evidence_transitions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    spec = _write_spec(root, status="audited")
    write_audit_report(
        root / "specs" / "US-031.audit.1.md",
        spec_id="US-031",
        spec_version="0.1.0",
        audit_round=1,
    )
    runner = PhaseRunner(console=_console())
    content = _tdd_content()

    with patch(
        "poseidon.core.litellm.completion", return_value=_response(content)
    ) as completion:
        runner.run("2", str(spec), model_name="m", executor="api")

    completion.assert_called_once()
    assert "status: implemented" in spec.read_text(encoding="utf-8")
    assert (root / "specs" / "US-031.tdd.1.md").read_text(encoding="utf-8") == content


def test_t4_cli_exits_1_on_gate_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root)
    spec = _write_spec(root, status="audited")

    with patch("poseidon.core.litellm.completion") as completion:
        result = CliRunner().invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                str(spec),
                "--executor",
                "api",
                "--model",
                "m",
            ],
        )

    assert result.exit_code == 1
    normalized = " ".join(result.output.split())
    assert PREFIX + "goldfish audit report not found" in normalized
    completion.assert_not_called()


# T-5: legacy behavior and allowlist/signature unchanged
def test_t5_validate_gate_keeps_missing_and_disallowed_messages(
    tmp_path: Path,
) -> None:
    with pytest.raises(GateError) as exc:
        SpecStateMachine().validate_gate(None, _ALLOWED_GATE_STATUSES)
    assert str(exc.value) == "Spec not found for gate validation"

    missing = tmp_path / "specs" / "missing.spec.md"
    with pytest.raises(GateError) as exc:
        SpecStateMachine().validate_gate(str(missing), _ALLOWED_GATE_STATUSES)
    assert str(exc.value) == "Spec not found for gate validation"

    draft = _write_spec(tmp_path, status="draft")
    with pytest.raises(GateError) as exc:
        SpecStateMachine().validate_gate(str(draft), _ALLOWED_GATE_STATUSES)
    assert str(exc.value) == (
        "GATEKEEPER BLOCKED THE PHASE: the spec has not passed the "
        "Goldfish audit (current status: draft). Run Phase 1b first."
    )


def test_t5_allowlist_and_signature_unchanged() -> None:
    assert _ALLOWED_GATE_STATUSES == {"audited", "approved", "implemented"}
    parameters = list(
        inspect.signature(SpecStateMachine.validate_gate).parameters
    )
    assert parameters == ["self", "spec_path", "allowed_statuses"]


# T-6: docs and fixture helper contract
def test_t6_context_docs_document_audit_evidence_gate() -> None:
    root = Path(__file__).resolve().parents[1]
    state_machine = (root / "docs" / "context" / "state_machine.md").read_text(
        encoding="utf-8"
    )
    orchestrator = (root / "docs" / "context" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    for document in (state_machine, orchestrator):
        assert "US-031" in document
        assert "verify_audit_evidence" in document
        assert "historical" in document
