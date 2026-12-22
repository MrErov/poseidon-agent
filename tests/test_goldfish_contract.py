"""US-023: Goldfish audit robustness contracts (TDD seed)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yaml
from rich.console import Console
from typer.testing import CliRunner

from poseidon import utils
from poseidon.core import PhaseRunner
from poseidon.exceptions import ArtifactValidationError, InputValidationError
from poseidon.goldfish_contract import (
    validate_goldfish_report,
    validate_spec_for_goldfish,
)
from poseidon.main import app
from poseidon.types import _split_frontmatter

TODAY = date(2026, 12, 17)
SPEC_ID = "US-999"
SPEC_VERSION = "0.3.0"
AUDIT_ROUND = 2

_SPEC_DEFAULTS: dict[str, object] = {
    "template": "spec",
    "version": "0.1.0",
    "phase": 1,
    "consumed_by": ["01-sdd-spec-writer", "02-egm-goldfish-audit"],
    "estimated_tokens_to_fill": "2000-4000",
    "max_lines": 120,
    "us_id": SPEC_ID,
    "spec_version": SPEC_VERSION,
    "created_by": "01-sdd-spec-writer",
    "created_at": "2026-12-16",
    "status": "draft",
    "goldfish_audit": "pending",
    "drift_report": "pending",
}

_REPORT_DEFAULTS: dict[str, object] = {
    "audit": "goldfish",
    "version": "0.1.0",
    "spec_id": SPEC_ID,
    "spec_version_audited": SPEC_VERSION,
    "verdict": "audited",
    "effective_verdict": "audited",
    "findings_blocking": 0,
    "findings_warning": 0,
    "findings_info": 0,
    "audited_at": TODAY.isoformat(),
    "audited_by": "02-egm-goldfish-audit",
    "audit_round": AUDIT_ROUND,
}

_SPEC_BODY = """# SPEC: US-999 — Test

## 1. [M] User Story

**As a** Navigator, **I want** a valid spec, **so that** Goldfish audits it.

**Explicit out of scope:**
- Nothing else.

## 2. [M] Acceptance Criteria

| AC-1 | Given | When | Then |
| AC-2 | Given | When | Then |
| AC-3 | Given | When | Then |

## 3. [M] Interface Contracts

Contract body.

## 4. [M] Test Plan

| T-1 | AC-1 | unit | test |
| T-2 | AC-2 | unit | test |
| T-3 | AC-3 | unit | test |

## 7. [M] Exit Gate (self-check)

| G1 | Done | [x] |

## 8. [M] Traceability Metadata

us_id: US-999
"""


def _frontmatter_block(data: dict[str, object]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _spec(
    *,
    meta: dict[str, object] | None = None,
    remove: tuple[str, ...] = (),
    body: str = _SPEC_BODY,
) -> str:
    data = dict(_SPEC_DEFAULTS)
    if meta:
        data.update(meta)
    for key in remove:
        data.pop(key, None)
    return f"---\n{_frontmatter_block(data)}---\n{body}"


def _report(
    *,
    meta: dict[str, object] | None = None,
    remove: tuple[str, ...] = (),
    verdict: str = "audited",
    effective_verdict: str | None = None,
    blocking: int = 0,
    warning: int = 0,
    info: int = 0,
    blocking_rows: list[str] | None = None,
    warning_rows: list[str] | None = None,
    info_rows: list[str] | None = None,
    override_rows: list[str] | None = None,
    body_prefix: str = "# GOLDFISH AUDIT: US-999 — Test\n",
    note: str = "Valid audit.",
) -> str:
    data = dict(_REPORT_DEFAULTS)
    data["verdict"] = verdict
    data["effective_verdict"] = (
        verdict if effective_verdict is None else effective_verdict
    )
    data["findings_blocking"] = blocking
    data["findings_warning"] = warning
    data["findings_info"] = info
    if meta:
        data.update(meta)
    for key in remove:
        data.pop(key, None)

    def _rows(prefix: str, count: int, provided: list[str] | None) -> str:
        if provided is not None:
            return "\n".join(provided)
        return "\n".join(
            f"| {prefix}{index} | LOGIC | AC-{index} | Finding {index} |"
            for index in range(1, count + 1)
        )

    def _section(name: str, count: int, prefix: str, provided: list[str] | None) -> str:
        rows = _rows(prefix, count, provided)
        table_header = "| # | Category | Location | Finding |\n"
        table_sep = "|---|----------|----------|---------|\n"
        content = "None." if count == 0 and provided is None else f"{table_header}{table_sep}{rows}"
        return f"## {name} ({count})\n\n{content}\n"

    if override_rows is None:
        overrides = "None."
    else:
        table_header = (
            "| # | Overrides finding | Navigator | Date | Justification | Scope |\n"
        )
        table_sep = "|---|-------------------|-----------|------|---------------|-------|\n"
        overrides = f"{table_header}{table_sep}" + "\n".join(override_rows)

    body = (
        f"\n{body_prefix}\n"
        "## Verdict\n\n"
        f"**{verdict}** — {blocking} blocking, {warning} warning, {info} info.\n\n"
        + _section("Blocking findings", blocking, "B", blocking_rows)
        + "\n"
        + _section("Warnings", warning, "W", warning_rows)
        + "\n"
        + _section("Info", info, "I", info_rows)
        + "\n## 8. Navigator overrides\n\n"
        f"{overrides}\n\n"
        "## Auditor's note\n\n"
        f"{note}\n"
    )
    return f"---\n{_frontmatter_block(data)}---\n{body}"


def _override_row(index: int, finding: int = 1) -> str:
    return (
        f"| O{index} | `B{finding}` | Alice | 2026-12-17 | "
        "Accepted for release | AC-1 |"
    )


def _body_after_frontmatter(report: str) -> str:
    parts = _split_frontmatter(report)
    assert parts is not None
    _, _, closing = parts
    lines = closing.splitlines(keepends=True)
    return "".join(lines[1:])


def _set_body_line_count(report: str, target: int) -> str:
    closing = _body_after_frontmatter(report)
    current = len(closing.splitlines())
    if current < target:
        report = report.rstrip("\n") + "\n" + ("filler line\n" * (target - current))
    return report


def _set_total_line_count(content: str, target: int) -> str:
    current = len(content.splitlines())
    if current < target:
        content = content.rstrip("\n") + "\n" + ("filler line\n" * (target - current))
    return content


# --- T-1: validate_spec_for_goldfish (AC-1) --------------------------------


def test_valid_spec_passes_and_performs_no_writes(tmp_path: Path) -> None:
    before = sorted(str(path) for path in tmp_path.rglob("*"))
    validate_spec_for_goldfish(_spec(), root=tmp_path, today=TODAY)
    assert sorted(str(path) for path in tmp_path.rglob("*")) == before


def test_spec_accepts_yaml_native_date_for_created_at(tmp_path: Path) -> None:
    content = _spec().replace("created_at: '2026-12-16'", "created_at: 2026-12-16")
    validate_spec_for_goldfish(content, root=tmp_path, today=TODAY)


@pytest.mark.parametrize(
    "content",
    [
        "",
        "# no frontmatter",
        "---\n- a list\n---\nbody",
        "---\nkey: [unclosed\n---\nbody",
    ],
)
def test_spec_rejects_invalid_frontmatter(tmp_path: Path, content: str) -> None:
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(content, root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: spec frontmatter"


@pytest.mark.parametrize(
    "meta",
    [
        {"template": "other"},
        {"template": 1},
        {"version": ""},
        {"version": 1},
        {"phase": True},
        {"phase": 2},
        {"phase": "1"},
        {"consumed_by": []},
        {"consumed_by": "01-sdd-spec-writer"},
        {"consumed_by": [""]},
        {"consumed_by": [1]},
        {"estimated_tokens_to_fill": "   "},
        {"us_id": ""},
        {"spec_version": "  "},
        {"created_by": ""},
        {"status": None},
        {"goldfish_audit": ""},
        {"drift_report": 5},
    ],
)
def test_spec_rejects_invalid_metadata(tmp_path: Path, meta: dict[str, object]) -> None:
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(meta=meta), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: spec metadata"


@pytest.mark.parametrize(
    "key",
    [
        "estimated_tokens_to_fill",
        "us_id",
        "spec_version",
        "created_by",
        "status",
        "goldfish_audit",
        "drift_report",
    ],
)
def test_spec_rejects_missing_required_metadata(tmp_path: Path, key: str) -> None:
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(remove=(key,)), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: spec metadata"


@pytest.mark.parametrize(
    "created_at",
    ["2026-13-01", "2026-02-30", "17-12-2026", "2026/12/17", "2026-12-17T00:00:00", 20261217],
)
def test_spec_rejects_invalid_created_at(tmp_path: Path, created_at: object) -> None:
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(
            _spec(meta={"created_at": created_at}), root=tmp_path, today=TODAY
        )
    assert str(excinfo.value) == "spec gate failed: invalid created_at"


def test_spec_rejects_future_created_at(tmp_path: Path) -> None:
    future = (TODAY + timedelta(days=1)).isoformat()
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(
            _spec(meta={"created_at": future}), root=tmp_path, today=TODAY
        )
    assert str(excinfo.value) == "spec gate failed: future created_at"


def test_spec_max_lines_boundary_and_default(tmp_path: Path) -> None:
    base = _spec()
    padded = _set_total_line_count(base, 120)
    assert len(padded.splitlines()) == 120
    validate_spec_for_goldfish(padded, root=tmp_path, today=TODAY)

    too_long = _set_total_line_count(base, 121)
    assert len(too_long.splitlines()) == 121
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(too_long, root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: too long: 121 > 120"

    defaulted = _spec(remove=("max_lines",))
    validate_spec_for_goldfish(_set_total_line_count(defaulted, 120), root=tmp_path, today=TODAY)
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(
            _set_total_line_count(defaulted, 121), root=tmp_path, today=TODAY
        )
    assert str(excinfo.value) == "spec gate failed: too long: 121 > 120"

    custom = _spec(meta={"max_lines": 50})
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(
            _set_total_line_count(custom, 51), root=tmp_path, today=TODAY
        )
    assert str(excinfo.value) == "spec gate failed: too long: 51 > 50"


@pytest.mark.parametrize("max_lines", [0, -1, True, "120", 1.5])
def test_spec_rejects_invalid_max_lines(tmp_path: Path, max_lines: object) -> None:
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(
            _spec(meta={"max_lines": max_lines}), root=tmp_path, today=TODAY
        )
    assert str(excinfo.value) == "spec gate failed: invalid max_lines"


@pytest.mark.parametrize(
    "boilerplate",
    [
        "> **How to use this template:** copy it",
        "  > Limit: 120 lines",
    ],
)
def test_spec_rejects_template_boilerplate(tmp_path: Path, boilerplate: str) -> None:
    content = _spec(body=_SPEC_BODY + f"\n{boilerplate}\n")
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(content, root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: template boilerplate"


@pytest.mark.parametrize(
    "body",
    [
        _SPEC_BODY.replace("## 8. [M] Traceability Metadata", "## 8. Traceability Metadata"),
        _SPEC_BODY + "\n## 9. [M] Extra\n",
        _SPEC_BODY + "\n## 2. [M] Duplicate\n",
        _SPEC_BODY.replace("## 3. [M] Interface Contracts\n\nContract body.\n", ""),
        _SPEC_BODY.replace("## 7. [M] Exit Gate (self-check)", "## Seven. [M] Exit Gate"),
    ],
)
def test_spec_rejects_invalid_sections(tmp_path: Path, body: str) -> None:
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: invalid sections"


def test_spec_ignores_non_level_two_headings(tmp_path: Path) -> None:
    body = _SPEC_BODY + "\n### not a level two heading\n"
    validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)


@pytest.mark.parametrize(
    "old",
    ["**As a**", "**I want**", "**so that**"],
)
def test_spec_rejects_g1_missing_story_token(tmp_path: Path, old: str) -> None:
    body = _SPEC_BODY.replace(old, "PLACEHOLDER")
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: gate G1"


@pytest.mark.parametrize(
    "replacement",
    [
        "",
        "**Explicit out of scope:** : * _ ` > -",
    ],
)
def test_spec_rejects_g2_missing_or_empty_scope(tmp_path: Path, replacement: str) -> None:
    old = "**Explicit out of scope:**\n- Nothing else."
    body = _SPEC_BODY.replace(old, replacement)
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: gate G2"


@pytest.mark.parametrize(
    "ac_lines",
    [
        "| AC-1 | Given | When | Then |\n| AC-2 | Given | When | Then |",
        "\n".join(f"| AC-{i} | x | x | x |" for i in range(1, 9)),
        "| AC-1 | x | x | x |\n| AC-1 | x | x | x |\n| AC-2 | x | x | x |",
    ],
)
def test_spec_rejects_g3_ac_count(tmp_path: Path, ac_lines: str) -> None:
    ac_rows = (
        "| AC-1 | Given | When | Then |\n"
        "| AC-2 | Given | When | Then |\n"
        "| AC-3 | Given | When | Then |"
    )
    body = _SPEC_BODY.replace(ac_rows, ac_lines)
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: gate G3"


def test_spec_rejects_g4_ac_missing_from_tests(tmp_path: Path) -> None:
    body = _SPEC_BODY.replace("| T-3 | AC-3 | unit | test |", "| T-3 | AC-9 | unit | test |")
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: gate G4"


@pytest.mark.parametrize("section3", ["\n---\n\n", "   \n---\n"])
def test_spec_rejects_g5_empty_contract(tmp_path: Path, section3: str) -> None:
    body = _SPEC_BODY.replace("Contract body.\n", section3)
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: gate G5"


def test_spec_context_docs_existing_and_missing_order(tmp_path: Path) -> None:
    docs = tmp_path / "docs" / "context"
    docs.mkdir(parents=True)
    (docs / "present.md").write_text("# Present\n", encoding="utf-8")
    body = _SPEC_BODY.replace(
        "Contract body.",
        "See `docs/context/present.md` and `docs/context/missing.md`.",
    )
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: missing context doc: docs/context/missing.md"

    (docs / "missing.md").write_text("# Missing\n", encoding="utf-8")
    validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    (docs / "present.md").unlink()
    with pytest.raises(InputValidationError) as excinfo:
        validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)
    assert str(excinfo.value) == "spec gate failed: missing context doc: docs/context/present.md"


def test_spec_optional_sections_5_and_6_allowed(tmp_path: Path) -> None:
    body = _SPEC_BODY.replace(
        "## 7. [M] Exit Gate (self-check)",
        "## 5. [O] Dependencies\n\nNone.\n\n"
        "## 6. [O] Notes\n\nNone.\n\n"
        "## 7. [M] Exit Gate (self-check)",
    )
    validate_spec_for_goldfish(_spec(body=body), root=tmp_path, today=TODAY)

# --- T-2: validate_goldfish_report (AC-3, AC-4) -----------------------------


def _validate_report(content: str, **overrides: object) -> None:
    params: dict[str, object] = {
        "spec_id": SPEC_ID,
        "spec_version": SPEC_VERSION,
        "audit_round": AUDIT_ROUND,
        "today": TODAY,
    }
    params.update(overrides)
    validate_goldfish_report(content, **params)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "report",
    [
        _report(),
        _report(verdict="rejected", blocking=1),
        _report(
            verdict="rejected",
            effective_verdict="audited",
            blocking=1,
            override_rows=[_override_row(1)],
        ),
        _report(
            verdict="rejected",
            effective_verdict="audited",
            blocking=2,
            override_rows=[_override_row(1, 1), _override_row(2, 2)],
        ),
        _report(warning=1, info=1),
    ],
)
def test_valid_reports_pass_and_no_writes(tmp_path: Path, report: str) -> None:
    before = sorted(str(path) for path in tmp_path.rglob("*"))
    _validate_report(report)
    assert sorted(str(path) for path in tmp_path.rglob("*")) == before


def test_report_accepts_yaml_native_date_for_audited_at() -> None:
    report = _report().replace("audited_at: '2026-12-17'", "audited_at: 2026-12-17")
    _validate_report(report)


@pytest.mark.parametrize(
    "report",
    [
        "",
        "# no frontmatter",
        "---\n- list\n---\nbody",
        "---\nkey: [unclosed\n---\nbody",
    ],
)
def test_report_rejects_invalid_frontmatter(report: str) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(report)
    assert str(excinfo.value) == "invalid frontmatter"


@pytest.mark.parametrize(
    ("meta", "expected"),
    [
        ({"audit": "other"}, "audit marker"),
        ({"version": ""}, "version"),
        ({"version": 1}, "version"),
        ({"spec_id": "US-001"}, "spec_id mismatch"),
        ({"spec_id": 999}, "spec_id mismatch"),
        ({"spec_version_audited": "9.9.9"}, "spec_version mismatch"),
        ({"verdict": "maybe"}, "invalid verdict: maybe"),
        ({"effective_verdict": "maybe"}, "invalid effective_verdict: maybe"),
        ({"audited_by": "someone"}, "invalid audited_by"),
    ],
)
def test_report_rejects_frontmatter_fields(
    meta: dict[str, object], expected: str
) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(_report(meta=meta))
    assert str(excinfo.value) == expected


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("audit", "audit marker"),
        ("version", "version"),
        ("spec_id", "spec_id mismatch"),
        ("spec_version_audited", "spec_version mismatch"),
        ("verdict", "missing verdict"),
        ("effective_verdict", "missing effective_verdict"),
        ("findings_blocking", "invalid findings_blocking"),
        ("findings_warning", "invalid findings_warning"),
        ("findings_info", "invalid findings_info"),
        ("audited_at", "invalid audited_at"),
        ("audited_by", "invalid audited_by"),
        ("audit_round", "invalid audit_round"),
    ],
)
def test_report_rejects_missing_frontmatter_fields(key: str, expected: str) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(_report(remove=(key,)))
    assert str(excinfo.value) == expected


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("findings_blocking", -1, "invalid findings_blocking"),
        ("findings_blocking", True, "invalid findings_blocking"),
        ("findings_blocking", "0", "invalid findings_blocking"),
        ("findings_warning", -1, "invalid findings_warning"),
        ("findings_warning", False, "invalid findings_warning"),
        ("findings_info", -1, "invalid findings_info"),
        ("findings_info", "many", "invalid findings_info"),
        ("audit_round", 0, "invalid audit_round"),
        ("audit_round", True, "invalid audit_round"),
        ("audit_round", "2", "invalid audit_round"),
        ("audit_round", 1, "incoherent audit_round"),
    ],
)
def test_report_rejects_invalid_counters_and_round(
    key: str, value: object, expected: str
) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(_report(meta={key: value}))
    assert str(excinfo.value) == expected


@pytest.mark.parametrize(
    "audited_at",
    ["2026-13-01", "2026-02-30", "17-12-2026", "2026/12/17", 20261217],
)
def test_report_rejects_invalid_audited_at(audited_at: object) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(_report(meta={"audited_at": audited_at}))
    assert str(excinfo.value) == "invalid audited_at"


@pytest.mark.parametrize("delta", [1, -1])
def test_report_rejects_stale_audited_at(delta: int) -> None:
    stale = (TODAY + timedelta(days=delta)).isoformat()
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(_report(meta={"audited_at": stale}))
    assert str(excinfo.value) == "stale audited_at"


@pytest.mark.parametrize("delta", [1, -1])
def test_report_historical_mode_accepts_other_date(delta: int) -> None:
    audited_at = (TODAY + timedelta(days=delta)).isoformat()
    _validate_report(_report(meta={"audited_at": audited_at}), historical=True)


@pytest.mark.parametrize(
    "audited_at", ["2026-13-01", "2026-02-30", 20261217]
)
def test_report_historical_mode_rejects_invalid_audited_at(
    audited_at: object,
) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(
            _report(meta={"audited_at": audited_at}), historical=True
        )
    assert str(excinfo.value) == "invalid audited_at"


def test_report_historical_mode_keeps_other_checks() -> None:
    stale = (TODAY + timedelta(days=1)).isoformat()
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(
            _report(meta={"audited_at": stale, "spec_id": "US-000"}),
            historical=True,
        )
    assert str(excinfo.value) == "spec_id mismatch"


@pytest.mark.parametrize(
    ("verdict", "blocking", "effective"),
    [
        ("audited", 1, "audited"),
        ("rejected", 0, "rejected"),
    ],
)
def test_report_rejects_incoherent_verdict_findings(
    verdict: str, blocking: int, effective: str
) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(
            _report(
                verdict=verdict,
                effective_verdict=effective,
                blocking=blocking,
            )
        )
    assert str(excinfo.value) == "incoherent verdict/findings"


def test_report_body_line_limit_200_passes_201_fails() -> None:
    base = _report()
    at_limit = _set_body_line_count(base, 200)
    assert len(_body_after_frontmatter(at_limit).splitlines()) == 200
    _validate_report(at_limit)

    overLimit = _set_body_line_count(base, 201)
    assert len(_body_after_frontmatter(overLimit).splitlines()) == 201
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(overLimit)
    assert str(excinfo.value) == "report too long: 201 > 200"


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("# GOLDFISH AUDIT: US-999 — Test", "# Audit", "missing section: title"),
        ("## Verdict", "## Verdicto", "missing section: verdict"),
        ("## 8. Navigator overrides", "## 8. Overrides", "missing section: overrides"),
        ("## Auditor's note", "## Auditor note", "missing section: note"),
        ("## Blocking findings (0)", "## Blockers (0)", "missing section: blocking"),
        ("## Warnings (0)", "## Warnings", "missing section: warning"),
        ("## Info (0)", "## Observations (0)", "missing section: info"),
        ("## Blocking findings (0)", "## Blocking findings (1)", "count mismatch: blocking"),
        ("## Warnings (0)", "## Warnings (2)", "count mismatch: warning"),
        ("## Info (0)", "## Info (many)", "count mismatch: info"),
    ],
)
def test_report_rejects_missing_sections_and_count_mismatch(
    old: str, new: str, expected: str
) -> None:
    report = _report().replace(old, new)
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(report)
    assert str(excinfo.value) == expected


def test_report_requires_none_line_for_zero_findings() -> None:
    report = _report().replace("None.", "Empty.", 1)
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(report)
    assert str(excinfo.value) == "invalid findings table"


def test_report_rejects_rows_when_count_is_zero() -> None:
    report = _report(blocking_rows=["| B1 | LOGIC | AC-1 | Finding |"])
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(report)
    assert str(excinfo.value) == "invalid findings table"


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (
            {"verdict": "rejected", "blocking": 1, "blocking_rows": ["| B2 | LOGIC | AC-1 | F |"]},
            "invalid findings table",
        ),
        (
            {"warning": 2, "warning_rows": ["| W1 | LOGIC | AC-1 | F |"]},
            "invalid findings table",
        ),
        (
            {
                "warning": 1,
                "warning_rows": [
                    "| W1 | LOGIC | AC-1 | F |",
                    "| W2 | LOGIC | AC-2 | F |",
                ],
            },
            "invalid findings table",
        ),
        (
            {"info": 1, "info_rows": ["| I1 | LOGIC | AC-1 |"]},
            "invalid findings table",
        ),
        (
            {"info": 1, "info_rows": ["| I1 | LOGIC | AC-1 | F | extra |"]},
            "invalid findings table",
        ),
        (
            {"info": 1, "info_rows": ["| I1 | logic | AC-1 | F |"]},
            "invalid findings table",
        ),
        (
            {"info": 1, "info_rows": ["| I1 | LOGIC |  | F |"]},
            "invalid findings table",
        ),
        (
            {"info": 1, "info_rows": ["| I1 | LOGIC | AC-1 |  |"]},
            "invalid findings table",
        ),
    ],
)
def test_report_rejects_invalid_findings_tables(
    kwargs: dict[str, object], expected: str
) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(_report(**kwargs))
    assert str(excinfo.value) == expected


def test_report_rejects_audited_effective_mismatch() -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(_report(verdict="audited", effective_verdict="rejected"))
    assert str(excinfo.value) == "incoherent effective_verdict"


def test_report_rejected_audited_requires_overrides() -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(
            _report(
                verdict="rejected",
                effective_verdict="audited",
                blocking=1,
            )
        )
    assert str(excinfo.value) == "missing overrides"

    empty_table = _report(
        verdict="rejected",
        effective_verdict="audited",
        blocking=1,
        override_rows=[],
    )
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(empty_table)
    assert str(excinfo.value) == "missing overrides"


@pytest.mark.parametrize(
    "override_rows",
    [
        ["| O1 | `B1` | Alice | 2026-12-17 | Accepted |"],
        ["| O1 | `B1` | Alice | 17-12-2026 | Accepted | AC-1 |"],
        ["| O1 | `B1` |  | 2026-12-17 | Accepted | AC-1 |"],
        ["| O1 | `B1` | Alice | 2026-12-17 |  | AC-1 |"],
        ["| O1 | `B1` | Alice | 2026-12-17 | Accepted |  |"],
        ["| O2 | `B1` | Alice | 2026-12-17 | Accepted | AC-1 |"],
        ["| O1 | `B2` | Alice | 2026-12-17 | Accepted | AC-1 |"],
        ["| O1 | `B1` | Alice | 2026-12-17 | Accepted | AC-1 | extra |"],
    ],
)
def test_report_rejects_incomplete_single_override(
    override_rows: list[str],
) -> None:
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(
            _report(
                verdict="rejected",
                effective_verdict="audited",
                blocking=1,
                override_rows=override_rows,
            )
        )
    assert str(excinfo.value) == "incomplete overrides"


@pytest.mark.parametrize(
    "override_rows",
    [
        ["| O1 | `B1` | Alice | 2026-12-17 | Accepted | AC-1 |"],
        [
            "| O1 | `B1` | Alice | 2026-12-17 | Accepted | AC-1 |",
            "| O1 | `B2` | Bob | 2026-12-17 | Accepted | AC-2 |",
        ],
        [
            "| O1 | `B1` | Alice | 2026-12-17 | Accepted | AC-1 |",
            "| O2 | `B1` | Bob | 2026-12-17 | Accepted | AC-2 |",
        ],
        [
            "| O1 | `B1` | Alice | 2026-12-17 | Accepted | AC-1 |",
            "| O2 | `B2` | Bob | 2026-12-17 | Accepted | AC-2 |",
            "| O3 | `B3` | Carol | 2026-12-17 | Accepted | AC-3 |",
        ],
    ],
)
def test_report_rejects_incomplete_multi_overrides(
    override_rows: list[str],
) -> None:
    blocking = 2
    with pytest.raises(ArtifactValidationError) as excinfo:
        _validate_report(
            _report(
                verdict="rejected",
                effective_verdict="audited",
                blocking=blocking,
                override_rows=override_rows,
            )
        )
    assert str(excinfo.value) == "incomplete overrides"


def test_report_accepts_backticked_override_cells() -> None:
    report = _report(
        verdict="rejected",
        effective_verdict="audited",
        blocking=1,
        override_rows=[
            "| `O1` | `B1` | `Alice` | `2026-12-17` | `Accepted` | `AC-1` |"
        ],
    )
    _validate_report(report)

# --- T-3: phase 1b preflight integration (AC-1, AC-2) -----------------------


def _phase_setup(tmp_path: Path, spec_content: str) -> Path:
    skills = tmp_path / ".meta-skills"
    skills.mkdir(parents=True, exist_ok=True)
    (skills / "02-egm-goldfish-audit.md").write_text(
        "Immutable Goldfish instructions.", encoding="utf-8"
    )
    spec = tmp_path / f"{SPEC_ID}.spec.md"
    spec.write_text(spec_content, encoding="utf-8")
    return spec


def _runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PhaseRunner:
    monkeypatch.chdir(tmp_path)
    utils._LOG_FILE = None
    utils.clear_run_context()
    return PhaseRunner(
        console=Console(
            file=StringIO(), force_terminal=False, color_system=None, width=120
        )
    )


def _response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _valid_spec_today() -> str:
    return _spec(meta={"created_at": date.today().isoformat()})


def _valid_report_today(
    *,
    round_number: int = 1,
    verdict: str = "audited",
    effective_verdict: str | None = None,
    blocking: int = 0,
    warning: int = 0,
    info: int = 0,
    override_rows: list[str] | None = None,
    blocking_rows: list[str] | None = None,
    warning_rows: list[str] | None = None,
    info_rows: list[str] | None = None,
) -> str:
    return _report(
        meta={
            "audited_at": date.today().isoformat(),
            "audit_round": round_number,
        },
        verdict=verdict,
        effective_verdict=effective_verdict,
        blocking=blocking,
        warning=warning,
        info=info,
        override_rows=override_rows,
        blocking_rows=blocking_rows,
        warning_rows=warning_rows,
        info_rows=info_rows,
    )


@pytest.mark.parametrize(
    ("spec_content", "detail"),
    [
        (_set_total_line_count(_valid_spec_today(), 121), "too long: 121 > 120"),
        (
            _valid_spec_today().replace(
                "## 8. [M] Traceability Metadata",
                "> **How to use this template:** remove me\n\n## 8. [M] Traceability Metadata",
            ),
            "template boilerplate",
        ),
        (
            _valid_spec_today().replace(
                "Contract body.",
                "See docs/context/missing.md for details.",
            ),
            "missing context doc: docs/context/missing.md",
        ),
        (
            _valid_spec_today().replace(
                f"created_at: '{date.today().isoformat()}'",
                f"created_at: '{(date.today() + timedelta(days=1)).isoformat()}'",
            ),
            "future created_at",
        ),
        (
            _valid_spec_today().replace("**so that**", "and then"),
            "gate G1",
        ),
        (
            _valid_spec_today().replace("**Explicit out of scope:**\n- Nothing else.", ""),
            "gate G2",
        ),
        (
            _valid_spec_today().replace("| AC-3 | Given | When | Then |", ""),
            "gate G3",
        ),
        (
            _valid_spec_today().replace("| T-3 | AC-3 | unit | test |", "| T-3 | test |"),
            "gate G4",
        ),
        (
            _valid_spec_today().replace("Contract body.\n", "\n---\n"),
            "gate G5",
        ),
    ],
)
def test_phase_1b_invalid_spec_fails_before_completion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    spec_content: str,
    detail: str,
) -> None:
    spec = _phase_setup(tmp_path, spec_content)
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)

    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(InputValidationError) as excinfo:
            runner.run("1b", str(spec), "modelo")

    assert str(excinfo.value) == f"spec gate failed: {detail}"
    completion.assert_not_called()
    assert spec.read_bytes() == before
    assert not (tmp_path / "specs").exists()
    assert not list(tmp_path.rglob("*.audit.*.md"))


def test_phase_1b_spec_gate_cli_stderr_and_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec_content = _valid_spec_today().replace("**so that**", "and then")
    spec = _phase_setup(tmp_path, spec_content)
    before = spec.read_bytes()
    monkeypatch.chdir(tmp_path)

    with patch("poseidon.core.litellm.completion") as completion:
        result = CliRunner().invoke(
            app, ["run", "--phase", "1b", "--spec", str(spec), "--model", "modelo"]
        )

    assert result.exit_code == 1
    assert "Error: spec gate failed: gate G1" in result.stderr
    completion.assert_not_called()
    assert spec.read_bytes() == before
    assert not (tmp_path / "specs").exists()


def test_phase_1b_spec_gate_manifest_error_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _phase_setup(
        tmp_path, _valid_spec_today().replace("**so that**", "and then")
    )
    runner = _runner(tmp_path, monkeypatch)

    with patch("poseidon.core.litellm.completion"):
        with pytest.raises(InputValidationError):
            runner.run("1b", str(spec), "modelo")

    manifests = list((tmp_path / ".poseidon" / "evidence").glob("*.json"))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "InputValidationError"
    assert manifest["artifact_path"] is None
    assert manifest["artifact_hash"] is None


# --- T-4: phase 1b report save integration (AC-3, AC-4, AC-5) ---------------


@pytest.mark.parametrize(
    ("report", "detail"),
    [
        (_valid_report_today(round_number=AUDIT_ROUND), "incoherent audit_round"),
        (
            _valid_report_today().replace(
                f"audited_at: '{date.today().isoformat()}'",
                f"audited_at: '{(date.today() - timedelta(days=1)).isoformat()}'",
            ),
            "stale audited_at",
        ),
        (
            _valid_report_today().replace("spec_id: US-999", "spec_id: US-001"),
            "spec_id mismatch",
        ),
        (
            _valid_report_today(warning=1, warning_rows=["| W1 | LOGIC | AC-1 |"]),
            "invalid findings table",
        ),
        (
            _set_body_line_count(_valid_report_today(), 201),
            "report too long: 201 > 200",
        ),
        (
            _valid_report_today(
                verdict="rejected",
                effective_verdict="audited",
                blocking=1,
            ),
            "missing overrides",
        ),
        (
            _valid_report_today(
                verdict="rejected",
                effective_verdict="audited",
                blocking=1,
                override_rows=[_override_row(1, 2)],
            ),
            "incomplete overrides",
        ),
        (
            _valid_report_today(
                verdict="audited",
                effective_verdict="rejected",
            ),
            "incoherent effective_verdict",
        ),
    ],
)
def test_phase_1b_invalid_report_writes_nothing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    report: str,
    detail: str,
) -> None:
    spec = _phase_setup(tmp_path, _valid_spec_today())
    before = spec.read_bytes()
    runner = _runner(tmp_path, monkeypatch)

    with patch(
        "poseidon.core.litellm.completion", return_value=_response(report)
    ) as completion:
        with pytest.raises(ArtifactValidationError) as excinfo:
            runner.run("1b", str(spec), "modelo")

    assert str(excinfo.value) == f"artifact invalid: {detail}"
    assert completion.call_count == 1
    assert spec.read_bytes() == before
    assert _body_after_frontmatter(spec.read_text(encoding="utf-8")) == _body_after_frontmatter(
        _valid_spec_today()
    )
    assert not (tmp_path / "specs").exists()


def test_phase_1b_invalid_report_cli_stderr_and_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _phase_setup(tmp_path, _valid_spec_today())
    before = spec.read_bytes()
    report = _valid_report_today(
        verdict="rejected",
        effective_verdict="audited",
        blocking=1,
    )
    monkeypatch.chdir(tmp_path)

    with patch("poseidon.core.litellm.completion", return_value=_response(report)):
        result = CliRunner().invoke(
            app, ["run", "--phase", "1b", "--spec", str(spec), "--model", "modelo"]
        )

    assert result.exit_code == 1
    assert "Error: artifact invalid: missing overrides" in result.stderr
    assert spec.read_bytes() == before
    assert not (tmp_path / "specs").exists()


def test_phase_1b_invalid_report_manifest_error_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _phase_setup(tmp_path, _valid_spec_today())
    report = _valid_report_today(
        verdict="rejected",
        effective_verdict="audited",
        blocking=1,
    )
    runner = _runner(tmp_path, monkeypatch)

    with patch("poseidon.core.litellm.completion", return_value=_response(report)):
        with pytest.raises(ArtifactValidationError):
            runner.run("1b", str(spec), "modelo")

    manifests = list((tmp_path / ".poseidon" / "evidence").glob("*.json"))
    assert len(manifests) == 1
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    assert manifest["status"] == "error"
    assert manifest["error_type"] == "ArtifactValidationError"
    assert manifest["artifact_path"] is None
    assert manifest["artifact_hash"] is None


@pytest.mark.parametrize(
    ("report_kwargs", "expected_status"),
    [
        ({}, "audited"),
        ({"verdict": "rejected", "blocking": 1}, "draft"),
        (
            {
                "verdict": "rejected",
                "effective_verdict": "audited",
                "blocking": 1,
                "override_rows": [_override_row(1)],
            },
            "audited",
        ),
    ],
)
def test_phase_1b_valid_reports_save_and_transition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    report_kwargs: dict[str, object],
    expected_status: str,
) -> None:
    spec = _phase_setup(tmp_path, _valid_spec_today())
    report = _valid_report_today(**report_kwargs)  # type: ignore[arg-type]
    runner = _runner(tmp_path, monkeypatch)

    with patch("poseidon.core.litellm.completion", return_value=_response(report)):
        assert runner.run("1b", str(spec), "modelo") == report

    artifact = tmp_path / "specs" / "US-999.audit.1.md"
    assert artifact.is_file()
    assert artifact.read_text(encoding="utf-8") == report
    parts = _split_frontmatter(spec.read_text(encoding="utf-8"))
    assert parts is not None
    data = yaml.safe_load(parts[1])
    assert data["status"] == expected_status
    assert data["goldfish_audit"] == "specs/US-999.audit.1.md"
