"""US-037: drift observation-blocked verdict and spec.template.md alignment."""

from __future__ import annotations

import re
from datetime import date
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_spec, write_audit_report

from poseidon.artifact_contract import (
    validate_api_artifact,
    validate_artifact,
    validate_phase_artifact,
)
from poseidon.core import PhaseRunner
from poseidon.exceptions import ArtifactValidationError
from poseidon.goldfish_contract import validate_spec_for_goldfish
from poseidon.prompt_builder import PromptBuilder

REPO_ROOT = Path(__file__).resolve().parents[1]


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


# T-1: observation-blocked accepted across all drift contract validators
@pytest.mark.parametrize("field", ["effective_verdict", "verdict"])
def test_t1_drift_accepts_observation_blocked(field: str) -> None:
    report = f"---\n{field}: observation-blocked\n---\n# Drift\n"
    validate_artifact("drift", report)
    validate_api_artifact("drift", report)
    validate_phase_artifact("drift", report)

    with pytest.raises(ArtifactValidationError, match="^invalid verdict: maybe$"):
        validate_artifact("drift", "---\neffective_verdict: maybe\n---\n# Drift\n")


# T-2: PromptBuilder drift contract includes observation-blocked
def test_t2_prompt_builder_drift_contract_includes_observation_blocked() -> None:
    messages = PromptBuilder().build_messages(
        phase="4",
        spec_path="specs/US-037.spec.md",
        cold_memory="cold",
        specification="# spec",
        context=None,
        graph_context="",
        artifact_path=Path("specs/US-037.drift.1.md"),
        preserve_spec_state=False,
        phase_kind="drift",
    )
    user_content = messages[1]["content"]
    assert (
        "effective_verdict: <no-drift | drifted | drifted-accepted | observation-blocked>"
        in user_content
    )


# T-3: PhaseRunner handles observation-blocked without transitioning spec
def test_t3_phase4_observation_blocked_leaves_spec_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    monkeypatch.chdir(root)
    skill = root / ".meta-skills" / "05-drift-control.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("Drift instructions.\n", encoding="utf-8")
    spec = root / "specs" / "US-037.spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(
        make_spec(
            us_id="US-037",
            spec_version="0.1.0",
            status="observed",
            goldfish_audit="specs/US-037.audit.1.md",
        ),
        encoding="utf-8",
    )
    write_audit_report(
        root / "specs" / "US-037.audit.1.md",
        spec_id="US-037",
        spec_version="0.1.0",
        audit_round=1,
    )
    before = spec.read_bytes()
    output = StringIO()
    runner = PhaseRunner(
        console=Console(file=output, force_terminal=False, color_system=None, width=120)
    )
    report = "---\neffective_verdict: observation-blocked\n---\n# Drift blocked\n"

    with patch("poseidon.core.litellm.completion", return_value=_response(report)):
        runner.run("4", str(spec), model_name="m", executor="api")

    assert (root / "specs" / "US-037.drift.1.md").read_text(encoding="utf-8") == report
    assert spec.read_bytes() == before
    assert "⚠️ Drift observation blocked; the spec was not changed." in output.getvalue()


# T-4: template structure, line limit, headings, no rejected boilerplate
def test_t4_spec_template_structure_and_no_boilerplate() -> None:
    text = (REPO_ROOT / "templates" / "spec.template.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    stripped = [line.strip() for line in lines]

    assert len(lines) <= 120
    assert "max_lines: 120" in stripped
    assert "write_scope: []" in stripped
    assert 'test_command: ""' in stripped
    assert "## 8. [M] Traceability Metadata" in stripped
    assert not any(line.startswith("> **How to use this template:**") for line in stripped)
    assert not any(line.startswith("> Limit:") for line in stripped)

    headings = [line for line in lines if line.startswith("## ")]
    pattern = re.compile(r"^## ([1-8])\. \[[MO]\] ")
    numbers = []
    for heading in headings:
        match = pattern.match(heading)
        assert match is not None, f"Invalid heading: {heading}"
        numbers.append(int(match.group(1)))
    assert numbers == [1, 2, 3, 4, 5, 6, 7, 8]


# T-5: filled template passes validate_spec_for_goldfish
def test_t5_filled_spec_template_passes_goldfish_validator() -> None:
    text = (REPO_ROOT / "templates" / "spec.template.md").read_text(encoding="utf-8")
    filled = text.replace("<US-ID>", "US-999").replace(
        "<YYYY-MM-DD>", date.today().isoformat()
    )
    validate_spec_for_goldfish(filled, root=REPO_ROOT, today=date.today())


# T-6: context docs reflect US-037
def test_t6_context_docs_reflect_us037() -> None:
    artifacts_doc = (REPO_ROOT / "docs" / "context" / "artifacts.md").read_text(
        encoding="utf-8"
    )
    prompt_doc = (REPO_ROOT / "docs" / "context" / "prompt.md").read_text(
        encoding="utf-8"
    )
    for text in (artifacts_doc, prompt_doc):
        assert "US-037" in text
        assert "observation-blocked" in text
    assert "spec.template.md" in artifacts_doc
