"""US-014: human decision provenance for audit-limit overrides (TDD seed)."""

from __future__ import annotations

import hashlib
import json
import re
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from rich.console import Console
from tests.goldfish_fixtures import make_report, make_spec
from typer.testing import CliRunner

from poseidon import evidence, metrics, utils
from poseidon.core import MAX_AUDIT_ROUNDS, PhaseRunner
from poseidon.exceptions import InputValidationError
from poseidon.main import app

cli = CliRunner()
_SPEC_NAME = "US-014-human-decision"
_REPORT = make_report(spec_id=_SPEC_NAME, spec_version="0.3.0", audit_round=4)


def _report(spec_id: str, audit_round: int, verdict: str = "audited") -> str:
    return make_report(
        spec_id=spec_id,
        spec_version="0.3.0",
        audit_round=audit_round,
        verdict=verdict,
    )
_ACTOR_MESSAGE = (
    "Goldfish audit limit reached (3 rounds for US-014-human-decision). "
    "--force requires --approved-by NAME."
)
_REASON_MESSAGE = (
    "Goldfish audit limit reached (3 rounds for US-014-human-decision). "
    "--override-reason must not be blank."
)
_NO_FORCE_MESSAGE = (
    "Goldfish audit limit reached (3 rounds for US-014-human-decision). "
    "Rerun with --force and --approved-by NAME after a Navigator override."
)


@pytest.fixture(autouse=True)
def _reset_observability(monkeypatch: pytest.MonkeyPatch):
    for name in (
        "POSEIDON_LOG_JSON",
        "POSEIDON_OTLP_ENDPOINT",
        "POSEIDON_OTLP_METRICS_ENDPOINT",
        "TRACEPARENT",
    ):
        monkeypatch.delenv(name, raising=False)
    utils._LOG_FILE = None
    utils.clear_run_context()
    yield
    utils.clear_run_context()
    utils._LOG_FILE = None


def _response(content: str = _REPORT) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _spec(root: Path, name: str = _SPEC_NAME, audits: int = 3) -> Path:
    skills = root / ".meta-skills"
    skills.mkdir(exist_ok=True)
    (skills / "02-egm-goldfish-audit.md").write_text(
        "Immutable phase instructions.", encoding="utf-8"
    )
    spec = root / "specs" / f"{name}.spec.md"
    spec.parent.mkdir(exist_ok=True)
    spec.write_text(
        make_spec(us_id=name, status="draft", goldfish_audit="pending"),
        encoding="utf-8",
    )
    for number in range(1, audits + 1):
        (spec.parent / f"{name}.audit.{number}.md").write_text(
            "old audit", encoding="utf-8"
        )
    return spec


def _runner(root: Path, monkeypatch: pytest.MonkeyPatch) -> PhaseRunner:
    monkeypatch.chdir(root)
    console = Console(file=StringIO(), force_terminal=False, color_system=None)
    return PhaseRunner(console=console)


def _events(root: Path) -> list[dict]:
    journal = root / ".poseidon" / "logs" / "poseidon.log.jsonl"
    if not journal.exists():
        return []
    return [
        json.loads(line)
        for line in journal.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _manifests(root: Path) -> list[dict]:
    directory = root / ".poseidon" / "evidence"
    return [json.loads(path.read_text("utf-8")) for path in directory.glob("*.json")]


def _normalized_output(result) -> str:
    return " ".join(result.output.split())


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _override(**changes) -> dict:
    values = {
        "actor": "alice",
        "reason": "risk accepted",
        "spec_path": "specs/demo.spec.md",
        "spec_hash": _sha(b"spec"),
        "audit_rounds": 3,
        "limit": 3,
        "created_at": "2026-12-13T00:00:00Z",
    }
    values.update(changes)
    return evidence.build_human_override(**values)


def _intact_manifest(root: Path, override: dict | None = None) -> dict:
    spec = root / "specs" / "demo.spec.md"
    config = root / "config.yaml"
    artifact = root / "specs" / "demo.audit.4.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_bytes(b"spec")
    config.write_bytes(b"config")
    artifact.write_bytes(b"artifact")
    return evidence.build_run_manifest(
        phase="1b",
        run_context={
            "run_id": "12345678-1234-4234-8234-123456789abc",
            "phase_id": "1b",
            "attempt": 1,
            "executor": "api",
            "model": "modelo",
            "policy_version": "1.0.0",
        },
        outcome={"status": "success", "error_type": None},
        spec_path="specs/demo.spec.md",
        spec_input_hash=_sha(b"spec"),
        spec_hash=_sha(b"spec"),
        config_path="config.yaml",
        config_hash=_sha(b"config"),
        artifact_path="specs/demo.audit.4.md",
        artifact_hash=_sha(b"artifact"),
        event_count=0,
        events_hash="0" * 64,
        created_at="2026-12-13T00:00:00Z",
        human_override=override,
    )


# T-1
@pytest.mark.parametrize(
    ("extra_args", "expected"),
    [
        ([], _ACTOR_MESSAGE),
        (["--approved-by", "   "], _ACTOR_MESSAGE),
        (
            ["--approved-by", "alice", "--override-reason", ""],
            _REASON_MESSAGE,
        ),
    ],
)
def test_t1_bypass_without_valid_actor_or_reason_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra_args: list[str], expected: str
) -> None:
    spec = _spec(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    args = [
        "run",
        "--phase",
        "1b",
        "--spec",
        str(spec),
        "--executor",
        "api",
        "--model",
        "modelo",
        "--force",
        *extra_args,
    ]
    with patch("poseidon.core.litellm.completion") as completion:
        result = cli.invoke(app, args)

    assert result.exit_code == 1
    assert expected in _normalized_output(result)
    completion.assert_not_called()
    assert not (tmp_path / "specs" / f"{_SPEC_NAME}.audit.4.md").exists()
    assert not [event for event in _events(tmp_path) if event["event"] == "human_override"]
    assert all(item["human_override"] is None for item in _manifests(tmp_path))


# T-2
def test_t2_valid_bypass_emits_one_bound_event_and_default_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _spec(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    base_args = [
        "run",
        "--phase",
        "1b",
        "--executor",
        "api",
        "--model",
        "modelo",
        "--force",
    ]
    with patch(
        "poseidon.core.litellm.completion",
        side_effect=[
            _response(_report(_SPEC_NAME, 4)),
            _response(_report("US-014-other", 4)),
        ],
    ):
        first = cli.invoke(
            app,
            [
                *base_args,
                "--spec",
                str(spec),
                "--approved-by",
                "alice",
                "--override-reason",
                "risk accepted",
            ],
        )
        other = _spec(tmp_path, "US-014-other")
        second = cli.invoke(
            app,
            [*base_args, "--spec", str(other), "--approved-by", "bob"],
        )

    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output
    assert (tmp_path / "specs" / f"{_SPEC_NAME}.audit.4.md").is_file()
    events = _events(tmp_path)
    overrides = [event for event in events if event["event"] == "human_override"]
    assert len(overrides) == 2
    alice = next(event for event in overrides if event["actor"] == "alice")
    bob = next(event for event in overrides if event["actor"] == "bob")
    assert bob["reason"] == "audit limit override"
    alice_index = events.index(alice)
    assert events[alice_index - 1]["event"] == "phase_start"
    assert events[alice_index + 1]["event"] == "llm_call"
    manifest = next(
        item for item in _manifests(tmp_path) if item["spec_path"].endswith(
            f"{_SPEC_NAME}.spec.md"
        )
    )
    assert alice["decision"] == "override_audit_limit"
    assert alice["reason"] == "risk accepted"
    assert alice["spec_path"] == manifest["spec_path"]
    assert alice["spec_hash"] == manifest["spec_input_hash"]
    assert alice["audit_rounds"] == MAX_AUDIT_ROUNDS
    assert alice["limit"] == MAX_AUDIT_ROUNDS
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", alice["created_at"])
    assert set(alice).issuperset(
        {
            "decision",
            "actor",
            "reason",
            "spec_path",
            "spec_hash",
            "audit_rounds",
            "limit",
            "created_at",
        }
    )


# T-3
def test_t3_builder_and_manifest_keep_valid_null_and_legacy_shapes(
    tmp_path: Path,
) -> None:
    override = _override(actor="  alice  ", reason="  risk accepted  ")
    assert override == {
        "decision": "override_audit_limit",
        "actor": "alice",
        "reason": "risk accepted",
        "spec_path": "specs/demo.spec.md",
        "spec_hash": _sha(b"spec"),
        "audit_rounds": 3,
        "limit": 3,
        "created_at": "2026-12-13T00:00:00Z",
    }
    bypass = _intact_manifest(tmp_path, override)
    assert bypass["human_override"] == override
    assert bypass["human_override"]["spec_path"] == bypass["spec_path"]
    assert bypass["human_override"]["spec_hash"] == bypass["spec_input_hash"]
    assert evidence.verify_run_manifest(bypass, root=tmp_path) == []

    non_bypass = _intact_manifest(tmp_path)
    assert non_bypass["human_override"] is None
    assert evidence.verify_run_manifest(non_bypass, root=tmp_path) == []
    legacy = dict(non_bypass)
    del legacy["human_override"]
    assert evidence.verify_run_manifest(legacy, root=tmp_path) == []

    base = {
        "actor": "alice",
        "reason": "risk accepted",
        "spec_path": "specs/demo.spec.md",
        "spec_hash": _sha(b"spec"),
        "audit_rounds": 3,
        "limit": 3,
        "created_at": "2026-12-13T00:00:00Z",
    }
    for invalid in (
        {"actor": ""},
        {"reason": " "},
        {"spec_path": "/absolute.spec.md"},
        {"spec_hash": "not-a-hash"},
        {"audit_rounds": True},
        {"audit_rounds": 2},
        {"limit": 0},
        {"created_at": "2026-12-13"},
    ):
        with pytest.raises(ValueError):
            evidence.build_human_override(**{**base, **invalid})


# T-4
def test_t4_verifier_reports_exact_structural_problems(tmp_path: Path) -> None:
    valid = _override()
    cases = [
        ("not-an-object", "human_override: must be an object or null"),
        ({**valid, "extra": 1}, "human_override: unexpected fields"),
        (
            {key: value for key, value in valid.items() if key != "actor"},
            "human_override: invalid actor",
        ),
        ({**valid, "decision": "other"}, "human_override: invalid decision"),
        ({**valid, "actor": ""}, "human_override: invalid actor"),
        ({**valid, "reason": " "}, "human_override: invalid reason"),
        ({**valid, "spec_path": "../demo.spec.md"}, "human_override: invalid spec_path"),
        ({**valid, "spec_hash": "x" * 64}, "human_override: invalid spec_hash"),
        ({**valid, "audit_rounds": True}, "human_override: invalid audit_rounds"),
        ({**valid, "audit_rounds": 2}, "human_override: invalid audit_rounds"),
        ({**valid, "limit": 0}, "human_override: invalid limit"),
        ({**valid, "created_at": "2026-12-13"}, "human_override: invalid created_at"),
    ]
    for candidate, expected in cases:
        manifest = _intact_manifest(tmp_path, valid)
        manifest["human_override"] = candidate
        assert evidence.verify_run_manifest(manifest, root=tmp_path) == [expected]


# T-5
def test_t5_verifier_reports_binding_problems_and_never_raises(tmp_path: Path) -> None:
    valid = _override()
    cases = [
        ({"phase_id": "1a"}, {}, "human_override: requires phase_id 1b"),
        ({"spec_input_hash": None}, {}, "human_override: requires spec_input_hash"),
        (
            {},
            {"spec_path": "specs/other.spec.md"},
            "human_override: spec_path mismatch",
        ),
        ({}, {"spec_hash": _sha(b"other")}, "human_override: spec_hash mismatch"),
    ]
    for manifest_changes, override_changes, expected in cases:
        manifest = _intact_manifest(tmp_path, {**valid, **override_changes})
        manifest.update(manifest_changes)
        assert evidence.verify_run_manifest(manifest, root=tmp_path) == [expected]


# T-6
def test_t6_cli_forwards_provenance_flags_in_normal_and_resume_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    runner_cls = Mock()
    runner = runner_cls.return_value
    common = [
        "run",
        "--phase",
        "1b",
        "--spec",
        "specs/demo.spec.md",
        "--executor",
        "api",
        "--model",
        "modelo",
        "--approved-by",
        "alice",
        "--override-reason",
        "risk accepted",
    ]
    with patch("poseidon.core.PhaseRunner", runner_cls):
        normal = cli.invoke(app, common)
        resumed = cli.invoke(app, [*common, "--resume", "session.json"])

    assert normal.exit_code == 0, normal.output
    assert resumed.exit_code == 0, resumed.output
    assert runner.run.call_count == 2
    normal_kwargs = runner.run.call_args_list[0].kwargs
    resume_kwargs = runner.run.call_args_list[1].kwargs
    assert normal_kwargs["approved_by"] == "alice"
    assert normal_kwargs["override_reason"] == "risk accepted"
    assert resume_kwargs["approved_by"] == "alice"
    assert resume_kwargs["override_reason"] == "risk accepted"
    assert resume_kwargs["resume_session"] == "session.json"


# T-7
def test_t7_counter_only_counts_an_actual_bypass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("POSEIDON_OTLP_METRICS_ENDPOINT", "http://collector:4318/v1/metrics")
    runner = _runner(tmp_path, monkeypatch)
    spec = _spec(tmp_path)
    exported = Mock(return_value=True)
    with (
        patch("poseidon.core.export_otlp_metrics", exported),
        patch(
            "poseidon.core.litellm.completion",
            return_value=_response(_report(_SPEC_NAME, 4)),
        ),
    ):
        runner.run("1b", str(spec), "modelo", force=True, approved_by="alice")
    assert exported.call_args.args[0].counters[metrics.HUMAN_OVERRIDES] == 1

    below = _spec(tmp_path, "US-014-below", audits=0)
    exported.reset_mock()
    with (
        patch("poseidon.core.export_otlp_metrics", exported),
        patch(
            "poseidon.core.litellm.completion",
            return_value=_response(_report("US-014-below", 1)),
        ),
    ):
        runner.run("1b", str(below), "modelo", force=True, approved_by="alice")
    assert metrics.HUMAN_OVERRIDES not in exported.call_args.args[0].counters

    blocked = _spec(tmp_path, "US-014-blocked")
    exported.reset_mock()
    with (
        patch("poseidon.core.export_otlp_metrics", exported),
        pytest.raises(InputValidationError) as caught,
    ):
        runner.run("1b", str(blocked), "modelo", approved_by="alice")
    assert "Goldfish audit limit reached" in str(caught.value)
    assert metrics.HUMAN_OVERRIDES not in exported.call_args.args[0].counters


# T-8
def test_t8_non_bypass_flags_gap_count_and_no_force_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
    runner = _runner(tmp_path, monkeypatch)
    below = _spec(tmp_path, "US-014-below", audits=2)
    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response(_report("US-014-below", 3)),
    ) as completion:
        runner.run(
            "1b",
            str(below),
            "modelo",
            force=True,
            approved_by="alice",
            override_reason="ignored below limit",
        )
    completion.assert_called_once()
    assert not [event for event in _events(tmp_path) if event["event"] == "human_override"]
    below_manifest = next(
        item for item in _manifests(tmp_path) if item["spec_path"].endswith(
            "US-014-below.spec.md"
        )
    )
    assert below_manifest["human_override"] is None

    gaps = _spec(tmp_path, "US-014-gaps", audits=0)
    for number in (1, 3):
        (gaps.parent / f"US-014-gaps.audit.{number}.md").write_text(
            "old", encoding="utf-8"
        )
    with patch(
        "poseidon.core.litellm.completion",
        return_value=_response(_report("US-014-gaps", 4)),
    ) as completion:
        runner.run("1b", str(gaps), "modelo", force=True)
    completion.assert_called_once()

    blocked = _spec(tmp_path, "US-014-blocked")
    with patch("poseidon.core.litellm.completion") as completion:
        with pytest.raises(InputValidationError) as caught:
            runner.run("1b", str(blocked), "modelo", approved_by="alice")
    assert str(caught.value) == _NO_FORCE_MESSAGE.replace(
        _SPEC_NAME, "US-014-blocked"
    )
    completion.assert_not_called()
