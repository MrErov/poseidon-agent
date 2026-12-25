## [Unreleased]

## [4.8.0] - 2026-12-24

### Added
- **Single state owner and unified artifact validation (US-028)**: Poseidon owns spec lifecycle transitions; bundled skills and prompts no longer instruct agents to write spec metadata, and phase artifacts pass one strict validator before saving or transitioning.
- **Opt-in write scope gate (US-029)**: `poseidon run --scope-gate MODE` (`off|observe|enforce`, default `off`) snapshots the workspace before execution and detects out-of-scope changes afterwards; `enforce` blocks the run and writes a rollback-compatible report.
- **Verifiable TDD evidence (US-030)**: config `evidence_mode` (`off|warn|enforce`, default `off`) can run a declared test command, validate cited test paths and record JSON evidence linked from the run manifest; `--allow-unverified-tdd --approved-by NAME` records an explicit override.
- **Fail-closed audit evidence gate (US-031)**: Phase 2 (`tdd`) validates the spec's `goldfish_audit` report via read-only `verify_audit_evidence(..., historical=True)` before loading cold memory or calling a model, blocking missing, unconfined, or unverified audit reports with `GateError`.
- **Status audit evidence indicator (US-032)**: `poseidon status` appends `audit=ok|missing|invalid` per spec using read-only `verify_audit_evidence` without core, model, or OTel imports.
- **Local Antigravity executor (US-033)**: `--executor antigravity` invokes `agy` over NDJSON `stream-json` stdin/stdout without approval flags, resolving the binary via `POSEIDON_ANTIGRAVITY_BIN`, `PATH`, or `~/.gemini/bin/agy(.exe)`.
- **Phase 3/4 audit gates (US-034)**: Phase 3 (`odd`, `_ODD_GATE_STATUSES`) and Phase 4 (`drift`, `_DRIFT_GATE_STATUSES`) now enforce `SpecStateMachine.validate_gate` and `verify_audit_evidence` before execution.
- **State machine hardening (US-035)**: `SpecStateMachine` uses `tempfile.mkstemp` atomic writes, top-level-only frontmatter updates, workspace-rooted `get_working_dir()` gate validation, and resets `drift_report: pending` on re-audit transitions.
- **Manifest and checks confinement (US-036)**: `verify_run_manifest`, `historical_changes`, and `checks.py` confine `spec_path`, `config_path`, `artifact_path`, and `tdd_evidence_path` inside `root.resolve()`, rejecting unsafe segments and symlink escapes.
- **Drift observation-blocked verdict and template compliance (US-037)**: `artifact_contract` and `PromptBuilder` accept `observation-blocked` for Phase 4 (`drift`), leaving the spec unchanged with a yellow notice; `templates/spec.template.md` now passes `validate_spec_for_goldfish`.
- **Invalid artifact metrics classification (US-038)**: `build_run_metrics` counts both `ArtifactSaveError` and `ArtifactValidationError` under `INVALID_ARTIFACTS`.
- **Opt-in scrubbed CLI traces and step telemetry (US-039)**: `POSEIDON_TRACE=1` writes secret-scrubbed traces (capped at `256 KiB`) to `.poseidon/traces/<run_id>.jsonl`, preserves partial stdout on `TimeoutExpired`, and emits additive `step_count` on `llm_response` for Antigravity runs.
- **Antigravity flags, configurable CLI timeouts, and fail-closed timeout adoption (US-040)**: Antigravity passes `--disable-slash-commands` by default; `config.yaml` supports `cli_timeout_seconds` and `roles.<r>.timeout_seconds` (`role > cli_timeout_seconds > 300.0`); post-timeout runs adopt newly written valid owned artifacts fail-closed after `_kill_process_tree`, emitting `artifact_adopted_after_timeout`.
- **Deterministic pre-turn bootstrapping for Phases 1b and 4 (US-041)**: when `--context` is omitted, Phase 1b pre-loads `audit_round` and confined referenced `docs/context/*.md` (`CONTEXT_DOC_PATTERN`), and Phase 4 pre-loads `drift_round`, `goldfish_audit`, and a bounded `write_scope` inventory (`MAX_BOOTSTRAPPED_SCOPE_FILES = 25`), preserving explicit `--context` verbatim.
- **Harness status JSON contract and Phase 1b resume guard (US-044)**: `poseidon status --json [--spec PATH]` emits deterministic schema-v1 JSON (`next_action`, state-machine `gate`, sorted `blockers`, separate `requires_navigator_approval`, static safe error details on exit `2`) documented in `docs/harness-contract.md`, and Phase 1b (`goldfish`) rejects `--resume` fail-closed across `api` and `herdr`.
- **PyPI OIDC release workflow and onboarding clarity (US-045)**: prepared `4.8.0` metadata and `[project.urls]`, added a tag-gated `publish-pypi` OIDC job (`environment: pypi`) to `.github/workflows/release.yml`, updated trilingual install docs for PyPI (`[api]` vs no-extra local CLI), and added an upfront "When NOT to use Poseidon" block before Quickstart.

### Changed
- **Documentation (US-043)**: public guides, READMEs, changelog, and context architecture maps synchronized through `US-042`, plus trilingual architecture notes documenting the engine-owned `.meta-skills/02..05` Keel Nav variant.
- **Context docs slimming (US-042)**: `docs/context/cli.md`, `docs/context/orchestrator.md`, and `docs/context/shared_kernel.md` were condensed into living contracts (`<= 5500` chars each, `-68.7%` combined) guarded by `tests/test_context_docs_budget.py`.

## [4.7.0] - 2026-12-17

### Added
- **Authenticated Graphify MCP client (US-024)**: `fetch_graph_context` performs the opt-in Streamable HTTP JSON-RPC 2.0 handshake (`initialize` → `notifications/initialized` → `tools/call query_graph`) with `Authorization: Bearer` from `GRAPHIFY_MCP_TOKEN`, parses JSON or SSE responses, propagates `Mcp-Session-Id`/`MCP-Protocol-Version`, applies a 10 s per-request timeout and returns `""` on any failure without leaking the token; phases `spec` and `goldfish` inject the returned text as a code-graph block.
- **Read-only OpenCode provisioning plan (US-025)**: `poseidon provision plan [--json]` inspects only repo-local `config.yaml`, `opencode.json`/`opencode.jsonc` and `.meta-skills/` against bundled canonical skills, emitting a deterministic schema-v1 plan with fixed action/status/reason/hash vocabulary and no writes, network, subprocess, global config or vault access.
- **Repo-local OpenCode provisioning apply (US-026)**: `poseidon provision apply [--json] [--apply]` previews read-only by default and writes only fresh `create`/`update` items with `--apply` after fail-closed unsupported/stale validation, using per-file atomic writes and exact previous-byte backups under `.poseidon/provision-backups/<sha256>/...`.
- **Canonical skills in standalone binaries (US-027)**: `build.spec` bundles the six canonical `.meta-skills/*.md` files under `poseidon/.meta-skills` using concrete data tuples, so the PyInstaller onefile binary resolves them from `_MEIPASS/poseidon/.meta-skills` with no runtime change; a packaging contract test pins parity with `provision.SKILL_FILES`, the CI `package` job runs a wheel provisioning smoke and the release jobs run binary provisioning smokes on Windows, Linux and macOS before upload.

### Changed
- **Provisioning context documentation**: `docs/context/cli.md` now documents the provision plan/apply contracts and the standalone-binary skill resolution, including the `build.spec` parity requirement.
- **CI and release verification**: the wheel and standalone-binary smokes assert the 8-item plan, `changed=8`/`changed=0`, byte-equal canonical skills and no `.poseidon` for an all-unchanged apply.

### Fixed
- **Goldfish audit title validation (US-023 dogfood)**: report validation, the demo fixture and tests now use the correctly spelled `# GOLDFISH AUDIT:` title instead of requiring `# GOLFISH AUDIT:`.
- **Snapshot symlink guard (US-016)**: snapshot source validation now rejects symlink components before resolving paths, so an explicit symlink source is never followed or captured.
- **Windows standalone binary loading (US-027)**: `build.spec` disables PyInstaller `strip` so the Windows release job does not run an incompatible PATH `strip` over PE DLLs, which broke the provisioning smoke with `Failed to load Python DLL ... Invalid access to memory location`.

### Verification
- Full suite: `1237 passed, 11 skipped` on Windows (Python 3.12); `ruff check .` and `uv lock --check` clean.
- Local wheel smoke: 8 create items, apply `changed=8` with six canonical skills byte-equal to the checkout, second apply `changed=0`; local PyInstaller archive inspection found the six `poseidon/.meta-skills/*.md` entries with byte-equal hashes.
- Dogfood specs US-024 through US-027 certified locally (Goldfish audited with 0 blocking findings, Drift no-drift).

## [4.6.0] - 2026-12-17

### Added
- **Versioned event contract (US-010)**: every new JSONL line carries `schema_version: 1` and a canonical lowercase UUIDv4 `event_id`; the public `validate_event(line)` accepts v1 and legacy v0 lines without raising and rejects invalid versions and malformed ids.
- **Staged policy enforcement (US-011)**: policies accept `stage: preflight|terminal` (default `terminal`) and config accepts `policy_mode: observe|enforce`; a `deny` is binding only in `enforce` mode and only when it changes the outcome (always preflight, terminal only on success), raising `PolicyViolationError`, while `policy_decision` carries `stage`, `mode` and `enforced`.
- **Run evidence manifests (US-012)**: each run writes `.poseidon/evidence/<run_id>.json` (schema v1) with streaming SHA-256 hashes of the input spec, effective config and saved artifact, plus count and head of the ordered JSONL event chain; the builder is pure, the writer atomic and the verifier non-raising, and manifest failures never alter the phase result.
- **Declarative checks sidecar (US-013)**: `specs/<base>.checks.yaml` supports read-only `file`, `spec-status` and `manifest` assertions; `poseidon checks verify <spec> [--manifest PATH] [--json]` confines paths, evaluates checks in order, never executes commands and adds at most one synthetic `manifest` result for unusable evidence.
- **Human decision provenance (US-014)**: a `--force` Goldfish bypass requires non-blank `--approved-by`, rejects a provided blank `--override-reason`, emits one `human_override` event and stores the same validated 8-key record (actor, reason, spec path, spec hash, rounds, limit, timestamp) in the run manifest; forced runs below the limit are not counted as overrides.
- **Security posture doctor (US-015)**: opt-in `poseidon doctor --security` reports approval mode, policy enforcement, declared write scope, sandbox/executor limits and credential-like environment variable names without rendering endpoint or secret values and without changing readiness or exit codes.
- **Workspace snapshots and diff (US-016)**: `poseidon snapshot create|list|diff` stores local content-addressed snapshots of explicitly selected paths under `.poseidon/snapshots/` and prints deterministic offline diffs including `--content` unified diffs, with no Git, network, subprocess or LLM dependency.
- **Selective rollback (US-017)**: `poseidon snapshot restore ID PATH... [--apply]` previews a per-file plan and writes only with explicit `--apply` after stale-plan, symlink and storage validation, leaving unrelated files and snapshot storage untouched.
- **Poseidon Lens (US-018)**: read-only `poseidon lens replay RUN_ID` reconstructs a recorded run with its evidence manifest and checks sidecar, and `poseidon lens live [--run ID] [--from-start] [--count N]` follows journal events; both are offline, read-only and never modify or execute anything.
- **Artifact integrity for the API executor (US-019/US-020)**: `validate_api_artifact` now covers Phase 1a, 1b, 2 and 4 and rejects malformed or contradictory responses before Poseidon creates directories, writes files or transitions specs; failures raise `ArtifactValidationError("artifact invalid: <detail>")`, exit 1 via CLI and record a typed error manifest. Phase 2 writes `specs/<name>.tdd.<N>.md` and advances to `implemented` only on a valid evidence artifact, including through the local/herdr artifact adoption path.
- **Historical evidence and Lens CI signal (US-021)**: `lens replay` treats post-run changes of mutable spec/config/artifact files as historical (`EVIDENCE ok historical: <names>`) while keeping structure, provenance, event-chain and missing-file checks strict; `CHECKS` counts only declared sidecar checks and replay exits nonzero on unverifiable evidence or failed declared checks.
- **Reproducible CI (US-022)**: GitHub Actions checks the lockfile, lints and runs the full pytest suite on Ubuntu and Windows across Python 3.10-3.13, then builds the wheel and verifies both `poseidon --version` and `python -m poseidon --version` in a clean environment.
- **Goldfish audit robustness (US-023)**: Phase 1b preflights the spec's frontmatter, line limit, template boilerplate, mandatory sections, Section 7 gates G1-G5 and referenced `docs/context` files before calling the model, then validates the report's identity/version/round, date, verdict-findings coherence, findings tables, override coverage and body length against the spec before writing or transitioning; failures create no artifact and change no spec state.

### Changed
- **Policy defaults**: `policy_mode` defaults to `observe` so existing configurations stay audit-only; rule `stage` defaults to `terminal`.
- **Phase 1a lifecycle reset**: a valid Phase 1a artifact must be `status: draft` with `goldfish_audit` and `drift_report` set to `pending`, and saving it resets those frontmatter values.
- **Phase 1b verdict handling**: `effective_verdict` takes precedence when both `effective_verdict` and `verdict` are present; rejected audits keep the current status and record the audit path.
- **Documentation**: context docs (`cli.md`, `orchestrator.md`, `shared_kernel.md`, `artifacts.md`) updated through US-023, and README changelog highlights refreshed in English, Spanish and Portuguese.

### Fixed
- **Herdr/local executor artifacts (US-020)**: Phase 2 artifacts produced through the `artifact_path=None` fallback are validated by the same contract before adoption or save.
- **Goldfish audit provenance (US-014/US-023)**: only an actual audit-limit bypass records `human_override_reason="audit_limit"`, and an invalid audit report can no longer be saved or advance a spec.

### Verification
- Full suite: `1122 passed, 10 skipped` on Windows (Python 3.12); `uv run ruff check .` and `uv lock --check` clean.
- Dogfood specs US-019 through US-023 certified locally; the CI matrix is covered by `tests/test_ci_workflow.py`.

## [4.5.0] - 2026-12-09

### Added
- **Enriched read-only status (US-006)**: `poseidon status` now reports each spec's `audits=N/3` and drift verdict, plus whether JSONL, traces and metrics are enabled, without rendering endpoint values. Metadata is read locally; no writes, network, model, core or OTel imports.
- **Extended offline doctor (US-007)**: `poseidon doctor` now validates `POSEIDON_*_BIN` overrides, LiteLLM/OTel dependency availability, OTLP URL syntax (secrets and full endpoints never rendered) and workspace permissions, while preserving existing rows, exit codes and `--strict` behavior.
- **OpenCode model catalog validation (US-008)**: `poseidon models check [--json] [--agents-dir PATH]` validates OpenCode role, Herdr and agent model IDs against one local `opencode models` call. Variants match after stripping one `#variant`; invalid/unreadable references exit 1 and catalog/config errors exit 2.
- **Terminal notifications (US-009)**: `POSEIDON_NOTIFY_DESKTOP=1` enables a native desktop alert and `POSEIDON_NOTIFY_WEBHOOK_URL` enables one JSON POST per terminal phase run. Notifications are best-effort, opt-in, environment-only and sent after policy evaluation, metrics export, trace flush and cleanup; channel failures never alter the phase result, artifact or exit code, and payloads/logs omit spec paths, URLs and credentials.

### Changed
- **Documentation**: README, `docs/context/cli.md`, `docs/context/orchestrator.md` and this changelog now cover US-006 through US-009, including `poseidon models check` and terminal notifications.
- **Verification**: suite total 641 collected (632 passed, 9 skipped on this Windows environment); the focused US-009 suite is 31/31.

## [4.4.0] - 2026-12-08

### Added
- **Real run metrics (US-005)**: the optional `POSEIDON_OTLP_METRICS_ENDPOINT` exports one result-aware snapshot per phase with duration, outcome, retry/resume, audit-override, LiteLLM token and cost metrics. The metrics SDK is imported lazily, export has an independent monotonic 5-second budget, and failures never change the phase result or trace flush.
- **Live Prometheus dashboard**: the eight certified panels now query the emitted OTLP/Prometheus series through a `DS_PROMETHEUS` input while preserving their US-001 IDs and titles. The generated dashboard is checked in at `docs/observability/grafana-dashboard.json`.
- **Local observability stack**: `examples/observability/` provides a pinned Collector/Prometheus/Grafana Compose environment, provisioning and manual verification instructions.
- **OTLP install extra**: `pip install "poseidon-agent[otlp]"` installs the OpenTelemetry SDK and HTTP exporters. The `dev` extra includes them so OTLP tests exercise the real exporter instead of silently taking the unavailable-dependency branch on CI.

### Changed
- **Tests and verification**: expanded metrics builder/exporter, lifecycle, local-executor, invalid-usage, dashboard and failure-isolation coverage. Suite total: 554 collected (545 passed, 9 skipped on Windows). A real PhaseRunner → Collector → Prometheus → Grafana smoke test verified all eight panel queries and dashboard import.

### Fixed
- **Cross-platform CI**: the timeout test now stubs POSIX process groups, and workspace export classifies unowned symlinks before collision checks. This matches US-004 AC-3 on Linux: unowned symlinks are reported as `unowned` and still abort under `--force`, while owned symlink destinations remain `collision` errors.
- **Metrics export integrity**: one-shot collection observes `MetricExportResult`, enforces a shared deadline, guarantees provider/exporter cleanup and logs one Poseidon error on failure. Duration includes run-context setup; forced runs below the audit limit are not counted as overrides.
- **Collector image availability**: the example pins the published `otel/opentelemetry-collector-contrib:0.115.1` image instead of the unavailable `0.115.0` tag.

## [4.3.0] - 2026-12-07

### Added
- **Run-scoped OTLP export (US-002)**: every run now carries its correlation context through JSONL and an independent, thread-local OTLP buffer. The terminal flush has a 5-second total budget and one retry after 1 second; collector failures are logged without changing phase results.
- **Automatic Grafana dashboard (US-003)**: a successful phase 1a artifact save now creates `docs/observability/grafana-dashboard.json` with the eight certified observability panels. Generation is best-effort and never changes the phase output or saved spec.
- **Auditable YAML policies (US-003)**: `config.yaml` accepts structurally validated `policies` rules (`id`, `when`, `action`). The first matching rule emits one correlated `policy_decision` with evidence after each terminal run; `deny` is deliberately audit-only and does not block execution.

### Changed
- **Tests**: expanded run-correlation, OTLP retry/failure, dashboard-hook, policy-validation, final-event and cross-hook independence coverage. Suite total: 503 collected (494 passed, 9 skipped on this Windows environment).

### Fixed
- **TDD re-entry**: phase 2 can process specs already marked `implemented`, allowing implementation fixes before a new drift round.
- **Provider response fallback**: LiteLLM responses with empty `content` now fall back to `reasoning_content` instead of failing with an empty completion.
- **Decision event integrity**: an input event's `event` field can no longer overwrite the explicit `policy_decision` event type.

## [4.2.0] - 2026-12-06

### Added
- **ICM workspace (US-004)**: `poseidon workspace init|export [--force]|check` mirrors specs, retained audits, drifts, `docs/context/*.md` and templates into a file-only ICM workspace at an absolute `workspace.root` outside the repository. `export: obsidian` adds an optional path-qualified wikilink mirror. Exports are deterministic (sorted manifest, atomic writes, scaffold-once), validate links and reachability, and never modify canonical artifacts. No network, MCP, Graphify or LLM calls are involved.
- **Structured logging (US-001)**: JSONL events now carry correlation fields (`run_id`, `phase_id`, `attempt`, `spec_hash`, `executor`, `model`, `policy_version`, `parent_span_id`) and recursively redact seven sensitive keys before export.
- **Observability helpers (US-001)**: `poseidon.utils` exposes a policy-expression evaluator (`evaluate_policy`), an opt-in OTLP/HTTP span exporter (`export_otlp_spans`) that imports OpenTelemetry only when `POSEIDON_OTLP_ENDPOINT` is set, and an atomic Grafana dashboard builder (`create_dashboard`).
- **`poseidon demo`**: offline, deterministic walkthrough that runs the real `PhaseRunner` and `SpecStateMachine` against a throwaway project with a stubbed model. It writes a spec, blocks Phase 2, records a rejected audit and blocks Phase 2 again — no API key, no network, no files left behind. Recorded to `docs/assets/demo.gif` with `docs/demo.tape`.
- **Subscription-first onboarding**: `poseidon config init` now asks how phases should run before asking for models, offering Claude Code, Codex, OpenCode and the LiteLLM API path. The first three reuse the login and plan of the CLI you already pay for, so Poseidon needs no API key of its own.
- **`poseidon doctor` executor checks**: validates the local CLI configured in `config.yaml` (`claude`, `codex` or `opencode`) and fails when it is missing. API keys are reported as optional when a subscription executor is configured; `hc` is optional unless a role uses the herdr runtime.
- **Hygiene tooling**: `poseidon clean` archives superseded audits and root scratch files into `.poseidon/archive/` instead of deleting them; `poseidon doctor --strict` fails on local residue; and Goldfish audits are capped at three rounds per spec unless `poseidon run ... --force` is passed.

### Changed
- **Workspace config**: `workspace.export` (`none|icm|obsidian`), `workspace.root` and `workspace.auto` are validated by `ConfigManager`. Omitted `export` defaults to `none`; relative roots and roots that overlap the repository are rejected; `auto: true` requires an active export mode.
- **CLI startup**: `litellm` is imported lazily on the first API call instead of during every command. `poseidon --version` and `poseidon demo` now start in about one second instead of waiting for LiteLLM's provider registry.
- **README Quickstart**: leads with the subscription path (`poseidon config init` → Claude Code/Codex/OpenCode) and presents the API key as the alternative. Adds the offline demo GIF and trims the changelog section to the last five releases. `poseidon models list` now notes when model routing is ignored because a local CLI is running the phases.
- **Tests**: Expanded coverage for workspace config/export/check/auto-export, audit limits and retention, the offline demo, subscription onboarding, executor switching, executor-aware `doctor` checks, Herdr fail-fast/artifact ownership, and local CLI tree kills and artifact adoption. Suite total: 442.

### Fixed
- **Herdr fail-fast**: `terminal.wait` now checks in every `min(wait_timeout_seconds, progress_interval_seconds)` (30 seconds by default) instead of blocking for 15 minutes, so progress and errors are visible while the agent runs. Fatal provider output (`AI_APICallError`, free-usage limits, invalid keys, missing models) kills the terminal tree and aborts with the cause instead of waiting for `total_timeout_seconds`. Patterns are configurable with `herdr.error_markers`.
- **Local executor artifacts**: `claude-code`, `codex` and `opencode` now receive the exact report path and Poseidon adopts the file they write instead of overwriting it with stdout. An invalid report is left untouched and reported as an error. Timeouts kill the whole CLI process tree.

## [4.1.3] - 2026-11-27
### Added
- **LICENSE**: Added MIT license file to satisfy distribution requirements and match `pyproject.toml` metadata.
### Fixed
- **Binary Naming Collision**: Linux and macOS binaries now named `poseidon-linux-amd64` and `poseidon-macos-arm64` to avoid artifact overwrite in release workflow.
### Changed
- **Metadata**: Updated version badges, package metadata, and documentation to reflect v4.1.3.

## [4.1.2] - 2026-11-27
### Fixed
- **Windows Installer Pipeline**: Removed `continue-on-error: true` from Inno Setup step; added explicit verification (`Test-Path`) and `shell: powershell` to ensure the installer artifact is built and uploaded on every tagged release.
- **Release Assets**: `poseidon-agent-setup.exe` now reliably appears in GitHub Releases alongside `poseidon.exe` and the Linux/macOS binaries.

### Changed
- **Test Count**: Confirmed 213 tests passing (11 more than v4.1.0); no tests were lost during v4.1.1.

## [4.1.1] - 2026-11-27
### Added
- **`poseidon config init`**: Interactive wizard that creates a complete `config.yaml` with `roles`, `phase_roles`, `herdr`, and `model_routing`. Offers NVIDIA NIM suggestions (Kimi K2, Nemotron 3 Ultra, Mistral Large) plus free-text custom model identifiers.
- **`poseidon models list`**: Rich table showing the model assigned to each orchestration role (`planner`, `coder`, `reviewer`, `default`) and the phases it covers. Reads local configuration only; no network calls.
- **Config Helpers**: `create_default_config()` and `save_config()` in `config_manager.py`; `save_config()` writes atomically and seeds defaults from an existing configuration.
- **`ConfigManager.load()`**: Public accessor for validated configuration data.

### Changed
- **CLI Model Routing**: `poseidon run` now uses `model_routing` when no explicit `--model` is provided, so a fresh installation works without hand-writing YAML.
- **Phase Aliases**: `ModelRouter` now resolves aliases such as `goldfish`, `tdd`, and `drift` through the shared `PHASE_ALIASES` map.
- **TUI**: Fixed model resolution to use the selected role (`resolve_role`) instead of forwarding the role name as a model.
- **README**: Quickstart now starts with `poseidon config init` and `poseidon doctor`; added model-routing commands to the Power-User section.
- **Release Workflow**: Removed the unsupported `cache: 'uv'` option from `actions/setup-python@v5`, which made every tagged release fail before the build started.
- **Tests**: Added 11 tests covering the wizard, `models list`, defaults, custom models, cancellation, invalid configs, phase aliases, and role resolution.

## [4.1.0] - 2026-11-27
### Added
- **Multi-Model Routing**: New `ModelRouter` class with `PHASE_TO_ROLE` mapping (planner/coder/reviewer) for automatic model selection per phase.
- **Config-driven Model Routing**: New `model_routing` section in `config.yaml` with `planner`, `coder`, `reviewer`, and `default` model assignments.
- **TUI Model Dropdown**: Replaced free-text model input with a `Select` dropdown populated from `model_routing`; auto-selects appropriate model when phase changes.
- **ConfigManager.get_model_routing()**: Returns `ModelRouting` object with defaults.

### Changed
- **PhaseRunner**: Now accepts `ModelRouter` / `ModelRouting` for automatic model resolution per phase (API executor only).
- **TUI**: Model input replaced with dropdown; auto-selects role-based model when phase changes.
- **Core**: Model resolution only applies to `api` executor; local executors use role config or CLI `--model`.
- **Tests**: Added `tests/test_model_router.py` with 7 tests for phase→model resolution, override, and fallback behavior.

## [4.0.0] - 2026-11-26
### Added
- **Golden Master Release**: Production-ready milestone with all core features stabilized.
- **Complete Feature Set**: Responsive TUI, Herdr delegation, MCP Registry Manager, API Session Resume, Doctor, JSONL Logging, optional `litellm`, Release Pipeline.
- **214 Tests**: Full test coverage including unit, integration, TUI layout, MCP, and session resume tests.

### Changed
- Version bump to 4.0.0 (Golden Master) — API and CLI considered stable.
- Documentation polished: README restructured with Quickstart, comprehensive usage, troubleshooting.
- All lints pass (Ruff clean), all tests pass (214), binary builds (99.9 MB).

## [3.9.0] - 2026-11-26
### Added
- **MCP Registry Manager** (`poseidon mcp`): `list` command scans OpenCode, Codex, and Claude Code configs; `sync` command copies MCP servers between agents with safe JSON/TOML merging.
- **API Session Resume**: `--resume` now works with `api` executor; Hot Memory (message history) persisted to `.poseidon/sessions/` and auto-resumed on failure/timeout.
- **Release Pipeline**: GitHub Actions workflow builds Windows (Inno Setup `.exe` installer), Linux, and macOS binaries; optional `cosign` signing; artifacts attached to GitHub Release.

### Changed
- `run` command: `--resume` now accepts API session files in addition to Herdr terminal IDs.
- Core deps: `litellm` remains optional `[api]` extra; session persistence added to `PhaseRunner`.

## [3.8.0] - 2026-11-26
### Added
- **Responsive TUI:** breakpoints collapse the phase sidebar into a selector on narrow terminals and show a minimum-size notice when the terminal is too small.
- **Theme-aware styling:** the Textual UI uses design tokens (`$primary`, `$surface`, `$panel`, `$accent`, `$success`, `$warning`, `$error`) instead of hardcoded colors, so light and dark themes stay readable.
- **Live progress feedback:** a spinner plus symbolic status (`● Ready`, `✓ Completed`, `! Cancelled`, `✗ Error`) makes long-running phases visibly active.
- **Standalone binary build:** `build.spec`, `scripts/build_binary.sh`, and `scripts/build_binary.ps1` produce a one-file PyInstaller executable.

### Changed
- TUI tests cover wide, narrow, and tiny layouts, phase selection, spinner visibility, cancellation, and error states.

## [3.6.1] - 2026-11-26
### Fixed
- **English auto-detect message:** the smart-defaults notice now reads `ℹ️ Auto-detected spec: ...`, completing the CLI localization.

## [3.6.0] - 2026-11-26
### Added
- **Interactive wizard:** `poseidon run` without arguments or with `-i` asks for phase, spec, and role.
- **Status dashboard:** `poseidon status` renders a Rich table with available phases, every spec's `status:`, and the default role.
- **Smart defaults:** `--spec` is auto-detected when `specs/` contains exactly one `*.spec.md`; `--role` falls back to `default_role` from `config.yaml`, then `tester`.
- **Questionary dependency** for the interactive wizard.

### Changed
- `--phase` on `poseidon run` is optional to enable the wizard.
- Added tests for auto-detection, wizard flow, default role resolution, and status output.

## [3.5.7] - 2026-11-26
### Changed
- **English CLI/TUI:** every user-facing message from the CLI, phase runner, Herdr delegation, prompt framing, and errors is now English.
- **Strict audit traceability:** US-002 was re-audited at version 0.4.0 in round 5 (`audit.5`, 0 blocking findings); its `certified` status and drift report are preserved.

### Added
- Message assertions updated to the English output.

## [3.5.6] - 2026-11-26
### Fixed
- **Drift verdict contract:** the Phase 4 prompt now declares the required `effective_verdict` frontmatter field (`no-drift | drifted | drifted-accepted`), and artifact validation accepts the plain `verdict` fallback defined by skill 05.
- **US-002 certified:** the health endpoint drift report passed with 0 blocking findings and the spec advanced to `certified`.

### Added
- Tests for the drift frontmatter contract and plain-verdict fallback.

## [3.5.5] - 2026-11-26
### Fixed
- **Headless output:** a finished `headless_in_terminal` run with `exit 0` no longer fails when Herdr returns truncated history (`complete=false`); terminal text is display-only and owned artifacts are validated separately.
- **Idempotent transitions:** self-transitions are allowed so Poseidon can write `drift_report` even when an agent already applied the target status.

### Added
- Regression tests for truncated headless reads and an agent-applied `certified` status.

## [3.5.4] - 2026-11-26
### Fixed
- **Lifecycle state gap:** `SpecStatus` now models `implemented`, the state the Keel Nav protocol requires between audit and drift. Adds `audited|approved -> implemented` and `implemented -> observed|certified`.
- **Phase 2 state ownership:** a successful TDD run advances the spec to `implemented` atomically and instructs the agent not to edit `status`, `goldfish_audit`, or `drift_report`. If the agent applied the state itself, Poseidon keeps it and warns instead of failing.

### Added
- Tests for the TDD transition, agent-edited `implemented` status, drift certification from `implemented`, and ODD observation from `implemented`.

## [3.5.3] - 2026-11-24
### Fixed
- **Artifact ownership:** Poseidon calculates and injects exact report paths, reads the actual artifact instead of raw terminal output, validates frontmatter, and uses coherent newer reports as fallback.
- **Atomic state ownership:** the agent cannot advance spec status; Poseidon reconciles audit status and updates `goldfish_audit`/`drift_report` atomically.
- **Resumable waits:** `terminal.wait` timeouts now poll progress and retry until a total deadline, with per-phase overrides and resume instructions.
- **Resume support:** `poseidon run --resume <terminal>` reattaches to live work, and subsequent runs reuse matching live terminals.
- **Prompt cleanup:** Windows prompt-file deletion retries with backoff, warns on remaining locks, and sweeps stale files on startup and atexit.

### Added
- `herdr.total_timeout_seconds` (3600), `progress_interval_seconds` (30), and validated `phase_timeouts`.
- Tests for owned artifacts, verdict metadata, atomic reconciliation, resumable waits, terminal reuse, resume CLI, and cleanup warnings.
- README long-phase/resume guidance, integrity prerequisites, model catalog guidance, and 138-test badge.

- **Debuggability:** `poseidon run --debug` prints exact Herdr commands, JSON-RPC responses, terminal IDs, and `hc attach <id>` instructions while leaving terminals alive for inspection.
- **RPC diagnostics:** `_HerdrSession` logs outgoing requests and matching responses with optional prompt/response content warnings.

### Added
- `herdr.auto_approve` configuration with boolean validation and `auto_approve: true` in `config.yaml`.
- Tests for RPC and terminal debug output, disabled debug mode, `--auto`, model fallback, config validation, and CLI debug propagation.
- README debug guidance, auto-approve risk note, and model precedence documentation.

- **Prompt-file safety:** prompts are written to `.poseidon/tmp/<uuid>.prompt.md` and removed in `finally`, with `.poseidon/tmp/` ignored by Git.
- **Model handling:** `herdr.agent_model` adds `--model "<model>"`; `herdr.agent_args` appends extra arguments. Paths with spaces are quoted.
- **Windows UTF-8:** shared `poseidon.console.configure_utf8_output()` reconfigures legacy cp1252 streams before delegator messages, preventing `UnicodeEncodeError` outside the CLI.
- **Local model propagation:** `LocalCLIDelegator.execute(..., model=...)` forwards models to OpenCode, Claude Code, and Codex without adding `opencode run -` (which is a literal argument).
- **Config validation:** `launch`, `agent_model`, and `agent_args` are validated with allowed values and types; obsolete `fallback_to_subprocess` was removed from `config.yaml`.

### Added
- `herdr.launch: interactive | headless_in_terminal` and documentation for the experimental interactive flow, headless-in-terminal recipe, Windows integrity requirements, and model prerequisites.
- Tests for prompt-file contents and cleanup, command-line quoting, real callers, read failures, UTF-8 output, local model flags, and launch/model/args validation.

- `terminal.wait` fallback when `terminal.send` does not return `wait`; wait results are interpreted by `reason`, `status`, and `exit_code` with explicit `attach`/`read`/`kill` guidance.
- Read validation rejects unstable output (`why`) and incomplete reads while accepting normal full-screen `stitched` history.
- Removed the redundant manual newline from Herdr prompts; Herdr already pastes and submits with Enter.
- OpenCode invocation corrected to `opencode run` (no positional message), matching its actual stdin behavior.
- `machine.exec` headless timeouts are capped at 600 seconds and respect truncation, exit codes, and base64 output.

### Added
- Optional `herdr.mode: headless` for one-shot, non-interactive execution with base64 stdin and stdout decoding.
- Strict `persistent | headless` validation and a 900-second default wait timeout across code, config, and docs.
- Config validation rejects unknown top-level, role, and Herdr keys (including obsolete `fallback_to_subprocess`) and non-string phase-role references.
- New tests for single-session transport, turn reasons, recovery hints, complete/stitched reads, headless execution, and strict configuration.
- README **Troubleshooting Herdr** section with terminal lifecycle, permission handling, and `Ctrl+C` behavior.

## [3.4.0] - 2026-11-24
### Added
- **VHS demo script** (`demo.tape`) to regenerate `docs/assets/tui-demo.gif` with a dark Dracula theme.
- **Keel Nav README** (`docs/keel-nav/README.md`) with the "Two Ways to Sail" comparison and a cross-link to Poseidón.

### Changed
- Redesigned product-style `README.md`: hero with version/tests/license badges, demo GIF, "Why Poseidon?" comparison table and an architecture diagram centered on `CLI/TUI → SpecStateMachine → ExecutionEngine (API/Herdr)`.

## [3.3.0] - 2026-11-24
### Refactored
- **W1 God Object**: Split `PhaseRunner` into three cohesive classes:
  - `SpecStateMachine`: Frontmatter I/O, state transitions, gate validation.
  - `PromptBuilder`: Hot memory construction, context injection, Graphify integration.
  - `ExecutionEngine`: LiteLLM API calls, local CLI delegation, Herdr integration.
  - `PhaseRunner` now acts as a thin orchestrator coordinating the three components.
- **W2 Config Validation**: Added `ConfigValidationError` with strict type checking for all config fields (executor, runtime, model, herdr settings). Rejects `bool("false")` → `True` bug; requires explicit `true`/`false`.
- **W3 Atomic Persistence**: All writes (artifacts, spec updates) use temp file + `os.replace()` for crash safety. No more truncated specs on power loss.
- **New Public API**: `SpecStateMachine`, `PromptBuilder`, `ExecutionEngine`, `ConfigValidationError` exported from package root.

### Fixed
- **GateError Type**: `validate_gate()` now raises `GateError` (not `InputValidationError`) for backward compatibility.
- **Tests**: Updated all patches to target new module locations (`execution_engine.litellm`, `prompt_builder.fetch_graph_context`).

### Added
- Strict herdr config validation (numeric ranges, type coercion).
- Atomic write helper in `SpecStateMachine._atomic_write()`.
- Tests for atomic persistence, config validation errors, and new class boundaries.

## [3.1.0] - 2026-11-24
### Fixed
- **B1 Gatekeeper Bypass**: Gatekeeper now validates using resolved `phase_kind` instead of raw phase string. Aliases like `03`, ` 2`, `tdd` are now properly blocked for draft specs.
- **B1 Illegal State Transitions**: Added `SpecStatus` enum and explicit transition table (`DRAFT → AUDITED → APPROVED/OBSERVED → CERTIFIED`). Transitions like `DRAFT → CERTIFIED` now raise `IllegalTransitionError`.
- **B2 Spec Contract**: Metadata (`status`, `goldfish_audit`, `drift_report`) moved to frontmatter (line 1) in `templates/spec.template.md`. Artifacts now strip Markdown fences before saving.
- **B3 Verdict Injection**: Added `_extract_strict_verdict()` that parses **only** the frontmatter of generated reports using `yaml.safe_load`. Regex search over full text is removed; injected verdicts in prose are ignored.
- **Security**: Herdr JSON-RPC validation hardened against malformed responses (non-dict `result`/`error`).

### Added
- `SpecStatus` enum with `DRAFT`, `AUDITED`, `APPROVED`, `OBSERVED`, `CERTIFIED`.
- `IllegalTransitionError` for invalid state transitions.
- Tests for gatekeeper alias blocking and prompt injection protection.

## [1.0.0-alpha] - 2026-11-22
### Added
- Initial release of the Deterministic Execution Engine for Keel Nav.
- `PhaseRunner` with support for Phases 0 to 4.
- Cold Memory injection from `.meta-skills/` and `specs/`.
- Strict memory isolation for the Goldfish Audit (Phase 1b).
- Auto-Save for all artifacts (`spec`, `audit`, `observation`, `drift`).
- State Machine and Gatekeeper (blocks Phase 2 if spec is not `audited`).
- LiteLLM integration for API execution (e.g., NVIDIA NIM).
- Delegation Engine for local CLI execution (Claude Code, Codex, OpenCode).
- Graphify MCP integration for dynamic dependency graph injection.
