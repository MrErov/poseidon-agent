---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-026
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-17
status: certified
goldfish_audit: specs/US-026-provision-apply.audit.1.md
drift_report: specs/US-026-provision-apply.drift.1.md
---

# SPEC: `US-026` — Apply OpenCode provisioning plan (repo-local)

## 1. [M] User Story

**As a** Navigator onboarding a repository to Poseidon with OpenCode,
**I want** `poseidon provision apply [--json]` to preview by default and `--apply` to write only the fresh plan's create/update items with deterministic repo-local backups,
**so that** onboarding happens with explicit consent and recoverable previous bytes without global, network or autonomous write authority.

**Bounded context:** `cli` (reference: `docs/context/cli.md`)

**Explicit out of scope:**
- Restore/undo/pruning backups, interactive prompts, `--force`, caller-supplied plans, whole-plan transactions, concurrency/crash guarantees, metadata/symlink restoration
- Multi-client, global configs/`$HOME`/AppData/vault, Graphify, network, subprocess/install, permission overlays; changing `provision plan`, existing commands, config defaults, canonical skills, packaging or READMEs/CHANGELOG/docs/context

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Any repository fixture, fake `$HOME`/global configs, network and symlink targets | `poseidon provision apply [--json]` without `--apply`, or `preview_apply(build_plan(...))` | Preview is read-only: no target/backup/temp/`.poseidon` creation, modification or deletion anywhere; no network, subprocess, `$HOME`/global/vault access or symlink following; only US-025 fixed targets, fixed canonical bundled skills and metadata-only `which("opencode")` are consulted; fresh-interpreter import of `poseidon.main` loads neither `litellm` nor `opentelemetry`; plans containing `unsupported` items still render successfully |
| AC-2 | Fresh plan with missing/outdated/unchanged managed targets | `apply_plan(root, which=...)` or CLI with `--apply` succeeds | Only `create`/`update` items are written, in US-025 order; missing `config.yaml` uses existing `create_default_config()` + `save_config()`, missing `opencode.json` gets exact bytes `{}\n`, missing skills get canonical bundled bytes and `.meta-skills/` is created only when needed; differing skills get canonical bytes; `unchanged` targets are never opened for write/replaced and valid `opencode.jsonc` is untouched; writes are atomic per file via temporary regular file in destination parent plus `os.replace` (`save_config` already does this); success returns `changed=N` equal to create/update count and a second apply returns `changed=0`, writes nothing and creates no backup |
| AC-3 | Plan contains unsupported items, or state changes after planning, or an injected filesystem failure | Apply is attempted | Any `unsupported` item raises `ProvisionError("unsupported items present")` before writes; before the first write every create must still be absent, every update must still be a regular non-symlink file whose SHA-256 equals `source_sha256`, every existing target parent must be a non-symlink directory and backup paths/root must pass AC-4, else fixed `stale plan: <path>`, `unsafe backup root` or `backup conflict: <backup_path>` with zero writes; invalid root raises `invalid root`; write-phase OSError cleans its temp, aborts remaining operations and raises `backup failed: <path>` or `write failed: <path>`; earlier files may already be written (per-file atomicity only, no whole-plan transaction) |
| AC-4 | An `update` item with existing bytes and lowercase SHA-256 `H`, or create/unchanged items | Apply runs | Before replacing an update target, exact previous bytes are stored atomically at repo-relative `.poseidon/provision-backups/H/<target-path>`; an existing backup with identical bytes is left untouched, while wrong type/content fails prevalidation as AC-3; existing `.poseidon` or `.poseidon/provision-backups` must be non-symlink directories (missing ones are created only during apply); create/unchanged items never create backups; update items expose that POSIX `backup_path`, others null; backup write precedes target replacement |
| AC-5 | Same initial state and injected `which`, files/env containing secrets or permission-escalation tokens | Preview/apply rendered repeatedly in human and JSON modes | Output is byte-identical for the same initial state; fixed US-025 item order/fields plus `mode`, `changed` and `backup_path`; preview header `Provision apply preview (read-only) for opencode`, applied header `Provision apply for opencode`, then `opencode binary: <present|missing>`, US-025 item lines, update lines append ` backup=<backup_path>`, final `planned=N` or `applied=N`; JSON has exactly top-level `binary`, `changed`, `client`, `items`, `mode`, `schema_version=1` and item keys `action`, `backup_path`, `path`, `reason`, `source_sha256`, `status`, serialized `json.dumps(..., indent=2, sort_keys=True)+"\n"`; no ANSI, file contents, config/env values, exception text, secrets, absolute paths, resolved `which` path or escalation tokens |
| AC-6 | CLI preview/apply across clean, actionable, unsupported and failing repos, plus unknown options | `poseidon provision apply [--json] [--apply]` runs | Successful preview/apply exits 0 with empty stderr; failure exits 1 with empty stdout and exactly `Error: provision apply: <detail>` on stderr where detail is `canonical skills unavailable`, `unsupported items present`, `invalid root`, `stale plan: <path>`, `unsafe backup root`, `backup conflict: <backup_path>`, `backup failed: <path>`, `write failed: <path>` or `unexpected failure`, without traceback/secrets; unknown options exit 2; US-025 `provision plan` behavior/tests and all existing commands stay unchanged |

## 3. [M] Interface Contracts
### 3.1 Input contract
```
CLI: poseidon provision apply [--json] [--apply]
Python: preview_apply(plan: ProvisionPlan) -> ProvisionApplyResult; apply_plan(root: Path | str | None = None, *, which=shutil.which) -> ProvisionApplyResult
ProvisionApplyResult(schema_version: int = 1, client: str = "opencode", binary: str, mode: "preview"|"applied", changed: int, items: tuple[ProvisionApplyItem, ...])
ProvisionApplyItem(action, status, path, reason, source_sha256: str | None, backup_path: str | None); apply_to_dict/render_apply/render_apply_json
```
- `root` is an existing non-symlink repo directory (default cwd); fixed targets/order/hashes come from a freshly rebuilt US-025 plan, never a caller-supplied plan; `changed` is planned create/update count in preview and successful write count in applied mode.
### 3.2 Output contract / side effects
- Preview performs zero writes and always sets `backup_path` null; apply writes only create/update items and reports deterministic backup paths for updates.
- Stdout only on success; stderr empty; failure stdout empty with AC-6 fixed one-line stderr; exits 0/1/2 as AC-6.
- Apply creates missing parents/backups only in the write phase, uses per-file atomic replacement and never modifies canonical package data, global configs or paths outside `root`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1, AC-5 | unit | Preview zero side effects (including no `.poseidon`/temp), socket/subprocess guards, fake HOME/symlinks, secret redaction, fresh-interpreter no LiteLLM/OTel |
| T-2 | AC-2, AC-5 | unit | Create/unchanged matrix: exact config/opencode/skill bytes, unchanged targets untouched, valid JSONC preserved, deterministic render and idempotent second apply |
| T-3 | AC-2, AC-3 | unit | Updates write canonical bytes atomically; stale existence/hash/type/parent prevalidation gives zero writes; injected temp/write/replace failures clean temp and abort remaining operations |
| T-4 | AC-3, AC-6 | unit/integration | Every unsupported kind fails apply closed with exact error and no writes while preview succeeds; invalid root, stale plan and unexpected failure fixed details |
| T-5 | AC-4 | unit | Backup exact path/bytes/order, identical existing backup untouched, wrong/symlink backup or unsafe root fails closed, no backups for create/unchanged, backup_path rendering |
| T-6 | AC-5, AC-6 | integration | CliRunner preview/apply human+JSON exact stdout/stderr and exits 0/1/2, no ANSI, missing canonical/unexpected errors, unchanged `provision plan` tests |
| T-7 | AC-1..AC-6 | e2e | Regression: full pytest suite (baseline 1204 passed, 11 skipped) and ruff clean |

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

- `us_id: US-026`
- `spec_version: 0.1.0`
- `created_by: 01-sdd-spec-writer`
- `created_at: 2026-12-17`
- `status: draft`
- `goldfish_audit: pending`
- `drift_report: pending`
