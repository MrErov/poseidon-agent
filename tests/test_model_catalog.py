"""US-008: OpenCode model catalog validation (`poseidon models check`, TDD seed)."""

from __future__ import annotations

import inspect
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from typer.testing import CliRunner

from poseidon.main import app
from poseidon.model_router import DEFAULT_MODEL_ROUTING, ModelRouter

cli = CliRunner()


def _model_catalog():
    import poseidon.model_catalog as mc

    return mc


@pytest.fixture(autouse=True)
def _no_xdg_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)


def _proc(stdout: str = "", stderr: str = "", returncode: int = 0) -> SimpleNamespace:
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def _write_config(root: Path, body: str) -> None:
    (root / "config.yaml").write_text(body, encoding="utf-8")


def test_t1_fetch_catalog_contract_and_variant_matching(tmp_path: Path) -> None:
    mc = _model_catalog()

    params = inspect.signature(mc.fetch_catalog).parameters
    assert list(params) == ["which", "runner", "timeout"]
    assert all(param.kind is inspect.Parameter.KEYWORD_ONLY for param in params.values())
    assert params["timeout"].default == 30.0

    calls: list[tuple[list[str], dict]] = []

    def runner(argv, **kwargs):
        calls.append((list(argv), dict(kwargs)))
        return _proc(stdout="kimi-k2\n\nnemotron-3\nkimi-k2\n   \n")

    catalog = mc.fetch_catalog(
        which=Mock(return_value="C:/tools/opencode"), runner=runner, timeout=7.5
    )

    assert len(calls) == 1
    argv, kwargs = calls[0]
    assert argv == ["C:/tools/opencode", "models"]
    assert kwargs["capture_output"] is True
    assert kwargs["text"] is True
    assert kwargs["timeout"] == 7.5
    assert kwargs["check"] is False
    assert "shell" not in kwargs
    assert catalog == ("kimi-k2", "nemotron-3")

    default_calls: list[tuple[list[str], dict]] = []

    def default_runner(argv, **kwargs):
        default_calls.append((list(argv), dict(kwargs)))
        return _proc(stdout="kimi-k2\n")

    assert (
        mc.fetch_catalog(which=Mock(return_value="opencode"), runner=default_runner)
        == ("kimi-k2",)
    )
    assert default_calls[0][1]["timeout"] == 30.0

    with pytest.raises(mc.CatalogUnavailable) as missing:
        mc.fetch_catalog(
            which=lambda name: None, runner=Mock(side_effect=AssertionError("called"))
        )
    assert "opencode" in str(missing.value)
    assert "not found" in str(missing.value)

    def timeout_runner(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    with pytest.raises(mc.CatalogUnavailable) as timed_out:
        mc.fetch_catalog(which=Mock(return_value="opencode"), runner=timeout_runner)
    assert "opencode" in str(timed_out.value)
    assert "timed out" in str(timed_out.value)

    with pytest.raises(mc.CatalogUnavailable) as failed:
        mc.fetch_catalog(
            which=Mock(return_value="opencode"),
            runner=Mock(return_value=_proc(returncode=3, stderr="SECRET-STDERR")),
        )
    assert "opencode" in str(failed.value)
    assert "exited 3" in str(failed.value)
    assert "SECRET-STDERR" not in str(failed.value)

    with pytest.raises(mc.CatalogUnavailable) as empty:
        mc.fetch_catalog(
            which=Mock(return_value="opencode"),
            runner=Mock(return_value=_proc(stdout="   \n\n")),
        )
    assert "opencode" in str(empty.value)
    assert "returned no models" in str(empty.value)

    references = [
        mc.ModelReference(source="config.yaml:roles.coder.model", model="gpt-5#xhigh"),
        mc.ModelReference(source="config.yaml:roles.reviewer.model", model="kimi-k2"),
        mc.ModelReference(source="config.yaml:roles.architect.model", model="gpt-4"),
    ]
    result = mc.evaluate(references, ("gpt-5", "kimi-k2#high"))
    assert [entry.status for entry in result.entries] == ["valid", "valid", "invalid"]
    assert [entry.model for entry in result.entries] == [
        "gpt-5#xhigh",
        "kimi-k2",
        "gpt-4",
    ]
    assert result.catalog == "opencode"
    assert result.catalog_size == 2
    assert result.checked == 3
    assert result.invalid == 1

    nothing = mc.evaluate([], ())
    assert nothing.entries == ()
    assert nothing.checked == 0
    assert nothing.invalid == 0
    assert nothing.catalog_size == 0


def test_t2_only_opencode_role_models_are_collected(tmp_path: Path) -> None:
    mc = _model_catalog()
    config = {
        "roles": {
            "coder": {"executor": "opencode", "model": "kimi-k2"},
            "reviewer": {"runtime": "api", "model": "api-model"},
            "architect": {"executor": "claude-code", "model": "claude-x"},
            "tester": {"executor": "codex", "model": "codex-y"},
            "blank": {"executor": "opencode", "model": "   "},
            "nullo": {"executor": "opencode", "model": None},
            "quiet": {"executor": "opencode"},
        },
        "model_routing": {"planner": "nvidia/planner", "coder": "nvidia/coder"},
    }

    refs = mc.collect_references(config, tmp_path / "missing-agents")

    assert [(ref.source, ref.model) for ref in refs] == [
        ("config.yaml:roles.coder.model", "kimi-k2"),
    ]


def test_t3_herdr_agent_and_model_precedence(tmp_path: Path) -> None:
    mc = _model_catalog()
    config = {
        "herdr": {"agent_model": "global-model"},
        "roles": {
            "r_model": {
                "runtime": "herdr",
                "executor": "opencode",
                "model": "role-model",
                "herdr": {"agent_model": "role-herdr-model"},
            },
            "r_role_herdr": {
                "runtime": "herdr",
                "executor": "opencode",
                "herdr": {"agent_model": "role-herdr-model"},
            },
            "r_global": {"runtime": "herdr", "executor": "opencode"},
            "r_whitespace": {
                "runtime": "herdr",
                "executor": "opencode",
                "model": "   ",
                "herdr": {"agent_model": "next-after-blank"},
            },
            "r_claude": {
                "runtime": "herdr",
                "executor": "claude-code",
                "model": "claude-model",
            },
            "r_explicit_agent": {"runtime": "herdr", "agent": "codex-cli", "model": "ignored"},
            "r_explicit_opencode": {
                "executor": "herdr",
                "agent": "opencode",
                "model": "explicit-agent-model",
            },
        },
    }

    refs = mc.collect_references(config, tmp_path / "missing-agents")

    assert [(ref.source, ref.model) for ref in refs] == [
        ("config.yaml:roles.r_model.model", "role-model"),
        ("config.yaml:roles.r_role_herdr.herdr.agent_model", "role-herdr-model"),
        ("config.yaml:herdr.agent_model", "global-model"),
        ("config.yaml:roles.r_whitespace.herdr.agent_model", "next-after-blank"),
        ("config.yaml:roles.r_explicit_opencode.model", "explicit-agent-model"),
    ]


def test_t4_agents_dir_resolution_and_frontmatter(tmp_path: Path, monkeypatch) -> None:
    mc = _model_catalog()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)

    xdg = tmp_path / "xdg"
    xdg_agents = xdg / "opencode" / "agents"
    xdg_agents.mkdir(parents=True)
    (xdg_agents / "a.md").write_text("---\nmodel: xdg-model\n---\n# A\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    refs = mc.collect_references({}, None)
    assert [(ref.source, ref.model) for ref in refs] == [
        (str(xdg_agents / "a.md"), "xdg-model"),
    ]

    fallback = home / ".config" / "opencode" / "agents"
    fallback.mkdir(parents=True)
    (fallback / "b.md").write_text("---\nmodel: home-model\n---\n", encoding="utf-8")
    (fallback / "empty.md").write_text("---\nmodel: ''\n---\n", encoding="utf-8")
    (fallback / "null.md").write_text("---\nmodel:\n---\n", encoding="utf-8")
    (fallback / "ws.md").write_text("---\nmodel: '   '\n---\n", encoding="utf-8")
    (fallback / "nofm.md").write_text("# No frontmatter\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", "")
    refs = mc.collect_references({}, None)
    assert [(ref.source, ref.model) for ref in refs] == [
        ("~/.config/opencode/agents/b.md", "home-model"),
    ]

    other = tmp_path / "other"
    other.mkdir()
    (other / "c.md").write_text("---\nmodel: other-model\n---\n", encoding="utf-8")
    refs = mc.collect_references({}, other)
    assert [(ref.source, ref.model) for ref in refs] == [
        (str(other / "c.md"), "other-model"),
    ]

    assert mc.collect_references({}, tmp_path / "nope") == []
    a_file = tmp_path / "plain.md"
    a_file.write_text("not a directory", encoding="utf-8")
    assert mc.collect_references({}, a_file) == []

    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "badyaml.md").write_text("---\nmodel: [unclosed\n---\n", encoding="utf-8")
    (bad / "dir.md").mkdir()
    (bad / "list.md").write_text("---\nmodel: [a, b]\n---\n", encoding="utf-8")
    (bad / "noclose.md").write_text("---\nmodel: x\n", encoding="utf-8")
    (bad / "nostring.md").write_text("---\nmodel: 123\n---\n", encoding="utf-8")
    (bad / "notmap.md").write_text("---\n- just a list\n---\n", encoding="utf-8")
    (bad / "sub").mkdir()
    (bad / "sub" / "x.md").write_text("---\nmodel: sub-model\n---\n", encoding="utf-8")
    refs = mc.collect_references({}, bad)
    assert [(ref.source, ref.model) for ref in refs] == [
        (str(bad / name), None)
        for name in (
            "badyaml.md",
            "dir.md",
            "list.md",
            "noclose.md",
            "nostring.md",
            "notmap.md",
        )
    ]


def test_t5_human_table_and_exit_codes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_TEST_SECRET", "sup3rsecret")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    _write_config(
        tmp_path,
        "version: 2\n"
        "roles:\n"
        "  coder:\n"
        "    executor: opencode\n"
        "    model: kimi-k2\n"
        "  reviewer:\n"
        "    executor: opencode\n"
        "    model: gpt-9\n",
    )
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "helper.md").write_text("---\nmodel: nemotron-3\n---\n", encoding="utf-8")
    (agents / "broken.md").write_text("---\nmodel: [broken\n", encoding="utf-8")

    with patch(
        "poseidon.main.fetch_catalog",
        Mock(return_value=("kimi-k2", "nemotron-3")),
    ):
        result = cli.invoke(app, ["models", "check", "--agents-dir", str(agents)])

    assert result.exit_code == 1
    out = result.output
    assert "config.yaml:roles.coder.model" in out
    assert "config.yaml:roles.reviewer.model" in out
    assert "kimi-k2" in out and "valid" in out
    assert "gpt-9" in out and "invalid" in out
    assert str(agents / "helper.md") in out and "nemotron-3" in out
    assert str(agents / "broken.md") in out and "(unreadable)" in out
    assert "catalog=opencode" in out
    assert "models=2" in out
    assert "checked=4" in out
    assert "sup3rsecret" not in out
    assert "SECRET-STDERR" not in out

    clean = tmp_path / "clean-agents"
    clean.mkdir()
    (clean / "helper.md").write_text("---\nmodel: nemotron-3\n---\n", encoding="utf-8")
    with patch(
        "poseidon.main.fetch_catalog",
        Mock(return_value=("kimi-k2", "gpt-9", "nemotron-3")),
    ):
        ok = cli.invoke(app, ["models", "check", "--agents-dir", str(clean)])

    assert ok.exit_code == 0
    assert "models=3" in ok.output
    assert "checked=3" in ok.output


def test_t6_json_schema_and_exit_codes(tmp_path: Path, monkeypatch) -> None:
    mc = _model_catalog()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("POSEIDON_TEST_SECRET", "sup3rsecret")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    _write_config(
        tmp_path,
        "version: 2\n"
        "roles:\n"
        "  coder:\n"
        "    executor: opencode\n"
        "    model: kimi-k2\n"
        "  reviewer:\n"
        "    executor: opencode\n"
        "    model: gpt-9\n",
    )
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "helper.md").write_text("---\nmodel: nemotron-3\n---\n", encoding="utf-8")
    (agents / "broken.md").write_text("---\nmodel: [broken\n", encoding="utf-8")

    with patch(
        "poseidon.main.fetch_catalog",
        Mock(return_value=("kimi-k2", "nemotron-3")),
    ):
        result = cli.invoke(app, ["models", "check", "--json", "--agents-dir", str(agents)])

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["catalog"] == "opencode"
    assert payload["catalog_size"] == 2
    assert payload["checked"] == 4
    assert len(payload["entries"]) == 4
    assert {
        "source": "config.yaml:roles.coder.model",
        "model": "kimi-k2",
        "status": "valid",
    } in payload["entries"]
    assert {
        "source": "config.yaml:roles.reviewer.model",
        "model": "gpt-9",
        "status": "invalid",
    } in payload["entries"]
    assert {
        "source": str(agents / "helper.md"),
        "model": "nemotron-3",
        "status": "valid",
    } in payload["entries"]
    unreadable = [entry for entry in payload["entries"] if entry["status"] == "unreadable"]
    assert len(unreadable) == 1
    assert unreadable[0]["model"] is None
    assert unreadable[0]["source"] == str(agents / "broken.md")
    assert "[bold" not in result.stdout
    assert "sup3rsecret" not in result.stdout
    assert "SECRET-STDERR" not in result.stdout

    with patch(
        "poseidon.main.fetch_catalog",
        Mock(side_effect=mc.CatalogUnavailable("opencode models timed out after 30.0s")),
    ):
        catalog_error = cli.invoke(app, ["models", "check", "--json"])

    assert catalog_error.exit_code == 2
    payload = json.loads(catalog_error.stdout)
    assert payload["ok"] is False
    assert payload["error"] == "catalog-unavailable"
    assert "opencode" in payload["detail"]
    assert "sup3rsecret" not in payload["detail"]

    bad = tmp_path / "badcfg"
    bad.mkdir()
    (bad / "config.yaml").write_text("default_role: [\n", encoding="utf-8")
    monkeypatch.chdir(bad)
    with patch("poseidon.main.fetch_catalog", Mock(side_effect=AssertionError("fetched"))):
        config_error = cli.invoke(app, ["models", "check", "--json"])

    assert config_error.exit_code == 2
    payload = json.loads(config_error.stdout)
    assert payload["ok"] is False
    assert payload["error"] == "config-invalid"
    assert payload["detail"]
    assert "sup3rsecret" not in payload["detail"]
    assert "fetched" not in config_error.output


def test_t7_no_writes_only_catalog_subprocess_no_core(tmp_path: Path, monkeypatch) -> None:
    mc = _model_catalog()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    _write_config(
        tmp_path,
        "version: 2\nroles:\n  coder:\n    executor: opencode\n    model: kimi-k2\n",
    )
    agents = tmp_path / "agents"
    agents.mkdir()
    (agents / "helper.md").write_text("---\nmodel: kimi-k2\n---\n", encoding="utf-8")

    def snapshot(root: Path) -> dict[Path, tuple[int, int]]:
        return {
            path: (path.stat().st_size, path.stat().st_mtime_ns)
            for path in sorted(root.rglob("*"))
            if path.is_file()
        }

    before = snapshot(tmp_path)

    captured: list[list[str]] = []

    def spy(**kwargs):
        def runner(argv, **runner_kwargs):
            captured.append(list(argv))
            return _proc(stdout="kimi-k2\n", stderr="SECRET-STDERR sup3rsecret")

        merged = dict(kwargs)
        merged.setdefault("which", lambda name: "C:/fake/opencode")
        merged["runner"] = runner
        return mc.fetch_catalog(**merged)

    with (
        patch("poseidon.main.fetch_catalog", side_effect=spy),
        patch("subprocess.run", side_effect=AssertionError("subprocess.run used")),
        patch("subprocess.Popen", side_effect=AssertionError("Popen used")),
        patch(
            "subprocess.check_output", side_effect=AssertionError("check_output used")
        ),
        patch("socket.socket", side_effect=AssertionError("network used")),
        patch(
            "poseidon.core.PhaseRunner",
            side_effect=AssertionError("PhaseRunner constructed"),
        ) as phase_runner,
    ):
        result = cli.invoke(app, ["models", "check", "--json"])

    assert result.exit_code == 0
    assert captured == [["C:/fake/opencode", "models"]]
    assert snapshot(tmp_path) == before
    assert "sup3rsecret" not in result.output
    assert "SECRET-STDERR" not in result.output
    phase_runner.assert_not_called()

    source = Path(mc.__file__).read_text(encoding="utf-8")
    assert "poseidon.core" not in source
    assert "litellm" not in source
    assert "PhaseRunner" not in source


def test_t8_config_error_zero_refs_and_message_fragments(
    tmp_path: Path, monkeypatch
) -> None:
    mc = _model_catalog()
    monkeypatch.setenv("POSEIDON_TEST_SECRET", "sup3rsecret")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")

    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "config.yaml").write_text("default_role: [\n", encoding="utf-8")
    monkeypatch.chdir(bad)
    with patch("poseidon.main.fetch_catalog", Mock(side_effect=AssertionError("fetched"))):
        human = cli.invoke(app, ["models", "check"])

    assert human.exit_code == 2
    assert "config" in human.stderr.lower()
    assert human.stdout.strip() == ""
    assert "sup3rsecret" not in human.stderr

    good = tmp_path / "good"
    good.mkdir()
    _write_config(
        good,
        "version: 2\nroles:\n  coder:\n    executor: opencode\n    model: m1\n",
    )
    monkeypatch.chdir(good)
    for detail, fragment in (
        ("opencode binary not found on PATH", "not found"),
        ("opencode models timed out after 30.0s", "timed out"),
        ("opencode models exited 3", "exited 3"),
        ("opencode models returned no models", "returned no models"),
    ):
        with patch(
            "poseidon.main.fetch_catalog",
            Mock(side_effect=mc.CatalogUnavailable(detail)),
        ):
            outcome = cli.invoke(app, ["models", "check"])

        assert outcome.exit_code == 2
        assert "opencode" in outcome.stderr
        assert fragment in outcome.stderr
        assert outcome.stdout.strip() == ""
        assert "sup3rsecret" not in outcome.stderr

    empty = tmp_path / "empty"
    empty.mkdir()
    _write_config(
        empty,
        "version: 2\nroles:\n  tester:\n    executor: api\n    model: api-model\n",
    )
    monkeypatch.chdir(empty)
    with patch("poseidon.main.fetch_catalog", Mock(side_effect=AssertionError("fetched"))):
        zero = cli.invoke(app, ["models", "check", "--json"])

    assert zero.exit_code == 0
    payload = json.loads(zero.stdout)
    assert payload["ok"] is True
    assert payload["catalog"] == "opencode"
    assert payload["catalog_size"] == 0
    assert payload["checked"] == 0
    assert payload["entries"] == []
    assert "fetched" not in zero.output

    with patch("poseidon.main.fetch_catalog", Mock(side_effect=AssertionError("fetched"))):
        zero_human = cli.invoke(app, ["models", "check"])

    assert zero_human.exit_code == 0
    assert "No OpenCode model references" in zero_human.output
    assert "fetched" not in zero_human.output

    withfile = tmp_path / "withfile"
    withfile.mkdir()
    _write_config(
        withfile,
        "version: 2\nroles:\n  coder:\n    executor: opencode\n    model: kimi-k2\n",
    )
    agents_file = tmp_path / "not-a-dir.md"
    agents_file.write_text("just a file", encoding="utf-8")
    monkeypatch.chdir(withfile)
    with patch(
        "poseidon.main.fetch_catalog",
        Mock(return_value=("kimi-k2",)),
    ):
        file_dir = cli.invoke(app, ["models", "check", "--agents-dir", str(agents_file)])

    assert file_dir.exit_code == 0
    assert "(unreadable)" not in file_dir.output
    assert "checked=1" in file_dir.output


def test_t9_existing_behavior_regressions(tmp_path: Path, monkeypatch) -> None:
    import poseidon.core
    from poseidon.config_manager import ConfigManager

    core_source = inspect.getsource(poseidon.core)
    assert "model_catalog" not in core_source

    for name in (
        "POSEIDON_CLAUDE_CODE_BIN",
        "POSEIDON_CODEX_BIN",
        "POSEIDON_OPENCODE_BIN",
        "POSEIDON_OTLP_ENDPOINT",
        "POSEIDON_OTLP_METRICS_ENDPOINT",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    _write_config(
        tmp_path,
        "version: 2\n"
        "default_role: tester\n"
        "phase_roles:\n"
        "  1b: reviewer\n"
        "model_routing:\n"
        "  planner: routing-planner-model\n"
        "  coder: routing-coder-model\n"
        "  reviewer: routing-reviewer-model\n"
        "  default: routing-default-model\n"
        "roles:\n"
        "  tester:\n"
        "    executor: api\n"
        "    model: routed-model\n"
        "  reviewer:\n"
        "    executor: api\n"
        "    model: reviewer-model\n",
    )

    listed = cli.invoke(app, ["models", "list"])
    assert listed.exit_code == 0
    assert "routing-planner-model" in listed.output

    skills = tmp_path / ".meta-skills"
    skills.mkdir()
    (skills / "00-context-bootstrap.md").write_text("Bootstrap", encoding="utf-8")
    monkeypatch.setenv("NVIDIA_NIM_API_KEY", "test-key")
    doctor = cli.invoke(app, ["doctor"])
    assert doctor.exit_code == 0, doctor.output

    manager = ConfigManager()
    resolved = manager.resolve("2")
    assert resolved.executor == "api"
    assert resolved.model == "routed-model"
    overridden = manager.resolve("2", cli_executor="claude-code")
    assert overridden.executor == "claude-code"
    by_phase = manager.resolve("1b")
    assert by_phase.role == "reviewer"
    assert by_phase.model == "reviewer-model"

    router = ModelRouter(DEFAULT_MODEL_ROUTING)
    assert router.resolve_role("coder") == DEFAULT_MODEL_ROUTING.coder
    assert router.resolve("goldfish") == DEFAULT_MODEL_ROUTING.reviewer
    assert router.resolve("2", "explicit-model") == "explicit-model"
