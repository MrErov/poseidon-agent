"""US-027: release workflow smoke contract for standalone binaries."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RELEASE_PATH = ROOT / ".github" / "workflows" / "release.yml"
JOBS = ("build-windows", "build-linux", "build-macos")
UPLOADS = {
    "build-windows": ("Upload Windows installer", "Upload Windows binary"),
    "build-linux": ("Upload Linux binary",),
    "build-macos": ("Upload macOS binary",),
}


def _workflow() -> dict:
    data = yaml.safe_load(RELEASE_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _job(name: str) -> dict:
    jobs = _workflow().get("jobs")
    assert isinstance(jobs, dict)
    job = jobs.get(name)
    assert isinstance(job, dict)
    return job


def _steps(job: dict) -> list[dict]:
    steps = job.get("steps")
    assert isinstance(steps, list)
    return [step for step in steps if isinstance(step, dict)]


def _step_index(job: dict, name: str) -> int:
    for index, step in enumerate(_steps(job)):
        if step.get("name") == name:
            return index
    raise AssertionError(f"missing step: {name}")


def _run_text(job: dict) -> str:
    return "\n".join(
        step["run"] for step in _steps(job) if isinstance(step.get("run"), str)
    )


def test_t3_release_build_jobs_smoke_provision_before_upload() -> None:
    for name in JOBS:
        job = _job(name)
        smoke = _step_index(job, "Provision smoke test")
        for upload in UPLOADS[name]:
            assert smoke < _step_index(job, upload)
        commands = _run_text(job)
        assert "provision plan --json" in commands
        assert "provision apply --apply --json" in commands
        assert ".meta-skills" in commands
        assert ".poseidon" in commands
        assert "secrets" not in commands.lower()


def test_t3_release_windows_uses_powershell_json_and_counts() -> None:
    commands = _run_text(_job("build-windows"))
    assert "ConvertFrom-Json" in commands
    assert "schema_version -ne 1" in commands
    assert "items).Count -ne 8" in commands
    assert "first.changed -ne 8" in commands
    assert "second.changed -ne 0" in commands
    assert "dist\\poseidon.exe" in commands


def test_t3_release_unix_uses_mktemp_and_python_assertions() -> None:
    for name in ("build-linux", "build-macos"):
        commands = _run_text(_job(name))
        assert "mktemp -d" in commands
        assert 'schema_version"] == 1' in commands
        assert 'len(plan["items"]) == 8' in commands
        assert 'first["changed"] == 8' in commands
        assert 'second["changed"] == 0' in commands
        assert "dist/poseidon" in commands


def test_us045_t3_release_workflow_publish_pypi_oidc_contract() -> None:
    workflow = _workflow()
    triggers = workflow.get("on") or workflow.get(True)
    assert isinstance(triggers, dict)
    assert "v*" in triggers["push"]["tags"]
    assert "workflow_dispatch" in triggers

    job = _job("publish-pypi")
    assert job.get("runs-on") == "ubuntu-latest"
    assert job.get("needs") == ["build-windows", "build-linux", "build-macos"]
    assert (
        job.get("if")
        == "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
    )
    assert job.get("environment") == "pypi"
    assert job.get("permissions") == {
        "id-token": "write",
        "contents": "read",
    }

    steps = _steps(job)
    commands = _run_text(job)
    assert "uv build --out-dir dist" in commands
    assert "GITHUB_REF_NAME#v" in commands
    assert "poseidon --version" in commands
    assert any(
        step.get("uses") == "pypa/gh-action-pypi-publish@release/v1"
        for step in steps
    )

    job_blob = yaml.safe_dump(job)
    for forbidden in (
        "PYPI_API_TOKEN",
        "TWINE_PASSWORD",
        "UV_PUBLISH_TOKEN",
        "secrets.PYPI",
        "password:",
    ):
        assert forbidden not in job_blob
