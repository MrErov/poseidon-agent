import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "ci.yml"
CONTRIBUTING_PATH = ROOT / "CONTRIBUTING.md"


def _workflow() -> dict:
    data = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _jobs(data: dict) -> dict:
    jobs = data.get("jobs")
    assert isinstance(jobs, dict)
    return jobs


def _run_commands(job: dict) -> str:
    steps = job.get("steps")
    assert isinstance(steps, list)
    return "\n".join(
        step["run"] for step in steps if isinstance(step, dict) and isinstance(step.get("run"), str)
    )


def _setup_uv_python(job: dict) -> str:
    steps = job.get("steps")
    assert isinstance(steps, list)
    for step in steps:
        if isinstance(step, dict) and str(step.get("uses", "")).startswith("astral-sh/setup-uv@"):
            with_config = step.get("with")
            assert isinstance(with_config, dict)
            return str(with_config.get("python-version"))
    raise AssertionError("missing astral-sh/setup-uv step")


def test_t1_workflow_contract() -> None:
    data = _workflow()
    assert "on" in data
    triggers = data["on"]
    assert triggers["push"]["branches"] == ["main"]
    assert triggers["pull_request"]["branches"] == ["main"]
    assert "workflow_dispatch" in triggers

    permissions = data["permissions"]
    assert permissions["contents"] == "read"

    concurrency = data["concurrency"]
    assert concurrency["group"] == "ci-${{ github.ref }}"
    assert concurrency["cancel-in-progress"] is True

    jobs = _jobs(data)
    for job_id in ("lint", "test", "package"):
        assert job_id in jobs
        timeout = jobs[job_id].get("timeout-minutes")
        assert isinstance(timeout, int) and timeout > 0


def test_t2_lint_job_contract() -> None:
    lint = _jobs(_workflow())["lint"]
    assert lint["runs-on"] == "ubuntu-latest"
    assert _setup_uv_python(lint) == "3.12"
    commands = _run_commands(lint)
    for expected in (
        "uv lock --check",
        "uv sync --locked --extra dev",
        "uv run ruff check .",
    ):
        assert expected in commands


def test_t3_test_matrix_and_steps_contract() -> None:
    test = _jobs(_workflow())["test"]
    assert test["runs-on"] == "${{ matrix.os }}"
    strategy = test["strategy"]
    assert strategy["fail-fast"] is False
    matrix = strategy["matrix"]
    assert matrix["os"] == ["ubuntu-latest", "windows-latest"]
    assert matrix["python"] == ["3.10", "3.11", "3.12", "3.13"]
    assert _setup_uv_python(test) == "${{ matrix.python }}"
    commands = _run_commands(test)
    for expected in (
        "uv sync --locked --extra dev",
        'uv run pytest -o addopts="" -q',
        "from poseidon.version import __version__",
    ):
        assert expected in commands


def test_t4_package_wheel_smoke_contract() -> None:
    package = _jobs(_workflow())["package"]
    assert package["runs-on"] == "ubuntu-latest"
    assert _setup_uv_python(package) == "3.12"
    commands = _run_commands(package)
    assert "uv build --wheel --out-dir dist" in commands
    assert "uv venv .venv-smoke" in commands
    assert "uv pip install --python .venv-smoke/bin/python dist/" in commands
    assert ".whl" in commands
    assert "--extra" not in commands
    assert "pip install -e" not in commands
    assert ".venv-smoke/bin/poseidon --version" in commands
    assert ".venv-smoke/bin/python -m poseidon --version" in commands
    assert "pyproject.toml" in commands
    assert "poseidon $version" in commands


def test_t4_package_provision_smoke_contract() -> None:
    package = _jobs(_workflow())["package"]
    commands = _run_commands(package)
    for expected in (
        "mktemp -d",
        "provision plan --json",
        "provision apply --apply --json",
        'plan["schema_version"] == 1',
        'len(plan["items"]) == 8',
        'first["changed"] == 8',
        'second["changed"] == 0',
        ".meta-skills",
        "config.yaml",
        "opencode.json",
    ):
        assert expected in commands
    assert ".venv-smoke/bin/poseidon --version" in commands
    assert ".venv-smoke/bin/python -m poseidon --version" in commands


def test_t5_guardrails_and_contributing_docs() -> None:
    raw = WORKFLOW_PATH.read_text(encoding="utf-8")
    lower = raw.lower()
    assert re.search(r"\bsecrets\s*[.[]", raw, flags=re.IGNORECASE) is None
    for token in ("litellm", "openai", "anthropic", "openrouter", "ollama", "--model", "api_key"):
        assert token not in lower
    for token in ("coverage", "codecov", "--cov", "coveralls"):
        assert token not in lower
    assert "release.yml" not in lower

    data = _workflow()
    uses = [
        str(step.get("uses", ""))
        for job in _jobs(data).values()
        for step in job.get("steps", [])
        if isinstance(step, dict) and step.get("uses")
    ]
    assert uses
    assert all(
        use.startswith(("actions/checkout@v4", "astral-sh/setup-uv@v5")) for use in uses
    )

    contributing = CONTRIBUTING_PATH.read_text(encoding="utf-8")
    doc = contributing.lower()
    assert "227" not in contributing
    for expected in ("lint", "package", "windows", "ubuntu", "3.10", "3.13", "--locked", "wheel"):
        assert expected in doc
