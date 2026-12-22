"""US-020: Phase 2 evidence gate (F6) - TDD seed."""

from __future__ import annotations

import hashlib
import json
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import yaml
from rich.console import Console
from tests.goldfish_fixtures import write_audit_report
from typer.testing import CliRunner

from poseidon import utils
from poseidon.artifact_contract import validate_api_artifact
from poseidon.core import PhaseRunner
from poseidon.exceptions import ArtifactValidationError, CompletionError
from poseidon.main import app
from poseidon.types import _split_frontmatter

_PHASE_FILENAMES = {
    "2": "03-tdd-cycle.md",
}
AUDITED_SPEC = (
    "---\n"
    "us_id: US-019\n"
    "status: audited\n"
    "goldfish_audit: specs/US-019.audit.1.md\n"
    "drift_report: pending\n"
    "spec_version: 0.6.0\n"
    "---\n"
    "# US-019\n"
)
IMPLEMENTED_SPEC = AUDITED_SPEC.replace("status: audited", "status: implemented")


def _tdd(
    *,
    phase: str | None = "tdd",
    test_plan: str | None = "Verify Phase 2 evidence gate",
    tests: str | None = (
        "tests:\n"
        "  - name: test_phase2_validator\n"
        "    path: tests/test_phase2_evidence_gate.py"
    ),
    passed: str | None = "true",
    timestamp: str | None = '"2026-12-16T10:00:00Z"',
    extra: str = "",
) -> str:
    fields: list[str] = []
    if phase is not None:
        fields.append(f"phase: {phase}")
    if test_plan is not None:
        fields.append(f"test_plan: {test_plan}")
    if tests is not None:
        fields.append(tests)
    if passed is not None:
        fields.append(f"passed: {passed}")
    if timestamp is not None:
        fields.append(f"timestamp: {timestamp}")
    if extra:
        fields.append(extra)
    return "---\n" + "\n".join(fields) + "\n---\n# TDD evidence\n"


VALID_TDD = _tdd()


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


def _phase_file(tmp_path: Path) -> None:
    skills_dir = tmp_path / ".meta-skills"
    skills_dir.mkdir(exist_ok=True)
    (skills_dir / _PHASE_FILENAMES["2"]).write_text(
        "Instrucciones inmutables de la fase.", encoding="utf-8"
    )


def _runner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    output: StringIO | None = None,
) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    return PhaseRunner(console=_console(output or StringIO()))


def _spec(tmp_path: Path, content: str = AUDITED_SPEC) -> Path:
    spec = tmp_path / "specs" / "US-019.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(content, encoding="utf-8")
    write_audit_report(
        spec.parent / "US-019.audit.1.md",
        spec_id="US-019",
        spec_version="0.6.0",
        audit_round=1,
    )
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


def _manifest(tmp_path: Path) -> dict:
    manifests = list((tmp_path / ".poseidon" / "evidence").glob("*.json"))
    assert len(manifests) == 1
    return json.loads(manifests[0].read_text(encoding="utf-8"))


# --- T-1: validator unit rules (AC-1) ---------------------------------------


def test_tdd_validator_accepts_minimal_evidence_and_extra_fields() -> None:
    assert validate_api_artifact("tdd", VALID_TDD) is None
    with_extra = _tdd(extra="notes: extra field is ignored")
    assert validate_api_artifact("tdd", with_extra) is None


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        (_tdd(phase=None), "missing phase"),
        (_tdd(phase="2"), "missing phase"),
        (_tdd(phase="TDD"), "phase must be tdd"),
        (_tdd(phase="spec"), "phase must be tdd"),
        (_tdd(test_plan=None), "missing test_plan"),
        (_tdd(test_plan="5"), "missing test_plan"),
        (_tdd(test_plan='""'), "empty test_plan"),
        (_tdd(test_plan='"   "'), "empty test_plan"),
        (_tdd(tests=None), "missing tests"),
        (_tdd(tests="tests: nope"), "missing tests"),
        (_tdd(tests="tests: []"), "empty tests"),
        (_tdd(tests="tests:\n  - foo"), "invalid test entry"),
        (_tdd(tests="tests:\n  - path: tests/test_x.py"), "invalid test entry"),
        (_tdd(tests="tests:\n  - name: test_x"), "invalid test entry"),
        (
            _tdd(tests='tests:\n  - name: "  "\n    path: tests/test_x.py'),
            "invalid test entry",
        ),
        (
            _tdd(tests='tests:\n  - name: test_x\n    path: "  "'),
            "invalid test entry",
        ),
        (
            _tdd(tests="tests:\n  - name: 5\n    path: tests/test_x.py"),
            "invalid test entry",
        ),
        (_tdd(passed=None), "tests not passed"),
        (_tdd(passed="false"), "tests not passed"),
        (_tdd(passed='"true"'), "tests not passed"),
        (_tdd(passed="1"), "tests not passed"),
        (_tdd(passed="null"), "tests not passed"),
        (_tdd(timestamp=None), "missing timestamp"),
        (_tdd(timestamp="123"), "missing timestamp"),
        (_tdd(timestamp='"2026-12-16 10:00:00"'), "invalid timestamp"),
        (_tdd(timestamp='"2026-12-16T10:00:00+00:00"'), "invalid timestamp"),
        (_tdd(timestamp='"2026-13-40T99:99:99Z"'), "invalid timestamp"),
    ],
)
def test_tdd_validator_rejects_invalid_evidence(content: str, detail: str) -> None:
    with pytest.raises(ArtifactValidationError, match=f"^{detail}$"):
        validate_api_artifact("tdd", content)


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        (_tdd(phase=None, test_plan=None), "missing phase"),
        (_tdd(phase="TDD", test_plan=None), "phase must be tdd"),
        (_tdd(test_plan=None, tests=None), "missing test_plan"),
        (_tdd(test_plan='""', tests=None), "empty test_plan"),
        (_tdd(tests=None, passed=None), "missing tests"),
        (_tdd(tests="tests: []", passed="false"), "empty tests"),
        (
            _tdd(tests='tests:\n  - name: ""', passed="false"),
            "invalid test entry",
        ),
        (_tdd(passed="false", timestamp="bad"), "tests not passed"),
    ],
)
def test_tdd_validator_uses_field_precedence(content: str, detail: str) -> None:
    with pytest.raises(ArtifactValidationError, match=f"^{detail}$"):
        validate_api_artifact("tdd", content)


def test_tdd_validator_frontmatter_and_tool_envelope_rules() -> None:
    with pytest.raises(ArtifactValidationError, match="^empty response$"):
        validate_api_artifact("tdd", "   ")
    with pytest.raises(ArtifactValidationError, match="^missing frontmatter$"):
        validate_api_artifact("tdd", "# solo markdown")
    with pytest.raises(ArtifactValidationError, match="^invalid frontmatter$"):
        validate_api_artifact("tdd", "---\n- a\n---\n# TDD\n")
    with pytest.raises(ArtifactValidationError, match="^tool-call envelope$"):
        validate_api_artifact("tdd", '{"tool": "read"}')
    with pytest.raises(ArtifactValidationError, match="^tool-call envelope$"):
        validate_api_artifact("tdd", '{"a": 1}\n{"tool": "read"}')
    with pytest.raises(ArtifactValidationError, match="^missing frontmatter$"):
        validate_api_artifact("tdd", '{"wrapper": {"tool": "read"}}')
    with pytest.raises(ArtifactValidationError, match="^missing frontmatter$"):
        validate_api_artifact("tdd", "[1, 2, 3]")


@pytest.mark.parametrize("phase_kind", ["odd", "context", "unknown"])
@pytest.mark.parametrize(
    "content",
    ["", "   ", '{"tool": "read"}', "---\nstatus: draft\n---\n", VALID_TDD],
)
def test_validator_pass_through_non_validated_kinds(
    phase_kind: str, content: str
) -> None:
    assert validate_api_artifact(phase_kind, content) is None


@pytest.mark.parametrize("phase_arg", ["2", "tdd", "03-tdd-cycle"])
def test_phase2_runtime_aliases_resolve_to_tdd(
    phase_arg: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)

    assert _run(runner, phase_arg, spec, VALID_TDD) == VALID_TDD

    assert (spec.parent / "US-019.tdd.1.md").read_text(encoding="utf-8") == VALID_TDD
    assert _frontmatter(spec)["status"] == "implemented"


# --- T-2: invalid Phase 2 integration (AC-2) --------------------------------


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        ('{"tool": "read"}', "tool-call envelope"),
        ("# plain markdown", "missing frontmatter"),
        ("---\n- not a mapping\n---\n# TDD\n", "invalid frontmatter"),
        ("---\nphase: [unclosed\n---\n", "invalid frontmatter"),
        (_tdd(phase=None), "missing phase"),
        (_tdd(test_plan=None), "missing test_plan"),
        (_tdd(tests=None), "missing tests"),
        (_tdd(passed="false"), "tests not passed"),
        (_tdd(timestamp="bad"), "invalid timestamp"),
    ],
)
def test_phase2_invalid_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str, detail: str
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError) as excinfo:
        _run(runner, "2", spec, content)

    assert str(excinfo.value) == f"artifact invalid: {detail}"
    assert spec.read_bytes() == before
    assert not list(spec.parent.glob("*.tdd.*.md"))
    assert not list(spec.parent.glob("*.tmp"))


def test_phase2_invalid_does_not_create_specs_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = tmp_path / "SINGLE.spec.md"
    spec.write_text(
        "---\n"
        "us_id: US-019\n"
        "spec_version: 0.6.0\n"
        "status: audited\n"
        "goldfish_audit: US-019.audit.1.md\n"
        "drift_report: pending\n"
        "---\n"
        "# S\n",
        encoding="utf-8",
    )
    write_audit_report(
        tmp_path / "US-019.audit.1.md",
        spec_id="US-019",
        spec_version="0.6.0",
        audit_round=1,
    )
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError, match="^artifact invalid: missing frontmatter$"):
        _run(runner, "2", spec, "plain markdown")

    assert not (tmp_path / "specs").exists()
    assert spec.read_bytes() == before


def test_phase2_invalid_cli_error_and_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    monkeypatch.chdir(tmp_path)

    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response("# plain markdown"),
    ):
        result = CliRunner().invoke(
            app,
            [
                "run",
                "--phase",
                "2",
                "--spec",
                "specs/US-019.spec.md",
                "--model",
                "modelo",
            ],
        )

    assert result.exit_code == 1
    assert "Error: artifact invalid: missing frontmatter" in result.stderr
    assert not list(spec.parent.glob("*.tdd.*.md"))


def test_phase2_invalid_manifest_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(ArtifactValidationError):
        _run(runner, "2", spec, _tdd(passed="false"))

    manifest = _manifest(tmp_path)
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "ArtifactValidationError"
    assert manifest["artifact_path"] is None
    assert manifest["artifact_hash"] is None


def test_phase2_empty_api_response_keeps_completion_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(CompletionError, match="Empty response or no text content."):
        _run(runner, "2", spec, "   ")

    assert not list(spec.parent.glob("*.tdd.*.md"))


def test_phase2_direct_save_empty_raises_validation_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(
        ArtifactValidationError, match="^artifact invalid: empty response$"
    ):
        runner._save_artifact("tdd", "   ", spec, None)

    assert not list(spec.parent.glob("*.tdd.*.md"))


# --- T-3: valid Phase 2 integration (AC-3) ----------------------------------


@pytest.mark.parametrize("status", ["audited", "approved"])
@pytest.mark.parametrize("info", [None, "", "md", "markdown"])
def test_phase2_valid_transitions_and_preserves_fields(
    status: str,
    info: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _phase_file(tmp_path)
    original = AUDITED_SPEC.replace("status: audited", f"status: {status}")
    spec = _spec(tmp_path, original)
    runner = _runner(tmp_path, monkeypatch)
    content = VALID_TDD if info is None else f"```{info}\n{VALID_TDD}\n```\n"

    assert _run(runner, "2", spec, content) == content

    artifact = spec.parent / "US-019.tdd.1.md"
    assert artifact.read_text(encoding="utf-8") == VALID_TDD
    assert spec.read_text(encoding="utf-8") == original.replace(
        f"status: {status}", "status: implemented"
    )


def test_phase2_valid_manifest_success_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)

    _run(runner, "2", spec, VALID_TDD)

    manifest = _manifest(tmp_path)
    artifact = spec.parent / "US-019.tdd.1.md"
    expected_hash = hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert manifest["status"] == "success"
    assert manifest["artifact_path"] == "specs/US-019.tdd.1.md"
    assert manifest["artifact_hash"] == expected_hash


def test_phase2_unrecognized_fence_info_is_not_stripped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)

    with pytest.raises(
        ArtifactValidationError, match="^artifact invalid: missing frontmatter$"
    ):
        _run(runner, "2", spec, f"```yaml\n{VALID_TDD}\n```\n")

    assert not list(spec.parent.glob("*.tdd.*.md"))


def test_phase2_inner_fences_survive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)
    inner = (
        "---\n"
        "phase: tdd\n"
        "test_plan: Keep inner fence\n"
        "tests:\n"
        "  - name: test_inner\n"
        "    path: tests/test_phase2_evidence_gate.py\n"
        "passed: true\n"
        'timestamp: "2026-12-16T10:00:00Z"\n'
        "---\n"
        "# Evidence\n\n"
        "```python\n"
        "print('x')\n"
        "```\n"
    )

    _run(runner, "2", spec, f"```markdown\n{inner}\n```\n")

    assert (spec.parent / "US-019.tdd.1.md").read_text(encoding="utf-8") == inner


@pytest.mark.parametrize("executor", ["claude-code", "herdr"])
def test_phase2_local_and_herdr_fallback_uses_poseidon_save_path(
    executor: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    runner = _runner(tmp_path, monkeypatch)
    if executor == "herdr":
        delegator = Mock()
        delegator.execute.return_value = VALID_TDD
        runner.execution_engine.herdr_delegator = delegator
        call_kwargs = {"phase_kind": "tdd", "artifact_path": None, "cancel_event": None}
    else:
        delegator = Mock()
        delegator.execute.return_value = VALID_TDD
        runner.execution_engine.delegator = delegator
        call_kwargs = {"model": None, "phase_kind": "tdd", "artifact_path": None}

    assert runner.run("2", str(spec), executor=executor) == VALID_TDD

    artifact = spec.parent / "US-019.tdd.1.md"
    assert artifact.read_text(encoding="utf-8") == VALID_TDD
    assert _frontmatter(spec)["status"] == "implemented"
    assert delegator.execute.call_args.kwargs == call_kwargs
    assert "Write your artifact to" not in delegator.execute.call_args.args[0]


@pytest.mark.parametrize("executor", ["claude-code", "herdr"])
def test_phase2_local_and_herdr_fallback_invalid_response_rejected(
    executor: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path)
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)
    if executor == "herdr":
        delegator = Mock()
        delegator.execute.return_value = "# plain"
        runner.execution_engine.herdr_delegator = delegator
    else:
        delegator = Mock()
        delegator.execute.return_value = "# plain"
        runner.execution_engine.delegator = delegator

    with pytest.raises(
        ArtifactValidationError, match="^artifact invalid: missing frontmatter$"
    ):
        runner.run("2", str(spec), executor=executor)

    assert spec.read_bytes() == before
    assert not list(spec.parent.glob("*.tdd.*.md"))
    assert delegator.execute.call_args.kwargs["artifact_path"] is None


# --- T-4: re-entry and numbering (AC-4) -------------------------------------


def test_phase2_reentry_uses_max_plus_one_and_keeps_spec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _phase_file(tmp_path)
    spec = _spec(tmp_path, IMPLEMENTED_SPEC)
    (spec.parent / "US-019.tdd.1.md").write_text("old one", encoding="utf-8")
    (spec.parent / "US-019.tdd.3.md").write_text("old three", encoding="utf-8")
    before = spec.read_bytes()
    output = StringIO()
    runner = _runner(tmp_path, monkeypatch, output)

    _run(runner, "2", spec, VALID_TDD)

    artifact = spec.parent / "US-019.tdd.4.md"
    assert artifact.read_text(encoding="utf-8") == VALID_TDD
    assert (spec.parent / "US-019.tdd.1.md").read_text(encoding="utf-8") == "old one"
    assert (spec.parent / "US-019.tdd.3.md").read_text(encoding="utf-8") == "old three"
    assert spec.read_bytes() == before
    assert (
        "The spec was already in status: implemented; Poseidon did not rewrite it."
        in output.getvalue()
    )
    manifest = _manifest(tmp_path)
    assert manifest["status"] == "success"
    assert manifest["artifact_path"] == "specs/US-019.tdd.4.md"
    assert manifest["artifact_hash"] == hashlib.sha256(
        artifact.read_bytes()
    ).hexdigest()


# --- T-5: PromptBuilder contract (AC-5) -------------------------------------

EXPECTED_TDD_BLOCK = (
    "--- POSEIDON SPEC OWNERSHIP ---\n"
    "Your response must begin with YAML frontmatter containing these required "
    "fields (extra keys allowed):\n"
    "phase: tdd\n"
    "test_plan: <non-empty string>\n"
    "tests:\n"
    "  - name: <non-empty string>\n"
    "    path: <non-empty string>\n"
    "passed: true\n"
    "timestamp: <YYYY-MM-DDTHH:MM:SSZ>\n"
    "Use exactly these field names; Poseidon validates them:\n"
    "- phase must be exactly tdd (case-sensitive)\n"
    "- test_plan must be a non-empty string\n"
    "- tests must be a non-empty list of mappings, each with non-empty string name and path\n"
    "- passed must be the YAML boolean true\n"
    "- timestamp must match YYYY-MM-DDTHH:MM:SSZ and be a valid UTC date-time\n"
    "Do not change 'status', 'goldfish_audit', or 'drift_report' in the spec frontmatter.\n"
    "Poseidon will apply the state transition itself."
)


def test_tdd_prompt_contains_exact_evidence_block_in_order() -> None:
    from poseidon.prompt_builder import PromptBuilder

    messages = PromptBuilder().build_messages(
        phase="2",
        spec_path=Path("specs/US-002.spec.md"),
        cold_memory="cold",
        specification="spec body",
        context="context body",
        graph_context="graph body",
        artifact_path=None,
        preserve_spec_state=True,
        phase_kind="tdd",
    )
    content = messages[-1]["content"]
    assert EXPECTED_TDD_BLOCK in content
    assert content.index("--- CONTEXT END ---") < content.index(EXPECTED_TDD_BLOCK)
    assert content.index(EXPECTED_TDD_BLOCK) < content.index("--- CODE GRAPH START")
    assert content.index(EXPECTED_TDD_BLOCK) < content.index("--- SPECIFICATION START")


def test_non_tdd_prompts_do_not_get_tdd_evidence_block() -> None:
    from poseidon.prompt_builder import PromptBuilder

    for phase_kind, preserve in [
        ("spec", False),
        ("goldfish", False),
        ("odd", False),
        ("context", False),
        ("drift", False),
    ]:
        content = PromptBuilder().build_messages(
            phase="x",
            spec_path=Path("specs/US-002.spec.md"),
            cold_memory="cold",
            artifact_path=None,
            preserve_spec_state=preserve,
            phase_kind=phase_kind,
        )[-1]["content"]
        assert EXPECTED_TDD_BLOCK not in content
        assert "test_plan: <non-empty string>" not in content
