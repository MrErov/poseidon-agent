"""US-049: Harness Driver Skill contract, security, driver-loop, and doc tests (T-1..T-5)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from tests.goldfish_fixtures import make_report, make_spec
from typer.testing import CliRunner

import poseidon.provision as provision
from poseidon.exceptions import DelegationError
from poseidon.main import app
from poseidon.run_output import (
    VALID_EXECUTORS,
    build_run_payload,
)
from poseidon.status import (
    ObservabilityStatus,
    SpecInfo,
    build_status_error_payload,
    build_status_payload,
    spec_status_entry,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = REPO_ROOT / "skills" / "poseidon-harness-driver" / "SKILL.md"
cli = CliRunner()

EXPECTED_CONSUMES_COMMANDS = [
    "poseidon status --json",
    "poseidon status --json --spec <path>",
    "poseidon audit --json --spec <path>",
    "poseidon run --phase 0 --json",
    "poseidon run --phase 1a --json --spec <path> --context <navigator-story.md>",
    "poseidon run --phase 2 --json --spec <path>",
    "poseidon run --phase 3 --json --spec <path>",
    "poseidon run --phase 4 --json --spec <path>",
]

EXPECTED_COMPATIBLE_WITH = [
    "claude-code",
    "codex",
    "opencode",
    "antigravity",
    "cursor",
    "generic-ci",
]

RUN_AUDIT_ERROR_CODES = (
    "invalid-arguments",
    "config-invalid",
    "invalid-input",
    "gate-blocked",
    "scope-violation",
    "tdd-evidence-failed",
    "policy-violation",
    "artifact-invalid",
    "illegal-transition",
    "executor-failed",
    "internal-error",
)

STATUS_ERROR_CODES = (
    "config-invalid",
    "spec-outside-workspace",
    "spec-not-found",
)

INVALID_ARGUMENTS_DETAILS = (
    "--json cannot be combined with --interactive",
    "--json requires --phase",
    "invalid --executor value",
    "--spec must not be blank",
    "audit requires --spec when specs/ does not contain exactly one spec",
    "spec path is outside workspace",
    "spec not found or not a regular file",
)


def _load_skill() -> tuple[dict, str, list[str]]:
    assert SKILL_PATH.is_file(), f"missing driver skill: {SKILL_PATH}"
    raw = SKILL_PATH.read_text(encoding="utf-8")
    lines = raw.splitlines()
    assert lines and lines[0].strip() == "---", "SKILL.md must start with YAML frontmatter"
    end_idx = next(
        (idx for idx, line in enumerate(lines[1:], start=1) if line.strip() == "---"),
        None,
    )
    assert end_idx is not None, "SKILL.md frontmatter closing --- missing"
    frontmatter = yaml.safe_load("\n".join(lines[1:end_idx]))
    assert isinstance(frontmatter, dict)
    body = "\n".join(lines[end_idx + 1 :])
    return frontmatter, body, lines


def _assert_canonical_json(stdout: str, *, expected_keys: set[str]) -> dict:
    assert "\x1b" not in stdout, f"ANSI leaked to stdout: {stdout!r}"
    payload = json.loads(stdout)
    expected = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert stdout == expected
    assert set(payload.keys()) == expected_keys
    assert payload["schema_version"] == 1
    return payload


def _write_minimal_config(root: Path, executor: str = "claude-code") -> None:
    (root / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  architect:\n"
        f"    executor: {executor}\n"
        "  tester:\n"
        f"    executor: {executor}\n",
        encoding="utf-8",
    )


def _write_spec(root: Path, *, name: str = "US-949-demo", status: str = "draft") -> Path:
    specs_dir = root / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    spec = specs_dir / f"{name}.spec.md"
    spec.write_text(
        make_spec(us_id=name, status=status, goldfish_audit="pending"),
        encoding="utf-8",
    )
    return spec


# --- T-1 (AC-1): Skill location, size, YAML frontmatter, and .meta-skills parity ---


def test_t1_skill_frontmatter_size_and_meta_skills_parity() -> None:
    fm, _body, lines = _load_skill()
    assert len(lines) <= 250, f"SKILL.md has {len(lines)} lines (max 250)"

    assert set(fm.keys()) == {
        "name",
        "version",
        "schema_version",
        "description",
        "compatible_with",
        "consumes_commands",
    }
    assert fm["name"] == "poseidon-harness-driver"
    assert fm["version"] == "0.1.0"
    assert fm["schema_version"] == 1
    assert isinstance(fm["description"], str) and fm["description"].strip()
    assert fm["compatible_with"] == EXPECTED_COMPATIBLE_WITH
    assert fm["consumes_commands"] == EXPECTED_CONSUMES_COMMANDS

    # .meta-skills/*.md must stay in exact 6-file parity with provision.SKILL_FILES
    meta_files = sorted(p.name for p in (REPO_ROOT / ".meta-skills").glob("*.md"))
    assert len(provision.SKILL_FILES) == 6
    assert meta_files == list(provision.SKILL_FILES)


# --- T-2 (AC-2): Live contract parity, enums, rules (0)-(5), nullability & fail-closed ---


def test_t2_skill_matches_live_status_and_run_contracts() -> None:
    _fm, body, _lines = _load_skill()

    # 1. Exact 19 run/audit keys from live build_run_payload
    sample_run = build_run_payload(
        ok=True,
        exit_code=0,
        phase="1b",
        executor="claude-code",
        model=None,
        spec="specs/US-049.spec.md",
        spec_status="audited",
        verdict="audited",
        gate="pass",
        next_action="run:2",
        blockers=[],
        requires_navigator_approval=True,
        artifacts=["specs/US-049.audit.1.md"],
        run_id="run-1",
        duration_seconds=0.5,
        usage=None,
        error=None,
        detail=None,
    )
    assert len(sample_run) == 19
    for key in sample_run:
        assert key in body, f"run/audit key {key!r} missing from SKILL.md"

    # 2. Exact 6 status success keys, 4 status error keys, and nested keys
    sample_spec_info = SpecInfo(
        path="specs/US-049.spec.md",
        status="audited",
        audit_rounds=1,
        drift="pending",
        audit_evidence="ok",
    )
    sample_status = build_status_payload(
        default_role="tester",
        observability=ObservabilityStatus(jsonl=False, traces=False, metrics=False),
        phases=[{"id": "0", "label": "Context Bootstrap", "ready": True}],
        specs=[sample_spec_info],
    )
    sample_status_err = build_status_error_payload("config-invalid")
    sample_entry = spec_status_entry(sample_spec_info)

    assert len(sample_status) == 6
    assert len(sample_status_err) == 4
    assert len(sample_entry) == 10
    for key in (
        *sample_status.keys(),
        *sample_status_err.keys(),
        *sample_status["observability"].keys(),
        *sample_status["phases"][0].keys(),
        *sample_entry.keys(),
    ):
        assert key in body, f"status key {key!r} missing from SKILL.md"

    # 3. All error codes, executors, enums, and static detail strings
    for token in (
        *RUN_AUDIT_ERROR_CODES,
        *STATUS_ERROR_CODES,
        *sorted(VALID_EXECUTORS),
        *INVALID_ARGUMENTS_DETAILS,
        "invalid config.yaml",
        "executor execution failed",
        "unexpected run failure",
        # status / spec_status enums
        "draft",
        "audited",
        "approved",
        "implemented",
        "observed",
        "certified",
        "unknown",
        # audit_evidence
        "ok",
        "missing",
        "invalid",
        # drift
        "pending",
        "no-drift",
        "drifted",
        "drifted-accepted",
        "observation-blocked",
        "missing-report",
        "invalid-path",
        # next_action
        "run:1b",
        "run:2",
        "run:3",
        "run:4",
        "none",
        # gate & blockers
        "pass",
        "blocked",
        "spec-unreadable",
        "audit-evidence-missing",
        "audit-evidence-invalid",
        "audit-limit-reached",
        # verdicts & usage keys
        "rejected",
        "prompt_tokens",
        "completion_tokens",
        "cost_usd",
        # channels & fail-closed
        "stderr",
        "stdout",
        "ANSI",
        "schema_version",
        "STOP",
        "COMPLETE",
    ):
        assert token in body, f"contract token {token!r} missing from SKILL.md"

    # 4. Rules (0)-(5), Phase 3 never auto-dispatched, post-Phase-3 stop, R6 W2/W3
    lower = body.lower()
    assert "run:3" in body and "stop" in lower
    assert "prompt_tokens" in body and "subset" in lower
    assert "posix" in lower and "non-symlink" in lower


# --- T-3 (AC-3): Security & governance invariants + Navigator checkpoint fields ---


def test_t3_skill_enforces_security_governance_and_checkpoints() -> None:
    _fm, body, _lines = _load_skill()
    lower = body.lower()

    for required in (
        "poseidon audit --json",
        "--context",
        "--resume",
        "--force",
        "--approved-by",
        "--override-reason",
        "--scope-gate",
        "--scope-gate off",
        "--test-command",
        "--allow-unverified-tdd",
        "--debug",
        "--no-debug",
        "-i",
        "--interactive",
        "requires_navigator_approval",
        "SpecStateMachine",
        "config.yaml",
        ".env",
        ".poseidon/traces/",
        # All 11 Navigator checkpoint fields (9 base + error & detail on failure)
        "spec",
        "spec_status",
        "verdict",
        "gate",
        "blockers",
        "next_action",
        "artifacts",
        "run_id",
        "error",
        "detail",
    ):
        assert required in body, f"security/checkpoint token {required!r} missing from SKILL.md"

    assert "never" in lower
    assert "secret" in lower
    assert "navigator" in lower


# --- T-4 (AC-4): Real CliRunner driver-loop parity with stubbed LocalCLIDelegator ---


def test_t4_clirunner_driver_loop_obeys_skill_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_minimal_config(tmp_path, executor="claude-code")
    spec = _write_spec(tmp_path, name="US-949-loop", status="draft")
    spec_rel = "specs/US-949-loop.spec.md"

    run_keys = set(
        build_run_payload(
            ok=True,
            exit_code=0,
            phase="1b",
            executor="claude-code",
            model=None,
            spec=spec_rel,
            spec_status="draft",
            verdict="rejected",
            gate="pass",
            next_action="run:1b",
            blockers=[],
            requires_navigator_approval=False,
            artifacts=[],
            run_id="r",
            duration_seconds=0.0,
            usage=None,
            error=None,
            detail=None,
        ).keys()
    )
    status_keys = {"default_role", "observability", "ok", "phases", "schema_version", "specs"}
    status_err_keys = {"detail", "error", "ok", "schema_version"}

    # Step 1: poseidon status --json -> 1 draft spec, next_action=run:1b
    r_status = cli.invoke(app, ["status", "--json"])
    assert r_status.exit_code == 0, r_status.stderr
    assert r_status.stderr == ""
    p_status = _assert_canonical_json(r_status.stdout, expected_keys=status_keys)
    assert p_status["ok"] is True
    assert len(p_status["specs"]) == 1
    assert p_status["specs"][0]["path"] == spec_rel
    assert p_status["specs"][0]["next_action"] == "run:1b"
    assert p_status["specs"][0]["requires_navigator_approval"] is False

    # Step 2: poseidon audit --json --spec <path> -> rejected (still exit 0, ok: true)
    rejected_report = make_report(
        spec_id="US-949-loop",
        spec_version="0.3.0",
        audit_round=1,
        verdict="rejected",
    )
    with patch("poseidon.delegator.LocalCLIDelegator.execute", return_value=rejected_report):
        r_rej = cli.invoke(app, ["audit", "--spec", spec_rel, "--json"])
    assert r_rej.exit_code == 0, r_rej.stderr
    p_rej = _assert_canonical_json(r_rej.stdout, expected_keys=run_keys)
    assert p_rej["ok"] is True
    assert p_rej["exit_code"] == 0
    assert p_rej["phase"] == "1b"
    assert p_rej["verdict"] == "rejected"
    assert p_rej["spec_status"] == "draft"
    assert p_rej["next_action"] == "run:1b"

    # Step 3: poseidon run --phase 2 --json on draft spec -> gate-blocked (exit 1)
    r_gate = cli.invoke(app, ["run", "--phase", "2", "--spec", spec_rel, "--json"])
    assert r_gate.exit_code == 1
    p_gate = _assert_canonical_json(r_gate.stdout, expected_keys=run_keys)
    assert p_gate["ok"] is False
    assert p_gate["exit_code"] == 1
    assert p_gate["error"] == "gate-blocked"
    assert p_gate["gate"] == "blocked"
    assert p_gate["next_action"] == "none"
    assert p_gate["blockers"] == []
    assert p_gate["artifacts"] == []

    # Step 4: poseidon audit --json --spec <path> -> audited (exit 0, requires_navigator_approval)
    audited_report = make_report(
        spec_id="US-949-loop",
        spec_version="0.3.0",
        audit_round=2,
        verdict="audited",
    )
    with patch("poseidon.delegator.LocalCLIDelegator.execute", return_value=audited_report):
        r_aud = cli.invoke(app, ["audit", "--spec", spec_rel, "--json"])
    assert r_aud.exit_code == 0, r_aud.stderr
    p_aud = _assert_canonical_json(r_aud.stdout, expected_keys=run_keys)
    assert p_aud["ok"] is True
    assert p_aud["verdict"] == "audited"
    assert p_aud["spec_status"] == "audited"
    assert p_aud["next_action"] == "run:2"
    assert p_aud["requires_navigator_approval"] is True

    # Step 5: status --json --spec confirms requires_navigator_approval == True stop gate
    r_st_aud = cli.invoke(app, ["status", "--json", "--spec", spec_rel])
    assert r_st_aud.exit_code == 0
    assert r_st_aud.stderr == ""
    p_st_aud = _assert_canonical_json(r_st_aud.stdout, expected_keys=status_keys)
    assert len(p_st_aud["specs"]) == 1
    assert p_st_aud["specs"][0]["requires_navigator_approval"] is True

    # Simulate Navigator approval transition (status: approved)
    spec_text = spec.read_text(encoding="utf-8")
    spec.write_text(spec_text.replace("status: audited", "status: approved", 1), encoding="utf-8")

    # Step 6: Phase 2 on approved spec -> exit 0, verdict: null, spec_status: "implemented"
    tdd_response = (
        "---\n"
        "phase: tdd\n"
        "test_plan: verify\n"
        "tests:\n"
        "  - name: t1\n"
        "    path: tests/test_demo.py\n"
        "passed: true\n"
        "timestamp: '2026-12-25T00:00:00Z'\n"
        "---\n\n"
        "TDD completed cleanly.\n"
    )
    with patch(
        "poseidon.delegator.LocalCLIDelegator.execute",
        return_value=tdd_response,
    ):
        r_p2 = cli.invoke(app, ["run", "--phase", "2", "--spec", spec_rel, "--json"])
    assert r_p2.exit_code == 0, r_p2.stderr
    p_p2 = _assert_canonical_json(r_p2.stdout, expected_keys=run_keys)
    assert p_p2["ok"] is True
    assert p_p2["phase"] == "2"
    assert p_p2["verdict"] is None
    assert p_p2["spec_status"] == "implemented"
    assert p_p2["next_action"] == "run:3"

    # Step 7: Phase 2 executor-failed -> static detail on stdout, diagnostics on stderr
    spec.write_text(
        spec.read_text(encoding="utf-8").replace("status: implemented", "status: approved", 1),
        encoding="utf-8",
    )
    with patch(
        "poseidon.delegator.LocalCLIDelegator.execute",
        side_effect=DelegationError("DIAG_STDERR_MARKER_SECRET_TOKEN"),
    ):
        r_fail = cli.invoke(app, ["run", "--phase", "2", "--spec", spec_rel, "--json"])
    assert r_fail.exit_code == 1
    p_fail = _assert_canonical_json(r_fail.stdout, expected_keys=run_keys)
    assert p_fail["ok"] is False
    assert p_fail["error"] == "executor-failed"
    assert p_fail["detail"] == "executor execution failed"
    assert "DIAG_STDERR_MARKER" not in r_fail.stdout
    assert "DIAG_STDERR_MARKER" in r_fail.stderr

    # Step 8: config-invalid across status, audit, and run -> exit 2, empty stderr
    (tmp_path / "config.yaml").write_text("version: [\n", encoding="utf-8")

    r_cfg_st = cli.invoke(app, ["status", "--json"])
    assert r_cfg_st.exit_code == 2
    assert r_cfg_st.stderr == ""
    p_cfg_st = _assert_canonical_json(r_cfg_st.stdout, expected_keys=status_err_keys)
    assert p_cfg_st["error"] == "config-invalid"
    assert p_cfg_st["detail"] == "invalid config.yaml"

    r_cfg_aud = cli.invoke(app, ["audit", "--spec", spec_rel, "--json"])
    assert r_cfg_aud.exit_code == 2
    assert r_cfg_aud.stderr == ""
    p_cfg_aud = _assert_canonical_json(r_cfg_aud.stdout, expected_keys=run_keys)
    assert p_cfg_aud["error"] == "config-invalid"
    assert p_cfg_aud["detail"] == "invalid config.yaml"

    r_cfg_run = cli.invoke(app, ["run", "--phase", "2", "--spec", spec_rel, "--json"])
    assert r_cfg_run.exit_code == 2
    assert r_cfg_run.stderr == ""
    p_cfg_run = _assert_canonical_json(r_cfg_run.stdout, expected_keys=run_keys)
    assert p_cfg_run["error"] == "config-invalid"
    assert p_cfg_run["detail"] == "invalid config.yaml"


# --- T-5 (AC-5): Documentation sync (harness-contract, trilingual usage, cli.md) ---


def test_t5_docs_reference_harness_driver_skill() -> None:
    contract = (REPO_ROOT / "docs" / "harness-contract.md").read_text(encoding="utf-8")
    assert "## Harness Driver Contract" in contract
    assert "../skills/poseidon-harness-driver/SKILL.md" in contract
    for token in (
        "poseidon status --json",
        "poseidon audit --json",
        "requires_navigator_approval",
        "executor-failed",
        "SpecStateMachine",
    ):
        assert token in contract

    usage_en = (REPO_ROOT / "docs" / "usage.md").read_text(encoding="utf-8")
    usage_es = (REPO_ROOT / "docs" / "es" / "usage.md").read_text(encoding="utf-8")
    usage_pt = (REPO_ROOT / "docs" / "pt" / "usage.md").read_text(encoding="utf-8")
    assert "../skills/poseidon-harness-driver/SKILL.md" in usage_en
    assert "../../skills/poseidon-harness-driver/SKILL.md" in usage_es
    assert "../../skills/poseidon-harness-driver/SKILL.md" in usage_pt

    cli_ctx = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert "US-049" in cli_ctx
    assert "skills/poseidon-harness-driver/SKILL.md" in cli_ctx
