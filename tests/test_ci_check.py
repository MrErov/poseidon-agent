"""US-053: Tests for offline deterministic CI/PR governance gate (`poseidon ci check`)."""

from __future__ import annotations

import json
import os
import socket
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from poseidon.main import app
from poseidon.status import build_status_error_payload

REPO_ROOT = Path(__file__).resolve().parents[1]
_TOP_KEYS = {
    "schema_version",
    "ok",
    "exit_code",
    "error",
    "detail",
    "allow_drifted_accepted",
    "specs",
}
_SPEC_KEYS = {
    "path",
    "ok",
    "status",
    "audit_evidence",
    "drift",
    "checks",
    "violations",
}


def _write_certified_spec(
    root: Path,
    *,
    filename: str = "US-001.spec.md",
    us_id: str = "US-001",
    status: str = "certified",
    audit_verdict: str | None = "audited",
    drift_verdict: str | None = "no-drift",
    checks_yaml: str | None = None,
) -> Path:
    specs_dir = root / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    stem = filename[: -len(".spec.md")]
    audit_rel = f"specs/{stem}.audit.1.md"
    drift_rel = f"specs/{stem}.drift.1.md"

    spec_path = specs_dir / filename
    spec_path.write_text(
        "---\n"
        "template: spec\n"
        f"us_id: {us_id}\n"
        "spec_version: 0.1.0\n"
        f"status: {status}\n"
        f"goldfish_audit: {audit_rel}\n"
        f"drift_report: {drift_rel if drift_verdict is not None else 'pending'}\n"
        "---\n"
        f"# SPEC: {us_id}\n",
        encoding="utf-8",
    )

    if audit_verdict is not None:
        (root / audit_rel).write_text(
            "---\n"
            "audit: goldfish\n"
            "version: 0.1.0\n"
            f"spec_id: {us_id}\n"
            "spec_version_audited: 0.1.0\n"
            f"verdict: {audit_verdict}\n"
            f"effective_verdict: {audit_verdict}\n"
            f"findings_blocking: {0 if audit_verdict == 'audited' else 1}\n"
            "findings_warning: 0\n"
            "findings_info: 0\n"
            "audited_at: 2026-12-26\n"
            "audited_by: 02-egm-goldfish-audit\n"
            "audit_round: 1\n"
            "---\n"
            f"# GOLDFISH AUDIT: {us_id}\n\n"
            "## Verdict\n\n"
            f"{audit_verdict}.\n\n"
            "## Blocking findings (0)\n\n"
            "None.\n\n"
            "## Warnings (0)\n\n"
            "None.\n\n"
            "## Info (0)\n\n"
            "None.\n\n"
            "## 8. Navigator overrides\n\n"
            "None.\n\n"
            "## Auditor's note\n\n"
            "Fixture.\n",
            encoding="utf-8",
        )

    if drift_verdict is not None:
        (root / drift_rel).write_text(
            "---\n"
            "drift: report\n"
            f"verdict: {drift_verdict}\n"
            f"effective_verdict: {drift_verdict}\n"
            "---\n"
            "# DRIFT\n",
            encoding="utf-8",
        )

    if checks_yaml is not None:
        (specs_dir / f"{stem}.checks.yaml").write_text(checks_yaml, encoding="utf-8")

    return spec_path


def _snapshot_tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _patch_symlink_lstat(monkeypatch: pytest.MonkeyPatch, target: Path) -> None:
    real_lstat = os.lstat
    target_norm = os.path.normcase(os.path.abspath(str(target)))

    class _FakeStat:
        def __init__(self, mode: int) -> None:
            self.st_mode = mode

    def fake_lstat(path: Any, *args: Any, **kwargs: Any) -> Any:
        if os.path.normcase(os.path.abspath(str(path))) == target_norm:
            return _FakeStat(stat.S_IFLNK | 0o777)
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", fake_lstat)


# --- T-1 (AC-1): Passing certified specs and schema-v1 JSON contract ---


def test_t1_ci_check_passes_certified_specs_and_json_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.ci_check import CI_EXIT_PASS, evaluate_ci_check, render_ci_check_json

    (tmp_path / "README.md").write_text("hello\n", encoding="utf-8")
    _write_certified_spec(
        tmp_path,
        filename="US-002-beta.spec.md",
        us_id="US-002",
        checks_yaml=(
            "schema_version: 1\n"
            "checks:\n"
            "  - id: readme-exists\n"
            "    type: file_exists\n"
            "    path: README.md\n"
        ),
    )
    _write_certified_spec(
        tmp_path,
        filename="us-001-alpha.spec.md",
        us_id="US-001",
    )

    payload, exit_code = evaluate_ci_check(tmp_path)
    assert exit_code == CI_EXIT_PASS == 0
    assert set(payload.keys()) == _TOP_KEYS
    assert payload["schema_version"] == 1
    assert payload["ok"] is True
    assert payload["exit_code"] == 0
    assert payload["error"] is None
    assert payload["detail"] is None
    assert payload["allow_drifted_accepted"] is False
    assert [s["path"] for s in payload["specs"]] == [
        "specs/us-001-alpha.spec.md",
        "specs/US-002-beta.spec.md",
    ]
    for item in payload["specs"]:
        assert set(item.keys()) == _SPEC_KEYS
        assert item["ok"] is True
        assert item["status"] == "certified"
        assert item["audit_evidence"] == "ok"
        assert item["drift"] == "no-drift"
        assert item["violations"] == []
    assert payload["specs"][0]["checks"] == "skipped"
    assert payload["specs"][1]["checks"] == "pass"

    monkeypatch.setattr("poseidon.main.get_working_dir", lambda: tmp_path)
    runner = CliRunner()
    res = runner.invoke(app, ["ci", "check", "--json"])
    assert res.exit_code == 0
    assert res.stderr == ""
    assert "\x1b" not in res.stdout
    assert res.stdout == render_ci_check_json(payload)

    single = runner.invoke(
        app, ["ci", "check", "--spec", "specs/us-001-alpha.spec.md", "--json"]
    )
    assert single.exit_code == 0
    assert single.stderr == ""
    single_data = json.loads(single.stdout)
    assert [s["path"] for s in single_data["specs"]] == ["specs/us-001-alpha.spec.md"]


# --- T-2 (AC-2): Exit 1 violations and --allow-drifted-accepted ---


def test_t2_ci_check_fails_with_ordered_violations_and_drifted_accepted_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.ci_check import CI_EXIT_FAIL, CI_EXIT_PASS, evaluate_ci_check

    # 1. Combined violations: uncertified, missing audit, drifted, failing checks
    _write_certified_spec(
        tmp_path,
        filename="US-010.spec.md",
        us_id="US-010",
        status="implemented",
        audit_verdict=None,
        drift_verdict="drifted",
        checks_yaml=(
            "schema_version: 1\n"
            "checks:\n"
            "  - id: missing-file\n"
            "    type: file_exists\n"
            "    path: does-not-exist.txt\n"
        ),
    )
    # 2. Invalid audit evidence + invalid checks yaml
    _write_certified_spec(
        tmp_path,
        filename="US-011.spec.md",
        us_id="US-011",
        status="certified",
        audit_verdict="rejected",
        drift_verdict="no-drift",
        checks_yaml="not: valid: checks: [",
    )
    # 3. Symlinked checks sidecar
    _write_certified_spec(
        tmp_path,
        filename="US-012.spec.md",
        us_id="US-012",
        checks_yaml=(
            "schema_version: 1\n"
            "checks:\n"
            "  - id: ok\n"
            "    type: spec_status\n"
            "    equals: certified\n"
        ),
    )
    # 4. Discovered symlinked spec
    sym_spec = _write_certified_spec(
        tmp_path,
        filename="US-013.spec.md",
        us_id="US-013",
    )

    real_lstat = os.lstat
    sym_spec_norm = os.path.normcase(os.path.abspath(str(sym_spec)))
    sym_checks_norm = os.path.normcase(
        os.path.abspath(str(tmp_path / "specs" / "US-012.checks.yaml"))
    )

    class _FakeStat:
        def __init__(self, mode: int) -> None:
            self.st_mode = mode

    def fake_lstat(path: Any, *args: Any, **kwargs: Any) -> Any:
        norm = os.path.normcase(os.path.abspath(str(path)))
        if norm in {sym_spec_norm, sym_checks_norm}:
            return _FakeStat(stat.S_IFLNK | 0o777)
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", fake_lstat)

    payload, exit_code = evaluate_ci_check(tmp_path)
    assert exit_code == CI_EXIT_FAIL == 1
    assert payload["ok"] is False
    assert payload["error"] is None
    assert payload["detail"] is None
    assert payload["allow_drifted_accepted"] is False

    by_path = {item["path"]: item for item in payload["specs"]}
    assert by_path["specs/US-010.spec.md"]["violations"] == [
        "status-not-certified",
        "audit-evidence-missing",
        "drift-not-clean",
        "checks-failed",
    ]
    assert by_path["specs/US-010.spec.md"]["checks"] == "fail"

    assert by_path["specs/US-011.spec.md"]["violations"] == [
        "audit-evidence-invalid",
        "checks-invalid",
    ]
    assert by_path["specs/US-011.spec.md"]["checks"] == "invalid"

    assert by_path["specs/US-012.spec.md"]["violations"] == ["checks-unavailable"]
    assert by_path["specs/US-012.spec.md"]["checks"] == "unavailable"

    assert by_path["specs/US-013.spec.md"] == {
        "path": "specs/US-013.spec.md",
        "ok": False,
        "status": "unknown",
        "audit_evidence": "missing",
        "drift": "unknown",
        "checks": "skipped",
        "violations": ["symlinked-spec"],
    }

    # 5. drifted-accepted: fails by default, passes with --allow-drifted-accepted
    monkeypatch.setattr(os, "lstat", real_lstat)
    ws_drift = tmp_path / "drift_ws"
    _write_certified_spec(
        ws_drift,
        filename="US-020.spec.md",
        us_id="US-020",
        drift_verdict="drifted-accepted",
    )
    p_default, code_default = evaluate_ci_check(ws_drift)
    assert code_default == CI_EXIT_FAIL == 1
    assert p_default["allow_drifted_accepted"] is False
    assert p_default["specs"][0]["violations"] == ["drift-not-clean"]

    p_allowed, code_allowed = evaluate_ci_check(ws_drift, allow_drifted_accepted=True)
    assert code_allowed == CI_EXIT_PASS == 0
    assert p_allowed["ok"] is True
    assert p_allowed["allow_drifted_accepted"] is True
    assert p_allowed["specs"][0]["violations"] == []

    monkeypatch.setattr("poseidon.main.get_working_dir", lambda: ws_drift)
    runner = CliRunner()
    cli_res = runner.invoke(
        app, ["ci", "check", "--allow-drifted-accepted", "--json"]
    )
    assert cli_res.exit_code == 0
    assert cli_res.stderr == ""
    cli_data = json.loads(cli_res.stdout)
    assert cli_data["allow_drifted_accepted"] is True
    assert cli_data["ok"] is True


# --- T-3 (AC-3): Exit 2 static errors in --json and human modes ---


def test_t3_ci_check_exit_2_errors_in_json_and_human_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from poseidon.ci_check import CI_EXIT_ERROR, evaluate_ci_check

    runner = CliRunner()

    # 1. Missing specs/ directory
    ws_missing = tmp_path / "missing_specs"
    ws_missing.mkdir()
    p_miss, c_miss = evaluate_ci_check(ws_missing)
    assert c_miss == CI_EXIT_ERROR == 2
    assert set(p_miss.keys()) == _TOP_KEYS
    assert p_miss["ok"] is False
    assert p_miss["specs"] == []
    assert p_miss["error"] == "no-specs-found"
    assert p_miss["detail"] == "no specs found in workspace"

    monkeypatch.setattr("poseidon.main.get_working_dir", lambda: ws_missing)
    j_res = runner.invoke(app, ["ci", "check", "--json"])
    assert j_res.exit_code == 2
    assert j_res.stderr == ""
    assert json.loads(j_res.stdout)["error"] == "no-specs-found"

    h_res = runner.invoke(app, ["ci", "check"])
    assert h_res.exit_code == 2
    assert h_res.stdout == ""
    assert h_res.stderr == "Error: ci check: no specs found in workspace\n"

    # 2. Empty specs/ directory
    ws_empty = tmp_path / "empty_specs"
    (ws_empty / "specs").mkdir(parents=True)
    p_emp, c_emp = evaluate_ci_check(ws_empty)
    assert c_emp == CI_EXIT_ERROR == 2
    assert p_emp["error"] == "no-specs-found"

    # 3. Symlinked specs/ directory
    ws_sym = tmp_path / "sym_specs"
    specs_dir = ws_sym / "specs"
    specs_dir.mkdir(parents=True)
    _patch_symlink_lstat(monkeypatch, specs_dir)
    p_sym, c_sym = evaluate_ci_check(ws_sym)
    assert c_sym == CI_EXIT_ERROR == 2
    assert p_sym["error"] == "invalid-specs-dir"
    assert p_sym["detail"] == "specs directory is a symlink or invalid"
    assert str(ws_sym) not in p_sym["detail"]

    # 4. --spec errors: missing, unconfined, symlinked
    ws_arg = tmp_path / "arg_specs"
    valid_spec = _write_certified_spec(ws_arg, filename="US-030.spec.md", us_id="US-030")

    p_not_found, c_not_found = evaluate_ci_check(ws_arg, spec="specs/absent.spec.md")
    assert c_not_found == CI_EXIT_ERROR == 2
    assert p_not_found["error"] == "spec-not-found"
    assert p_not_found["detail"] == build_status_error_payload("spec-not-found")["detail"]

    p_outside, c_outside = evaluate_ci_check(ws_arg, spec="../escape.spec.md")
    assert c_outside == CI_EXIT_ERROR == 2
    assert p_outside["error"] == "invalid-spec-path"
    assert (
        p_outside["detail"]
        == build_status_error_payload("spec-outside-workspace")["detail"]
    )
    assert "escape.spec.md" not in p_outside["detail"]

    non_spec = ws_arg / "README.md"
    non_spec.write_text("# not a spec\n", encoding="utf-8")
    p_invalid, c_invalid = evaluate_ci_check(ws_arg, spec="README.md")
    assert c_invalid == CI_EXIT_ERROR == 2
    assert p_invalid["error"] == "spec-invalid"
    assert p_invalid["detail"] == "spec file must end with .spec.md"

    valid_spec_norms = {
        os.path.normcase(os.path.abspath(str(valid_spec))),
        os.path.normcase(os.path.abspath(str(valid_spec.resolve()))),
    }
    real_is_symlink = Path.is_symlink

    def _fake_is_symlink(self: Path) -> bool:
        if os.path.normcase(os.path.abspath(str(self))) in valid_spec_norms:
            return True
        return real_is_symlink(self)

    with monkeypatch.context() as mp:
        mp.setattr(Path, "is_symlink", _fake_is_symlink)
        p_sym_spec, c_sym_spec = evaluate_ci_check(ws_arg, spec="specs/US-030.spec.md")
    assert c_sym_spec == CI_EXIT_ERROR == 2
    assert p_sym_spec["error"] == "spec-not-found"
    assert p_sym_spec["detail"] == build_status_error_payload("spec-not-found")["detail"]

    monkeypatch.setattr("poseidon.main.get_working_dir", lambda: ws_arg)
    h_err = runner.invoke(app, ["ci", "check", "--spec", "../escape.spec.md"])
    assert h_err.exit_code == 2
    assert h_err.stdout == ""
    assert (
        h_err.stderr
        == f"Error: ci check: {build_status_error_payload('spec-outside-workspace')['detail']}\n"
    )


# --- T-4 (AC-4): Human output, UTF-8, read-only, import isolation, live US-052 ---


def test_t4_ci_check_cli_human_mode_isolation_readonly_and_us052_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_certified_spec(tmp_path, filename="US-040.spec.md", us_id="US-040")
    _write_certified_spec(
        tmp_path,
        filename="US-041.spec.md",
        us_id="US-041",
        status="draft",
        audit_verdict=None,
        drift_verdict=None,
    )
    before = _snapshot_tree(tmp_path)

    utf8_calls: list[bool] = []
    monkeypatch.setattr("poseidon.main._configure_utf8_output", lambda: utf8_calls.append(True))
    monkeypatch.setattr("poseidon.main.get_working_dir", lambda: tmp_path)

    def _forbid(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("network/subprocess forbidden in poseidon ci check")

    monkeypatch.setattr(socket, "socket", _forbid)
    monkeypatch.setattr(socket, "create_connection", _forbid)
    real_run = subprocess.run
    monkeypatch.setattr(subprocess, "Popen", _forbid)
    monkeypatch.setattr(subprocess, "run", _forbid)

    runner = CliRunner()
    res_fail = runner.invoke(app, ["ci", "check"])
    assert res_fail.exit_code == 1
    assert res_fail.stderr == ""
    assert "\x1b" not in res_fail.stdout
    assert utf8_calls == [True]
    assert res_fail.stdout.splitlines() == [
        "PASS specs/US-040.spec.md",
        "FAIL specs/US-041.spec.md: status-not-certified, audit-evidence-missing, drift-not-clean",
    ]
    assert _snapshot_tree(tmp_path) == before

    res_pass = runner.invoke(app, ["ci", "check", "--spec", "specs/US-040.spec.md"])
    assert res_pass.exit_code == 0
    assert res_pass.stderr == ""
    assert res_pass.stdout == "PASS specs/US-040.spec.md\n"
    assert _snapshot_tree(tmp_path) == before

    # Live check against certified US-052 spec in this repository
    monkeypatch.setattr("poseidon.main.get_working_dir", lambda: REPO_ROOT)
    live = runner.invoke(
        app,
        ["ci", "check", "--spec", "specs/US-052-mcp-stdio-server.spec.md", "--json"],
    )
    assert live.exit_code == 0
    assert live.stderr == ""
    live_data = json.loads(live.stdout)
    assert live_data["ok"] is True
    assert live_data["exit_code"] == 0

    # Clean subprocess import isolation (bypass poseidon/__init__.py)
    monkeypatch.undo()
    source = REPO_ROOT / "src" / "poseidon"
    probe = (
        "import json, sys, types; "
        f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]; "
        "sys.modules['poseidon'] = pkg; "
        "import poseidon.ci_check as mod; "
        "loaded = sorted(m for m in ('poseidon.core', 'litellm', 'opentelemetry') "
        "if m in sys.modules); "
        "print(json.dumps({'loaded': loaded, 'all': list(mod.__all__)}))"
    )
    proc = real_run(
        [sys.executable, "-X", "utf8", "-c", probe],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(proc.stdout)
    assert info["loaded"] == []
    assert info["all"] == [
        "CI_EXIT_PASS",
        "CI_EXIT_FAIL",
        "CI_EXIT_ERROR",
        "evaluate_ci_check",
        "render_ci_check_json",
    ]


# --- T-5 (AC-5): Documentation markers and context doc budget ---


def test_t5_ci_check_docs_and_context_budget_markers() -> None:
    for rel in (
        "docs/harness-contract.md",
        "docs/usage.md",
        "docs/es/usage.md",
        "docs/pt/usage.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "poseidon ci check" in text, f"missing 'poseidon ci check' in {rel}"

    cli_doc = (REPO_ROOT / "docs" / "context" / "cli.md").read_text(encoding="utf-8")
    assert "ci check" in cli_doc
    assert "US-053" in cli_doc
    assert len(cli_doc) <= 5500
