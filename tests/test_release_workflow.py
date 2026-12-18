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
