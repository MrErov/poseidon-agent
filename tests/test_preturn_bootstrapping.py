"""US-041: Deterministic pre-turn bootstrapping for Phase 1b (Goldfish) and Phase 4 (Drift)."""

from __future__ import annotations

from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec

from poseidon import goldfish_contract
from poseidon.core import PhaseRunner
from poseidon.prompt_builder import PromptBuilder

REPO_ROOT = Path(__file__).resolve().parents[1]
_PRELOADED_LINE = (
    "Use the pre-loaded inputs in CONTEXT first and avoid scanning files "
    "outside the declared scope."
)


def _setup_workspace(tmp_path: Path) -> None:
    skills = tmp_path / ".meta-skills"
    skills.mkdir(parents=True, exist_ok=True)
    for name in (
        "00-context-bootstrap.md",
        "01-sdd-spec-writer.md",
        "02-egm-goldfish-audit.md",
        "03-tdd-cycle.md",
        "04-odd-vertical-slice.md",
        "05-drift-control.md",
    ):
        (skills / name).write_text(f"Instructions for {name}\n", encoding="utf-8")


def _write_doc(tmp_path: Path, rel_path: str, body: str) -> Path:
    path = tmp_path / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def _make_runner() -> PhaseRunner:
    return PhaseRunner(
        console=Console(file=StringIO(), force_terminal=False, color_system=None)
    )


# --- T-1 (AC-1): explicit --context precedence & non-target phases ----------


def test_t1_explicit_context_preserved_and_other_phases_pass_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _setup_workspace(tmp_path)
    _write_doc(tmp_path, "docs/context/prompt.md", "# Prompt context doc\n")

    spec = tmp_path / "specs" / "US-041.spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec_text = make_spec(
        us_id="US-041",
        spec_version="0.1.0",
        status="draft",
        contracts="Bounded context: prompt (docs/context/prompt.md).",
    )
    spec.write_text(spec_text, encoding="utf-8")

    explicit_ctx = tmp_path / "custom-context.md"
    explicit_ctx.write_text("EXPLICIT_USER_CONTEXT_ONLY\n", encoding="utf-8")

    valid_audit = make_report(
        spec_id="US-041",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )
    captured_contexts: list[str | None] = []
    real_build = PromptBuilder.build_messages

    def spy_build(self, *args, **kwargs):
        captured_contexts.append(kwargs.get("context"))
        return real_build(self, *args, **kwargs)

    runner = _make_runner()
    with (
        patch.object(PromptBuilder, "build_messages", spy_build),
        patch.object(runner.execution_engine, "execute", return_value=valid_audit),
    ):
        runner.run(
            "1b",
            str(spec),
            model_name="test-model",
            context_path=str(explicit_ctx),
            executor="api",
        )
    assert captured_contexts == ["EXPLICIT_USER_CONTEXT_ONLY\n"]

    # Phase 4 with explicit --context preserves explicit context verbatim
    audit_file = tmp_path / "specs" / "US-041.audit.1.md"
    audit_file.write_text(valid_audit, encoding="utf-8")
    spec.write_text(
        make_spec(
            us_id="US-041",
            spec_version="0.1.0",
            status="implemented",
            goldfish_audit="specs/US-041.audit.1.md",
            contracts="Bounded context: prompt (docs/context/prompt.md).",
        ),
        encoding="utf-8",
    )
    valid_drift = "---\neffective_verdict: no-drift\n---\n# Drift\n"
    captured_contexts.clear()
    with (
        patch.object(PromptBuilder, "build_messages", spy_build),
        patch.object(runner.execution_engine, "execute", return_value=valid_drift),
    ):
        runner.run(
            "4",
            str(spec),
            model_name="test-model",
            context_path=str(explicit_ctx),
            executor="api",
        )
    assert captured_contexts == ["EXPLICIT_USER_CONTEXT_ONLY\n"]

    # Phases 0, 1a, 2, and 3 without --context still receive context=None
    spec.write_text(
        make_spec(
            us_id="US-041",
            spec_version="0.1.0",
            status="implemented",
            goldfish_audit="specs/US-041.audit.1.md",
            contracts="Bounded context: prompt (docs/context/prompt.md).",
        ),
        encoding="utf-8",
    )
    valid_tdd = (
        "---\nphase: tdd\ntest_plan: plan\ntests:\n"
        "  - name: t\n    path: tests/t.py\n"
        "passed: true\ntimestamp: '2026-12-24T00:00:00Z'\n---\n# TDD\n"
    )
    valid_spec_out = make_spec(us_id="US-041", spec_version="0.1.0", status="draft")
    for phase_id, target_spec, response in (
        ("0", None, "# Context\n"),
        ("1a", str(tmp_path / "specs" / "US-041-new.spec.md"), valid_spec_out),
        ("2", str(spec), valid_tdd),
        ("3", str(spec), "---\nphase: odd\n---\n# ODD\n"),
    ):
        captured_contexts.clear()
        with (
            patch.object(PromptBuilder, "build_messages", spy_build),
            patch.object(runner.execution_engine, "execute", return_value=response),
        ):
            runner.run(phase_id, target_spec, model_name="test-model", executor="api")
        assert captured_contexts == [None], f"phase {phase_id} leaked context"


# --- T-2 (AC-2): Phase 1b Goldfish bootstrapping ----------------------------


def test_t2_goldfish_bootstrapping_loads_confined_docs_and_audit_round(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _setup_workspace(tmp_path)

    assert hasattr(goldfish_contract, "CONTEXT_DOC_PATTERN")
    assert "CONTEXT_DOC_PATTERN" in goldfish_contract.__all__

    _write_doc(tmp_path, "docs/context/prompt.md", "PROMPT_DOC_BODY\n")
    _write_doc(tmp_path, "docs/context/orchestrator.md", "ORCH_DOC_BODY\n")
    _write_doc(tmp_path, "docs/context/unrelated.md", "UNRELATED_DOC_BODY\n")
    _write_doc(tmp_path, "src/secret.py", "SECRET_SOURCE_CODE = 1\n")

    # Prior audit round exists -> next audit_round must be 2
    prior_audit = tmp_path / "specs" / "US-041.audit.1.md"
    prior_audit.parent.mkdir(parents=True, exist_ok=True)
    prior_audit.write_text("PRIOR_AUDIT_SECRET_MARKER\n", encoding="utf-8")

    spec = tmp_path / "specs" / "US-041.spec.md"
    spec.write_text(
        make_spec(
            us_id="US-041",
            spec_version="0.1.0",
            status="draft",
            contracts=(
                "Bounded context: prompt (docs/context/prompt.md, "
                "docs/context/orchestrator.md, docs/context/prompt.md)."
            ),
        ),
        encoding="utf-8",
    )

    valid_audit_r2 = make_report(
        spec_id="US-041",
        spec_version="0.1.0",
        audit_round=2,
        audited_at=date.today().isoformat(),
    )
    captured_contexts: list[str | None] = []
    real_build = PromptBuilder.build_messages

    def spy_build(self, *args, **kwargs):
        captured_contexts.append(kwargs.get("context"))
        return real_build(self, *args, **kwargs)

    runner = _make_runner()
    with (
        patch.object(PromptBuilder, "build_messages", spy_build),
        patch.object(runner.execution_engine, "execute", return_value=valid_audit_r2),
    ):
        runner.run("1b", str(spec), model_name="test-model", executor="api")

    assert len(captured_contexts) == 1
    ctx = captured_contexts[0]
    assert ctx is not None
    assert "# Bootstrapped Phase 1b Inputs" in ctx
    assert "audit_round: 2" in ctx
    assert "## Context Doc: docs/context/prompt.md" in ctx
    assert "PROMPT_DOC_BODY" in ctx
    assert "## Context Doc: docs/context/orchestrator.md" in ctx
    assert "ORCH_DOC_BODY" in ctx
    # First-seen unique order
    assert ctx.index("docs/context/prompt.md") < ctx.index("docs/context/orchestrator.md")
    assert ctx.count("## Context Doc: docs/context/prompt.md") == 1
    # Goldfish isolation: no unrelated docs, no prior audit, no source code
    assert "UNRELATED_DOC_BODY" not in ctx
    assert "PRIOR_AUDIT_SECRET_MARKER" not in ctx
    assert "SECRET_SOURCE_CODE" not in ctx

    # Zero-reference spec still returns header + next audit_round (3 after round 2 saved)
    empty_ctx = runner._bootstrap_goldfish_context(spec, "# No refs here\n", None)
    assert "# Bootstrapped Phase 1b Inputs" in empty_ctx
    assert "audit_round: 3" in empty_ctx

    # Escaping paths and symlinks are rejected by confinement
    assert runner._read_confined_file(tmp_path, "../outside.md") is None
    assert runner._read_confined_file(tmp_path, "/etc/passwd") is None
    assert runner._read_confined_file(tmp_path, "docs/context/../../outside.md") is None

    sym_doc = _write_doc(tmp_path, "docs/context/symlinked.md", "SYMLINK_SECRET\n")
    real_is_symlink = Path.is_symlink

    def fake_is_symlink(self: Path) -> bool:
        if self.resolve() == sym_doc.resolve():
            return True
        return real_is_symlink(self)

    with patch.object(Path, "is_symlink", fake_is_symlink):
        sym_ctx = runner._bootstrap_goldfish_context(
            spec,
            "refs: docs/context/prompt.md and docs/context/symlinked.md",
            None,
        )
    assert "PROMPT_DOC_BODY" in sym_ctx
    assert "SYMLINK_SECRET" not in sym_ctx
    assert "docs/context/symlinked.md" not in sym_ctx


# --- T-3 (AC-3): Phase 4 Drift bootstrapping & bounded write_scope ----------


def test_t3_drift_bootstrapping_loads_audit_report_and_bounded_write_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _setup_workspace(tmp_path)

    from poseidon import core as core_module

    assert core_module.MAX_BOOTSTRAPPED_SCOPE_FILES == 25

    # Create 30 matching files under src/mod/, 1 under src/extra.py, plus excluded files
    for idx in range(30):
        _write_doc(
            tmp_path,
            f"src/mod/f{idx:02d}.py",
            f"# DO_NOT_DUMP_SOURCE_BODY\nx = {idx}\n",
        )
    _write_doc(tmp_path, "src/extra.py", "# DO_NOT_DUMP_SOURCE_BODY\ny = 1\nz = 2\n")
    _write_doc(tmp_path, ".env.local", "API_KEY=supersecret\n")
    _write_doc(tmp_path, ".git/hook.py", "ignored = True\n")
    _write_doc(tmp_path, ".venv/lib.py", "ignored = True\n")

    valid_audit = make_report(
        spec_id="US-041",
        spec_version="0.1.0",
        audit_round=1,
        audited_at=date.today().isoformat(),
    )
    audit_path = tmp_path / "specs" / "US-041.audit.1.md"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(valid_audit, encoding="utf-8")

    spec_text = make_spec(
        us_id="US-041",
        spec_version="0.1.0",
        status="implemented",
        goldfish_audit="specs/US-041.audit.1.md",
    ).replace(
        "write_scope: []",
        "write_scope:\n  - src/mod/*.py\n  - src/extra.py\n  - '*.local'",
    )
    if "write_scope:" not in spec_text:
        scope_block = (
            "drift_report: pending\n"
            "write_scope:\n"
            "  - src/mod/*.py\n"
            "  - src/extra.py\n"
            "  - '*.local'"
        )
        spec_text = spec_text.replace("drift_report: pending", scope_block)
    spec = tmp_path / "specs" / "US-041.spec.md"
    spec.write_text(spec_text, encoding="utf-8")

    valid_drift = "---\neffective_verdict: no-drift\n---\n# Drift\n"
    captured_contexts: list[str | None] = []
    real_build = PromptBuilder.build_messages

    def spy_build(self, *args, **kwargs):
        captured_contexts.append(kwargs.get("context"))
        return real_build(self, *args, **kwargs)

    runner = _make_runner()
    with (
        patch.object(PromptBuilder, "build_messages", spy_build),
        patch.object(runner.execution_engine, "execute", return_value=valid_drift),
    ):
        runner.run(
            "4",
            str(spec),
            model_name="test-model",
            executor="api",
            scope_gate="off",
        )

    assert len(captured_contexts) == 1
    ctx = captured_contexts[0]
    assert ctx is not None
    assert "# Bootstrapped Phase 4 Inputs" in ctx
    assert "drift_round: 1" in ctx
    assert "## Goldfish Audit Report: specs/US-041.audit.1.md" in ctx
    assert "effective_verdict: audited" in ctx
    assert "## Declared Write Scope Inventory" in ctx
    assert "- src/mod/*.py -> matched_files=30" in ctx
    assert "- src/extra.py -> matched_files=1" in ctx
    assert "- *.local -> matched_files=0" in ctx
    assert "- src/extra.py (3 lines)" in ctx
    assert "- src/mod/f00.py (2 lines)" in ctx
    assert "... (+6 more matched files omitted)" in ctx
    assert "DO_NOT_DUMP_SOURCE_BODY" not in ctx
    assert ".env.local" not in ctx
    assert ".git/hook.py" not in ctx
    assert ".venv/lib.py" not in ctx
    # scope_gate=off must not create any scope-gate report directory
    assert not (tmp_path / ".poseidon" / "scope-gate").exists()

    # Invalid write_scope pattern omits inventory without failing Phase 4
    bad_spec = tmp_path / "specs" / "US-041-bad.spec.md"
    bad_spec.write_text(
        spec_text.replace("  - src/mod/*.py", "  - ../escape.py"),
        encoding="utf-8",
    )
    bad_ctx = runner._bootstrap_drift_context(bad_spec, None)
    assert "# Bootstrapped Phase 4 Inputs" in bad_ctx
    assert "## Declared Write Scope Inventory" not in bad_ctx

    # Symlinks are skipped during the write_scope inventory walk
    symlinked_src = _write_doc(tmp_path, "src/mod/zz_link.py", "link = 1\n")
    real_is_symlink = Path.is_symlink

    def fake_walk_symlink(self: Path) -> bool:
        if self.name == symlinked_src.name:
            return True
        return real_is_symlink(self)

    with patch.object(Path, "is_symlink", fake_walk_symlink):
        sym_drift_ctx = runner._bootstrap_drift_context(spec, None)
    assert "- src/mod/*.py -> matched_files=30" in sym_drift_ctx
    assert "zz_link.py" not in sym_drift_ctx

    # Unconfined goldfish_audit path is rejected and omitted safely
    unconfined_spec = tmp_path / "specs" / "US-041-unconfined.spec.md"
    unconfined_spec.write_text(
        spec_text.replace(
            "goldfish_audit: specs/US-041.audit.1.md",
            "goldfish_audit: ../outside.audit.1.md",
        ),
        encoding="utf-8",
    )
    unconfined_ctx = runner._bootstrap_drift_context(unconfined_spec, None)
    assert "# Bootstrapped Phase 4 Inputs" in unconfined_ctx
    assert "## Goldfish Audit Report:" not in unconfined_ctx


# --- T-4 (AC-4): PromptBuilder pre-loaded context instruction ---------------


@pytest.mark.parametrize("phase_kind", ["goldfish", "drift"])
def test_t4_prompt_builder_includes_preloaded_line_only_when_applicable(
    phase_kind: str,
) -> None:
    builder = PromptBuilder()
    artifact = Path(f"specs/US-041.{phase_kind}.1.md")

    msgs_with_ctx = builder.build_messages(
        phase="1b" if phase_kind == "goldfish" else "4",
        spec_path=Path("specs/US-041.spec.md"),
        cold_memory="cold",
        context="# Bootstrapped\n",
        artifact_path=artifact,
        phase_kind=phase_kind,
    )
    assert _PRELOADED_LINE in msgs_with_ctx[-1]["content"]

    for empty_ctx in (None, "", "   "):
        msgs_empty = builder.build_messages(
            phase="1b" if phase_kind == "goldfish" else "4",
            spec_path=Path("specs/US-041.spec.md"),
            cold_memory="cold",
            context=empty_ctx,
            artifact_path=artifact,
            phase_kind=phase_kind,
        )
        assert _PRELOADED_LINE not in msgs_empty[-1]["content"]

    # API mode (artifact_path=None) omits the ownership-block line
    msgs_api = builder.build_messages(
        phase="1b" if phase_kind == "goldfish" else "4",
        spec_path=Path("specs/US-041.spec.md"),
        cold_memory="cold",
        context="# Bootstrapped\n",
        artifact_path=None,
        phase_kind=phase_kind,
    )
    assert _PRELOADED_LINE not in msgs_api[-1]["content"]


@pytest.mark.parametrize("phase_kind", ["context", "spec", "tdd", "odd"])
def test_t4_prompt_builder_omits_preloaded_line_for_other_phases(
    phase_kind: str,
) -> None:
    msgs = PromptBuilder().build_messages(
        phase=phase_kind,
        spec_path=Path("specs/US-041.spec.md"),
        cold_memory="cold",
        context="# Some context\n",
        artifact_path=Path("specs/US-041.out.md"),
        phase_kind=phase_kind,
    )
    assert _PRELOADED_LINE not in msgs[-1]["content"]


# --- T-5 (AC-5): context docs reflect US-041 --------------------------------


def test_t5_context_docs_document_us041_bootstrapping() -> None:
    orch_doc = (REPO_ROOT / "docs" / "context" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    prompt_doc = (REPO_ROOT / "docs" / "context" / "prompt.md").read_text(
        encoding="utf-8"
    )

    for token in (
        "US-041",
        "CONTEXT_DOC_PATTERN",
        "MAX_BOOTSTRAPPED_SCOPE_FILES",
        "--context",
        "US-029",
    ):
        assert token in orch_doc
    assert "US-041" in prompt_doc
    assert "Use the pre-loaded inputs in CONTEXT first" in prompt_doc
