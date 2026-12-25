---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-046
spec_version: 0.1.2
created_by: 01-sdd-spec-writer
created_at: 2026-12-25
status: certified
goldfish_audit: specs/US-046-bundled-skills-fallback-and-minimal-init.audit.3.md
drift_report: specs/US-046-bundled-skills-fallback-and-minimal-init.drift.1.md
write_scope:
  [src/poseidon/provision.py, src/poseidon/core.py, src/poseidon/config_manager.py,
   src/poseidon/main.py, docs/harness-contract.md,
   README.md, README.es.md, README.pt.md,
   docs/installation.md, docs/es/installation.md, docs/pt/installation.md,
   docs/quickstart.md, docs/es/quickstart.md, docs/pt/quickstart.md,
   docs/usage.md, docs/es/usage.md, docs/pt/usage.md,
   docs/context/cli.md, docs/context/config.md, docs/context/orchestrator.md,
   tests/test_provision.py, tests/test_core.py, tests/test_config_init.py,
   tests/test_cli.py, tests/test_status.py, tests/test_packaging.py]
test_command: '.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_provision.py tests/test_provision_apply.py tests/test_core.py tests/test_config_init.py tests/test_cli.py tests/test_status.py tests/test_packaging.py tests/test_context_docs_budget.py tests/test_docs_links.py tests/test_docs_sync.py'
---

## 1. [M] User Story

**As a** developer adopting Poseidon in a new repository
**I want** `PhaseRunner._resolve_phase_file`, `poseidon status`, and `poseidon doctor` to use unified effective skill resolution (repo-local regular non-symlink `.meta-skills/` first, bundled canonical skills fallback only when absent) and `poseidon config init --minimal --executor <cli>` to generate a minimal `config.yaml` (no `herdr` or `model_routing`) plus `specs/` non-interactively
**so that** onboarding works in three commands without copying `.meta-skills/` or stepping through an interactive wizard

**Bounded context:** `cli`, `config`, and `orchestrator` (references: `docs/context/cli.md`, `docs/context/config.md`, `docs/context/orchestrator.md`)

**Explicit out of scope:**
- Changing the 8-item `poseidon provision plan|apply` OpenCode contract, adding `poseidon run --json` (`US-047`), or adding `poseidon audit` (`US-048`)
- Modifying `src/poseidon/status.py`, `src/poseidon/doctor.py`, `CHANGELOG.md` (pinned empty under `## [Unreleased]` by `tests/test_docs_sync.py`), or the sibling `keel-nav` repository
- Adding non-interactive flags for `herdr` or per-role `model_routing` selection in `config init`

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | a repo with absent, partial, full, or symlink-conflicted local `.meta-skills/` | `PhaseRunner._resolve_phase_file` resolves aliases (`0`, `00`, `context`, `1a`, `spec`, `1b`, `goldfish`, `2`, `tdd`, `3`, `odd`, `4`, `drift`), stems (`00-context-bootstrap`), or flexible tokens (`03`, `egm`) | local regular non-symlink `.meta-skills/` takes priority per file; falls back via `provision.resolve_bundled_skill` **only** on `FileNotFoundError`; local symlink/non-regular conflicts raise `InputValidationError` fail-closed immediately (never returning a symlink path to `_ensure_file` and never silently substituting bundled); invalid/unknown phases raise `InputValidationError`; genuinely absent local+bundled aliases return `skills_dir / alias` so gates still run before `Cold memory not found` |
| AC-2 | a repo with absent, empty, partial, full, or symlink-conflicted local `.meta-skills/` | `poseidon doctor` and `poseidon status [--json]` run (`doctor_command`/`status_command` in `src/poseidon/main.py`; `status.py`/`doctor.py` untouched) | both evaluate the 6 canonical `SKILL_FILES` via `resolve_effective_skill` (`L+B=6`): `doctor` passes (`✅`, exit `0` if other checks pass) with exact §3.2 strings whenever all 6 resolve effectively, and fails (`❌ Missing at <dir> (<M> missing)`, exit `1`) if any skill is unresolvable or has a local symlink/non-regular conflict; `status [--json]` sets `ready: true` iff effective resolution succeeds (`schema_version: 1`, exact `phases[]` keys `{id, label, ready}`, 1:1 plain labels in §3.2, `poseidon.status` import isolation unchanged) |
| AC-3 | a target directory without `config.yaml` (or with `--force`) and valid `--executor` (`claude-code\|codex\|opencode\|antigravity\|api`) | `poseidon config init --minimal --executor <cli> [--path PATH] [--force]` runs | runs non-interactively (zero `questionary` calls), atomically writes `config.yaml` containing only `version`, `default_role`, `roles`, and `phase_roles` (no `herdr`, `model_routing`, `scope_gate`, `evidence_mode`, `policies`, `workspace`, or `cli_timeout_seconds`), creates `<target.parent>/specs/` idempotently, produces YAML accepted by `ConfigManager.load()`, `resolve()` (phases `0..4`), and `get_model_routing()`, and exits `0` |
| AC-4 | invalid flag pairs, unsupported executors (`herdr`/unknown/blank), existing `config.yaml` without `--force`, or (in `--minimal` mode) symlink/non-regular `target` or non-directory/symlink `specs` | `poseidon config init` runs | `--minimal` without `--executor`, `--executor` without `--minimal`, and unsupported executors print to stderr and exit `1` without calling `questionary` or writing files; under `--minimal`, existing regular `config.yaml` without `--force` exits `1` untouched, and symlink/non-regular `target` (even with `--force`) or non-directory/symlink `specs` fails (`exit 1`) before any write; omitting both `--minimal` and `--executor` preserves the interactive wizard verbatim |
| AC-5 | a writable empty `tmp_path` (no `.meta-skills/`, `.git/`, or `docs/context/`, `load_dotenv` disabled, `shutil.which("claude")` stubbed so all other offline doctor checks pass) | minimal onboarding runs `config init --minimal --executor claude-code`, `status --json`, `doctor`, and `PhaseRunner.run("1a", ...)` (stubbed delegator) | CLI commands exit `0`, `status --json` reports all 6 phases `ready: true`, `specs/` exists, `config.yaml` omits `herdr`/`model_routing`, and `PhaseRunner.run("1a", ...)` returns phase output with bundled `01-sdd-spec-writer.md` injected into the prompt |
| AC-6 | public and context docs updated | doc sync, link, budget, and `tests/test_config_init.py` doc assertions run | `README{,.es,.pt}.md` and trilingual `installation`, `quickstart`, and `usage` guides document `--minimal --executor <cli>` and bundled `.meta-skills` fallback; `docs/harness-contract.md` updates `phases[].ready`; `docs/context/{cli,config,orchestrator}.md` reflect `US-046` and pass `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` |

## 3. [M] Interface Contracts

### 3.1 Input contract

- `poseidon.provision`: export `resolve_bundled_skill(name: str) -> Path | None` and `resolve_effective_skill(name: str, root: Path) -> tuple[Path | None, Literal["local", "bundled", "missing"]]` in `__all__`. Both reject `name not in SKILL_FILES` immediately (`None` / `(None, "missing")`) before touching disk. `resolve_bundled_skill` probes `(_package_skills_dir(), _source_checkout_skills_dir())` in order; for each base dir it checks via `os.lstat` that `base` is a non-symlink dir (`S_ISDIR`) and `base / name` is a non-symlink regular file (`S_ISREG`), skipping missing/symlink/non-regular/`OSError` entries to probe the next base dir and returning `None` if neither qualifies (`_read_canonical_skill` delegates to it). `resolve_effective_skill(name, root)` checks `local_dir = root / ".meta-skills"` via `os.lstat`: on `FileNotFoundError`, returns `(b, "bundled")` if `(b := resolve_bundled_skill(name))` else `(None, "missing")`; if symlink/non-dir/other `OSError` → `(None, "missing")` fail-closed; if regular non-symlink dir, `os.lstat(local_dir / name)`: regular non-symlink → `(path, "local")`, `FileNotFoundError` → `(b, "bundled")` if `(b := resolve_bundled_skill(name))` else `(None, "missing")`, else (symlink/non-regular/error) → `(None, "missing")` fail-closed.
- `PhaseRunner._resolve_phase_file(phase: str) -> Path`: validates `_PHASE_PATTERN`. For aliases (`_PHASE_ALIASES`): calls `path, src = resolve_effective_skill(alias, root)`; returns `path` if `src != "missing"`; if `src == "missing"`, checks `os.lstat` on `skills_dir` and `skills_dir / alias` — if either exists as a symlink/non-regular conflict (or non-`FileNotFoundError` `OSError`), raises `InputValidationError` fail-closed immediately; only when genuinely absent (`FileNotFoundError`) and bundled unavailable returns `skills_dir / alias` (preserving gate-before-cold-memory ordering). For non-aliases: `os.lstat(skills_dir)` fails closed on symlink/non-dir; regular non-symlink dir checks exact `<phase>.md` (`lstat`: regular → return; symlink/non-regular → fail closed) then sorted regular non-symlink `*.md` case-insensitively against `path.stem.lower()` (`startswith`, then `contains`). If absent locally, matches `normalized_lower` case-insensitively against `Path(name).stem.lower()` (without `.md`) over `sorted(SKILL_FILES, key=str.lower)` (`exact stem` → `startswith` → `contains`), takes the **first** matched canonical name, and calls `resolve_effective_skill(matched, root)`; if `(None, "missing")` (conflict or unavailable bundle), stops immediately and raises `InputValidationError` without probing later candidates.
- `poseidon.config_manager`: export `MINIMAL_EXECUTORS = ("claude-code", "codex", "opencode", "antigravity", "api")` and `create_minimal_config(executor: str) -> dict[str, Any]` normalizing `executor.strip().lower()`, raising `ConfigValidationError` if invalid, returning `{"version": 2, "default_role": "tester", "roles": {"architect": {"executor": e}, "tester": {"executor": e}}, "phase_roles": {0: "architect", "1a": "architect", "1b": "tester", 2: "tester", 3: "tester", 4: "architect"}}` (matching `_DEFAULT_PHASE_ROLES`, referencing only `"architect"`/`"tester"`; `ConfigManager` normalizes int/str keys via `str(k).strip().lower()`).
- CLI `poseidon config init [--path PATH] [--force] [--minimal] [--executor TEXT]` in `src/poseidon/main.py`: `--minimal` and `--executor` are required together; non-interactive `--minimal` path validates executor via `create_minimal_config` and pre-checks `target` and `specs_dir = target.parent / "specs"` via `os.lstat` before any write. `doctor_command` and `status_command` live in `src/poseidon/main.py` (`status.py`/`doctor.py` untouched).

### 3.2 Output contract / side effects

- Minimal init atomically writes `<target>` via `save_config` and creates `<target.parent>/specs/` as a regular directory; zero `questionary` calls; exit `0` on success, `1` on validation/conflict/IO error (stderr, zero writes on pre-check failure).
- `doctor` `.meta-skills/` row (counting only the 6 canonical `SKILL_FILES`, `L+B=6`): `L==6` → `✅ Found 6 local skill file(s)`; `0<L<6` → `✅ Found <L> local + <B> bundled skill file(s)`; `L==0` with existing regular `.meta-skills/` → `✅ Using 6 bundled canonical skill(s) (local .meta-skills/ has 0 canonical skills)`; `L==0` with absent `.meta-skills/` → `✅ Using 6 bundled canonical skill(s)`; `M>0` → `❌ Missing at <meta_skills_dir> (<M> missing)` (`exit 1`).
- `status`: read-only; plain labels map 1:1 from `resolve_effective_skill` (`"local"` → `"ready"`, `"bundled"` → `"ready (bundled)"`, `"missing"` → `"missing cold memory"`); `status --json` keeps exact `schema_version: 1` `phases[]` objects `{"id", "label", "ready"}` with no added/removed fields.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | `resolve_bundled_skill` & `resolve_effective_skill` allowlist, `_MEIPASS` priority & symlink fallback-to-checkout, local symlink fail-closed (`test_provision.py`/`test_packaging.py`); `_resolve_phase_file` local > bundled for all aliases/stems/deterministic case-insensitive stem matches, alias & non-alias local symlink fail-closed (stopping on first matched candidate), unknown error, gate-before-cold-memory (`test_core.py`) |
| T-2 | AC-2 | integration | `doctor` exact §3.2 detail strings & exit codes across full/partial/empty/absent/symlink-conflict/unavailable-bundle (`test_cli.py`); `status` / `status --json` 1:1 plain labels, exact `phases[]` keys `{id, label, ready}`, local symlink fail-closed `ready: false`, and `poseidon.status` import isolation (`test_status.py`) |
| T-3 | AC-3 | integration | `create_minimal_config` across all 5 executors (no `herdr`/`model_routing`, accepted by `ConfigManager.load/resolve/get_model_routing`); `config init --minimal --executor <cli>` writes `config.yaml`, creates `specs/` (incl. `--path subdir/config.yaml`), idempotent on existing `specs/`, zero `questionary` calls (`test_config_init.py`) |
| T-4 | AC-4 | integration | Missing `--executor` with `--minimal`, `--executor` without `--minimal`, `herdr`/unknown/blank executor, existing file without `--force` (untouched), `--force` clean overwrite, `--minimal` symlink/non-regular target, file/symlink `specs` conflict, plus interactive wizard unchanged (`test_config_init.py`) |
| T-5 | AC-5 | integration | Empty workspace E2E (`load_dotenv` disabled, `which("claude")` stubbed): `config init --minimal --executor claude-code` → `status --json` (6 ready) → `doctor` (exit 0) → `PhaseRunner.run("1a", ...)` returns output with bundled `01-sdd-spec-writer.md` in prompt (`test_cli.py`/`test_core.py`) |
| T-6 | AC-6 | unit | New doc assertions in `tests/test_config_init.py` verify `--minimal --executor` and bundled fallback in EN/ES/PT README/installation/quickstart/usage and `docs/harness-contract.md` `phases[].ready`; `test_context_docs_budget.py`, `test_docs_links.py`, and `test_docs_sync.py` pass |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** `US-027` bundled skills layout (`build.spec`/`pyproject.toml`), `US-044` (`docs/harness-contract.md`). Unblocks `US-047` and `US-049`.
- **Main risk:** Breaking the 4 existing missing-`.meta-skills` tests (`test_core.py`, `test_cli.py`, `test_status.py`) or exceeding the 5500-char budget in `docs/context/{cli,orchestrator}.md`.
- **Mitigation:** Patch `resolve_bundled_skill -> None` in unavailable-bundle test cases, keep `provision` 8-item contract intact, and run `test_context_docs_budget.py`.

## 6. [O] Observation Notes (ODD)

- **Observed (Navigator approved 2026-12-25, see `specs/US-046-bundled-skills-fallback-and-minimal-init.observation.md`):**
  - `poseidon config init --minimal --executor claude-code` in empty temp dir exited `0`, wrote minimal `config.yaml` (no `herdr`/`model_routing`), and created `specs/` (T-3).
  - `poseidon status --json` exited `0` (`schema_version: 1`, 6 phases `ready: true`) and plain `status` showed `ready (bundled)` (T-2).
  - `poseidon doctor` exited `0` with `Using 6 bundled canonical skill(s)` and real `claude.EXE`; negative `--minimal` without `--executor` exited `1` writing `0` files (T-2/T-4/T-5).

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

- `us_id`: US-046
- `spec_version`: 0.1.2
- `created_by`: 01-sdd-spec-writer
- `created_at`: 2026-12-25
- `status`: draft
- `goldfish_audit`: pending
- `drift_report`: pending
