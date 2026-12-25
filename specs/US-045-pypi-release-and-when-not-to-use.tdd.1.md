---
phase: tdd
test_plan: "Execute US-045 T-1..T-5 tests-first - 4.8.0 package metadata, PyPI OIDC publish-pypi workflow job, trilingual README When NOT to use + PyPI install paths, and architecture engine-owned Keel Nav notes"
tests:
  - name: T-1 Package metadata 4.8.0, English description, project.urls, version.py, uv.lock offline check, and SECURITY.md 4.8.x
    path: tests/test_docs_sync.py
  - name: T-2 CHANGELOG.md empty [Unreleased], [4.8.0] - 2026-12-24 covering US-028..US-045, and [4.7.0] preserved
    path: tests/test_docs_sync.py
  - name: T-3 release.yml publish-pypi OIDC job with needs on 3 binary jobs, push+v* guard, environment pypi, wheel smoke, and zero static tokens
    path: tests/test_release_workflow.py
  - name: T-4 Trilingual READMEs place 4-bullet When NOT to use before Quickstart with PyPI badge, v4.8.0, 4.8.x, and [api] vs no-extra installs
    path: tests/test_docs_sync.py
  - name: T-5 Trilingual installation, quickstart, and architecture guides document PyPI paths, binaries/source install, and engine-owned .meta-skills/02..05 variant
    path: tests/test_docs_sync.py
passed: true
timestamp: "2026-12-25T00:40:00Z"
---

# TDD: US-045

## RED Phase

Updated `tests/test_docs_sync.py` and `tests/test_release_workflow.py` covering T-1..T-5 before modifying metadata, workflows, or docs. Initial `test_command` failed with `12 failed`.

## GREEN Phase

- `pyproject.toml`, `src/poseidon/version.py`, `uv.lock`, `SECURITY.md`: bumped package version to `4.8.0`, updated `description` to English, added `[project.urls]` (`Homepage`, `Repository`, `Issues`, `Changelog`), refreshed `uv.lock` offline (`v4.7.0 -> v4.8.0`), and updated `SECURITY.md` supported table to `4.8.x` (`Yes`) / `< 4.8` (`No`).
- `CHANGELOG.md`: promoted `US-028` through `US-045` into `## [4.8.0] - 2026-12-24` under an empty `## [Unreleased]`, keeping `## [4.7.0]` preserved below.
- `.github/workflows/release.yml`: added `publish-pypi` (`runs-on: ubuntu-latest`, `needs: [build-windows, build-linux, build-macos]`, `if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')`, `environment: pypi`, `permissions: {id-token: write, contents: read}`, `uv build --out-dir dist`, tag-vs-version parity + clean-venv `poseidon --version` smoke, and `pypa/gh-action-pypi-publish@release/v1` with zero static API tokens).
- `README.md`, `README.es.md`, `README.pt.md`: added upfront 4-bullet "When NOT to use Poseidon" / "Cuándo NO usar Poseidon" / "Quando NÃO usar o Poseidon" section before localized Quickstart, PyPI badge (`https://pypi.org/project/poseidon-agent/` + `https://img.shields.io/pypi/v/poseidon-agent`), `v4.8.0`, `4.8.x`, and both `uv tool install "poseidon-agent[api]"` and `uv tool install poseidon-agent` replacing Git URL install.
- `docs/{,es/,pt/}installation.md`, `docs/{,es/,pt/}quickstart.md`, `docs/{,es/,pt/}architecture.md`: updated PyPI install guidance distinguishing `[api]` default vs no-extra local CLI while preserving `uv pip install -e .` and standalone binaries, and documented the engine-owned `.meta-skills/02..05` Keel Nav variant (`SpecStateMachine` / `ADR-0001`).

## Verification

- `test_command` (`tests/test_docs_sync.py`, `tests/test_docs_links.py`, `tests/test_release_workflow.py`, `tests/test_packaging.py`) -> **105 passed**.
- `.venv\Scripts\python.exe -m ruff check .` -> clean.
- `git diff --check` -> clean.
- `uv build` smoke into temp dir -> built `.whl` and `.tar.gz` for `poseidon_agent-4.8.0` cleanly.
