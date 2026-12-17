---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-022
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: certified
goldfish_audit: specs/US-022-ci-reproducible.audit.1.md
drift_report: specs/US-022-ci-reproducible.drift.1.md
---

# SPEC: `US-022` — Reproducible CI matrix and wheel smoke

---

## 1. [M] User Story

**As a** Poseidon maintainer merging changes that must work on every supported OS and Python version,
**I want** GitHub Actions CI to install strictly from the committed lockfile, run lint and the full test suite on Ubuntu and Windows across Python 3.10–3.13, and prove the built wheel installs into a clean environment and exposes the `poseidon` CLI,
**so that** regressions and packaging breakage are caught before merge deterministically, without relying only on a local Windows/Python 3.12 checkout.

**Bounded context:** `ci` (workflow infrastructure; reference: `docs/context/00-overview.md`; no dedicated `docs/context/ci.md` exists).

**Explicit out of scope:**
- `.github/workflows/release.yml`, tags, releases, publishing, npm/PyPI, and `git push`.
- Changes under `src/poseidon/`, new dependencies, `uv.lock` content changes, macOS runners, extra Python versions.
- Coverage thresholds/Codecov, branch protection, Dependabot, LLM judges, API keys, live phases or network model calls in CI.
- US-023 Goldfish robustness (F5) and README files.

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `.github/workflows/ci.yml` exists | Workflow YAML is parsed | `'on'` has push/pull_request for `main` plus `workflow_dispatch`; `permissions.contents == "read"`; concurrency group `ci-${{ github.ref }}` with `cancel-in-progress: true`; jobs `lint`, `test`, `package` exist, each with `timeout-minutes` |
| AC-2 | `lint` job | Steps are inspected | Runs on `ubuntu-latest` with setup-uv Python 3.12; steps contain `uv lock --check`, `uv sync --locked --extra dev`, and `uv run ruff check .` |
| AC-3 | `test` job | Matrix and steps are inspected | `runs-on: ${{ matrix.os }}`; `fail-fast: false`; matrix `os: [ubuntu-latest, windows-latest]` and `python: ['3.10','3.11','3.12','3.13']`; steps contain `uv sync --locked --extra dev`, `uv run pytest -o addopts="" -q`, and an import/version smoke |
| AC-4 | `package` job | Steps are inspected | Runs on `ubuntu-latest` with setup-uv Python 3.12; `uv build --wheel --out-dir dist`; fresh isolated venv installs only the built `.whl` (non-editable, no `--extra dev`); installed console script and `python -m poseidon --version` both print `poseidon` plus the `version` read from `pyproject.toml` (currently `poseidon 4.5.0`) |
| AC-5 | `tests/test_ci_workflow.py` exists | `pytest` runs offline | Parses `ci.yml` with `yaml.safe_load` and asserts AC-1–AC-4 contracts; guardrails: no `secrets.` reference, no LLM/model invocation, no coverage threshold/upload step, `ci.yml` does not reference `release.yml`; tests do not call GitHub, network or execute workflow shell steps |
| AC-6 | `CONTRIBUTING.md` is read | CI/checks section is inspected | Describes `lint`, `test` matrix (Ubuntu + Windows, Python 3.10–3.13, `--locked`), `package` wheel/CLI smoke, and has no stale numeric test count (`227`) |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

```
.github/workflows/ci.yml       # modified workflow; valid YAML, keep 'on' quoted
tests/test_ci_workflow.py      # new offline pytest contract tests
CONTRIBUTING.md                # updated CI/checks section
```

```
triggers: push.main + pull_request.main + workflow_dispatch
permissions: contents: read; concurrency: ci-${{ github.ref }}, cancel-in-progress: true
jobs: lint (ubuntu-latest, 3.12); test (matrix os x python 3.10-3.13); package (ubuntu-latest, 3.12)
```

### 3.2 Output contract / side effects

- Workflow keeps `actions/checkout@v4` and `astral-sh/setup-uv@v5`; every dependency sync uses `--locked --extra dev`; the package job installs the wheel only into an isolated smoke venv.
- Allowed diff: `.github/workflows/ci.yml`, `tests/test_ci_workflow.py`, `CONTRIBUTING.md`; no `release.yml`, application code, dependency or lockfile changes.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Parse `ci.yml`; assert triggers, permissions, concurrency, job ids `lint`/`test`/`package` and timeouts |
| T-2 | AC-2 | unit | Assert `lint` job: `ubuntu-latest`, Python 3.12, `uv lock --check`, `uv sync --locked --extra dev`, `uv run ruff check .` |
| T-3 | AC-3 | unit | Assert `test` job: matrix OS x Python, `fail-fast: false`, `runs-on: ${{ matrix.os }}`, locked sync, pytest, import/version smoke |
| T-4 | AC-4 | unit | Assert `package` job: Ubuntu Python 3.12, wheel build to `dist`, fresh-venv wheel-only install, console script and module version smoke comparing against `pyproject.toml` |
| T-5 | AC-5, AC-6 | unit | Guardrails in `ci.yml` (no `secrets.`, LLM calls, coverage gate or `release.yml` reference); `CONTRIBUTING.md` describes the jobs/matrix and has no stale `227` count |

**Expected initial state:** all **RED** (`FAIL`).

---

## 5. [O] Dependencies and Risks

- **Depends on:** PyYAML (runtime dependency), existing `uv`/`pytest`/`ruff` tooling and `ci.yml` from commit `dc6940d`.
- **Main risk:** offline tests assert workflow configuration, not actual GitHub runner execution; **mitigation:** keep commands identical to the locally verified ones and validate the first push as live evidence.
- **Main risk:** Windows `run` steps default to PowerShell; **mitigation:** the `test` job uses only shell-portable `uv` commands, and the wheel smoke stays on Ubuntu where the console script path is POSIX.
- **Docs:** no `docs/context` file covers CI; `CONTRIBUTING.md` is updated in Phase 2.

---

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete or "N/A" justified | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

us_id: US-022
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: draft
goldfish_audit: pending
drift_report: pending
