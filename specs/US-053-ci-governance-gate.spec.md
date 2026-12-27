---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-053
spec_version: 0.1.1
created_by: 01-sdd-spec-writer
created_at: 2026-12-26
status: certified
goldfish_audit: specs/US-053-ci-governance-gate.audit.2.md
drift_report: specs/US-053-ci-governance-gate.drift.2.md
write_scope:
  [src/poseidon/ci_check.py, src/poseidon/main.py,
   docs/harness-contract.md, docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, tests/test_ci_check.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_ci_check.py tests/test_cli.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

# SPEC: `US-053` — Offline Deterministic CI/PR Governance Gate (`poseidon ci check`)

## 1. [M] User Story

**As a** CI pipeline or repository maintainer enforcing Keel Nav governance on pull requests and main builds
**I want** a zero-LLM, strictly offline, read-only `poseidon ci check` command with deterministic exit codes and schema-v1 JSON output
**so that** CI deterministically fails whenever any spec is uncertified, lacks valid audit evidence, has unacceptable drift, or fails its declarative `.checks.yaml` sidecar

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Modifying `.github/workflows/`, creating GitHub Actions YAML files, or installing git hooks automatically
- Invoking any LLM, network call, subprocess, or mutating any file in the workspace
- Modifying `pyproject.toml`, `build.spec`, `src/poseidon/core.py`, `src/poseidon/status.py`, `src/poseidon/checks.py`, `src/poseidon/mcp_server.py`, or `CHANGELOG.md`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a workspace with one or more certified specs (`status: certified`, `audit_evidence: ok`, `drift: no-drift`) and optional passing `.checks.yaml` | `evaluate_ci_check(root)` or `poseidon ci check --json` runs | evaluates every spec in `specs/*.spec.md` (sorted case-insensitively) or a single confined `--spec`, returns exit `0` (`CI_EXIT_PASS`), empty `stderr`, zero ANSI, and schema-v1 JSON with exact 7 top-level keys (`schema_version: 1`, `ok: true`, `exit_code: 0`, `error: null`, `detail: null`, `allow_drifted_accepted: false`, `specs: [...]`) where each spec item has exact 7 keys (`path` as workspace-relative POSIX, `ok`, `status`, `audit_evidence`, `drift`, `checks`, `violations`) |
| AC-2 | a workspace containing a spec that is not `certified`, has `audit_evidence` missing or invalid, has `drift` not in the allowed set (`no-drift` by default, plus `drifted-accepted` only when `--allow-drifted-accepted` is passed), is a discovered symlinked `*.spec.md` in `specs/`, or has a failing/invalid/symlinked `.checks.yaml` sidecar | `evaluate_ci_check` or `poseidon ci check [--allow-drifted-accepted] [--json]` runs | returns exit `1` (`CI_EXIT_FAIL`) with `ok: false`, `error: null`, `detail: null`, and ordered static violation codes in `specs[].violations` (`status-not-certified`, `audit-evidence-missing`, `audit-evidence-invalid`, `drift-not-clean`, `symlinked-spec`, `checks-failed`, `checks-invalid`, `checks-unavailable`); with `--allow-drifted-accepted`, payload sets `allow_drifted_accepted: true` and a certified spec with `audit_evidence: ok` and `drift: drifted-accepted` passes (`exit 0`) |
| AC-3 | a workspace with a symlinked `specs/` directory, missing or empty `specs/` directory, or an invalid/unconfined/missing/symlinked `--spec` argument | `evaluate_ci_check` or `poseidon ci check [--spec PATH] [--json]` runs | returns exit `2` (`CI_EXIT_ERROR`) with `ok: false`, `specs: []`, and one of the 5 static error codes (`invalid-spec-path`, `spec-not-found`, `spec-invalid`, `invalid-specs-dir`, `no-specs-found`) with a static `detail` string (reusing `build_status_error_payload` details for the 3 `--spec` errors; never leaking raw paths, traces, or secrets); in `--json` mode emits JSON to `stdout` with empty `stderr`; in human mode prints `"Error: ci check: <detail>\n"` to `stderr` with empty `stdout` |
| AC-4 | `poseidon ci check` invoked via CLI or clean subprocess import | CLI runs in human and `--json` modes (including `--spec specs/US-052-mcp-stdio-server.spec.md` on this repo), and `poseidon.ci_check` is imported in a clean Python process | calls `_configure_utf8_output()`, performs zero file writes, zero network calls, and zero subprocesses; human mode emits plain ANSI-free `PASS <path>` / `FAIL <path>: <violations>` lines to `stdout` with empty `stderr` on exit `0`/`1`; `poseidon.ci_check` never imports `poseidon.core`, `litellm`, or `opentelemetry`; `--spec specs/US-052-mcp-stdio-server.spec.md --json` passes (`exit 0`, `ok: true`) |
| AC-5 | documentation updated | doc assertions in `tests/test_ci_check.py` and standalone doc suites in `test_command` run | `docs/harness-contract.md` and `docs/{,es/,pt/}usage.md` include `"poseidon ci check"`; `docs/context/cli.md` includes `"ci check"` and `"US-053"` within `5500` chars; `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

## 3. [M] Interface Contracts

### 3.1 Input contract

- New module `src/poseidon/ci_check.py` (stdlib plus internal `status` [`build_status_error_payload`, `collect_spec_info`, `resolve_confined_spec`] and `checks` [`ChecksError`, `checks_path_for_spec`, `load_checks`, `verify_checks`] only; never imports `poseidon.core`, `litellm`, or `opentelemetry`; exports `CI_EXIT_PASS`, `CI_EXIT_FAIL`, `CI_EXIT_ERROR`, `evaluate_ci_check`, `render_ci_check_json` in `__all__`):
  - Exit constants: `CI_EXIT_PASS = 0`, `CI_EXIT_FAIL = 1`, `CI_EXIT_ERROR = 2`.
  - `evaluate_ci_check(root: Path, *, spec: str | None = None, allow_drifted_accepted: bool = False) -> tuple[dict[str, Any], int]`:
    - Resolves `root = root.resolve()`.
    - When `spec is not None`: calls `resolve_confined_spec(spec, root)`; if `error_code is not None` or `resolved is None`, uses `code = error_code or "spec-not-found"` and `detail = build_status_error_payload(code)["detail"]`, returning exit `2` (symlinked, missing, non-regular, or unconfined `--spec` targets all fail here with exit `2`). Otherwise evaluates `[resolved]` through the exact same per-entry rules below.
    - When `spec is None`: probes `root / "specs"` via `os.lstat`; on `FileNotFoundError` returns exit `2` (`"no-specs-found"`, `"no specs found in workspace"`); on `S_ISLNK` or not `S_ISDIR` or other `OSError` returns exit `2` (`"invalid-specs-dir"`, `"specs directory is a symlink or invalid"`). Collects sorted `*.spec.md` entries (case-insensitive by filename); if empty returns exit `2` (`"no-specs-found"`, `"no specs found in workspace"`).
    - Per-entry evaluation: checks `os.lstat(entry)`; if `S_ISLNK` or not `S_ISREG`, records `{"path": entry.relative_to(root).as_posix(), "ok": False, "status": "unknown", "audit_evidence": "missing", "drift": "unknown", "checks": "skipped", "violations": ["symlinked-spec"]}`. Otherwise calls `collect_spec_info(entry, root)` (using `info.path`, workspace-relative POSIX) and checks in order: (1) `status == "certified"` (else `"status-not-certified"`), (2) `audit_evidence == "ok"` (else `"audit-evidence-missing"` or `"audit-evidence-invalid"`), (3) `drift` in `("no-drift",)` or `("no-drift", "drifted-accepted")` when `allow_drifted_accepted` is `True` (else `"drift-not-clean"`), (4) optional sidecar `checks_path_for_spec(entry)` via `os.lstat`: `FileNotFoundError` -> `checks = "skipped"`; `S_ISLNK` or not `S_ISREG` or `OSError` -> `checks = "unavailable"`, violation `"checks-unavailable"`; `load_checks` raising `ChecksError` -> `checks = "invalid"`, violation `"checks-invalid"`; `verify_checks(checks_doc, root=root, spec_path=entry, manifest=None, include_manifest_check=False)` all `ok` -> `checks = "pass"`, else `checks = "fail"`, violation `"checks-failed"`.
  - `render_ci_check_json(payload: dict[str, Any]) -> str`: returns `json.dumps(payload, indent=2, sort_keys=True) + "\n"`.
- CLI in `src/poseidon/main.py`:
  - Typer sub-app `ci_app = typer.Typer(help="Offline CI/PR governance gates.", add_completion=False)` registered via `app.add_typer(ci_app, name="ci")`.
  - `@ci_app.command("check") def ci_check_command(spec: Annotated[str | None, typer.Option("--spec", help="Check a single workspace-confined spec.")] = None, json_output: Annotated[bool, typer.Option("--json", help="Emit canonical schema-v1 JSON.")] = False, allow_drifted_accepted: Annotated[bool, typer.Option("--allow-drifted-accepted", help="Allow drifted-accepted verdict in addition to no-drift.")] = False) -> None`: calls `_configure_utf8_output()`, calls `evaluate_ci_check(get_working_dir().resolve(), spec=spec, allow_drifted_accepted=allow_drifted_accepted)`; when `--json` is set emits `render_ci_check_json(payload)` to `stdout` via `typer.echo(..., nl=False)` (empty `stderr`); in human mode, on exit `2` writes `"Error: ci check: <detail>\n"` to `sys.stderr` (empty `stdout`), and on exit `0`/`1` writes one ANSI-free line per spec to `stdout` (`PASS <path>` if `item["ok"]` else `FAIL <path>: <", ".join(item["violations"])>`) with empty `stderr`; raises `typer.Exit(code=exit_code)` when `exit_code != 0`.

### 3.2 Output contract / side effects

- Strictly read-only: zero file writes, zero network calls, zero subprocesses, never follows symlinks for `specs/`, specs, or `.checks.yaml`.
- JSON payload always has exact 7 keys: `schema_version` (`1`), `ok` (bool), `exit_code` (`0`, `1`, or `2`), `error` (`None` on exit `0`/`1`, static code on exit `2`), `detail` (`None` on exit `0`/`1`, static text on exit `2`), `allow_drifted_accepted` (bool), `specs` (list of 7-key dicts with workspace-relative POSIX `path`).
- Required doc markers: `"poseidon ci check"` in `docs/harness-contract.md` and `docs/{,es/,pt/}usage.md`; `"ci check"` and `"US-053"` in `docs/context/cli.md` (`<= 5500` chars).

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Verifies `evaluate_ci_check` and `poseidon ci check --json` on certified specs with and without passing `.checks.yaml`, asserting exit `0`, exact 7-key envelope, 7-key spec entries with POSIX `path`, empty `stderr`, and zero ANSI (`test_ci_check.py`) |
| T-2 | AC-2 | unit | Verifies exit `1` (`error: null`, `detail: null`) and exact violation codes for uncertified status, missing/invalid audit evidence, `drifted` vs `drifted-accepted` (default vs `--allow-drifted-accepted` setting `allow_drifted_accepted: true`), discovered symlinked spec file, and failing/invalid/symlinked `.checks.yaml` (`test_ci_check.py`) |
| T-3 | AC-3 | unit | Verifies exit `2` and static error payloads for symlinked `specs/`, missing/empty `specs/`, and missing/unconfined/symlinked/invalid `--spec` in both `--json` and human CLI modes (`test_ci_check.py`) |
| T-4 | AC-4 | integration | Verifies `_configure_utf8_output()`, human-mode `PASS`/`FAIL` ANSI-free `stdout`, zero writes/network/subprocesses, clean subprocess import isolation of `poseidon.ci_check` (no `core`/`litellm`/`opentelemetry`), and `--spec specs/US-052-mcp-stdio-server.spec.md --json` returning exit `0` (`test_ci_check.py`) |
| T-5 | AC-5 | unit | Asserts `"poseidon ci check"` in `docs/harness-contract.md` and `docs/{,es/,pt/}usage.md`, `"ci check"` and `"US-053"` in `docs/context/cli.md` (`<= 5500` chars) in `tests/test_ci_check.py`; standalone doc suites pass via `test_command` |

**Expected initial state:** all tests in `tests/test_ci_check.py` (T-1..T-5) are **RED** (`FAIL`); pre-existing suites stay **GREEN**.

## 5. [O] Dependencies and Risks

- **Depends on:** `US-044` (`status.py` `collect_spec_info` / `resolve_confined_spec` / `build_status_error_payload`), `US-035`/`US-036` (`checks.py` `load_checks` / `verify_checks`).
- **Main risk:** Drift between `ci check` and `status --json` spec confinement or error detail strings.
- **Mitigation:** Reuse `resolve_confined_spec`, `collect_spec_info`, and `build_status_error_payload` directly from `poseidon.status`; `--allow-drifted-accepted` gives teams an explicit opt-in flag when Navigator-accepted drift is permitted.

## 6. [O] Observation Notes (ODD)

- Navigator runs real `.venv\Scripts\poseidon.exe ci check --spec specs/US-052-mcp-stdio-server.spec.md --json` confirming exit `0`, valid 7-key schema-v1 JSON (`ok: true`), and empty `stderr` (and full `poseidon ci check --json` once all specs in `specs/` are certified).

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

- `us_id`: US-053
- `spec_version`: 0.1.1
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-26
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
