---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-027
spec_version: 0.2.1
created_by: 01-sdd-spec-writer
created_at: 2026-12-17
status: certified
goldfish_audit: specs/US-027-bundle-skills-binaries.audit.3.md
drift_report: specs/US-027-bundle-skills-binaries.drift.1.md
---

# SPEC: `US-027` — Bundle canonical skills in standalone binaries

## 1. [M] User Story

**As a** Navigator onboarding a repository with the standalone Poseidon binary (no Python/source checkout),
**I want** `provision plan/apply` to resolve the six canonical skills bundled inside the PyInstaller onefile executable,
**so that** repo-local OpenCode onboarding works from the distributed binary exactly as from the wheel or source checkout.

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Changing `provision` behavior/output/errors, CLI flags, wheel force-include or `src/poseidon/provision.py` runtime logic
- Bundling `.poseidon`, tests, docs, templates, configs or anything beyond the six canonical `.meta-skills/*.md`; PyInstaller runtime/signing/installer/UPX/size changes, new dependencies, network/global configs, PyInstaller in the normal pytest suite

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Repo root with `build.spec`, six tracked canonical `.meta-skills/*.md` and the US-025 wheel force-include | `build.spec` is evaluated by PyInstaller on any platform | The spec evaluates a sorted `Path(SPECPATH) / ".meta-skills"` `*.md` glob **in Python at spec-execution time** (`SPECPATH` is the spec-directory variable PyInstaller injects) and passes one concrete `(source_path, "poseidon/.meta-skills")` tuple per file to PyInstaller's `datas` (PyInstaller receives no glob pattern), so the onefile bundle contains `poseidon/.meta-skills/<name>`; the `pyproject.toml` wheel force-include is unchanged; no `.poseidon`, tests, docs, templates, configs or other files are added; the spec stays platform-agnostic |
| AC-2 | A simulated frozen layout (`provision.__file__` under `_MEIPASS/poseidon/`) with bundled skills, and a fake source checkout at `parents[2]` containing different bytes | `build_plan`/`apply_plan` run without any runtime code change | Canonical bytes resolve from the package directory (precedence over the fake source checkout), producing the same plan/apply results as the real source checkout; when neither bundle nor source checkout exists, `ProvisionError("canonical skills unavailable")` is still raised; no symlink following |
| AC-3 | Freshly built Windows, Linux and macOS onefile binaries in the GitHub-hosted release workflow (execution is intentionally not local; local evidence is the T-5 archive inspection) | Each build job runs its binary in a clean temp repo before uploading artifacts | `provision plan --json` emits 8 create items, six under `.meta-skills/` (create items carry a null target hash by design); `provision apply --apply --json` reports changed=8 and writes `config.yaml`, `opencode.json` and the six canonical skills, byte-equal to the repo's `.meta-skills/*.md`; a second identical apply reports changed=0 and creates no `.poseidon`; any failure fails the job before upload; no source checkout is read by the binary, no global config, network or secrets are used |
| AC-4 | The `ci.yml` `package` job with a freshly built wheel installed in clean `.venv-smoke` | The job runs after the existing version smoke | The same plan/apply smoke runs against the installed wheel and passes, proving the existing force-include; wheel build and both `--version` smoke commands remain unchanged |
| AC-5 | US-027 changes applied | Full verification runs | `provision plan/apply` output, exit codes and behavior are unchanged; US-025/US-026 tests remain unchanged; full pytest suite and `ruff check .` pass; `uv lock --check` passes; no new dependencies; `build.spec` remains valid for PyInstaller |

## 3. [M] Interface Contracts
### 3.1 Input contract
```
Artifacts: build.spec (repo root), .github/workflows/{ci,release}.yml, pyproject.toml force-include (unchanged)
CLI (unchanged): poseidon provision plan --json; poseidon provision apply --apply --json
Resolution (unchanged): _package_skills_dir() = Path(__file__).resolve().parent / ".meta-skills"
```
- The spec roots the glob at `Path(SPECPATH) / ".meta-skills"` so it is independent of cwd; it expands the glob itself and passes concrete existing file paths (no glob) with destination `poseidon/.meta-skills`; T-1 executes that data-entry prefix with `SPECPATH` and stubbed PyInstaller hooks to prove the six concrete tuples.
### 3.2 Output contract / side effects
- Frozen binaries contain `poseidon/.meta-skills/*.md`; wheel behavior is unchanged; CI smokes write only under `RUNNER_TEMP`/`mktemp` and the job's `.venv-smoke`; no runtime or CLI output changes.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `tests/test_packaging.py`: execute the spec's data-entry prefix with `SPECPATH` and stubbed PyInstaller hooks, asserting six concrete existing source paths, destination `poseidon/.meta-skills`, exact parity with `SKILL_FILES`, no extras; pyproject force-include unchanged |
| T-2 | AC-2 | unit | Simulated frozen layout: bundle precedence over fake source checkout, exact canonical bytes in plan/apply, `canonical skills unavailable` when both are absent |
| T-3 | AC-3 | unit | `tests/test_release_workflow.py`: all three build jobs smoke plan/apply before upload, 8 create items, changed 8/0, six-skill byte equality, no secrets |
| T-4 | AC-4 | unit | Extend `tests/test_ci_workflow.py`: package job runs wheel plan/apply smoke and preserves version smoke |
| T-5 | AC-1..AC-5 | e2e | Regression: full pytest suite, ruff, `uv lock --check`; local wheel smoke and PyInstaller build/archive inspection asserting the six `poseidon/.meta-skills/*.md` entries are embedded (execution smoke runs in the release workflow) |

**Expected initial state:** the new US-027 tests are **RED** (`FAIL`); the pre-existing 1227 tests remain **GREEN**.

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

- `us_id: US-027`
- `spec_version: 0.2.1`
- `created_by: 01-sdd-spec-writer`
- `created_at: 2026-12-17`
- `status: draft`
- `goldfish_audit: specs/US-027-bundle-skills-binaries.audit.2.md`
- `drift_report: pending`
