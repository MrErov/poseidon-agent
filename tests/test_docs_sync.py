"""US-043: Public documentation, changelog, and context-overview sync contracts."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib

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


# --- US-045 T-1 (AC-1) & T-2 (AC-2): Version, metadata, lockfile, SECURITY, CHANGELOG ---


def test_us045_t1_package_metadata_version_lock_and_security() -> None:
    pyproject_data = tomllib.loads(
        (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    project = pyproject_data["project"]
    assert project["version"] == "4.8.0"
    assert (
        project["description"]
        == "Deterministic phase-governed execution engine for Keel Nav."
    )
    assert project["urls"] == {
        "Homepage": "https://poseidon-agent.apposters.com/",
        "Repository": "https://github.com/MrErov/poseidon-agent",
        "Issues": "https://github.com/MrErov/poseidon-agent/issues",
        "Changelog": "https://github.com/MrErov/poseidon-agent/blob/main/CHANGELOG.md",
    }

    version_py = (REPO_ROOT / "src" / "poseidon" / "version.py").read_text(
        encoding="utf-8"
    )
    assert '__version__ = "4.8.0"' in version_py

    lock_text = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8")
    assert re.search(
        r'name = "poseidon-agent"\s+version = "4\.8\.0"', lock_text
    ), "uv.lock must record poseidon-agent at version 4.8.0"
    if shutil.which("uv"):
        lock_check = subprocess.run(
            ["uv", "lock", "--check", "--offline"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert lock_check.returncode == 0, lock_check.stderr

    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert re.search(r"\|\s*4\.8\.x\s*\|\s*Yes\s*\|", security)
    assert re.search(r"\|\s*<\s*4\.8\s*\|\s*No\s*\|", security)
    assert "| 4.7.x" not in security


def test_t1_changelog_promotes_us028_through_us045_to_480() -> None:
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = [line.strip() for line in changelog.splitlines() if line.startswith("## ")]
    assert len(headings) >= 3
    assert headings[0] == "## [Unreleased]"
    assert headings[1] == "## [4.8.0] - 2026-12-24"
    assert headings[2].startswith("## [4.7.0]")

    unreleased_body = changelog.split(headings[0], 1)[1].split(headings[1], 1)[0]
    assert unreleased_body.strip() == "", "## [Unreleased] must be empty"

    release_section = changelog.split(headings[1], 1)[1].split(headings[2], 1)[0]
    bullet_lines = [
        line for line in release_section.splitlines() if line.lstrip().startswith("- **")
    ]
    bullets_blob = "\n".join(bullet_lines)
    for number in range(28, 46):
        spec_id = f"US-0{number}"
        assert spec_id in bullets_blob, f"{spec_id} missing from CHANGELOG [4.8.0] bullets"


# --- T-2 / US-045 T-4 (AC-4): Trilingual READMEs ---------------------------

_WHEN_NOT_HEADINGS = {
    "en": "## When NOT to use Poseidon",
    "es": "## Cuándo NO usar Poseidon",
    "pt": "## Quando NÃO usar o Poseidon",
}
_QUICKSTART_HEADINGS = {
    "en": "## Quickstart",
    "es": "## Inicio rápido",
    "pt": "## Início rápido",
}


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_t2_readmes_reflect_v480_pypi_when_not_and_capabilities(locale: str) -> None:
    text = README_BY_LOCALE[locale].read_text(encoding="utf-8")
    for token in (
        "v4.8.0",
        "4.8.x",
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
        "https://pypi.org/project/poseidon-agent/",
        "https://img.shields.io/pypi/v/poseidon-agent",
        'uv tool install "poseidon-agent[api]"',
        "uv tool install poseidon-agent",
    ):
        assert token in text, f"{token!r} missing from {locale} README"

    assert "git+https://" not in text, f"git+https:// install left in {locale} README"

    when_not = _WHEN_NOT_HEADINGS[locale]
    quickstart = _QUICKSTART_HEADINGS[locale]
    assert when_not in text, f"{when_not!r} missing from {locale} README"
    assert quickstart in text, f"{quickstart!r} missing from {locale} README"
    when_pos = text.index(when_not)
    quick_pos = text.index(quickstart)
    assert when_pos < quick_pos, f"{when_not!r} must precede {quickstart!r}"

    between = text[when_pos + len(when_not) : quick_pos]
    bullets = [line.strip() for line in between.splitlines() if line.lstrip().startswith("- ")]
    assert len(bullets) == 4, f"expected 4 bullets in {locale} {when_not}, got {len(bullets)}"
    lowered = "\n".join(bullets).lower()
    assert "claude code" in lowered and "codex" in lowered
    assert "prototyp" in lowered or "prototip" in lowered or "protótip" in lowered
    assert "spec" in lowered
    assert "sandbox" in lowered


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
        ".meta-skills/02..05",
        "SpecStateMachine",
        "ADR-0001",
    ):
        assert token in text, f"{token!r} missing from {locale} architecture guide"


@pytest.mark.parametrize("locale", ("en", "es", "pt"))
def test_us045_t5_installation_and_quickstart_use_pypi_and_keep_binaries(
    locale: str,
) -> None:
    install_text = GUIDE_BY_LOCALE[locale]("installation").read_text(encoding="utf-8")
    quick_text = GUIDE_BY_LOCALE[locale]("quickstart").read_text(encoding="utf-8")

    for name, body in (("installation", install_text), ("quickstart", quick_text)):
        assert 'uv tool install "poseidon-agent[api]"' in body, (
            f"missing [api] PyPI install in {locale} {name}"
        )
        assert "uv tool install poseidon-agent" in body, (
            f"missing no-extra PyPI install in {locale} {name}"
        )
        assert "git+https://" not in body, f"stale git+https:// install in {locale} {name}"
        assert "releases/latest" in body, f"missing standalone binary link in {locale} {name}"

    assert "uv pip install -e ." in install_text, (
        f"missing source install in {locale} installation guide"
    )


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
