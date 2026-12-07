from pathlib import Path

from typer.testing import CliRunner

from poseidon.main import app
from poseidon.spec_state_machine import SpecStateMachine

cli = CliRunner()


def _invoke_demo():
    return cli.invoke(app, ["demo"], terminal_width=120)


def test_demo_ends_with_the_gate_blocking_phase_two() -> None:
    result = _invoke_demo()

    assert result.exit_code == 0, result.output
    assert "GATEKEEPER BLOCKED THE PHASE" in result.output
    assert "current status: draft" in result.output
    assert "effective_verdict: rejected" in result.output
    assert "Audit rejected" in result.output
    assert "0 lines of code written" in result.output


def test_demo_uses_the_real_state_machine_gate(monkeypatch) -> None:
    calls: list[tuple[str, set[str]]] = []
    original = SpecStateMachine.validate_gate

    def spy(self, spec_path, allowed_statuses):
        calls.append((spec_path, allowed_statuses))
        return original(self, spec_path, allowed_statuses)

    monkeypatch.setattr(SpecStateMachine, "validate_gate", spy)

    result = _invoke_demo()

    assert result.exit_code == 0, result.output
    assert len(calls) == 2
    assert calls[0][1] == {"audited", "approved", "implemented"}


def test_demo_ignores_a_configured_graphify_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("GRAPHIFY_MCP_URL", "http://127.0.0.1:1/graph")
    calls: list[str] = []

    def fail_if_called(query: str) -> str:
        calls.append(query)
        raise AssertionError("the demo must not fetch graph context")

    monkeypatch.setattr("poseidon.prompt_builder.fetch_graph_context", fail_if_called)

    result = _invoke_demo()

    assert result.exit_code == 0, result.output
    assert calls == []


def test_demo_leaves_the_project_untouched(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    before = Path.cwd()

    result = _invoke_demo()

    assert result.exit_code == 0, result.output
    assert Path.cwd() == before
    assert list(tmp_path.iterdir()) == []


def test_demo_output_is_deterministic() -> None:
    first = _invoke_demo()
    second = _invoke_demo()

    assert first.exit_code == 0
    assert second.exit_code == 0
    assert first.output == second.output
