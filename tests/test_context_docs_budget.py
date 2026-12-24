"""US-042: Size budget, structure, and contract-literal guards for slimmed context docs."""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTEXT_DIR = REPO_ROOT / "docs" / "context"

MAX_CONTEXT_DOC_CHARS = 5500
MIN_CONTEXT_DOC_CHARS = 1000

TARGET_DOCS = ("cli", "orchestrator", "shared_kernel")
EXPECTED_SECTIONS = [
    "## Purpose",
    "## Responsibilities",
    "## Public interface",
    "## Dependencies",
    "## Persistence / State",
    "## Commands",
    "## Gotchas / Observed tech debt",
    "## Last updated",
]

REQUIRED_LITERALS: dict[str, tuple[str, ...]] = {
    "cli": (
        "US-036",
        "tdd_evidence_path",
        "--scope-gate",
        "audit=ok|missing|invalid",
        "--test-command",
        "--allow-unverified-tdd",
    ),
    "orchestrator": (
        "US-029",
        "US-031",
        "verify_audit_evidence",
        "historical",
        "US-034",
        "_ODD_GATE_STATUSES",
        "_DRIFT_GATE_STATUSES",
        "scope_gate",
        "evidence_mode",
        "tdd_evidence",
        "US-039",
        "POSEIDON_TRACE",
        "step_count",
        "US-040",
        "artifact_adopted_after_timeout",
        "US-041",
        "CONTEXT_DOC_PATTERN",
        "MAX_BOOTSTRAPPED_SCOPE_FILES",
        "--context",
    ),
    "shared_kernel": (
        "US-036",
        "tdd_evidence_path",
        "US-039",
        "POSEIDON_TRACE",
        "step_count",
    ),
}


@pytest.mark.parametrize("name", TARGET_DOCS)
def test_t1_context_doc_within_character_budget(name: str) -> None:
    text = (CONTEXT_DIR / f"{name}.md").read_text(encoding="utf-8")
    assert MIN_CONTEXT_DOC_CHARS <= len(text) <= MAX_CONTEXT_DOC_CHARS, (
        f"docs/context/{name}.md length {len(text)} outside "
        f"[{MIN_CONTEXT_DOC_CHARS}, {MAX_CONTEXT_DOC_CHARS}]"
    )


def test_t1_combined_context_docs_within_budget() -> None:
    total = sum(
        len((CONTEXT_DIR / f"{name}.md").read_text(encoding="utf-8"))
        for name in TARGET_DOCS
    )
    assert total <= MAX_CONTEXT_DOC_CHARS * len(TARGET_DOCS)


@pytest.mark.parametrize("name", TARGET_DOCS)
def test_t2_context_doc_preserves_header_sections_and_last_updated(name: str) -> None:
    text = (CONTEXT_DIR / f"{name}.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines[0] == f"# CONTEXT: {name}"
    headings = [line for line in lines if line.startswith("## ")]
    assert headings == EXPECTED_SECTIONS

    last_updated_idx = lines.index("## Last updated")
    tail = "\n".join(lines[last_updated_idx + 1 :])
    assert "2026-12-24 (US-042)" in tail


@pytest.mark.parametrize("name", TARGET_DOCS)
def test_t3_context_doc_retains_required_contract_literals(name: str) -> None:
    text = (CONTEXT_DIR / f"{name}.md").read_text(encoding="utf-8")
    for literal in REQUIRED_LITERALS[name]:
        assert literal in text, f"missing {literal!r} in docs/context/{name}.md"

    if name == "shared_kernel":
        metrics_lines = [
            line for line in text.splitlines() if line.startswith("- **metrics.py**:")
        ]
        assert len(metrics_lines) == 1
        for token in (
            "US-038",
            "ArtifactSaveError",
            "ArtifactValidationError",
            "INVALID_ARTIFACTS",
        ):
            assert token in metrics_lines[0]
