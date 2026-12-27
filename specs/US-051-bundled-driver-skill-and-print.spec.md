---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-051
spec_version: 0.1.1
created_by: 01-sdd-spec-writer
created_at: 2026-12-26
status: certified
goldfish_audit: specs/US-051-bundled-driver-skill-and-print.audit.2.md
drift_report: specs/US-051-bundled-driver-skill-and-print.drift.1.md
write_scope:
  [pyproject.toml, build.spec, src/poseidon/provision.py, src/poseidon/main.py,
   skills/poseidon-harness-driver/SKILL.md, docs/harness-contract.md,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md, docs/context/cli.md,
   tests/test_packaging.py, tests/test_skill_print.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_skill_print.py tests/test_packaging.py tests/test_provision.py tests/test_provision_apply.py tests/test_harness_driver_skill.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-051` — Bundled Harness Driver Skill & `poseidon skill print`

## 1. [M] User Story

**As a** developer or CI operator who installed Poseidon from PyPI or a standalone binary (without cloning this repository)
**I want** `skills/poseidon-harness-driver/SKILL.md` bundled inside wheels and PyInstaller binaries and printed via a read-only `poseidon skill print` command
**so that** I can inspect or redirect the canonical driver skill into any external harness in one command without cloning the repo or altering `.meta-skills/00..05`

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Modifying `provision.SKILL_FILES` (stays exact 6 files), `.meta-skills/00..05`, the 8-item OpenCode `provision plan` / `provision apply` manifest, or `poseidon doctor`'s 6-skill count
- Adding file-writing `--export` or `--target <harness>` flags, modifying external agent config directories, or adding new third-party dependencies
- Modifying `src/poseidon/core.py`, `src/poseidon/status.py`, `src/poseidon/run_output.py`, `src/poseidon/human_decisions.py`, or `CHANGELOG.md`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | `pyproject.toml` and `build.spec` | wheel `force-include` and PyInstaller `datas` are inspected | `pyproject.toml` keeps `".meta-skills" = "poseidon/.meta-skills"` unchanged and adds `"skills/poseidon-harness-driver/SKILL.md" = "poseidon/skills/poseidon-harness-driver/SKILL.md"`; `build.spec` keeps `skill_datas` equal to the exact 6 canonical `provision.SKILL_FILES` under `poseidon/.meta-skills` and sets `datas = collect_data_files(...) + skill_datas + driver_skill_datas` (no extra entries; `driver_skill_datas` bundles `skills/poseidon-harness-driver/SKILL.md` to `poseidon/skills/poseidon-harness-driver`); built wheels contain exact bytes of `poseidon/skills/poseidon-harness-driver/SKILL.md` |
| AC-2 | a packaged/frozen layout (`_MEIPASS/poseidon/provision.py`, where `Path(__file__).resolve().parent` is `_MEIPASS/poseidon`), source checkout, symlinked package dir/file, unreadable file, or unavailable bundle | `provision.resolve_bundled_driver_skill()` and `provision.read_bundled_driver_skill()` run | probes `(Path(__file__).resolve().parent, Path(__file__).resolve().parents[2])` in order (mirroring `resolve_bundled_skill`: package/frozen dir wins in wheels and PyInstaller, `parents[2]` serves editable/source checkouts); for each base, checks `skills`, `skills/poseidon-harness-driver`, and `skills/poseidon-harness-driver/SKILL.md` via `os.lstat`, skipping symlinks, non-dirs, non-regular files, and `OSError` to probe the next base; returns `None` when neither qualifies; `read_bundled_driver_skill()` reads the resolved path via `provision._read_bytes(path).decode("utf-8")` and raises `ProvisionError("bundled driver skill unavailable")` immediately if missing or on `OSError`/`UnicodeDecodeError` |
| AC-3 | any working directory (even empty, without `config.yaml` or `.meta-skills/`) | `poseidon skill print` runs | calls `_configure_utf8_output()`, performs zero file writes, zero network calls, and zero subprocess calls, prints the exact UTF-8 text of `skills/poseidon-harness-driver/SKILL.md` to `stdout` via `typer.echo(text, nl=False)` (matching `SKILL.md.read_text(encoding="utf-8")`, zero ANSI, zero extra banners or added trailing newlines, empty `stderr`) and exits `0`; when unavailable, prints `"Error: skill print: bundled driver skill unavailable\n"` to `stderr` with empty `stdout` and exits `1` |
| AC-4 | `poseidon.provision` imported in a clean Python process | import isolation and OpenCode provision regression checks run | `poseidon.provision` never imports `poseidon.core`, `litellm`, or `opentelemetry`; `provision.SKILL_FILES` remains 6 files; `test_provision.py`, `test_provision_apply.py`, and `test_packaging.py` pass |
| AC-5 | documentation updated | doc assertions in `tests/test_skill_print.py` plus driver, budget, link, and sync suites run | `skills/poseidon-harness-driver/SKILL.md` (`<= 250` lines, `consumes_commands` unchanged) and `docs/harness-contract.md` remove `"not packaged in wheel"` and include `"poseidon skill print"`; `docs/{,es/,pt/}usage.md` include `"poseidon skill print"`; `docs/context/cli.md` includes `"skill print"` and `"US-051"` within `5500` chars; `test_harness_driver_skill.py`, `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- Packaging:
  - `pyproject.toml` `[tool.hatch.build.targets.wheel.force-include]`: keeps `".meta-skills" = "poseidon/.meta-skills"` and adds `"skills/poseidon-harness-driver/SKILL.md" = "poseidon/skills/poseidon-harness-driver/SKILL.md"`.
  - `build.spec`: keeps `skill_files` / `skill_datas` (6 files -> `poseidon/.meta-skills`), defines `driver_skill_datas = [(str(Path(SPECPATH) / "skills" / "poseidon-harness-driver" / "SKILL.md"), "poseidon/skills/poseidon-harness-driver")]`, and sets `datas = datas + skill_datas + driver_skill_datas` (so with `collect_data_files` stubbed to `[]`, `datas == skill_datas + driver_skill_datas`).
- `src/poseidon/provision.py` (export `DRIVER_SKILL_RELPATH`, `resolve_bundled_driver_skill`, and `read_bundled_driver_skill` in `__all__`; no `core`/`litellm`/`opentelemetry` imports):
  - `DRIVER_SKILL_RELPATH: tuple[str, str, str] = ("skills", "poseidon-harness-driver", "SKILL.md")`.
  - `resolve_bundled_driver_skill() -> Path | None`: probes `(Path(__file__).resolve().parent, Path(__file__).resolve().parents[2])` in order (in PyInstaller frozen layout `Path(__file__).resolve().parent` is `_MEIPASS/poseidon`, prioritizing bundled frozen data over source checkout); for each base, checks `base / "skills"` and `base / "skills" / "poseidon-harness-driver"` via `os.lstat` (`not S_ISLNK` and `S_ISDIR`), then `SKILL.md` via `os.lstat` (`not S_ISLNK` and `S_ISREG`); returns first qualifying `Path` or `None`.
  - `read_bundled_driver_skill() -> str`: calls `resolve_bundled_driver_skill()`; if `None`, raises `ProvisionError("bundled driver skill unavailable")`; reads via existing `_read_bytes(path).decode("utf-8")` and raises `ProvisionError("bundled driver skill unavailable")` immediately on `OSError` or `UnicodeDecodeError` (never probes a second base after a read failure).
- CLI in `src/poseidon/main.py`:
  - Typer sub-app `skill_app = typer.Typer(help="Inspect bundled harness skills.")` registered via `app.add_typer(skill_app, name="skill")`.
  - `@skill_app.command("print") def skill_print_command() -> None`: calls `_configure_utf8_output()`, calls `read_bundled_driver_skill()`, writes exact text via `typer.echo(text, nl=False)` (exit `0`, empty `stderr`); on `ProvisionError`, writes `"Error: skill print: bundled driver skill unavailable\n"` to `sys.stderr` (empty `stdout`, exit `1`).

### 3.2 Output contract / side effects

- Read-only: zero file writes, zero network calls, zero subprocesses; never follows symlinks under either base dir.
- Success (`exit 0`, empty `stderr`): `stdout` matches `skills/poseidon-harness-driver/SKILL.md` UTF-8 text (`read_text(encoding="utf-8")`), zero ANSI, no extra banners or added trailing newlines.
- Failure (`exit 1`, empty `stdout`): `stderr` is `"Error: skill print: bundled driver skill unavailable\n"`.
- Required doc markers: `"poseidon skill print"` in `SKILL.md`, `docs/harness-contract.md`, `docs/{,es/,pt/}usage.md`; `"not packaged in wheel"` absent from `SKILL.md` and `docs/harness-contract.md`; `"skill print"` and `"US-051"` in `docs/context/cli.md` (`<= 5500` chars).

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit/integration | Verifies `pyproject.toml` wheel `force-include`, `build.spec` `skill_datas` (6 canonical) + `driver_skill_datas` (1 driver skill) with `datas == skill_datas + driver_skill_datas`, and built wheel contains exact bytes of `poseidon/skills/poseidon-harness-driver/SKILL.md` (`test_packaging.py`) |
| T-2 | AC-2 | unit | Verifies `resolve_bundled_driver_skill()` and `read_bundled_driver_skill()` across frozen `_MEIPASS/poseidon/provision.py` layout priority, symlinked package dir/file falling through to source checkout, both unavailable raising `ProvisionError("bundled driver skill unavailable")`, and read-time `OSError`/`UnicodeDecodeError` failing immediately (`test_skill_print.py`) |
| T-3 | AC-3 | integration | Invokes `poseidon skill print` via `CliRunner` in an empty `tmp_path` verifying `stdout == SKILL.md.read_text(encoding="utf-8")`, zero ANSI, empty `stderr`, `exit 0`, `_configure_utf8_output()` called, zero writes/network/subprocesses, and unavailable error path (`exit 1`, empty `stdout`, exact `stderr`) (`test_skill_print.py`) |
| T-4 | AC-4 | unit | Clean subprocess import proves `poseidon.provision` avoids `core`/`litellm`/`opentelemetry`, `len(SKILL_FILES) == 6`, and `test_provision.py`/`test_provision_apply.py` pass unchanged (`test_skill_print.py`) |
| T-5 | AC-5 | unit | Verifies required §3.2 doc markers in `SKILL.md`, `docs/harness-contract.md`, trilingual `docs/{,es/,pt/}usage.md`, and `docs/context/cli.md` (`<= 5500` chars); regression suites pass (`test_skill_print.py`) |

**Expected initial state:** new tests in `tests/test_skill_print.py` (T-2..T-5) and new assertions in `tests/test_packaging.py` (T-1) are **RED** (`FAIL`); pre-existing suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-027` (bundled `.meta-skills` layout), `US-049` (`skills/poseidon-harness-driver/SKILL.md`).
- **Main risk:** Breaking `tests/test_packaging.py::test_t1_build_spec_bundles_exactly_the_canonical_skills` (which currently asserts `namespace["datas"] == skill_datas`).
- **Mitigation:** Update `test_packaging.py` in `write_scope` to assert `skill_datas` == 6 canonical skills AND `datas == skill_datas + driver_skill_datas`, while keeping `provision.SKILL_FILES` and 8-item OpenCode manifest untouched.

## 6. [O] Observation Notes (ODD)

- Navigator runs `.venv\Scripts\poseidon.exe skill print` from an empty temporary directory outside the repo verifying exact text match with `skills/poseidon-harness-driver/SKILL.md` (`exit 0`, empty `stderr`, zero ANSI).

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

- `us_id`: US-051
- `spec_version`: 0.1.1
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-26
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
