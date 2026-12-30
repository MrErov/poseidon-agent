"""US-056: Offline poseidon audit --preflight probe & automatic Phase 3 skip without Section 6."""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from tests.goldfish_fixtures import make_spec, write_audit_report
from typer.testing import CliRunner

import poseidon.goldfish_contract as gc
from poseidon.main import app
from poseidon.run_output import build_run_payload
from poseidon.status import (
    SpecInfo,
    collect_spec_info,
    spec_status_entry,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = REPO_ROOT / "skills" / "poseidon-harness-driver" / "SKILL.md"
cli = CliRunner()

RUN_KEYS = set(
    build_run_payload(
        ok=True,
        exit_code=0,
        phase="1b",
        executor=None,
        model=None,
        spec="specs/US-956.spec.md",
        spec_status="draft",
        verdict=None,
        gate="pass",
        next_action="run:1b",
        blockers=[],
        requires_navigator_approval=False,
        artifacts=[],
        run_id=None,
        duration_seconds=0.0,
        usage=None,
        error=None,
        detail=None,
    ).keys()
)


def _strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _assert_run_json(stdout: str) -> dict:
    assert "\x1b" not in stdout
    payload = json.loads(stdout)
    expected = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert stdout == expected
    assert set(payload.keys()) == RUN_KEYS
    assert payload["schema_version"] == 1
    return payload


def _write_valid_spec(
    root: Path,
    *,
    name: str = "US-956-demo",
    status: str = "draft",
    with_section6: str | None = None,
    extra_frontmatter: dict | None = None,
    extra_body: str = "",
) -> Path:
    specs_dir = root / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    fm_extra = {
        "write_scope": ["src/a.py", "tests/test_a.py"],
        "test_command": "pytest -q",
    }
    if extra_frontmatter is not None:
        fm_extra.update(extra_frontmatter)
    audit_rel = f"specs/{name}.audit.1.md"
    if status != "draft":
        write_audit_report(
            specs_dir / f"{name}.audit.1.md",
            spec_id=name,
            spec_version="0.3.0",
            audit_round=1,
        )
    text = make_spec(
        us_id=name,
        status=status,
        goldfish_audit=audit_rel if status != "draft" else "pending",
        extra_frontmatter=fm_extra,
        extra_body=extra_body,
    )
    if with_section6 is not None:
        text = text.replace("## 7. [M]", f"{with_section6}\n\n## 7. [M]", 1)
    spec_path = specs_dir / f"{name}.spec.md"
    spec_path.write_text(text, encoding="utf-8", newline="\n")
    return spec_path


# --- T-1 (AC-1): has_observation_section, SpecInfo.has_observation, status next_action ---


def test_t1_has_observation_section_and_status_odd_skip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    has_obs = gc.has_observation_section

    assert has_obs(make_spec(us_id="US-956-none")) is False

    # Bare and titled Section 6 with blank, comments (single & multi-line), or placeholders -> False
    for empty_s6 in (
        "## 6. [O]\n\n",
        "## 6. [O] Observation Notes\n\n<!-- single line -->\n",
        "## 6. [O] Observation Notes\n\n<!--\nmulti\nline\ncomment\n-->\n",
        "## 6. [O] Observation Notes\n\n- None.\n* N/A\n> na.\nTBD\n",
        "## 6. [M] Observation Notes\n\n### Subsection\n\nNone.\n",
    ):
        text = make_spec(us_id="US-956-e").replace("## 7. [M]", f"{empty_s6}\n## 7. [M]", 1)
        assert has_obs(text) is False, f"expected False for {empty_s6!r}"

    # Fenced code block example of ## 6. [O] must NOT count as real Section 6
    fenced_s6 = make_spec(
        us_id="US-956-fence",
        extra_body="```markdown\n## 6. [O] Example\n\nVerify UI.\n```\n",
    )
    assert has_obs(fenced_s6) is False

    # Substantive Section 6 (bare or titled) -> True
    for real_s6 in (
        "## 6. [O]\n\n- Navigator runs smoke CLI and verifies exit 0.\n",
        "## 6. [O] Observation Notes\n\nVerify output in terminal.\n",
    ):
        text = make_spec(us_id="US-956-r").replace("## 7. [M]", f"{real_s6}\n## 7. [M]", 1)
        assert has_obs(text) is True, f"expected True for {real_s6!r}"

    # SpecInfo default has_observation=True preserves backward compatibility
    default_info = SpecInfo(
        path="specs/a.spec.md",
        status="implemented",
        audit_rounds=1,
        drift="pending",
        audit_evidence="ok",
    )
    assert default_info.has_observation is True
    assert spec_status_entry(default_info)["next_action"] == "run:3"

    # Unreadable spec fallback -> has_observation=True
    missing_info = collect_spec_info(tmp_path / "specs" / "missing.spec.md", tmp_path)
    assert missing_info.has_observation is True

    # Real workspace: implemented without §6 -> run:4; implemented with §6 -> run:3
    monkeypatch.chdir(tmp_path)
    spec_no_s6 = _write_valid_spec(tmp_path, name="US-956-no6", status="implemented")
    spec_with_s6 = _write_valid_spec(
        tmp_path,
        name="US-956-with6",
        status="implemented",
        with_section6="## 6. [O] Observation Notes\n\n- Manual UI check.",
    )
    info_no6 = collect_spec_info(spec_no_s6, tmp_path)
    info_with6 = collect_spec_info(spec_with_s6, tmp_path)
    assert info_no6.has_observation is False
    assert info_with6.has_observation is True

    entry_no6 = spec_status_entry(info_no6)
    entry_with6 = spec_status_entry(info_with6)
    assert len(entry_no6) == 10 and len(entry_with6) == 10
    assert entry_no6["next_action"] == "run:4"
    assert entry_with6["next_action"] == "run:3"

    # status --json keeps exact 10-key specs[] entries
    st_res = cli.invoke(app, ["status", "--json", "--spec", "specs/US-956-no6.spec.md"])
    assert st_res.exit_code == 0 and st_res.stderr == ""
    st_data = json.loads(st_res.stdout)
    assert len(st_data["specs"]) == 1
    assert len(st_data["specs"][0]) == 10
    assert st_data["specs"][0]["next_action"] == "run:4"


# --- T-2 (AC-2): Offline zero-LLM poseidon audit --preflight pass (plain & JSON) ---


def test_t2_audit_preflight_pass_offline_without_core_or_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    for key in ("NVIDIA_NIM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)

    audit_help = _strip_ansi(cli.invoke(app, ["audit", "--help"]).stdout)
    assert "--preflight" in audit_help

    spec = _write_valid_spec(tmp_path, name="US-956-ok", status="draft")
    before_files = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))

    # Block poseidon.core import + forbid load_dotenv and ConfigManager
    monkeypatch.setitem(sys.modules, "poseidon.core", None)
    with (
        patch("poseidon.main.load_dotenv", side_effect=AssertionError("load_dotenv called")),
        patch("poseidon.main.ConfigManager", side_effect=AssertionError("ConfigManager called")),
    ):
        res_json = cli.invoke(
            app,
            [
                "audit",
                "--preflight",
                "--spec",
                "specs/US-956-ok.spec.md",
                "--executor",
                "antigravity",
                "--model",
                "ignored-model",
                "--role",
                "auditor",
                "--herdr-agent",
                "x",
                "--debug",
                "--approved-by",
                "Nav",
                "--override-reason",
                "ignored",
                "--json",
            ],
        )
        res_plain = cli.invoke(
            app, ["audit", "--preflight", "--spec", "specs/US-956-ok.spec.md"]
        )

    assert res_json.exit_code == 0, res_json.stderr
    assert res_json.stderr == ""
    payload = _assert_run_json(res_json.stdout)
    assert payload["ok"] is True
    assert payload["exit_code"] == 0
    assert payload["phase"] == "1b"
    assert payload["executor"] is None
    assert payload["model"] is None
    assert payload["spec"] == "specs/US-956-ok.spec.md"
    assert payload["spec_status"] == "draft"
    assert payload["verdict"] is None
    assert payload["gate"] == "pass"
    assert payload["next_action"] == "run:1b"
    assert payload["blockers"] == []
    assert payload["requires_navigator_approval"] is False
    assert payload["artifacts"] == []
    assert payload["run_id"] is None
    assert payload["usage"] is None
    assert payload["error"] is None
    assert payload["detail"] is None
    assert payload["duration_seconds"] >= 0.0

    assert res_plain.exit_code == 0, res_plain.stderr
    assert "preflight" in res_plain.stdout.lower() or "ok" in res_plain.stdout.lower()

    after_files = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert after_files == before_files
    assert spec.is_file()


# --- T-3 (AC-3): --preflight --force precedence (exit 2) & probe errors (exit 1) ---


def test_t3_audit_preflight_invalid_args_and_probe_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    # --preflight --force MUST fire BEFORE --executor and --spec checks
    r_force_j = cli.invoke(
        app,
        [
            "audit",
            "--preflight",
            "--force",
            "--executor",
            "bogus",
            "--spec",
            "../outside.spec.md",
            "--json",
        ],
    )
    assert r_force_j.exit_code == 2
    assert r_force_j.stderr == ""
    p_force = _assert_run_json(r_force_j.stdout)
    assert p_force["error"] == "invalid-arguments"
    assert p_force["detail"] == "--preflight cannot be combined with --force"

    r_force_p = cli.invoke(app, ["audit", "--preflight", "--force"])
    assert r_force_p.exit_code == 2
    assert "--preflight cannot be combined with --force" in r_force_p.stderr

    # Invalid --executor and unconfined --spec keep exit 2
    r_exec = cli.invoke(
        app, ["audit", "--preflight", "--executor", "bogus", "--json"]
    )
    assert r_exec.exit_code == 2 and r_exec.stderr == ""
    assert _assert_run_json(r_exec.stdout)["detail"] == "invalid --executor value"

    r_out = cli.invoke(
        app, ["audit", "--preflight", "--spec", "../escape.spec.md", "--json"]
    )
    assert r_out.exit_code == 2 and r_out.stderr == ""
    assert _assert_run_json(r_out.stdout)["error"] == "invalid-arguments"

    # Invalid spec (>120 lines + bad write_scope + URL in error sanitized + warning on stderr)
    long_body = "\n".join(f"line {i} https://secret.example.com/tok" for i in range(130))
    _write_valid_spec(
        tmp_path,
        name="US-956-bad",
        extra_frontmatter={"write_scope": ["../escape.py"], "test_command": None},
        extra_body=f"\n{long_body}\n",
    )
    before_files = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))

    r_bad_j = cli.invoke(
        app, ["audit", "--preflight", "--spec", "specs/US-956-bad.spec.md", "--json"]
    )
    assert r_bad_j.exit_code == 1
    p_bad = _assert_run_json(r_bad_j.stdout)
    assert p_bad["ok"] is False
    assert p_bad["exit_code"] == 1
    assert p_bad["phase"] == "1b"
    assert p_bad["executor"] is None
    assert p_bad["model"] is None
    assert p_bad["spec"] == "specs/US-956-bad.spec.md"
    assert p_bad["spec_status"] is None
    assert p_bad["verdict"] is None
    assert p_bad["gate"] == "blocked"
    assert p_bad["next_action"] == "none"
    assert p_bad["blockers"] == []
    assert p_bad["requires_navigator_approval"] is False
    assert p_bad["artifacts"] == []
    assert p_bad["run_id"] is None
    assert p_bad["usage"] is None
    assert p_bad["error"] == "invalid-input"
    assert isinstance(p_bad["detail"], str) and p_bad["detail"]
    assert "https://" not in p_bad["detail"]
    assert "\x1b" not in p_bad["detail"]
    # Omitted test_command warning emitted to stderr even on exit 1
    assert "test_command" in r_bad_j.stderr

    r_bad_p = cli.invoke(
        app, ["audit", "--preflight", "--spec", "specs/US-956-bad.spec.md"]
    )
    assert r_bad_p.exit_code == 1
    assert r_bad_p.stderr

    # Non-string test_command -> exit 1
    _write_valid_spec(
        tmp_path,
        name="US-956-badcmd",
        extra_frontmatter={"test_command": 12345},
    )
    r_badcmd = cli.invoke(
        app, ["audit", "--preflight", "--spec", "specs/US-956-badcmd.spec.md", "--json"]
    )
    assert r_badcmd.exit_code == 1
    assert _assert_run_json(r_badcmd.stdout)["error"] == "invalid-input"

    # Zero new files written by preflight
    after_files = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert len(after_files) == len(before_files) + 1  # only US-956-badcmd we created


# --- T-4 (AC-4): Non-blocking warnings (>10 write_scope, omitted test_command, raw pipes) ---


def test_t4_audit_preflight_non_blocking_warnings_and_line_numbers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    probe = gc.probe_spec_preflight

    many_files = [f"src/f{i}.py" for i in range(11)]
    spec = _write_valid_spec(
        tmp_path,
        name="US-956-warn",
        extra_frontmatter={"write_scope": many_files, "test_command": None},
        extra_body=(
            "\n```python\nx = a | b  # inside fence, must be ignored\n```\n"
            "\nProse with raw pipe a | b here.\n"
        ),
    )
    lines = spec.read_text(encoding="utf-8").splitlines()
    pipe_line = next(i + 1 for i, line in enumerate(lines) if "Prose with raw pipe" in line)

    errors, warnings = probe(spec, root=tmp_path, today=date.today())
    assert errors == []
    joined = "\n".join(warnings)
    assert "write_scope has 11 entries (>10)" in joined
    assert "test_command is omitted in frontmatter" in joined
    assert f"(line {pipe_line})" in joined
    assert "inside fence" not in joined

    res_j = cli.invoke(
        app, ["audit", "--preflight", "--spec", "specs/US-956-warn.spec.md", "--json"]
    )
    assert res_j.exit_code == 0
    payload = _assert_run_json(res_j.stdout)
    assert payload["ok"] is True
    assert f"(line {pipe_line})" in res_j.stderr

    res_p = cli.invoke(
        app, ["audit", "--preflight", "--spec", "specs/US-956-warn.spec.md"]
    )
    assert res_p.exit_code == 0
    assert f"(line {pipe_line})" in res_p.stdout


# --- T-5 (AC-5): Skill, docs, and budget alignment ---


def test_t5_skill_and_docs_document_preflight_rescue_and_odd_skip() -> None:
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    skill_lines = skill_text.splitlines()
    assert len(skill_lines) <= 250
    fm = yaml.safe_load("\n".join(skill_lines[1 : skill_lines.index("---", 1)]))
    assert len(fm["consumes_commands"]) == 8
    for token in (
        "--preflight",
        "--preflight cannot be combined with --force",
        "Propose",
        "Probe",
        "Compose",
        "run:4",
    ):
        assert token in skill_text, f"missing {token!r} in SKILL.md"

    contract = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    assert "--preflight" in contract
    assert "run:4" in contract

    for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
        assert "poseidon audit --preflight" in (REPO_ROOT / rel).read_text(encoding="utf-8")

    cli_ctx = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert len(cli_ctx) <= 5500
    assert "--preflight" in cli_ctx
    assert "US-056" in cli_ctx
