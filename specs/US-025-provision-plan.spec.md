---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-025
spec_version: 0.3.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-17
status: certified
goldfish_audit: specs/US-025-provision-plan.audit.3.md
drift_report: specs/US-025-provision-plan.drift.1.md
---

# SPEC: `US-025` — Read-only provisioning plan (OpenCode, repo-local)

## 1. [M] User Story

**As a** Navigator onboarding a repository to Poseidon with OpenCode,
**I want** a deterministic read-only `poseidon provision plan` command that inspects only the repository's `config.yaml`, repo-local OpenCode config and `.meta-skills/` files and reports create/update/unchanged/unsupported actions,
**so that** I can see exactly what onboarding would change before granting any write authority, without installing tools, touching global configs, calling the network or exposing secrets.

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Any write, `--apply`, backup, restore, install, download, subprocess spawn, cache or log file; multi-client matrix or permission overlays (`bypassPermissions`/auto-approve)
- Graphify MCP calls, Obsidian vault reads/writes, wikilink generation or graph fusion; reading `$HOME`, AppData or global OpenCode/Poseidon configs; following symlinks
- Changing existing `doctor`, `config init`, `mcp sync`, `workspace` or `status` behavior; new phases, gates or artifacts; READMEs/docs/context updates

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | A repository fixture containing any managed targets, plus `$HOME`/global configs and network | `build_plan(root)` or `poseidon provision plan [--json]` runs | No file/directory is created, modified or deleted under `root` or elsewhere; no network call, subprocess spawn, or `litellm`/`opentelemetry` call occurs, and in a fresh interpreter neither package appears in `sys.modules` after importing `poseidon.main`; no `$HOME`/AppData/global config/vault read occurs; only fixed repo-relative targets, fixed canonical bundled skill files (when present) and metadata-only `which("opencode")` are consulted; no symlink is followed; stdout/stderr never expose file contents, parse exception text, env values, secrets, absolute paths or the resolved `which` path |
| AC-2 | Same repository state and injected `which` result | Plan built/rendered repeatedly, and CLI run in human and `--json` modes | Output is byte-identical and deterministic; fixed item order is `config.yaml`, OpenCode config (`opencode.json` then `opencode.jsonc` when both exist, else the existing one, else `opencode.json`), then either the six `.meta-skills` entries in order `00-context-bootstrap.md`, `01-sdd-spec-writer.md`, `02-egm-goldfish-audit.md`, `03-tdd-cycle.md`, `04-odd-vertical-slice.md`, `05-drift-control.md` when `.meta-skills` is absent or a directory, or exactly one item `path: .meta-skills` when `.meta-skills` is a symlink or non-directory (no six entries in that case); `--json` emits only `json.dumps({"schema_version": 1, "client": "opencode", "binary": "present"|"missing", "items": [...]}, indent=2, sort_keys=True)` plus newline, with each item having exactly `action`, `path`, `reason`, `status`, `source_sha256` |
| AC-3 | Managed target state varies: missing, valid, malformed, unreadable/unsupported, conflict (both OpenCode files, symlink/non-regular, `.meta-skills` not a directory), or outdated skill whose bytes differ from the canonical bundled skill | `build_plan(root, which=...)` runs with `which("opencode")` returning a path or `None` | `config.yaml`: missing -> `create`/`missing`/`missing`; valid `ConfigManager.load()` (including `{}` from an empty existing file) -> `unchanged`/`valid`/`valid`; `ConfigError`/`ConfigValidationError` -> `unsupported`/`malformed`/`malformed: invalid config.yaml`. OpenCode: valid JSON object (`opencode.json`, or `opencode.jsonc` accepting only `//` line comments, non-nesting `/* */` block comments and trailing commas before `}`/`]`, all outside double-quoted JSON strings with backslash escapes; unterminated comment/string -> malformed) -> `unchanged`/`valid`/`valid`; invalid/non-object -> `unsupported`/`malformed`/`malformed: invalid opencode config`. Skills: missing -> `create`/`missing`/`missing`; equal canonical bytes -> `unchanged`/`valid`/`up to date`; different bytes -> `update`/`valid`/`outdated: differs from bundled skill`. Any regular target with read OSError -> `unsupported`/`unsupported`/`unsupported: could not read file`; symlink or non-regular -> `unsupported`/`conflict`/`conflict: not a regular file`; both OpenCode files -> two items (order above) `unsupported`/`conflict`/`conflict: both opencode.json and opencode.jsonc exist`; `.meta-skills` symlink/non-directory -> one item `path: .meta-skills` `unsupported`/`conflict`/`conflict: not a directory`; canonical skills resolve from package data `poseidon/.meta-skills/<name>` first, else source-checkout repo-root `.meta-skills/<name>` (never target `root`), and if any canonical file is absent from both sources `build_plan` raises `ProvisionError` (`canonical skills unavailable`); `source_sha256` is lowercase 64-hex SHA-256 of exact target bytes for `unchanged`/`update`/`malformed` items and null for create/conflict/unreadable items; `binary` is `present` iff `which("opencode")` is truthy |
| AC-4 | Any valid fixture whose files contain permission-escalation tokens (`bypassPermissions`, `auto_approve`, `autoApprove`, `danger-full-access`, `dangerously-skip-permissions`) or secret values | Human and JSON plan render | Output contains none of the escalation tokens or secret values; plan never proposes or echoes permission settings |
| AC-5 | Repository root contains symlinks pointing outside, global config at `$HOME`/AppData and a fake OpenCode binary path returned by `which` | `build_plan(root, which=...)` / CLI runs | Only fixed repo-relative targets under `root` and the fixed canonical bundled skill files from Poseidon package data (when present) are opened/read; no other path outside `root` is opened, listed or read (the metadata-only `which("opencode")` PATH lookup reports presence only); symlinks are reported as conflict without following; `which` result path never appears in output and binary status is only `present`/`missing` |
| AC-6 | CLI invocations in human and `--json` modes across clean, actionable, malformed and conflict repos, missing canonical skills, plus unknown options | `poseidon provision plan [--json]` invoked | Human output starts `Provision plan (read-only) for opencode`, then `opencode binary: <present|missing>`, then one line per item: `<UPPER_ACTION> <path>: <reason>`, appending ` (sha256=<hash>)` iff hash is non-null; plain text with no ANSI/markup; any emitted plan exits 0 with empty stderr; failure exits 1 with empty stdout and exactly one stderr line `Error: provision plan: <detail>` where `<detail>` is `canonical skills unavailable` (missing canonical skill bytes) or `unexpected failure` (any other exception), no traceback/secrets; unknown options exit 2 |

## 3. [M] Interface Contracts
### 3.1 Input contract
```
CLI: poseidon provision plan [--json]
Python: build_plan(root: Path | str | None = None, *, which: Callable[[str], str | None] = shutil.which) -> ProvisionPlan
ProvisionPlan(dataclass: schema_version: int = 1, client: str = "opencode", binary: str, items: tuple[ProvisionItem, ...])
ProvisionItem(dataclass: action, status, path, reason, source_sha256: str | None); render_plan(plan)->str; plan_to_dict(plan)->dict; render_plan_json(plan)->str; ProvisionError(Exception)
```
- `root`: repo root (default cwd); targets are fixed repo-relative POSIX paths from AC-2; no other flags; `action` ∈ `{create, update, unchanged, unsupported}`; `status` ∈ `{missing, valid, malformed, unsupported, conflict}`; `reason` exact fixed string from AC-3; `path` repo-relative POSIX; `source_sha256` 64-char lowercase hex or null.
- Canonical skill bytes: package data `poseidon/.meta-skills/<name>` wins, else source-checkout repo-root `.meta-skills/<name>` resolved relative to the installed `poseidon` package (never target `root`); the wheel must ship all six files unchanged at `poseidon/.meta-skills/` (no new dependency), verified by T-6 building the wheel.
### 3.2 Output contract / side effects
- Stdout only: human plan or exactly one deterministic JSON object per AC-2; stderr empty on emitted plan; exit codes 0 (plan emitted, including `unsupported` items), 1 (failure with fixed one-line stderr), 2 (Typer usage error).
- Zero side effects: no writes, network, subprocess spawn, logs, `.poseidon` creation, global config access or symlink following; existing commands/tests unchanged.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1, AC-5 | unit | Temp-repo fixtures with secrets/global configs/symlinks; assert zero writes, no network/subprocess/global reads, no symlink traversal, no leaked content/paths, binary presence without path; fresh-interpreter `sys.modules` has no `litellm`/`opentelemetry` after importing `poseidon.main` |
| T-2 | AC-2, AC-3 | unit | Repeated `build_plan`/render/CLI outputs byte-identical; fixed item order; `ProvisionPlan`/`ProvisionItem` attributes and JSON schema/keys exactly as AC-2; human format exact; canonical resolution prefers package data and falls back to source-checkout skills |
| T-3 | AC-3 | unit | Detection matrix for config.yaml (missing/valid/empty/malformed/unreadable/non-regular/symlink), OpenCode JSON/JSONC (comments, trailing commas, escaped quotes, unterminated comment/string, non-object)/conflict/unreadable, six skills create/unchanged/update, `.meta-skills` conflict path, missing canonical skill -> `ProvisionError`; exact action/status/reason/hash rules and `which` present/missing |
| T-4 | AC-4 | unit | Fixtures with forbidden permission tokens and secrets in files/env; human/JSON output contains none and no config values |
| T-5 | AC-6 | integration | CliRunner: human and `--json` clean/actionable/malformed/conflict repos exit 0 and stderr empty; missing canonical skills and injected unexpected failure exit 1 with exact one-line stderr/empty stdout; unknown option exit 2; no ANSI |
| T-6 | §3.1 packaging | integration | Build a wheel with `uv build --wheel --out-dir <tmp>` and assert the archive contains `poseidon/.meta-skills/` with all six files byte-identical to repository-root `.meta-skills/` |
| T-7 | AC-1..AC-6 | e2e | Regression: full pytest suite (baseline 1189 passed, 10 skipped) and ruff clean |

**Expected initial state:** all **RED** (`FAIL`).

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

- `us_id: US-025`
- `spec_version: 0.3.0`
- `created_by: 01-sdd-spec-writer`
- `created_at: 2026-12-17`
- `status: draft`
- `goldfish_audit: specs/US-025-provision-plan.audit.2.md`
- `drift_report: pending`
