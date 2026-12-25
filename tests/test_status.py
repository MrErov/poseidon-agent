"""US-006/US-032: enriched, local-only `poseidon status` (TDD seed)."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from dataclasses import fields
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tests.goldfish_fixtures import make_spec, write_audit_report
from typer.testing import CliRunner

import poseidon.provision as provision
from poseidon.exceptions import GateError, PoseidonError
from poseidon.main import app
from poseidon.spec_state_machine import SpecStateMachine
from poseidon.status import (
    ObservabilityStatus,
    SpecInfo,
    collect_spec_info,
    observability_status,
)

cli = CliRunner()

AUDIT_EVIDENCE_PREFIX = (
    "GATEKEEPER BLOCKED THE PHASE: goldfish audit evidence is invalid: "
)
AUDIT_REPORT_NOT_FOUND = AUDIT_EVIDENCE_PREFIX + "goldfish audit report not found"


def _compact(output: str) -> str:
    """Remove Rich table padding/wrapping without changing content."""
    return "".join(output.split()).replace("│", "")


@pytest.fixture(autouse=True)
def _clear_observability_env(monkeypatch: pytest.MonkeyPatch):
    for name in (
        "POSEIDON_LOG_JSON",
        "POSEIDON_OTLP_ENDPOINT",
        "POSEIDON_OTLP_METRICS_ENDPOINT",
    ):
        monkeypatch.delenv(name, raising=False)


def _write_spec(
    root: Path,
    *,
    name: str = "US-006",
    status: str = "certified",
    drift_report: str | None = "pending",
) -> Path:
    specs = root / "specs"
    specs.mkdir(parents=True, exist_ok=True)
    drift_line = "" if drift_report is None else f"drift_report: {drift_report}\n"
    path = specs / f"{name}.spec.md"
    path.write_text(
        f"---\nstatus: {status}\n{drift_line}---\n# Spec\n",
        encoding="utf-8",
    )
    return path


def _write_config(root: Path) -> None:
    (root / "config.yaml").write_text(
        "version: 2\n"
        "default_role: tester\n"
        "roles:\n"
        "  tester:\n"
        "    executor: api\n"
        "    model: test-model\n",
        encoding="utf-8",
    )


def _write_drift(path: Path, frontmatter: str, body: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{frontmatter}\n---\n{body}", encoding="utf-8")
    return path


def _write_audit_spec(
    root: Path,
    *,
    name: str = "US-032",
    status: str = "certified",
    goldfish_audit: str | None = None,
    us_id: str | None = None,
    spec_version: str = "0.1.0",
) -> Path:
    specs = root / "specs"
    specs.mkdir(parents=True, exist_ok=True)
    audit_path = (
        goldfish_audit
        if goldfish_audit is not None
        else f"specs/{name}.audit.1.md"
    )
    path = specs / f"{name}.spec.md"
    path.write_text(
        make_spec(
            us_id=us_id or name,
            spec_version=spec_version,
            status=status,
            goldfish_audit=audit_path,
            drift_report="pending",
        ),
        encoding="utf-8",
    )
    return path


class TestExistingStatus:
    def test_existing_output_is_preserved_and_enriched(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_config(tmp_path)
        _write_spec(tmp_path)
        monkeypatch.chdir(tmp_path)

        result = cli.invoke(app, ["status"])

        assert result.exit_code == 0, result.output
        assert "Default role" in result.output
        assert "tester" in result.output
        assert "1b" in result.output
        assert "specs/US-006.spec.md" in result.output
        assert "certified·audits=0/3·drift=pending" in _compact(result.output)
        assert "Observability" in result.output

    def test_invalid_config_keeps_exit_and_prints_no_table(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "config.yaml").write_text("default_role: [\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path)

        result = cli.invoke(app, ["status"])

        assert result.exit_code == 1
        assert "Configuration error" in result.output
        assert "Poseidon Status" not in result.output
        assert "Observability" not in result.output


class TestAuditRounds:
    @pytest.mark.parametrize(
        ("current", "archived", "expected"),
        [(0, 0, 0), (2, 1, 3), (3, 2, 5)],
    )
    def test_current_and_archived_counts(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        current: int,
        archived: int,
        expected: int,
    ) -> None:
        spec = _write_spec(tmp_path)
        archive = tmp_path / ".poseidon" / "archive" / "specs"
        archive.mkdir(parents=True)
        for number in range(1, current + 1):
            (spec.parent / f"US-006.audit.{number}.md").write_text("current")
        for number in range(current + 1, current + archived + 1):
            (archive / f"US-006.audit.{number}.md").write_text("archived")

        info = collect_spec_info(spec, tmp_path)

        assert info.audit_rounds == expected
        monkeypatch.chdir(tmp_path)
        result = cli.invoke(app, ["status"])
        assert (
            f"certified·audits={expected}/3·drift=pending"
            in _compact(result.output)
        )


class TestDriftResolution:
    @pytest.mark.parametrize(
        ("metadata", "report", "expected"),
        [
            (None, None, "pending"),
            ("pending", None, "pending"),
            ("specs/missing.drift.md", None, "missing-report"),
            (
                "specs/US-006.drift.1.md",
                ("effective_verdict: no-drift", "effective_verdict: drifted"),
                "no-drift",
            ),
            ("specs/US-006.drift.1.md", ("verdict: drifted", ""), "drifted"),
            ("specs/US-006.drift.1.md", ("effective_verdict: [", ""), "unknown"),
        ],
    )
    def test_verdict_contract(
        self,
        tmp_path: Path,
        metadata: str | None,
        report: tuple[str, str] | None,
        expected: str,
    ) -> None:
        spec = _write_spec(tmp_path, drift_report=metadata)
        if report is not None:
            _write_drift(tmp_path / "specs" / "US-006.drift.1.md", *report)

        assert collect_spec_info(spec, tmp_path).drift == expected

    def test_absolute_and_traversal_paths_are_rejected_without_reading(
        self, tmp_path: Path
    ) -> None:
        outside = _write_drift(
            tmp_path.parent / "outside.drift.md", "effective_verdict: no-drift"
        )
        spec = _write_spec(tmp_path)

        for unsafe in (str(outside), "../outside.drift.md", "specs/../../outside.drift.md"):
            spec.write_text(
                f"---\nstatus: certified\ndrift_report: {unsafe}\n---\n",
                encoding="utf-8",
            )
            assert collect_spec_info(spec, tmp_path).drift == "invalid-path"

    def test_resolved_symlink_escape_is_rejected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        spec = _write_spec(tmp_path, drift_report="specs/escape.drift.md")
        candidate = _write_drift(
            tmp_path / "specs" / "escape.drift.md", "effective_verdict: no-drift"
        )
        outside = tmp_path.parent / "outside.drift.md"
        original_resolve = Path.resolve

        def fake_resolve(path: Path, strict: bool = False) -> Path:
            if path == candidate:
                return outside
            return original_resolve(path, strict=strict)

        monkeypatch.setattr(Path, "resolve", fake_resolve)

        assert collect_spec_info(spec, tmp_path).drift == "invalid-path"


class TestObservabilityFlags:
    def test_exact_environment_semantics(self) -> None:
        assert observability_status({}) == ObservabilityStatus(False, False, False)
        assert observability_status(
            {
                "POSEIDON_LOG_JSON": "1",
                "POSEIDON_OTLP_ENDPOINT": "http://trace",
                "POSEIDON_OTLP_METRICS_ENDPOINT": "http://metrics",
            }
        ) == ObservabilityStatus(True, True, True)
        assert observability_status(
            {
                "POSEIDON_LOG_JSON": "true",
                "POSEIDON_OTLP_ENDPOINT": "",
                "POSEIDON_OTLP_METRICS_ENDPOINT": "",
            }
        ) == ObservabilityStatus(False, False, False)

    def test_flags_never_disclose_endpoint_values(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("POSEIDON_LOG_JSON", "1")
        monkeypatch.setenv(
            "POSEIDON_OTLP_ENDPOINT", "http://trace-user:trace-secret@example.test"
        )
        monkeypatch.setenv(
            "POSEIDON_OTLP_METRICS_ENDPOINT",
            "http://metric-user:metric-secret@example.test",
        )

        result = cli.invoke(app, ["status"])

        assert result.exit_code == 0
        assert "jsonl=on traces=on metrics=on" in result.output
        for secret in (
            "trace-secret",
            "metric-secret",
            "trace-user",
            "metric-user",
            "example.test",
        ):
            assert secret not in result.output


class TestSpecInfoAuditEvidence:
    def test_audit_evidence_is_final_field_and_record_is_frozen(self) -> None:
        assert [field.name for field in fields(SpecInfo)] == [
            "path",
            "status",
            "audit_rounds",
            "drift",
            "audit_evidence",
        ]
        info = SpecInfo(
            path="specs/US-032.spec.md",
            status="audited",
            audit_rounds=1,
            drift="pending",
            audit_evidence="ok",
        )
        with pytest.raises(AttributeError):
            info.status = "draft"  # type: ignore[misc]

    @pytest.mark.parametrize("value", ["ok", "missing", "invalid"])
    def test_accepts_documented_values(self, value: str) -> None:
        info = SpecInfo(
            path="specs/US-032.spec.md",
            status="audited",
            audit_rounds=1,
            drift="pending",
            audit_evidence=value,  # type: ignore[arg-type]
        )
        assert info.audit_evidence == value

    def test_rejects_any_other_value(self) -> None:
        with pytest.raises(ValueError) as exc:
            SpecInfo(
                path="specs/US-032.spec.md",
                status="audited",
                audit_rounds=1,
                drift="pending",
                audit_evidence="unknown",  # type: ignore[arg-type]
            )
        assert str(exc.value) == "invalid audit_evidence"


class TestAuditEvidenceClassification:
    @pytest.mark.parametrize(
        ("error_type", "message", "expected"),
        [
            (None, None, "ok"),
            (GateError, AUDIT_REPORT_NOT_FOUND, "missing"),
            (PoseidonError, AUDIT_REPORT_NOT_FOUND, "invalid"),
            (
                GateError,
                AUDIT_EVIDENCE_PREFIX + "invalid spec metadata",
                "invalid",
            ),
            (PoseidonError, "boom", "invalid"),
            (OSError, "denied", "invalid"),
            (RuntimeError, "unexpected", "invalid"),
        ],
    )
    def test_classifies_verifier_outcome(
        self,
        tmp_path: Path,
        error_type: type[Exception] | None,
        message: str | None,
        expected: str,
    ) -> None:
        spec = _write_spec(tmp_path)
        root = tmp_path.resolve()
        if error_type is None:
            verifier = patch(
                "poseidon.status.verify_audit_evidence", return_value=None
            )
        else:
            verifier = patch(
                "poseidon.status.verify_audit_evidence",
                side_effect=error_type(message or ""),
            )
        with verifier:
            info = collect_spec_info(spec, root)
        assert info.audit_evidence == expected

    def test_calls_verifier_with_spec_path_and_resolved_root(
        self, tmp_path: Path
    ) -> None:
        root = (tmp_path / "ws").resolve()
        spec = _write_spec(root)
        with patch(
            "poseidon.status.verify_audit_evidence", return_value=None
        ) as verifier:
            info = collect_spec_info(spec, root)
        verifier.assert_called_once_with(spec, root=root)
        assert info.audit_evidence == "ok"

    def test_base_exceptions_are_not_swallowed(self, tmp_path: Path) -> None:
        spec = _write_spec(tmp_path)
        with patch(
            "poseidon.status.verify_audit_evidence",
            side_effect=KeyboardInterrupt("stop"),
        ):
            with pytest.raises(KeyboardInterrupt):
                collect_spec_info(spec, tmp_path.resolve())


class TestAuditEvidenceCli:
    @pytest.mark.parametrize("state", ["ok", "missing", "invalid"])
    def test_detail_appends_audit_evidence(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
    ) -> None:
        _write_config(tmp_path)
        if state == "missing":
            _write_audit_spec(tmp_path, goldfish_audit="pending")
            expected_audits = 0
        else:
            _write_audit_spec(tmp_path)
            report = tmp_path / "specs" / "US-032.audit.1.md"
            if state == "ok":
                write_audit_report(
                    report,
                    spec_id="US-032",
                    spec_version="0.1.0",
                    audit_round=1,
                    audited_at="2020-01-02",
                )
            else:
                write_audit_report(
                    report,
                    spec_id="US-032",
                    spec_version="0.1.0",
                    audit_round=1,
                    audited_at="2020-01-02",
                    verdict="rejected",
                    effective_verdict="rejected",
                    blocking=1,
                )
            expected_audits = 1
        monkeypatch.chdir(tmp_path)

        result = cli.invoke(app, ["status"])

        assert result.exit_code == 0, result.output
        compact = _compact(result.output)
        assert "specs/US-032.spec.md" in result.output
        assert f"certified·audits={expected_audits}/3·drift=pending" in compact
        assert (
            f"certified·audits={expected_audits}/3·drift=pending·audit={state}"
            in compact
        )


class TestAuditEvidenceMatrix:
    @pytest.mark.parametrize("status", ["draft", "audited", "certified"])
    def test_valid_historical_report_is_ok_independent_of_status(
        self, tmp_path: Path, status: str
    ) -> None:
        root = tmp_path.resolve()
        spec = _write_audit_spec(root, status=status)
        write_audit_report(
            root / "specs" / "US-032.audit.1.md",
            spec_id="US-032",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
        )

        assert collect_spec_info(spec, root).audit_evidence == "ok"

    @pytest.mark.parametrize(
        "goldfish_audit", ["pending", "specs/US-032.audit.1.md"]
    )
    def test_missing_report_is_missing(
        self, tmp_path: Path, goldfish_audit: str
    ) -> None:
        root = tmp_path.resolve()
        spec = _write_audit_spec(root, goldfish_audit=goldfish_audit)

        assert collect_spec_info(spec, root).audit_evidence == "missing"

    @pytest.mark.parametrize(
        "unsafe_path",
        [
            "specs\\US-032.audit.1.md",
            "/specs/US-032.audit.1.md",
            "C:/specs/US-032.audit.1.md",
            "specs//US-032.audit.1.md",
            "specs/./US-032.audit.1.md",
            "specs/../specs/US-032.audit.1.md",
        ],
    )
    def test_unsafe_or_traversal_path_is_invalid(
        self, tmp_path: Path, unsafe_path: str
    ) -> None:
        root = tmp_path.resolve()
        spec = _write_audit_spec(root, goldfish_audit=unsafe_path)

        assert collect_spec_info(spec, root).audit_evidence == "invalid"

    @pytest.mark.parametrize(
        "filename",
        ["US-032.drift.1.md", "US-032.audit.0.md", "US-032-report.md"],
    )
    def test_wrong_audit_round_filename_is_invalid(
        self, tmp_path: Path, filename: str
    ) -> None:
        root = tmp_path.resolve()
        spec = _write_audit_spec(
            root, goldfish_audit=f"specs/{filename}"
        )
        write_audit_report(
            root / "specs" / filename,
            spec_id="US-032",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
        )

        assert collect_spec_info(spec, root).audit_evidence == "invalid"

    def test_rejected_report_is_invalid(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        spec = _write_audit_spec(root)
        write_audit_report(
            root / "specs" / "US-032.audit.1.md",
            spec_id="US-032",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
            verdict="rejected",
            effective_verdict="rejected",
            blocking=1,
        )

        assert collect_spec_info(spec, root).audit_evidence == "invalid"

    def test_incoherent_report_round_is_invalid(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        spec = _write_audit_spec(
            root, goldfish_audit="specs/US-032.audit.2.md"
        )
        write_audit_report(
            root / "specs" / "US-032.audit.2.md",
            spec_id="US-032",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
        )

        assert collect_spec_info(spec, root).audit_evidence == "invalid"

    def test_missing_required_metadata_is_invalid(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        spec = _write_spec(root)

        assert collect_spec_info(spec, root).audit_evidence == "invalid"

    def test_unreadable_spec_is_invalid(self, tmp_path: Path) -> None:
        root = tmp_path.resolve()
        spec = _write_audit_spec(root)
        write_audit_report(
            root / "specs" / "US-032.audit.1.md",
            spec_id="US-032",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
        )

        with patch.object(
            Path, "read_text", side_effect=OSError("permission denied")
        ):
            info = collect_spec_info(spec, root)

        assert info.status == "unknown"
        assert info.drift == "unknown"
        assert info.audit_evidence == "invalid"


class TestAuditEvidenceDocs:
    @pytest.mark.parametrize(
        "relative_path",
        [
            "docs/context/cli.md",
            "docs/usage.md",
            "docs/es/usage.md",
            "docs/pt/usage.md",
        ],
    )
    def test_docs_document_audit_evidence_values(
        self, relative_path: str
    ) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        text = (repo_root / relative_path).read_text(encoding="utf-8")

        assert "audit=ok|missing|invalid" in text


class TestOfflineReadOnly:
    def test_status_does_not_write_or_use_network_or_runner(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = tmp_path.resolve()
        _write_audit_spec(root)
        write_audit_report(
            root / "specs" / "US-032.audit.1.md",
            spec_id="US-032",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
        )
        monkeypatch.chdir(root)
        before = {
            path.relative_to(tmp_path): path.read_bytes()
            for path in tmp_path.rglob("*")
            if path.is_file()
        }

        with (
            patch("socket.socket", side_effect=AssertionError("network used")),
            patch(
                "poseidon.core.PhaseRunner",
                side_effect=AssertionError("PhaseRunner constructed"),
            ),
        ):
            result = cli.invoke(app, ["status"])

        assert result.exit_code == 0, result.output
        after = {
            path.relative_to(tmp_path): path.read_bytes()
            for path in tmp_path.rglob("*")
            if path.is_file()
        }
        assert after == before

    def test_status_module_import_is_isolated_from_heavy_dependencies(self) -> None:
        source = Path(__file__).resolve().parents[1] / "src" / "poseidon"
        code = (
            "import sys, types\n"
            f"pkg = types.ModuleType('poseidon'); pkg.__path__ = [{str(source)!r}]\n"
            "sys.modules['poseidon'] = pkg\n"
            "import poseidon.status\n"
            "bad = [name for name in sys.modules if name == 'poseidon.core' "
            "or name == 'litellm' or name.startswith('opentelemetry')]\n"
            "print(','.join(bad))\n"
        )

        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == ""


class TestDegradation:
    def test_empty_workspace_keeps_no_specs_placeholder(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)

        result = cli.invoke(app, ["status"])

        assert result.exit_code == 0
        assert "no specs found" in result.output
        assert "Observability" in result.output

    def test_unreadable_spec_uses_exact_fallbacks(self, tmp_path: Path) -> None:
        spec = _write_spec(tmp_path)
        (spec.parent / "US-006.audit.1.md").write_text("audit")

        with patch.object(
            SpecStateMachine, "_read_file", side_effect=OSError("permission denied")
        ):
            info = collect_spec_info(spec, tmp_path)

        assert info.status == "unknown"
        assert info.audit_rounds == 1
        assert info.drift == "unknown"

    def test_malformed_spec_metadata_means_pending_drift(self, tmp_path: Path) -> None:
        spec = _write_spec(tmp_path)
        spec.write_text(
            "---\nstatus: certified\ndrift_report: [\n---\n# Spec\n",
            encoding="utf-8",
        )

        info = collect_spec_info(spec, tmp_path)

        assert info.status == "certified"
        assert info.drift == "pending"
        assert info.audit_evidence == "invalid"


class TestStatusJsonContract:
    """US-044: poseidon status --json [--spec] contract tests (T-1..T-4, T-6)."""

    def test_t1_json_zero_one_and_many_specs_and_spec_filter(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_config(tmp_path)
        skills = tmp_path / ".meta-skills"
        skills.mkdir()
        (skills / "00-context-bootstrap.md").write_text("# phase 0\n", encoding="utf-8")
        (skills / "02-egm-goldfish-audit.md").write_text("# phase 1b\n", encoding="utf-8")
        empty_bundle = tmp_path / "no-bundle"
        empty_bundle.mkdir()
        monkeypatch.setattr(provision, "_package_skills_dir", lambda: empty_bundle)
        monkeypatch.setattr(
            provision, "_source_checkout_skills_dir", lambda: empty_bundle
        )
        monkeypatch.chdir(tmp_path)

        # 0 specs
        empty = cli.invoke(app, ["status", "--json"])
        assert empty.exit_code == 0, empty.stderr
        assert empty.stderr == ""
        assert "\x1b" not in empty.stdout
        empty_payload = json.loads(empty.stdout)
        assert empty.stdout == json.dumps(empty_payload, indent=2, sort_keys=True) + "\n"
        assert empty_payload["schema_version"] == 1
        assert empty_payload["ok"] is True
        assert empty_payload["default_role"] == "tester"
        assert empty_payload["observability"] == {
            "jsonl": False,
            "metrics": False,
            "traces": False,
        }
        assert [p["id"] for p in empty_payload["phases"]] == [
            "0",
            "1a",
            "1b",
            "2",
            "3",
            "4",
        ]
        ready_by_id = {p["id"]: p["ready"] for p in empty_payload["phases"]}
        assert ready_by_id == {
            "0": True,
            "1a": False,
            "1b": True,
            "2": False,
            "3": False,
            "4": False,
        }
        assert empty_payload["specs"] == []

        # Multiple specs + sorting by POSIX path
        _write_audit_spec(tmp_path, name="US-020", status="draft", goldfish_audit="pending")
        _write_audit_spec(tmp_path, name="US-005", status="audited")
        write_audit_report(
            tmp_path / "specs" / "US-005.audit.1.md",
            spec_id="US-005",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
        )
        many = cli.invoke(app, ["status", "--json"])
        assert many.exit_code == 0, many.stderr
        assert many.stderr == ""
        many_payload = json.loads(many.stdout)
        assert many.stdout == json.dumps(many_payload, indent=2, sort_keys=True) + "\n"
        assert [s["path"] for s in many_payload["specs"]] == [
            "specs/US-005.spec.md",
            "specs/US-020.spec.md",
        ]
        for entry in many_payload["specs"]:
            assert not entry["path"].startswith(("./", "/"))
            assert "\\" not in entry["path"]

        # --spec inside specs/
        single = cli.invoke(app, ["status", "--json", "--spec", "specs/US-020.spec.md"])
        assert single.exit_code == 0, single.stderr
        assert single.stderr == ""
        single_payload = json.loads(single.stdout)
        assert [s["path"] for s in single_payload["specs"]] == ["specs/US-020.spec.md"]

        # --spec outside specs/ (confined regular file)
        custom = tmp_path / "custom" / "adhoc.spec.md"
        custom.parent.mkdir(parents=True)
        custom.write_text(
            make_spec(us_id="CUSTOM-1", status="draft", goldfish_audit="pending"),
            encoding="utf-8",
        )
        outside_specs = cli.invoke(
            app, ["status", "--json", "--spec", "custom/adhoc.spec.md"]
        )
        assert outside_specs.exit_code == 0, outside_specs.stderr
        assert outside_specs.stderr == ""
        outside_payload = json.loads(outside_specs.stdout)
        assert [s["path"] for s in outside_payload["specs"]] == ["custom/adhoc.spec.md"]

        # Plain poseidon status --spec filters Rich rows without breaking plain status
        plain_filtered = cli.invoke(app, ["status", "--spec", "specs/US-020.spec.md"])
        assert plain_filtered.exit_code == 0, plain_filtered.stderr
        assert "specs/US-020.spec.md" in plain_filtered.stdout
        assert "specs/US-005.spec.md" not in plain_filtered.stdout

    @pytest.mark.parametrize(
        ("status", "evidence", "rounds", "next_action", "blockers", "approval"),
        [
            ("draft", "missing", 0, "run:1b", [], False),
            ("draft", "invalid", 2, "run:1b", [], False),
            ("draft", "missing", 3, "run:1b", ["audit-limit-reached"], True),
            ("draft", "ok", 4, "run:1b", ["audit-limit-reached"], True),
            ("audited", "ok", 1, "run:2", [], True),
            ("audited", "ok", 3, "run:2", [], True),
            ("audited", "missing", 1, "run:1b", ["audit-evidence-missing"], False),
            (
                "audited",
                "invalid",
                3,
                "run:1b",
                ["audit-evidence-invalid", "audit-limit-reached"],
                True,
            ),
            ("approved", "ok", 1, "run:2", [], False),
            ("approved", "missing", 2, "run:1b", ["audit-evidence-missing"], False),
            (
                "approved",
                "invalid",
                3,
                "run:1b",
                ["audit-evidence-invalid", "audit-limit-reached"],
                True,
            ),
            ("implemented", "ok", 1, "run:3", [], False),
            ("implemented", "missing", 0, "run:1b", ["audit-evidence-missing"], False),
            (
                "implemented",
                "invalid",
                3,
                "run:1b",
                ["audit-evidence-invalid", "audit-limit-reached"],
                True,
            ),
            ("observed", "ok", 2, "run:4", [], False),
            ("observed", "missing", 1, "run:1b", ["audit-evidence-missing"], False),
            (
                "observed",
                "invalid",
                3,
                "run:1b",
                ["audit-evidence-invalid", "audit-limit-reached"],
                True,
            ),
            ("certified", "ok", 1, "none", [], False),
            ("certified", "ok", 4, "none", [], False),
            ("certified", "missing", 1, "none", ["audit-evidence-missing"], False),
            ("certified", "invalid", 4, "none", ["audit-evidence-invalid"], False),
            ("unknown", "invalid", 0, "none", ["spec-unreadable"], False),
            ("unknown", "invalid", 3, "none", ["spec-unreadable"], False),
        ],
    )
    def test_t2_exhaustive_state_machine_matrix(
        self,
        status: str,
        evidence: str,
        rounds: int,
        next_action: str,
        blockers: list[str],
        approval: bool,
    ) -> None:
        from poseidon.status import build_status_payload, spec_status_entry

        info = SpecInfo(
            path="specs/US-044.spec.md",
            status=status,
            audit_rounds=rounds,
            drift="unknown" if status == "unknown" else "pending",
            audit_evidence=evidence,  # type: ignore[arg-type]
        )
        entry = spec_status_entry(info)

        assert entry["path"] == "specs/US-044.spec.md"
        assert entry["status"] == status
        assert entry["audit_rounds"] == rounds
        assert entry["max_audit_rounds"] == 3
        assert entry["audit_evidence"] == evidence
        assert entry["next_action"] == next_action
        assert entry["blockers"] == sorted(blockers)
        assert entry["gate"] == ("blocked" if blockers else "pass")
        assert entry["requires_navigator_approval"] is approval
        assert isinstance(entry["drift"], str)

        # build_status_payload sorts specs internally regardless of caller order
        unsorted = [
            SpecInfo("specs/z.spec.md", "draft", 0, "pending", "missing"),
            SpecInfo("specs/a.spec.md", "draft", 0, "pending", "missing"),
        ]
        payload = build_status_payload(
            default_role="tester",
            observability=ObservabilityStatus(False, False, False),
            phases=[{"id": "0", "label": "Context Bootstrap", "ready": False}],
            specs=unsorted,
        )
        assert [s["path"] for s in payload["specs"]] == [
            "specs/a.spec.md",
            "specs/z.spec.md",
        ]

    def test_t3_error_codes_precedence_symlinks_and_unreadable_boundary(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("POSEIDON_OTLP_ENDPOINT", "http://secret-user:pw@otlp.test")

        # Unreadable confined regular spec -> exit 0 with unknown + spec-unreadable
        _write_config(tmp_path)
        spec = _write_spec(tmp_path, name="US-044", status="draft")
        (spec.parent / "US-044.audit.1.md").write_text("audit", encoding="utf-8")
        orig_read_text = Path.read_text

        def fake_read_text(self: Path, *args, **kwargs):
            if self.resolve() == spec.resolve():
                raise OSError("permission denied")
            return orig_read_text(self, *args, **kwargs)

        with patch.object(Path, "read_text", fake_read_text):
            unreadable = cli.invoke(app, ["status", "--json"])
        assert unreadable.exit_code == 0, unreadable.stderr
        assert unreadable.stderr == ""
        u_payload = json.loads(unreadable.stdout)
        assert len(u_payload["specs"]) == 1
        u_entry = u_payload["specs"][0]
        assert u_entry["status"] == "unknown"
        assert u_entry["drift"] == "unknown"
        assert u_entry["audit_evidence"] == "invalid"
        assert u_entry["audit_rounds"] == 1
        assert u_entry["gate"] == "blocked"
        assert u_entry["next_action"] == "none"
        assert u_entry["blockers"] == ["spec-unreadable"]
        assert u_entry["requires_navigator_approval"] is False

        # Nonexistent confined --spec -> exit 2 spec-not-found
        missing = cli.invoke(app, ["status", "--json", "--spec", "specs/missing.spec.md"])
        assert missing.exit_code == 2
        assert missing.stderr == ""
        m_payload = json.loads(missing.stdout)
        assert missing.stdout == json.dumps(m_payload, indent=2, sort_keys=True) + "\n"
        assert m_payload == {
            "detail": "spec not found or not a regular file",
            "error": "spec-not-found",
            "ok": False,
            "schema_version": 1,
        }

        # Non-regular confined --spec (directory) -> exit 2 spec-not-found
        dir_res = cli.invoke(app, ["status", "--json", "--spec", "specs"])
        assert dir_res.exit_code == 2
        assert dir_res.stderr == ""
        assert json.loads(dir_res.stdout)["error"] == "spec-not-found"

        # Confined symlink (pointing inside root) -> exit 2 spec-not-found (never followed)
        confined_link = tmp_path / "specs" / "linked.spec.md"
        confined_link.write_text("---\nstatus: draft\n---\n", encoding="utf-8")
        orig_is_symlink = Path.is_symlink

        def fake_is_symlink(self: Path) -> bool:
            if self == confined_link:
                return True
            return orig_is_symlink(self)

        with patch.object(Path, "is_symlink", fake_is_symlink):
            sym_res = cli.invoke(
                app, ["status", "--json", "--spec", "specs/linked.spec.md"]
            )
        assert sym_res.exit_code == 2
        assert sym_res.stderr == ""
        assert json.loads(sym_res.stdout)["error"] == "spec-not-found"

        # Outside workspace (traversal / absolute) -> exit 2 spec-outside-workspace
        outside_file = tmp_path.parent / "outside-us044.spec.md"
        for bad_spec in ("../outside-us044.spec.md", str(outside_file)):
            out_res = cli.invoke(app, ["status", "--json", "--spec", bad_spec])
            assert out_res.exit_code == 2
            assert out_res.stderr == ""
            out_payload = json.loads(out_res.stdout)
            assert out_payload == {
                "detail": "spec path is outside workspace",
                "error": "spec-outside-workspace",
                "ok": False,
                "schema_version": 1,
            }

        # Escaping symlink (resolves outside root) -> exit 2 spec-outside-workspace
        orig_resolve = Path.resolve

        def fake_resolve(self: Path, strict: bool = False) -> Path:
            if self == confined_link:
                return outside_file
            return orig_resolve(self, strict=strict)

        with patch.object(Path, "resolve", fake_resolve):
            esc_res = cli.invoke(
                app, ["status", "--json", "--spec", "specs/linked.spec.md"]
            )
        assert esc_res.exit_code == 2
        assert esc_res.stderr == ""
        assert json.loads(esc_res.stdout)["error"] == "spec-outside-workspace"

        # Plain status --spec invalid -> exit 2 on stderr, empty stdout
        plain_bad = cli.invoke(app, ["status", "--spec", "specs/missing.spec.md"])
        assert plain_bad.exit_code == 2
        assert plain_bad.stdout == ""
        assert plain_bad.stderr.strip() != ""

        # Config precedence over --spec + zero secret/URL disclosure
        (tmp_path / "config.yaml").write_text(
            "default_role: [http://leak-secret@evil.test\n", encoding="utf-8"
        )
        cfg_json = cli.invoke(
            app, ["status", "--json", "--spec", "../outside-us044.spec.md"]
        )
        assert cfg_json.exit_code == 2
        assert cfg_json.stderr == ""
        cfg_payload = json.loads(cfg_json.stdout)
        assert cfg_payload == {
            "detail": "invalid config.yaml",
            "error": "config-invalid",
            "ok": False,
            "schema_version": 1,
        }
        assert "leak-secret" not in cfg_json.stdout
        assert "secret-user" not in cfg_json.stdout
        assert "otlp.test" not in cfg_json.stdout

        # Plain status invalid config still exits 1
        cfg_plain = cli.invoke(app, ["status", "--spec", "../outside-us044.spec.md"])
        assert cfg_plain.exit_code == 1

    def test_t4_max_audit_rounds_parity_and_json_read_only(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import poseidon.core as core
        import poseidon.status as status_mod

        assert status_mod.SCHEMA_VERSION == 1
        assert status_mod.MAX_AUDIT_ROUNDS == core.MAX_AUDIT_ROUNDS

        root = tmp_path.resolve()
        _write_config(root)
        _write_audit_spec(root, name="US-044", status="audited")
        write_audit_report(
            root / "specs" / "US-044.audit.1.md",
            spec_id="US-044",
            spec_version="0.1.0",
            audit_round=1,
            audited_at="2020-01-02",
        )
        monkeypatch.chdir(root)
        before = {
            p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()
        }
        with (
            patch("socket.socket", side_effect=AssertionError("network used")),
            patch(
                "poseidon.core.PhaseRunner",
                side_effect=AssertionError("PhaseRunner constructed"),
            ),
        ):
            res = cli.invoke(app, ["status", "--json"])
        assert res.exit_code == 0, res.stderr
        after = {
            p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()
        }
        assert after == before

    def test_t6_harness_contract_state_machine_and_usage_docs(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        contract = (repo_root / "docs" / "harness-contract.md").read_text(
            encoding="utf-8"
        )
        for token in (
            "schema_version",
            "config-invalid",
            "spec-not-found",
            "spec-outside-workspace",
            "next_action",
            "gate",
            "blockers",
            "requires_navigator_approval",
            "approve",
            "MAX_AUDIT_ROUNDS",
            "--context",
            ".meta-skills/02..05",
            "SpecStateMachine",
            "Keel Nav",
        ):
            assert token in contract, f"{token!r} missing from docs/harness-contract.md"

        sm_doc = (
            repo_root / "docs" / "context" / "state_machine.md"
        ).read_text(encoding="utf-8")
        assert "certified" in sm_doc

        for rel in ("docs/usage.md", "docs/es/usage.md", "docs/pt/usage.md"):
            usage_text = (repo_root / rel).read_text(encoding="utf-8")
            assert "--phase 1b --executor herdr --resume" not in usage_text
            assert "--phase 2 --executor herdr --resume" in usage_text
            assert "poseidon status --json" in usage_text

    def test_us046_t2_status_effective_resolution_labels_symlinks_and_schema(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_config(tmp_path)
        skills = tmp_path / ".meta-skills"
        skills.mkdir()
        local_0 = skills / "00-context-bootstrap.md"
        local_0.write_text("# local 0\n", encoding="utf-8")
        symlink_1b = skills / "02-egm-goldfish-audit.md"
        symlink_1b.write_text("# symlink target\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path)

        original_lstat = os.lstat

        def _lstat_1b_symlink(path):
            if Path(path) == symlink_1b:
                return SimpleNamespace(st_mode=stat.S_IFLNK | 0o777)
            return original_lstat(path)

        monkeypatch.setattr(provision.os, "lstat", _lstat_1b_symlink)

        json_res = cli.invoke(app, ["status", "--json"])
        assert json_res.exit_code == 0, json_res.stderr
        assert json_res.stderr == ""
        payload = json.loads(json_res.stdout)
        assert payload["schema_version"] == 1
        for phase in payload["phases"]:
            assert set(phase.keys()) == {"id", "label", "ready"}
        ready_by_id = {p["id"]: p["ready"] for p in payload["phases"]}
        assert ready_by_id == {
            "0": True,
            "1a": True,
            "1b": False,
            "2": True,
            "3": True,
            "4": True,
        }

        plain_res = cli.invoke(app, ["status"])
        assert plain_res.exit_code == 0, plain_res.output
        assert "ready (bundled)" in plain_res.output
        assert "missing cold memory" in plain_res.output
        # Phase 0 is local -> plain "ready" (not bundled)
        lines = [line for line in plain_res.output.splitlines() if "Context Bootstrap" in line]
        assert lines and "ready" in lines[0] and "bundled" not in lines[0]
