# CONTEXT: cli

## Purpose
Typer-based command-line interface exposing Poseidon's phase orchestration, configuration, MCP management, model inspection, and environment diagnostics.

## Responsibilities
- Parse CLI arguments and subcommands (`run`, `status`, `demo`, `tui`, `doctor`, `config`, `mcp`, `models`, `checks`, `snapshot`, `lens`, `workspace`, `clean`)
- `workspace init|export|check` for the opt-in ICM/Obsidian mirror (US-004, certified)
- Resolve execution config via ConfigManager (CLI > role > phase role > default precedence)
- Launch PhaseRunner with resolved executor, model, phase, spec, and context
- Provide interactive wizard for phase/spec/role selection
- Manage MCP server registry across agents (opencode, codex, claude)
- Run environment health checks (`doctor`) and archive local residue (`clean`)
- **US-006 (certified): enriched read-only status** — `status.py` collects recorded spec status, current+archived audit counts, safely confined drift verdicts and observability flags; no writes, network, model/core/OTel imports or endpoint disclosure
- **US-032: status audit evidence** — `poseidon status` appends `audit=ok|missing|invalid` using the unchanged read-only `verify_audit_evidence`: `ok` for valid historical audited evidence, `missing` only when the report file is absent, and `invalid` for metadata/path/round/report/verdict failures; local, read-only and isolated from core/model/OTel imports
- **US-007 (certified): extended offline doctor** — `doctor.py` validates executor binary overrides, LiteLLM/OTel package availability, OTLP URL syntax and workspace permissions without imports, executions, network probes or writes
- **US-008 (certified): OpenCode model catalog check** — `model_catalog.py` collects OpenCode-bound role/Herdr/agent model references and compares them with one `opencode models` call; read-only, no model execution, no writes and no stderr/environment disclosure
- **US-013 (certified): declarative checks sidecar** — `checks verify` loads the sibling `.checks.yaml`, wires the US-012 manifest and filtered journal events, and reports PASS/FAIL; read-only, no command execution, no core/LLM/OTel imports beyond the package initializer; **US-036** includes `tdd_evidence_path` in `_ALLOWED_FIELDS` and unsafe-path checks and rejects empty, `.`, `..`, and NUL segments
- **US-014 (certified): Goldfish override provenance flags** — `run --force --approved-by NAME [--override-reason TEXT]` forwards the Navigator identity/reason to `PhaseRunner.run` in both normal and API `--resume` paths; at the audit limit a missing/blank actor or provided blank reason fails closed through the existing `PoseidonError` exit-1 handler
- **US-015 (certified): opt-in security posture doctor** — `doctor --security` appends deterministic, read-only rows for executor approval mode, policy enforcement, declared write scope, sandbox boundary and credential-like environment variable names; rows are only `pass`/`info`, never change exit readiness, and `doctor.py` performs no probes, writes, network/subprocess calls, integration imports or secret-value rendering
- **US-016 (certified): local workspace snapshots** — `snapshot create|list|diff` captures explicitly selected files under ignored `.poseidon/snapshots/`, using content-addressed manifests, verified bytes, deterministic status reports and optional unified diffs without Git/network/subprocess
- **US-017 (certified): selective snapshot rollback** — `snapshot restore ID PATH... [--apply]` plans individual changed-file restore/recreate/delete operations, dry-runs by default and writes only with `--apply` after full stale-plan/symlink/storage validation; unrelated files and snapshot storage stay unchanged, with per-file rather than whole-plan atomicity
- **US-018: read-only run lens** — `lens replay RUN_ID` reconstructs one run from the journal with its evidence manifest and checks sidecar, and `lens live [--run ID] [--from-start] [--count N]` follows the tail; both are strictly read-only, offline and consume US-010/012/013 without reimplementing them
- **US-019: artifact integrity for the API executor** — phase 1a/1b/4 API responses are validated before writing: frontmatter, spec `status: draft` with pending audit/drift metadata, Goldfish/drift verdict, and tool-call envelope rejection; on failure nothing is written, no transition occurs, `run` exits 1 with `Error: artifact invalid: <detail>`, and the US-012 manifest records `ArtifactValidationError` with `artifact_path`/`artifact_hash` null
- **US-021: historical evidence and Lens CI signal** — `lens replay` verifies immutable historical evidence (structure, provenance, event chain), reports post-run changes of mutable spec/config/artifact files as `EVIDENCE ok historical: <names>` in fixed order, counts only declared sidecar checks (no synthetic `manifest` result), and exits 1 when evidence is missing/invalid or a declared check fails/invalidates; `poseidon checks verify` keeps its default behavior
- **US-025 (certified): read-only OpenCode provisioning plan** — `provision plan [--json]` inspects only repo-local `config.yaml`, `opencode.json`/`opencode.jsonc` and `.meta-skills/` against bundled canonical skills; deterministic human/JSON output with fixed action/status/reason/hash vocabulary, no writes/network/subprocess/global config/vault reads, and no secret or permission-token disclosure
- **US-026 (certified): repo-local OpenCode provisioning apply** — `provision apply [--json] [--apply]` previews read-only by default and writes only fresh `create`/`update` items with `--apply` after fail-closed unsupported/stale validation; missing config uses existing defaults, OpenCode config and canonical skills are created deterministically, and updates use per-file atomic writes with exact previous-byte backups under `.poseidon/provision-backups/<sha256>/...`
- **US-027 (certified): canonical skills in standalone binaries** — the PyInstaller onefile bundle ships the six canonical `.meta-skills/*.md` under `poseidon/.meta-skills`; `provision plan/apply` resolve them from `_MEIPASS/poseidon/.meta-skills` with no runtime code change, and the CI/release smokes exercise the wheel and the Windows/Linux/macOS binaries

- **US-029: opt-in write scope gate** — `run --scope-gate MODE` forwards `off|observe|enforce` to `PhaseRunner.run` in both normal and API `--resume` paths; CLI override beats config `scope_gate`; invalid mode fails before any model call with `Error: invalid scope_gate...` and exit 1; `ScopeViolationError` exits 1 with `Error: scope violation...`
- **US-030: verifiable TDD evidence** — `run --test-command TEXT` overrides spec `test_command`, and `--allow-unverified-tdd` (with existing `--approved-by NAME` / `--override-reason TEXT`) records an explicit override; both are forwarded in normal and API `--resume` paths. With config `evidence_mode: warn`, unverified evidence prints `Unverified TDD evidence: <reason>; evidence: <path>` and continues; with `enforce`, Poseidon raises `TestEvidenceError` and exits 1 with `Error: unverified TDD evidence: ...`; absent or `off` mode keeps existing behavior.

## Public interface
- `poseidon` — Typer app entry point (`src/poseidon/main.py:app`)
- `poseidon run` — Execute a phase (core user-facing command); `--force` allows another Goldfish round after the 3-round limit and then requires `--approved-by NAME`; `--override-reason TEXT` is optional and defaults to `audit limit override` (US-014); `--scope-gate MODE` overrides config `scope_gate` for this run (US-029); `--test-command TEXT` overrides spec `test_command`, and `--allow-unverified-tdd` with `--approved-by NAME` allows unverified TDD evidence (US-030)
- `poseidon status` — Show phases, default role, spec `status · audits=N/3 · drift=verdict · audit=ok|missing|invalid`, and `jsonl/traces/metrics` flags without endpoint values (US-006, US-032)
- `poseidon demo` — Offline walkthrough ending with blocked gate
- `poseidon tui` — Launch Textual interactive interface
- `poseidon doctor` — Environment health check; validates skills/config/executors/API keys, local binary overrides, dependency metadata, OTLP URL syntax (values never rendered) and workspace permissions; `--strict` fails on local hygiene residue (US-007); `--security` adds informational trust-boundary rows without changing exit readiness (US-015)
- `poseidon clean` — Archive superseded audits and root scratch files; dry-run by default, `--apply` moves them
- `poseidon config init` — Interactive config.yaml creation wizard
- `poseidon mcp list|sync` — MCP registry management
- `poseidon models list` — Show model routing per role
- `poseidon models check [--json] [--agents-dir PATH]` — Validate OpenCode role, Herdr and agent model references against `opencode models`; exit 0 all valid, 1 findings, 2 catalog/config error (US-008)
- `poseidon checks verify <spec> [--manifest PATH] [--json]` — Verify the sibling `.checks.yaml`; exit 0 all pass, 1 findings (including `manifest not provided` or journal problems), 2 invalid input (`spec-missing`, `checks-missing`, `checks-invalid`, `manifest-invalid`) (US-013)
- `poseidon workspace init|export [--force]|check` — Manage the opt-in ICM/Obsidian mirror (US-004)
- `poseidon snapshot create PATH...|list|diff ID [--content]` — Create/list/diff verified local snapshots (US-016)
- `poseidon snapshot restore ID PATH... [--apply]` — Preview or selectively apply changed-file rollback; dry-run by default (US-017)
- `poseidon lens replay RUN_ID` — Print `RUN`, numbered events, `EVIDENCE` (`ok`, `ok historical: <names>`, `invalid: <detail>` or `missing`), `CHECKS` (declared checks only: `ok`, `failed`, `missing`, `invalid: <detail>` or `skipped`) and `events=N skipped=M`; exit 0 when evidence is ok (plain or historical) and checks are not failed/invalid, otherwise 1; `lens: <detail>` errors exit 1 on stderr (US-018, US-021)
- `poseidon lens live [--run ID] [--from-start] [--count N]` — Follow the journal tail from the current end or from the start; `--count 0` runs until interrupt (US-018)
- `poseidon provision plan [--json]` — Read-only OpenCode onboarding plan for the current repository; exit 0 when a plan is emitted (including `unsupported` items), 1 on failure with fixed one-line stderr, 2 on Typer usage errors (US-025)
- `poseidon provision apply [--json] [--apply]` — Preview by default or apply repo-local OpenCode onboarding changes; preview emits `planned=N`, successful apply emits `applied=N` and deterministic backup paths; unsupported/stale/write failures exit 1 with fixed one-line stderr and unknown options exit 2 (US-026)

## Dependencies
- Internal: orchestrator (PhaseRunner), config (ConfigManager), shared_kernel (types, utils, exceptions, console)
- External: typer, rich, questionary, python-dotenv, textual (for tui command)

## Persistence / State
- Reads `config.yaml` from working directory
- Reads `.meta-skills/` for phase cold memory
- Reads `specs/*.spec.md` for spec discovery
- Writes `.poseidon/sessions/` for API resume (delegated to orchestrator)
- Moves local-only residue to `.poseidon/archive/` (`specs/` and `scratch/`); never deletes
- Writes the opt-in workspace mirror under `workspace.root`, outside the repository

## Commands
- Build: `uv build` (hatchling)
- Test: `.venv\Scripts\python.exe -m pytest tests/test_cli.py`
- Run: `poseidon --help` or `uv run poseidon --help`

## Gotchas / Observed tech debt
- 1627 lines in single file; command handlers mixed with wizard logic
- `_wizard_defaults`, `_prompt_executor`, `_bind_roles_to_executor` are internal helpers not tested in isolation
- Herdr resume path (`--resume`) only works for `herdr` and `api` executors
- `config.yaml` path resolution uses `get_working_dir()` which behaves differently in PyInstaller frozen mode
- `status.py` reads recorded metadata only: drift report paths are confined to the resolved workspace before reading (`invalid-path` on absolute/traversal/symlink escapes); it never imports `poseidon.core`, `litellm` or OpenTelemetry
- `doctor.py` uses `find_spec("litellm")` and OTel distribution metadata only, injects `shutil.which` from `main.py` for mock compatibility, and never imports, executes or contacts integrations
- `security_checks` is a pure function over validated config, environment names and the working directory string: no `Path.resolve`, filesystem access, probes, writes, `poseidon.core` import or secret values; `main.py` calls it only with `--security` and never feeds its rows into `all_ok`
- `snapshots.py` never follows symlinks or imports core/LiteLLM/OTel; `plan_rollback` is read-only and `apply_rollback` requires explicit changed-file paths, revalidates all operations before writing and never claims whole-plan transactions
- `model_catalog.py` runs only `opencode models` (30 s timeout, argv, no shell), strips one `#variant` suffix for matching only, and never imports `poseidon.core`, LiteLLM or PhaseRunner
- `checks verify` validates the spec name before existence (`checks-invalid` wins for a non-`.spec.md` name), always emits JSON for exit-2 input errors, and adds at most one `manifest` result for journal problems (`journal missing` / `no events for run_id`); `event_count == 0` skips the journal entirely
- `lens.py` is a pure read/render module plus the module-private `_tail_once` byte-offset reader; it imports only `poseidon.checks`, `poseidon.evidence`, `poseidon.exceptions` and `poseidon.utils`, never creates `.poseidon`, and the CLI keeps the poll interval outside the contract
- `lens.py` uses `read_manifest(..., historical=True)` and `verify_checks(..., include_manifest_check=False)` inside `replay_report`/`replay_lines`, so historical content changes are informational for `EVIDENCE` and the synthetic `manifest` check is never counted in `CHECKS`; `ReplayReport(lines, exit_code)` is the machine signal consumed by `lens replay`
- `provision.py` lstat-checks only fixed repo-relative targets (no symlink following), resolves canonical skills from package data `poseidon/.meta-skills/` then source-checkout repo root, and never renders file contents, exception text, env/config values, absolute paths or resolved `which` paths; it imports stdlib plus `poseidon.config_manager`, no network/subprocess/core/LLM/OTel calls
- `provision apply` never accepts a caller-supplied plan: it rebuilds the US-025 plan, rejects unsupported items before writes, revalidates create/update hashes, types, parents and backup storage, writes each file atomically and stores exact previous update bytes at content-addressed repo-local paths; preview and all-unchanged apply create no `.poseidon`, and atomicity is per file rather than a whole-plan transaction
- `build.spec` appends six concrete `(source, "poseidon/.meta-skills")` data tuples from a sorted `Path(SPECPATH) / ".meta-skills"` glob; keep it in exact parity with `provision.SKILL_FILES`. In a onefile binary `__file__` lives under `_MEIPASS/poseidon/`, so the package-data lookup is the bundle and the source-checkout fallback is outside it; `tests/test_packaging.py` pins both contracts

## Last updated
2026-12-22 (US-036)
