"""Shared compliant spec and Goldfish report fixtures for US-023 tests."""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml


def make_spec(
    *,
    us_id: str = "US-001",
    spec_version: str = "0.3.0",
    status: str = "draft",
    goldfish_audit: str = "pending",
    drift_report: str = "pending",
    created_at: str | None = None,
    max_lines: int = 120,
    title: str | None = None,
    story: str | None = None,
    out_of_scope: str = "- Nothing else.",
    contracts: str = "Contract body.",
    extra_body: str = "",
    extra_frontmatter: dict[str, Any] | None = None,
) -> str:
    created = created_at or date.today().isoformat()
    frontmatter: dict[str, Any] = {
        "template": "spec",
        "version": "0.1.0",
        "phase": 1,
        "consumed_by": ["01-sdd-spec-writer", "02-egm-goldfish-audit"],
        "estimated_tokens_to_fill": "2000-4000",
        "max_lines": max_lines,
        "us_id": us_id,
        "spec_version": spec_version,
        "created_by": "01-sdd-spec-writer",
        "created_at": created,
        "status": status,
        "goldfish_audit": goldfish_audit,
        "drift_report": drift_report,
    }
    if extra_frontmatter:
        frontmatter.update(extra_frontmatter)
    rendered = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True)
    # Keep the date unquoted like the real specs in this repository.
    rendered = rendered.replace(
        f"created_at: '{created}'\n", f"created_at: {created}\n"
    )
    heading = title or f"{us_id} — Test"
    if not heading.startswith("#"):
        heading = f"# {heading}"
    story_text = story or (
        "**As a** Navigator, **I want** a valid spec, "
        "**so that** Goldfish audits it."
    )
    body = (
        f"\n{heading}\n\n"
        "## 1. [M] User Story\n\n"
        f"{story_text}\n\n"
        "**Explicit out of scope:**\n"
        f"{out_of_scope}\n\n"
        "## 2. [M] Acceptance Criteria\n\n"
        "| AC-1 | Given | When | Then |\n"
        "| AC-2 | Given | When | Then |\n"
        "| AC-3 | Given | When | Then |\n\n"
        "## 3. [M] Interface Contracts\n\n"
        f"{contracts}\n"
        f"{extra_body}\n"
        "## 4. [M] Test Plan\n\n"
        "| T-1 | AC-1 | unit | test |\n"
        "| T-2 | AC-2 | unit | test |\n"
        "| T-3 | AC-3 | unit | test |\n\n"
        "## 7. [M] Exit Gate (self-check)\n\n"
        "| G1 | Done | [x] |\n\n"
        "## 8. [M] Traceability Metadata\n\n"
        f"us_id: {us_id}\n"
    )
    return f"---\n{rendered}---\n{body}"


def make_report(
    *,
    spec_id: str = "US-001",
    spec_version: str = "0.3.0",
    audit_round: int = 1,
    verdict: str = "audited",
    effective_verdict: str | None = None,
    blocking: int | None = None,
    warning: int = 0,
    info: int = 0,
    audited_at: str | None = None,
    audited_by: str = "02-egm-goldfish-audit",
    override_rows: list[str] | None = None,
    extra_body: str = "",
    note: str = "Valid audit.",
) -> str:
    if blocking is None:
        blocking = 0 if verdict == "audited" else 1
    effective = verdict if effective_verdict is None else effective_verdict
    if (
        override_rows is None
        and verdict == "rejected"
        and effective == "audited"
    ):
        override_rows = [
            f"| O{index} | `B{index}` | Navigator | 2026-12-17 | "
            f"Accepted for release | AC-{index} |"
            for index in range(1, blocking + 1)
        ]
    frontmatter = {
        "audit": "goldfish",
        "version": "0.1.0",
        "spec_id": spec_id,
        "spec_version_audited": spec_version,
        "verdict": verdict,
        "effective_verdict": effective,
        "findings_blocking": blocking,
        "findings_warning": warning,
        "findings_info": info,
        "audited_at": audited_at or date.today().isoformat(),
        "audited_by": audited_by,
        "audit_round": audit_round,
    }
    rendered = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True)

    def _section(name: str, count: int, prefix: str) -> str:
        if count == 0:
            content = "None."
        else:
            rows = "\n".join(
                f"| {prefix}{index} | LOGIC | AC-{index} | Finding {index} |"
                for index in range(1, count + 1)
            )
            content = (
                "| # | Category | Location | Finding |\n"
                "|---|----------|----------|---------|\n"
                f"{rows}"
            )
        return f"## {name} ({count})\n\n{content}\n"

    if override_rows is None:
        overrides = "None."
    else:
        header = (
            "| # | Overrides finding | Navigator | Date | Justification | Scope |\n"
            "|---|-------------------|-----------|------|---------------|-------|\n"
        )
        overrides = header + "\n".join(override_rows)

    body = (
        f"\n# GOLDFISH AUDIT: {spec_id} — Test\n\n"
        "## Verdict\n\n"
        f"**{verdict}** — {blocking} blocking, {warning} warning, {info} info.\n\n"
        + _section("Blocking findings", blocking, "B")
        + "\n"
        + _section("Warnings", warning, "W")
        + "\n"
        + _section("Info", info, "I")
        + "\n## 8. Navigator overrides\n\n"
        f"{overrides}\n\n"
        "## Auditor's note\n\n"
        f"{note}{extra_body}\n"
    )
    return f"---\n{rendered}---\n{body}"


def write_audit_report(
    path: Path,
    *,
    spec_id: str = "US-001",
    spec_version: str = "0.3.0",
    audit_round: int | None = None,
    audited_at: str | None = None,
    verdict: str = "audited",
    effective_verdict: str | None = None,
    blocking: int | None = None,
    override_rows: list[str] | None = None,
) -> Path:
    """Write a valid Goldfish report for a spec fixture.

    Defaults to yesterday's date so the Phase 2 gate must use historical mode.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    if audit_round is None:
        match = re.search(r"\.audit\.(\d+)\.md$", path.name)
        audit_round = int(match.group(1)) if match else 1
    if audited_at is None:
        audited_at = (date.today() - timedelta(days=1)).isoformat()
    content = make_report(
        spec_id=spec_id,
        spec_version=spec_version,
        audit_round=audit_round,
        verdict=verdict,
        effective_verdict=effective_verdict,
        blocking=blocking,
        audited_at=audited_at,
        override_rows=override_rows,
    )
    path.write_text(content, encoding="utf-8")
    return path
