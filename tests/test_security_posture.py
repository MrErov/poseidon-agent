"""Repository security posture contracts: Dependabot, CodeQL and SECURITY.md."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEPENDABOT_PATH = ROOT / ".github" / "dependabot.yml"
CODEQL_PATH = ROOT / ".github" / "workflows" / "codeql.yml"
SECURITY_PATH = ROOT / "SECURITY.md"
PYPROJECT_PATH = ROOT / "pyproject.toml"

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib


def _load_yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_dependabot_tracks_uv_and_actions_weekly() -> None:
    data = _load_yaml(DEPENDABOT_PATH)
    assert data["version"] == 2
    updates = data["updates"]
    assert isinstance(updates, list)

    by_ecosystem = {
        entry["package-ecosystem"]: entry
        for entry in updates
        if isinstance(entry, dict) and "package-ecosystem" in entry
    }
    for ecosystem in ("uv", "github-actions"):
        assert ecosystem in by_ecosystem
        entry = by_ecosystem[ecosystem]
        assert entry["directory"] == "/"
        assert entry["schedule"]["interval"] == "weekly"
        limit = entry.get("open-pull-requests-limit")
        assert isinstance(limit, int) and 0 < limit <= 5


def test_codeql_scans_python_with_least_privilege() -> None:
    data = _load_yaml(CODEQL_PATH)
    triggers = data["on"]
    assert triggers["push"]["branches"] == ["main"]
    assert triggers["pull_request"]["branches"] == ["main"]
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers

    permissions = data["permissions"]
    assert permissions["contents"] == "read"
    assert permissions["actions"] == "read"
    assert permissions["security-events"] == "write"

    jobs = data["jobs"]
    assert isinstance(jobs, dict)
    analyze = jobs["analyze"]
    assert analyze["runs-on"] == "ubuntu-latest"
    timeout = analyze.get("timeout-minutes")
    assert isinstance(timeout, int) and timeout > 0

    steps = analyze["steps"]
    assert isinstance(steps, list)
    init_steps = [
        step
        for step in steps
        if isinstance(step, dict)
        and str(step.get("uses", "")).startswith("github/codeql-action/init@")
    ]
    analyze_steps = [
        step
        for step in steps
        if isinstance(step, dict)
        and str(step.get("uses", "")).startswith("github/codeql-action/analyze@")
    ]
    assert len(init_steps) == 1
    assert len(analyze_steps) == 1
    with_config = init_steps[0].get("with")
    assert isinstance(with_config, dict)
    assert with_config["languages"] == "python"
    assert with_config.get("build-mode") == "none"
    assert init_steps[0]["uses"].endswith("@v4")
    assert analyze_steps[0]["uses"].endswith("@v4")


def test_security_supported_version_matches_project() -> None:
    pyproject = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    version = pyproject["project"]["version"]
    match = re.match(r"^(\d+)\.(\d+)\.", version)
    assert match is not None
    supported_line = f"{match.group(1)}.{match.group(2)}.x"

    security = SECURITY_PATH.read_text(encoding="utf-8")
    assert supported_line in security
    assert "4.1.x" not in security


def test_local_config_is_gitignored() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    entries = {line.strip() for line in gitignore.splitlines()}
    assert "/config.yaml" in entries


def test_local_env_variants_are_gitignored() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    entries = {line.strip() for line in gitignore.splitlines()}
    assert ".env.*" in entries
    assert "!.env.example" in entries
