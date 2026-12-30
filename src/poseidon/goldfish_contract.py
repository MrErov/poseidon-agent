"""US-023: deterministic Goldfish input/output contracts."""

from __future__ import annotations

import os
import re
import stat
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from poseidon.exceptions import ArtifactValidationError, InputValidationError
from poseidon.types import _split_frontmatter

__all__ = [
    "CONTEXT_DOC_PATTERN",
    "has_observation_section",
    "probe_spec_preflight",
    "validate_goldfish_report",
    "validate_spec_for_goldfish",
]

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CONTEXT_DOC_PATTERN = re.compile(
    r"docs/context/[A-Za-z0-9][A-Za-z0-9_.-]*\.md"
)
_CONTEXT_DOC_PATTERN = CONTEXT_DOC_PATTERN
_SECTION_HEADING_PATTERN = re.compile(r"^## ([1-8])\. \[[MO]\] ")
_AC_PATTERN = re.compile(r"\bAC-\d+\b")
_REQUIRED_SECTIONS = {1, 2, 3, 4, 7, 8}
_VERDICTS = frozenset({"audited", "rejected"})
_GOLDFISH_AUDITOR = "02-egm-goldfish-audit"
_OVERRIDE_STRIP_CHARS = frozenset(":*_`>-")
_CATEGORY_PATTERN = re.compile(r"^[A-Z][A-Z_]*$")


def _load_frontmatter(content: str) -> tuple[dict[str, Any], str] | None:
    parts = _split_frontmatter(content)
    if parts is None:
        return None
    _, frontmatter_body, closing = parts
    try:
        data = yaml.safe_load(frontmatter_body)
    except yaml.YAMLError:
        return None
    if not isinstance(data, dict):
        return None
    return data, closing


def _body_after_frontmatter(closing: str) -> str:
    lines = closing.splitlines(keepends=True)
    return "".join(lines[1:])


def _non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return None
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _spec_fail(detail: str) -> None:
    raise InputValidationError(f"spec gate failed: {detail}")


def _report_fail(detail: str) -> None:
    raise ArtifactValidationError(detail)


def _parse_spec_sections(content: str) -> dict[int, list[str]] | None:
    lines = content.splitlines()
    headings: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        if not line.startswith("## "):
            continue
        match = _SECTION_HEADING_PATTERN.match(line)
        if match is None:
            return None
        number = int(match.group(1))
        if any(existing_number == number for _, existing_number, _ in headings):
            return None
        headings.append((index, number, line))
    numbers = {number for _, number, _ in headings}
    if not _REQUIRED_SECTIONS.issubset(numbers):
        return None
    sections: dict[int, list[str]] = {}
    for position, (index, number, _) in enumerate(headings):
        next_index = (
            headings[position + 1][0]
            if position + 1 < len(headings)
            else len(lines)
        )
        sections[number] = lines[index + 1 : next_index]
    return sections


def validate_spec_for_goldfish(
    spec_content: str, *, root: Path, today: date
) -> None:
    """Validate the deterministic Section 7 gates before calling Goldfish."""
    loaded = _load_frontmatter(spec_content)
    if loaded is None:
        _spec_fail("spec frontmatter")
    assert loaded is not None
    data, _ = loaded

    metadata_ok = (
        data.get("template") == "spec"
        and _non_empty_string(data.get("version"))
        and isinstance(data.get("phase"), int)
        and not isinstance(data.get("phase"), bool)
        and data.get("phase") == 1
        and isinstance(data.get("consumed_by"), list)
        and bool(data.get("consumed_by"))
        and all(_non_empty_string(item) for item in data.get("consumed_by", []))
        and all(
            _non_empty_string(data.get(field))
            for field in (
                "estimated_tokens_to_fill",
                "us_id",
                "spec_version",
                "created_by",
                "status",
                "goldfish_audit",
                "drift_report",
            )
        )
    )
    if not metadata_ok:
        _spec_fail("spec metadata")

    created_at = _parse_date(data.get("created_at"))
    if created_at is None:
        _spec_fail("invalid created_at")
    if created_at > today:
        _spec_fail("future created_at")

    if "max_lines" in data:
        max_lines = data.get("max_lines")
        if (
            not isinstance(max_lines, int)
            or isinstance(max_lines, bool)
            or max_lines <= 0
        ):
            _spec_fail("invalid max_lines")
    else:
        max_lines = 120
    line_count = len(spec_content.splitlines())
    if line_count > max_lines:
        _spec_fail(f"too long: {line_count} > {max_lines}")

    for line in spec_content.splitlines():
        stripped = line.strip()
        if stripped.startswith("> **How to use this template:**") or stripped.startswith(
            "> Limit:"
        ):
            _spec_fail("template boilerplate")

    sections = _parse_spec_sections(spec_content)
    if sections is None:
        _spec_fail("invalid sections")

    section1 = "\n".join(sections[1])
    lowered = section1.lower()
    if not all(token in lowered for token in ("as a", "i want", "so that")):
        _spec_fail("gate G1")
    marker = lowered.find("out of scope")
    if marker == -1:
        _spec_fail("gate G2")
    remainder = section1[marker + len("out of scope") :]
    remaining = "".join(
        char
        for char in remainder
        if not char.isspace() and char not in _OVERRIDE_STRIP_CHARS
    )
    if not remaining:
        _spec_fail("gate G2")

    section2 = "\n".join(sections[2])
    acceptance_ids = set(_AC_PATTERN.findall(section2))
    if not 3 <= len(acceptance_ids) <= 7:
        _spec_fail("gate G3")
    section4 = "\n".join(sections[4])
    test_ids = set(_AC_PATTERN.findall(section4))
    if not acceptance_ids.issubset(test_ids):
        _spec_fail("gate G4")
    if not any(
        line.strip() and line.strip() != "---" for line in sections[3]
    ):
        _spec_fail("gate G5")

    seen: set[str] = set()
    root_resolved = root.resolve()
    for match in _CONTEXT_DOC_PATTERN.finditer(spec_content):
        reference = match.group(0)
        if reference in seen:
            continue
        seen.add(reference)
        cursor = root_resolved
        valid_doc = True
        for part in reference.split("/"):
            cursor = cursor / part
            try:
                mode = os.lstat(cursor).st_mode
            except OSError:
                valid_doc = False
                break
            if stat.S_ISLNK(mode):
                valid_doc = False
                break
        if not valid_doc or not stat.S_ISREG(mode):
            _spec_fail(f"missing context doc: {reference}")


def _extract_section_body(
    body_lines: list[str], heading: str
) -> list[str]:
    for index, line in enumerate(body_lines):
        if line.strip() == heading:
            result: list[str] = []
            for following in body_lines[index + 1 :]:
                if following.strip().startswith("## "):
                    break
                result.append(following)
            return result
    return []


def _is_separator_row(row: str) -> bool:
    inner = row[1:-1]
    cells = inner.split("|")
    if not cells:
        return False
    return all(
        bool(cell.strip())
        and re.fullmatch(r":?-+:?", cell.strip()) is not None
        for cell in cells
    )


def _pipe_data_rows(lines: list[str]) -> list[str]:
    pipe_rows = [
        line.strip()
        for line in lines
        if len(line.strip()) >= 2
        and line.strip().startswith("|")
        and line.strip().endswith("|")
    ]
    data_rows: list[str] = []
    index = 0
    while index < len(pipe_rows):
        row = pipe_rows[index]
        if _is_separator_row(row):
            index += 1
            continue
        if index + 1 < len(pipe_rows) and _is_separator_row(pipe_rows[index + 1]):
            index += 2
            continue
        data_rows.append(row)
        index += 1
    return data_rows


def _split_markdown_cells(row: str) -> list[str]:
    """Split a pipe-delimited table row while preserving pipes in inline code or ``\\|``."""
    inner = row[1:-1]
    cells: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(inner)
    while i < n:
        ch = inner[i]
        if ch == "`":
            end = i
            while end < n and inner[end] == "`":
                end += 1
            ticks = inner[i:end]
            close = inner.find(ticks, end)
            if close != -1:
                buf.append(inner[i : close + len(ticks)])
                i = close + len(ticks)
                continue
            buf.append(ticks)
            i = end
            continue
        if ch == "\\" and i + 1 < n and inner[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "|":
            cells.append("".join(buf))
            buf.clear()
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf))
    return cells


def _validate_findings_section(
    body_lines: list[str],
    *,
    heading: str,
    count: int,
    prefix: str,
) -> None:
    section_body = _extract_section_body(body_lines, heading)
    data_rows = _pipe_data_rows(section_body)
    if count == 0:
        has_none = any(line.strip() == "None." for line in section_body)
        if not has_none or data_rows:
            _report_fail("invalid findings table")
        return
    if len(data_rows) != count:
        _report_fail("invalid findings table")
    for index, row in enumerate(data_rows, start=1):
        cells = [cell.strip() for cell in _split_markdown_cells(row)]
        if len(cells) != 4:
            _report_fail("invalid findings table")
        finding_id, category, location, finding = cells
        if finding_id != f"{prefix}{index}":
            _report_fail("invalid findings table")
        if _CATEGORY_PATTERN.fullmatch(category) is None:
            _report_fail("invalid findings table")
        if not location or not finding:
            _report_fail("invalid findings table")


def _heading_count(
    body_lines: list[str], prefix: str
) -> int | None:
    for line in body_lines:
        stripped = line.strip()
        if not stripped.startswith(prefix):
            continue
        if not stripped.endswith(")"):
            return None
        raw_count = stripped[len(prefix) : -1]
        if not re.fullmatch(r"\d+", raw_count):
            return None
        return int(raw_count)
    return None


def _strip_override_cell(cell: str) -> str:
    value = cell.strip()
    if len(value) >= 2 and value.startswith("`") and value.endswith("`"):
        value = value[1:-1].strip()
    return value


def _validate_overrides(body_lines: list[str], blocking_count: int) -> None:
    section_body = _extract_section_body(body_lines, "## 8. Navigator overrides")
    data_rows = _pipe_data_rows(section_body)
    if not data_rows:
        _report_fail("missing overrides")
    if len(data_rows) != blocking_count:
        _report_fail("incomplete overrides")
    covered: set[int] = set()
    for index, row in enumerate(data_rows, start=1):
        cells = [
            _strip_override_cell(cell) for cell in _split_markdown_cells(row)
        ]
        if len(cells) != 6:
            _report_fail("incomplete overrides")
        override_id, finding_id, navigator, raw_date, justification, scope = cells
        if override_id != f"O{index}":
            _report_fail("incomplete overrides")
        finding_match = re.fullmatch(r"B([1-9]\d*)", finding_id)
        if finding_match is None:
            _report_fail("incomplete overrides")
        finding_number = int(finding_match.group(1))
        if (
            finding_number < 1
            or finding_number > blocking_count
            or finding_number in covered
        ):
            _report_fail("incomplete overrides")
        covered.add(finding_number)
        if (
            not navigator
            or _parse_date(raw_date) is None
            or not justification
            or not scope
        ):
            _report_fail("incomplete overrides")
    if covered != set(range(1, blocking_count + 1)):
        _report_fail("incomplete overrides")


def validate_goldfish_report(
    content: str,
    *,
    spec_id: str,
    spec_version: str,
    audit_round: int,
    today: date,
    historical: bool = False,
) -> None:
    """Validate a Goldfish report after the US-019 base artifact check."""
    loaded = _load_frontmatter(content)
    if loaded is None:
        _report_fail("invalid frontmatter")
    assert loaded is not None
    data, closing = loaded

    if data.get("audit") != "goldfish":
        _report_fail("audit marker")
    if not _non_empty_string(data.get("version")):
        _report_fail("version")
    if not isinstance(data.get("spec_id"), str) or data.get("spec_id") != spec_id:
        _report_fail("spec_id mismatch")
    if (
        not isinstance(data.get("spec_version_audited"), str)
        or data.get("spec_version_audited") != spec_version
    ):
        _report_fail("spec_version mismatch")
    verdict = data.get("verdict")
    if not isinstance(verdict, str):
        _report_fail("missing verdict")
    if verdict not in _VERDICTS:
        _report_fail(f"invalid verdict: {verdict}")
    effective_verdict = data.get("effective_verdict")
    if not isinstance(effective_verdict, str):
        _report_fail("missing effective_verdict")
    if effective_verdict not in _VERDICTS:
        _report_fail(f"invalid effective_verdict: {effective_verdict}")
    for field in ("findings_blocking", "findings_warning", "findings_info"):
        value = data.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            _report_fail(f"invalid {field}")
    audited_at = _parse_date(data.get("audited_at"))
    if audited_at is None:
        _report_fail("invalid audited_at")
    if not historical and audited_at != today:
        _report_fail("stale audited_at")
    if data.get("audited_by") != _GOLDFISH_AUDITOR:
        _report_fail("invalid audited_by")
    actual_round = data.get("audit_round")
    if (
        not isinstance(actual_round, int)
        or isinstance(actual_round, bool)
        or actual_round < 1
    ):
        _report_fail("invalid audit_round")
    if actual_round != audit_round:
        _report_fail("incoherent audit_round")

    blocking = data["findings_blocking"]
    warning = data["findings_warning"]
    info = data["findings_info"]
    if (verdict == "audited" and blocking != 0) or (
        verdict == "rejected" and blocking < 1
    ):
        _report_fail("incoherent verdict/findings")

    body = _body_after_frontmatter(closing)
    body_lines = body.splitlines()
    if len(body_lines) > 200:
        _report_fail(f"report too long: {len(body_lines)} > 200")

    first_non_empty = next(
        (line for line in body_lines if line.strip()), ""
    )
    if not first_non_empty.strip().startswith("# GOLDFISH AUDIT:"):
        _report_fail("missing section: title")
    if not any(line.strip() == "## Verdict" for line in body_lines):
        _report_fail("missing section: verdict")
    if not any(
        line.strip() == "## 8. Navigator overrides" for line in body_lines
    ):
        _report_fail("missing section: overrides")
    if not any(line.strip() == "## Auditor's note" for line in body_lines):
        _report_fail("missing section: note")

    section_specs = (
        ("blocking", "## Blocking findings (", blocking),
        ("warning", "## Warnings (", warning),
        ("info", "## Info (", info),
    )
    headings: dict[str, str] = {}
    for name, prefix, expected in section_specs:
        count = _heading_count(body_lines, prefix)
        if count is None and not any(
            line.strip().startswith(prefix) for line in body_lines
        ):
            _report_fail(f"missing section: {name}")
        if count is None or count != expected:
            _report_fail(f"count mismatch: {name}")
        for line in body_lines:
            if line.strip().startswith(prefix):
                headings[name] = line.strip()
                break

    _validate_findings_section(
        body_lines,
        heading=headings["blocking"],
        count=blocking,
        prefix="B",
    )
    _validate_findings_section(
        body_lines,
        heading=headings["warning"],
        count=warning,
        prefix="W",
    )
    _validate_findings_section(
        body_lines,
        heading=headings["info"],
        count=info,
        prefix="I",
    )

    if effective_verdict == verdict:
        return
    if verdict == "rejected" and effective_verdict == "audited":
        _validate_overrides(body_lines, blocking)
        return
    _report_fail("incoherent effective_verdict")


_SECTION6_HEADING_RE = re.compile(r"^## 6\. \[[MO]\](?:\s+.*)?$")
_ANY_H2_RE = re.compile(r"^##\s+")
_SUBHEADING_RE = re.compile(r"^#{3,6}\s+")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_OBS_PLACEHOLDERS = frozenset({"none", "n/a", "na", "tbd"})
_MAX_WRITE_SCOPE_WARNING = 10


def has_observation_section(spec_content: str) -> bool:
    """Return True iff Section 6 (ODD) has at least one substantive non-placeholder line."""
    loaded = _load_frontmatter(spec_content)
    body = _body_after_frontmatter(loaded[1]) if loaded is not None else spec_content

    in_fence = False
    in_section6 = False
    section_lines: list[str] = []
    for line in body.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            if in_section6:
                section_lines.append(line)
            continue
        if not in_fence:
            if not in_section6:
                if _SECTION6_HEADING_RE.match(line):
                    in_section6 = True
                continue
            if _ANY_H2_RE.match(line):
                break
        if in_section6:
            section_lines.append(line)

    if not in_section6:
        return False

    cleaned_block = _HTML_COMMENT_RE.sub("", "\n".join(section_lines))
    for line in cleaned_block.splitlines():
        raw = line.strip()
        if not raw or _SUBHEADING_RE.match(raw):
            continue
        normalized = raw.lstrip("-*> \t").rstrip(". \t").lower()
        if normalized and normalized not in _OBS_PLACEHOLDERS:
            return True
    return False


def probe_spec_preflight(
    spec_path: Path,
    *,
    root: Path,
    today: date | None = None,
) -> tuple[list[str], list[str]]:
    """Run read-only offline Goldfish/scope/test-command/pipe preflight checks."""
    from poseidon.scope_gate import parse_write_scope
    from poseidon.tdd_evidence import parse_test_command

    errors: list[str] = []
    warnings: list[str] = []

    try:
        text = spec_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return ([f"could not read spec {spec_path}: {exc}"], warnings)

    check_date = today if today is not None else date.today()
    try:
        validate_spec_for_goldfish(text, root=root, today=check_date)
    except InputValidationError as exc:
        errors.append(str(exc))

    try:
        patterns = parse_write_scope(spec_path)
    except InputValidationError as exc:
        errors.append(str(exc))
    else:
        if len(patterns) > _MAX_WRITE_SCOPE_WARNING:
            warnings.append(
                f"write_scope has {len(patterns)} entries (>{_MAX_WRITE_SCOPE_WARNING}); "
                "consider splitting the spec"
            )

    try:
        cmd = parse_test_command(spec_path)
    except InputValidationError as exc:
        errors.append(str(exc))
    else:
        if cmd is None:
            warnings.append("test_command is omitted in frontmatter")

    lines = text.splitlines()
    start_idx = 0
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                start_idx = idx + 1
                break

    in_fence = False
    for line_no in range(start_idx + 1, len(lines) + 1):
        line = lines[line_no - 1]
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or stripped.startswith("|"):
            continue
        if "|" in line:
            warnings.append(
                f"raw pipe character found outside Markdown tables (line {line_no}); "
                "prefer commas or 'or' for Goldfish tables"
            )

    return errors, warnings
