"""US-043: Public documentation, changelog, and context-overview sync contracts."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

README_BY_LOCALE = {
    "en": REPO_ROOT / "README.md",
    "es": REPO_ROOT / "README.es.md",
    "pt": REPO_ROOT / "README.pt.md",
}

GUIDE_BY_LOCALE = {
    "en": lambda name: REPO_ROOT / "docs" / f"{name}.md",
    "es": lambda name: REPO_ROOT / "docs" / "es" / f"{name}.md",
    "pt": lambda name: REPO_ROOT / "docs" / "pt" / f"{name}.md",
}

_MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL)


# --- T-1 (AC-1): CHANGELOG.md [Unreleased] covers US-031..US-042 -----------


def test_t1_changelog_unreleased_covers_us031_through_us042_and_version_stays_470() -> None:
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = [line.strip() for line in changelog.splitlines() if line.startswith("## ")]
    assert len(headings) >= 2
    assert headings[0] == "## [Unreleased]"
    assert headings[1].startswith("## [4.7.0]")

    unreleased_section = changelog.split(headings[1], 1)[0]
    bullet_lines = [
        line for line in unreleased_section.splitlines() if line.lstrip().startswith("- **")
    ]
    bullets_blob = "\n".join(bullet_lines)
    for number in range(31, 43):
        spec_id = f"US-0{number}"
        assert spec_id in bullets_blob, f"{spec_id} missing from CHANGELOG [Unreleased] bullets"

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'version = "4.7.0"' in pyproject


# --- T-2 (AC-2): Trilingual READMEs ----------------------------------------


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_t2_readmes_reflect_us031_through_us042_capabilities(locale: str) -> None:
    text = README_BY_LOCALE[locale].read_text(encoding="utf-8")
    for token in (
        "v4.7.0",
        "English",
        "Español",
        "Português",
        "POSEIDON_TRACE=1",
        "--disable-slash-commands",
        "cli_timeout_seconds",
        "artifact_adopted_after_timeout",
        "audit_round",
        "drift_round",
        "write_scope",
    ):
        assert token in text, f"{token!r} missing from {locale} README"


# --- T-3 (AC-3): Trilingual observability guides ---------------------------


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_t3_observability_guides_document_traces_step_count_and_adoption(locale: str) -> None:
    text = GUIDE_BY_LOCALE[locale]("observability").read_text(encoding="utf-8")
    for token in (
        "POSEIDON_TRACE=1",
        ".poseidon/traces/<run_id>.jsonl",
        "[REDACTED]",
        "256 KiB",
        "step_count",
        "llm_response",
        "artifact_adopted_after_timeout",
    ):
        assert token in text, f"{token!r} missing from {locale} observability guide"


# --- T-4 (AC-4): Trilingual executors, usage, and architecture guides ------


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_t4_executors_guides_document_flags_timeouts_and_adoption(locale: str) -> None:
    text = GUIDE_BY_LOCALE[locale]("executors").read_text(encoding="utf-8")
    for token in (
        "--disable-slash-commands",
        "roles.<r>.timeout_seconds",
        "cli_timeout_seconds",
        "300.0",
        "artifact_adopted_after_timeout",
    ):
        assert token in text, f"{token!r} missing from {locale} executors guide"


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_t4_usage_guides_document_timeouts_checks_traces_and_bootstrapping(
    locale: str,
) -> None:
    text = GUIDE_BY_LOCALE[locale]("usage").read_text(encoding="utf-8")
    for token in (
        "cli_timeout_seconds",
        "poseidon checks verify",
        "POSEIDON_TRACE=1",
        "audit=ok|missing|invalid",
        "audit_round",
        "drift_round",
        "goldfish_audit",
        "write_scope",
    ):
        assert token in text, f"{token!r} missing from {locale} usage guide"


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_t4_architecture_guides_document_antigravity_gates_and_bootstrapping(
    locale: str,
) -> None:
    text = GUIDE_BY_LOCALE[locale]("architecture").read_text(encoding="utf-8")
    match = _MERMAID_BLOCK_RE.search(text)
    assert match is not None, f"missing mermaid block in {locale} architecture guide"
    mermaid_body = match.group(1)
    assert "Antigravity" in mermaid_body, (
        f"Antigravity missing from mermaid block in {locale} architecture guide"
    )
    outside_mermaid = text[: match.start()] + text[match.end() :]
    assert "Antigravity" in outside_mermaid, (
        f"Antigravity missing from prose/table in {locale} architecture guide"
    )
    for token in (
        "verify_audit_evidence",
        "US-031",
        "US-034",
        "US-041",
        "CONTEXT_DOC_PATTERN",
        "MAX_BOOTSTRAPPED_SCOPE_FILES",
    ):
        assert token in text, f"{token!r} missing from {locale} architecture guide"


# --- T-5 (AC-5): Context overview, dependency map, and risk register -------


def test_t5_context_overview_dependency_map_and_risk_register_are_current() -> None:
    ctx_dir = REPO_ROOT / "docs" / "context"
    overview = (ctx_dir / "00-overview.md").read_text(encoding="utf-8")
    dep_map = (ctx_dir / "01-dependency-map.md").read_text(encoding="utf-8")
    risks = (ctx_dir / "02-risk-register.md").read_text(encoding="utf-8")

    # 00-overview.md bounded-context module placement
    overview_lines = overview.splitlines()
    sk_line = next(line for line in overview_lines if "`shared_kernel`" in line)
    orch_line = next(line for line in overview_lines if "`orchestrator`" in line)
    cli_line = next(line for line in overview_lines if "`cli`" in line)
    for mod in ("goldfish_contract.py", "evidence.py", "checks.py"):
        assert mod in sk_line
    assert "scope_gate.py" in orch_line
    assert "snapshots.py" in cli_line

    # 01-dependency-map.md data stores and module references
    assert "## Data stores" in dep_map
    data_stores = dep_map.split("## Data stores", 1)[1]
    for store in (
        ".poseidon/traces/<run_id>.jsonl",
        ".poseidon/evidence/",
        ".poseidon/scope-gate/",
    ):
        assert store in data_stores
    for mod in ("goldfish_contract", "scope_gate", "evidence", "checks", "snapshots"):
        assert mod in dep_map

    # 02-risk-register.md R12, R13, R14 rows matching 5-column schema
    expected_rows = {
        "R12": ("shared_kernel", "POSEIDON_TRACE", "low"),
        "R13": ("execution", "cli_timeout_seconds", "low"),
        "R14": ("orchestrator", "artifact_adopted_after_timeout", "low"),
    }
    for row_id, (ctx_name, keyword, severity) in expected_rows.items():
        matching = [line for line in risks.splitlines() if line.startswith(f"| {row_id} |")]
        assert len(matching) == 1, f"expected single {row_id} row in 02-risk-register.md"
        cells = [cell.strip() for cell in matching[0].strip().strip("|").split("|")]
        assert len(cells) == 5, f"{row_id} row must have 5 columns"
        assert cells[0] == row_id
        assert cells[1] == ctx_name
        assert keyword in cells[2] or keyword in cells[3]
        assert cells[4] == severity
