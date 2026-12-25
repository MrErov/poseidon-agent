---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-045
spec_version: 0.1.2
created_by: 01-sdd-spec-writer
created_at: 2026-12-24
status: certified
goldfish_audit: specs/US-045-pypi-release-and-when-not-to-use.audit.3.md
drift_report: specs/US-045-pypi-release-and-when-not-to-use.drift.1.md
write_scope:
  [pyproject.toml, src/poseidon/version.py, uv.lock, CHANGELOG.md, SECURITY.md,
   .github/workflows/release.yml, README.md, README.es.md, README.pt.md,
   docs/installation.md, docs/es/installation.md, docs/pt/installation.md,
   docs/quickstart.md, docs/es/quickstart.md, docs/pt/quickstart.md,
   docs/architecture.md, docs/es/architecture.md, docs/pt/architecture.md,
   tests/test_docs_sync.py, tests/test_release_workflow.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_docs_sync.py tests/test_docs_links.py tests/test_release_workflow.py tests/test_packaging.py'
---

## 1. [M] User Story

**As a** developer evaluating or installing Poseidon Agent
**I want** version `4.8.0` prepared for automated PyPI publication via OIDC Trusted Publishing and trilingual docs updated with PyPI install paths plus an upfront "When NOT to use Poseidon" block
**so that** installation drops Git URL friction without misstating `[api]` requirements, and newcomers immediately understand where Poseidon fits before running Quickstart

**Bounded context:** `cli` plus repository packaging, release automation, and public documentation (references: `docs/context/cli.md`, `docs/context/00-overview.md`)

**Explicit out of scope:**
- Creating the `pypi` GitHub Actions environment, registering the matching PyPI Trusted Publisher in PyPI's UI, pushing git tag `v4.8.0`, or executing a live PyPI upload (manual release steps with human approval outside this story)
- Changing `poseidon` Python runtime behavior, `build.spec`, SVG assets (`readme/assets/hero.svg`, `docs/assets/**`), or the sibling `keel-nav` repository
- Removing standalone PyInstaller binaries or publishing a PEP 440 pre-release (`4.7.0a1` / `4.8.0a1`)

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `pyproject.toml`, `src/poseidon/version.py`, `uv.lock`, and `SECURITY.md` | `tests/test_docs_sync.py` and `tests/test_packaging.py` run | `pyproject.toml` and `src/poseidon/version.py` both set `4.8.0`; `pyproject.toml` sets `description = "Deterministic phase-governed execution engine for Keel Nav."` and exact `[project.urls]` per §3.1; `uv.lock` records `poseidon-agent` at `4.8.0` and `uv lock --check --offline` exits `0` when `uv` is on `PATH`; `SECURITY.md` lists `4.8.x` as `Yes`, `< 4.8` as `No`, and omits `4.7.x`; `tests/test_packaging.py` passes |
| AC-2 | `CHANGELOG.md` and `tests/test_docs_sync.py` | changelog structure is parsed | after optional `# Changelog` preamble, the first `## ` heading is `## [Unreleased]` with no non-blank lines before the second `## ` heading `## [4.8.0] - 2026-12-24`; every ID `US-028` through `US-045` inclusive appears verbatim in `- **` bullets inside `## [4.8.0]`; the third `## ` heading starts with `## [4.7.0]` |
| AC-3 | `.github/workflows/release.yml` and `tests/test_release_workflow.py` | release workflow YAML is validated statically | existing `on:` triggers (`push.tags: ['v*']` and `workflow_dispatch`) and all existing binary-job contract assertions in `tests/test_release_workflow.py` remain green; a new `publish-pypi` job defines `runs-on: ubuntu-latest`, `needs: [build-windows, build-linux, build-macos]`, `if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')`, `environment: pypi`, `permissions: {id-token: write, contents: read}`, `uv build --out-dir dist`, tag-equals-version check plus clean-venv wheel smoke (`poseidon --version` equals `poseidon $version`), and `pypa/gh-action-pypi-publish@release/v1` with zero static API tokens |
| AC-4 | `README.md`, `README.es.md`, and `README.pt.md` | `tests/test_docs_sync.py` and `tests/test_docs_links.py` parse each locale README | localized heading (`## When NOT to use Poseidon` before `## Quickstart`; `## Cuándo NO usar Poseidon` before `## Inicio rápido`; `## Quando NÃO usar o Poseidon` before `## Início rápido`) contains exactly 4 `- ` bullets covering the §3.1 per-locale topic tokens; each README includes the PyPI badge (`https://pypi.org/project/poseidon-agent/` + `https://img.shields.io/pypi/v/poseidon-agent`), `v4.8.0`, `4.8.x`, `uv tool install "poseidon-agent[api]"`, and `uv tool install poseidon-agent`, with no `git+https://` quickstart command |
| AC-5 | trilingual `installation.md`, `quickstart.md`, and `architecture.md` (en/es/pt) | `tests/test_docs_sync.py` and `tests/test_docs_links.py` run | `quickstart.md` and `installation.md` document PyPI install (`poseidon-agent[api]` for default `api` config vs no-extra `poseidon-agent` for local CLIs) with no `git+https://` install command while preserving source install (`uv pip install -e .`) and standalone binaries; `architecture.md` documents the §3.2 engine-owned `.meta-skills/02..05` Keel Nav variant; both suites pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `pyproject.toml`: `version = "4.8.0"`, `description = "Deterministic phase-governed execution engine for Keel Nav."`, `[project.urls]`: `Homepage = "https://poseidon-agent.apposters.com/"`, `Repository = "https://github.com/MrErov/poseidon-agent"`, `Issues = "https://github.com/MrErov/poseidon-agent/issues"`, `Changelog = "https://github.com/MrErov/poseidon-agent/blob/main/CHANGELOG.md"`. Parity with `src/poseidon/version.py` (`__version__ = "4.8.0"`) and `uv.lock` (`poseidon-agent` `version = "4.8.0"`, plus `uv lock --check --offline` exit `0` when `uv` is on `PATH`).
- `SECURITY.md`: supported-versions table updated to `| 4.8.x | Yes |` and `| < 4.8 | No |`, removing `4.7.x`.
- `.github/workflows/release.yml` job `publish-pypi`: `runs-on: ubuntu-latest`, `needs: [build-windows, build-linux, build-macos]`, `if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')`, `environment: pypi`, `permissions: {id-token: write, contents: read}`. Steps: checkout, setup Python 3.12 + `uv`, `uv build --out-dir dist` (wheel + sdist), install wheel in clean `uv venv` and verify both `test "${GITHUB_REF_NAME#v}" = "$version"` and `test "$(.venv-smoke/bin/poseidon --version)" = "poseidon $version"` (`version` parsed from `pyproject.toml`), then `pypa/gh-action-pypi-publish@release/v1` with zero static API tokens.
- README "When NOT to use" 4-bullet section (placed immediately before localized Quickstart) verifies: exactly 4 `- ` lines, containing `"Claude Code"`/`"Codex"`, `"prototyp"`/`"prototip"`, `"spec"`, and `"sandbox"` (case-insensitive across EN/ES/PT). PyPI badge links `https://pypi.org/project/poseidon-agent/` with image `https://img.shields.io/pypi/v/poseidon-agent`.
- Install guidance across READMEs, `installation.md`, and `quickstart.md` (en/es/pt): `uv tool install "poseidon-agent[api]"` for default `api` config; `uv tool install poseidon-agent` for local CLIs (`claude-code`, `codex`, `opencode`, `antigravity`); no `git+https://` install line; source install (`uv pip install -e .`) and GitHub Releases binaries preserved.

### 3.2 Output contract / side effects

- Repository-only metadata, workflow, documentation, and test updates; zero live network publishes during TDD/verification.
- Engine-owned `.meta-skills/02..05` Keel Nav variant (documented in `docs/{,es/,pt/}architecture.md`): `00`/`01` remain unchanged (`00` writes no spec; `01` writes initial `draft`), while bundled `.meta-skills/02..05` follow the Keel Nav protocol and delegate spec frontmatter transitions (`status`, `goldfish_audit`, `drift_report`) exclusively to `SpecStateMachine` (ADR-0001) instead of agent self-edits.
- `test_command` (`tests/test_docs_sync.py`, `tests/test_docs_links.py`, `tests/test_release_workflow.py`, `tests/test_packaging.py`) exits `0`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | In `tests/test_docs_sync.py`: verifies `pyproject.toml` (`4.8.0`, exact English description, exact `[project.urls]`), `src/poseidon/version.py` (`4.8.0`), `uv.lock` package version `4.8.0` (+ `uv lock --check --offline` when `uv` is on `PATH`), and `SECURITY.md` (`4.8.x` Yes / `< 4.8` No / `4.7.x` absent), plus `tests/test_packaging.py` |
| T-2 | AC-2 | unit | In `tests/test_docs_sync.py`: verifies `CHANGELOG.md` has blank `## [Unreleased]`, followed by `## [4.8.0] - 2026-12-24` containing `- **` bullets for every `US-028`..`US-045`, followed by `## [4.7.0]` |
| T-3 | AC-3 | unit | In `tests/test_release_workflow.py`: verifies `publish-pypi` (`runs-on: ubuntu-latest`, `needs` on all 3 binary jobs, `if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')`, `environment: pypi`, `permissions.id-token == 'write'` and `permissions.contents == 'read'`, `uv build --out-dir dist`, tag-vs-version + clean-venv `poseidon --version` checks, `pypa/gh-action-pypi-publish@release/v1`, zero static tokens) while existing binary-job tests stay green |
| T-4 | AC-4 | unit | In `tests/test_docs_sync.py`: verifies EN/ES/PT READMEs place localized 4-bullet "When NOT to use" headings before localized Quickstart headings with all §3.1 topic tokens, PyPI badge URL/link, `v4.8.0`, `4.8.x`, both `[api]` and no-extra `uv tool install` commands, and no `git+https://` quickstart |
| T-5 | AC-5 | unit/regression | In `tests/test_docs_sync.py`: verifies EN/ES/PT `installation.md`, `quickstart.md`, and `architecture.md` (PyPI `[api]` vs local CLI, no `git+https://`, source install/binaries preserved, engine-owned `.meta-skills/02..05` note) alongside `tests/test_docs_links.py` |

**Expected initial state:** T-1..T-5 **RED** (`FAIL`) before version/workflow/doc updates.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-044` certified first so `4.8.0` ships with `poseidon status --json` and Phase 1b `--resume` guard. Manual prerequisite before tagging `v4.8.0`: create GitHub Actions environment `pypi` and register the matching Trusted Publisher on PyPI.
- **Main risk:** Broken locale links, stale `4.7.0` assertions in `tests/test_docs_sync.py`, or accidental PyPI publish on `workflow_dispatch` (including tag-targeted dispatch).
- **Mitigation:** Update all 3 locales together, enforce `github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')` in `tests/test_release_workflow.py`, refresh `uv.lock`, and run `test_command`.

## 6. [O] Observation Notes (ODD)

- **Observed (Navigator approved 2026-12-24, see `specs/US-045-pypi-release-and-when-not-to-use.observation.md`):**
  - `poseidon --version` prints `poseidon 4.8.0`, `uv lock --check --offline` exits `0`, and `uv build` produces `poseidon_agent-4.8.0` wheel (with 6 bundled skills) + sdist (covered by T-1 / `test_packaging.py`).
  - `README*.md` place the 4-bullet "When NOT to use" block before localized Quickstart with PyPI badge and `[api]` vs no-extra commands (covered by T-4/T-5).
  - `.github/workflows/release.yml` `publish-pypi` job guards `push` + `refs/tags/v*` under `environment: pypi` with OIDC `id-token: write` and zero static tokens (covered by T-3).

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in Section 4 | [x] |
| G5 | Interface contracts complete or N/A justified | [x] |
| G6 | Total length <= 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

## 8. [M] Traceability Metadata

- `us_id`: US-045
- `spec_version`: 0.1.2
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-24
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
