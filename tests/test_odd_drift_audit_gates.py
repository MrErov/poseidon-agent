"""US-034: fail-closed Goldfish audit evidence gates for Phases 3 (odd) and 4 (drift)."""

from __future__ import annotations

import inspect
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_spec, write_audit_report

from poseidon.core import PhaseRunner
from poseidon.exceptions import GateError, IllegalTransitionError
from poseidon.spec_state_machine import SpecStateMachine
from poseidon.types import _ALLOWED_GATE_STATUSES, SpecStatus

REPO_ROOT = Path(__file__).resolve().parents[1]
PREFIX = "GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: "


def _console() -> Console:
    return Console(file=StringIO(), force_terminal=False, color_system=None, width=120)


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _setup_skill(root: Path, filename: str) -> None:
    skill = root / ".meta-skills" / filename
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text("Phase instructions.\n", encoding="utf-8")


def _write_spec(
    root: Path,
    *,
    status: str,
    us_id: str = "US-034",
    spec_version: str = "0.1.0",
    goldfish_audit: str = "specs/US-034.audit.1.md",
) -> Path:
    spec = root / "specs" / f"{us_id}.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(
        make_spec(
            us_id=us_id,
            spec_version=spec_version,
            status=status,
            goldfish_audit=goldfish_audit,
        ),
        encoding="utf-8",
    )
    return spec


def _write_report(root: Path, *, us_id: str = "US-034", spec_version: str = "0.1.0") -> Path:
    return write_audit_report(
        root / "specs" / f"{us_id}.audit.1.md",
        spec_id=us_id,
        spec_version=spec_version,
        audit_round=1,
    )


# T-1: observed requires valid audit evidence
def test_t1_validate_gate_observed_requires_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    spec = _write_spec(root, status="observed")

    with pytest.raises(GateError) as excinfo:
        SpecStateMachine().validate_gate(str(spec), {"implemented", "observed"})
    assert str(excinfo.value) == f"{PREFIX}goldfish audit report not found"

    _write_report(root)
    assert (
        SpecStateMachine().validate_gate(str(spec), {"implemented", "observed"})
        == SpecStatus.OBSERVED
    )


# T-2: Phase 3 (odd) gate blocks disallowed statuses, missing spec, and invalid evidence
@pytest.mark.parametrize("phase", ["3", "odd"])
@pytest.mark.parametrize("status", ["draft", "audited", "observed", "certified"])
def test_t2_odd_blocks_disallowed_status_before_ensure_or_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, status: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    # Intentionally omit .meta-skills file to prove gate runs before _ensure_file.
    spec = _write_spec(root, status=status)
    before = spec.read_bytes()
    runner = PhaseRunner(console=_console())

    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(GateError, match=f"current status: {status}"):
            runner.run(phase, str(spec), model_name="m", executor="api")

    completion.assert_not_called()
    assert spec.read_bytes() == before
    assert not (root / "specs" / "US-034.observation.md").exists()


@pytest.mark.parametrize("phase", ["3", "odd"])
@pytest.mark.parametrize("status", ["approved", "implemented"])
def test_t2_odd_blocks_missing_audit_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, status: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    spec = _write_spec(root, status=status)
    before = spec.read_bytes()
    runner = PhaseRunner(console=_console())

    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(GateError) as excinfo:
            runner.run(phase, str(spec), model_name="m", executor="api")

    completion.assert_not_called()
    assert str(excinfo.value) == f"{PREFIX}goldfish audit report not found"
    assert spec.read_bytes() == before
    assert not (root / "specs" / "US-034.observation.md").exists()


@pytest.mark.parametrize("phase", ["3", "odd"])
def test_t2_odd_blocks_missing_spec_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    runner = PhaseRunner(console=_console())
    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(GateError, match="^Spec not found for gate validation$"):
            runner.run(phase, None, model_name="m", executor="api")
    completion.assert_not_called()


# T-3: Phase 4 (drift) gate blocks disallowed statuses, missing spec, and invalid evidence
@pytest.mark.parametrize("phase", ["4", "drift"])
@pytest.mark.parametrize("status", ["draft", "audited", "approved", "certified"])
def test_t3_drift_blocks_disallowed_status_before_ensure_or_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, status: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    spec = _write_spec(root, status=status)
    before = spec.read_bytes()
    runner = PhaseRunner(console=_console())

    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(GateError, match=f"current status: {status}"):
            runner.run(phase, str(spec), model_name="m", executor="api")

    completion.assert_not_called()
    assert spec.read_bytes() == before
    assert not (root / "specs" / "US-034.drift.1.md").exists()


@pytest.mark.parametrize("phase", ["4", "drift"])
@pytest.mark.parametrize("status", ["implemented", "observed"])
def test_t3_drift_blocks_missing_audit_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, status: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    spec = _write_spec(root, status=status)
    before = spec.read_bytes()
    runner = PhaseRunner(console=_console())

    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(GateError) as excinfo:
            runner.run(phase, str(spec), model_name="m", executor="api")

    completion.assert_not_called()
    assert str(excinfo.value) == f"{PREFIX}goldfish audit report not found"
    assert spec.read_bytes() == before
    assert not (root / "specs" / "US-034.drift.1.md").exists()


@pytest.mark.parametrize("phase", ["4", "drift"])
def test_t3_drift_blocks_missing_spec_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    runner = PhaseRunner(console=_console())
    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(GateError, match="^Spec not found for gate validation$"):
            runner.run(phase, None, model_name="m", executor="api")
    completion.assert_not_called()


# T-4: valid audit evidence passes for odd/drift; Phase 2 contract unchanged
@pytest.mark.parametrize("status", ["approved", "implemented"])
def test_t4_odd_passes_with_valid_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root, "04-odd-vertical-slice.md")
    spec = _write_spec(root, status=status)
    _write_report(root)
    runner = PhaseRunner(console=_console())

    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response("---\neffective_verdict: approved\n---\n# Obs\n"),
    ) as completion:
        runner.run("odd", str(spec), model_name="m", executor="api")

    completion.assert_called_once()
    assert (root / "specs" / "US-034.observation.md").is_file()
    assert "status: observed" in spec.read_text(encoding="utf-8")


@pytest.mark.parametrize("status", ["implemented", "observed"])
def test_t4_drift_passes_with_valid_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    _setup_skill(root, "05-drift-control.md")
    spec = _write_spec(root, status=status)
    _write_report(root)
    runner = PhaseRunner(console=_console())

    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response("---\neffective_verdict: no-drift\n---\n# Drift\n"),
    ) as completion:
        runner.run("drift", str(spec), model_name="m", executor="api")

    completion.assert_called_once()
    assert (root / "specs" / "US-034.drift.1.md").is_file()
    assert "status: certified" in spec.read_text(encoding="utf-8")


def test_t4_phase2_allowlist_and_signature_unchanged() -> None:
    assert _ALLOWED_GATE_STATUSES == {"audited", "approved", "implemented"}
    params = list(inspect.signature(SpecStateMachine.validate_gate).parameters)
    assert params == ["self", "spec_path", "allowed_statuses"]


# T-5: direct state machine still rejects draft -> certified
def test_t5_direct_transition_draft_to_certified_raises_illegal(tmp_path: Path) -> None:
    spec = _write_spec(tmp_path, status="draft")
    with pytest.raises(IllegalTransitionError) as excinfo:
        SpecStateMachine().transition(spec, SpecStatus.CERTIFIED)
    assert "draft" in str(excinfo.value).lower()
    assert "certified" in str(excinfo.value).lower()


# T-6: context docs document US-034 gates while keeping US-031 terms
def test_t6_docs_reflect_odd_and_drift_gates() -> None:
    orch = (REPO_ROOT / "docs" / "context" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    sm = (REPO_ROOT / "docs" / "context" / "state_machine.md").read_text(
        encoding="utf-8"
    )
    for text in (orch, sm):
        assert "US-031" in text
        assert "verify_audit_evidence" in text
        assert "historical" in text
        assert "US-034" in text
    assert "_ODD_GATE_STATUSES" in orch
    assert "_DRIFT_GATE_STATUSES" in orch
    assert "observed" in sm
