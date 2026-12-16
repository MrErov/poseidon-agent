---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-017
spec_version: 0.6.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-14
status: certified
goldfish_audit: specs/US-017-selective-rollback.audit.5.md
drift_report: specs/US-017-selective-rollback.drift.1.md
---

# SPEC: `US-017` — Selective Rollback

## 1. [M] User Story

**As a** Poseidon operator reviewing an agent's changes,
**I want** to preview and then explicitly apply a rollback of only selected changed files from a verified local snapshot,
**so that** I can undo mistakes without reverting unrelated work or trusting an autonomous agent with destructive authority.

**Bounded context:** `cli` (`snapshots.py` and its `main.py` consumer; reference: `docs/context/cli.md`).

**Explicit out of scope:** full-snapshot restore, directory/glob/prefix selection, short IDs/latest alias, automatic restore, autonomous/LLM approval, merges, current-state backups, undo, whole-plan transactions, concurrency guarantees, metadata/symlink restoration, empty-dir deletion, pruning, Git/remote/events/config/TUI, network/subprocess/judges.

## 2. [M] Acceptance Criteria

| ID | Given | When | Then |
|----|-------|------|------|
| AC-1 | Snapshot with added/deleted/modified/unchanged current files | `plan_rollback` selects changed files | Exact sorted operations, action mapping/hashes and `applied=False`; zero writes |
| AC-2 | Valid plan covering all three actions | `apply_rollback` runs | Modified bytes restored, deleted bytes recreated, only selected added files deleted; unrelated/snapshot bytes unchanged; `applied=True` |
| AC-3 | CLI restore with explicit ID/paths | Run without/with `--apply` | Dry-run prints operation lines then `planned=N` and writes nothing; successful apply prints the same lines then `applied=N`; exact stdout/stderr and exit codes |
| AC-4 | Invalid selections/snapshots, symlinks or stale plans | Plan or apply runs | Exact §3.2 error and zero selected-file writes/deletions during validation |
| AC-5 | Any selection/apply scenario | Operations run | No implicit full restore; duplicates normalized; directory/glob/prefix rejected; parents only for recreate; empty dirs never removed; per-file atomicity only |
| AC-6 | Any plan/apply path | Execution | Offline without core/LiteLLM/OTel/network/subprocess/Git; existing snapshot/workspace/doctor/clean behavior and tests unchanged |

## 3. [M] Interface Contracts

### 3.1 Input and data contract

```
poseidon snapshot restore SNAPSHOT_ID PATH [PATH ...] [--apply]
plan_rollback(root: Path, snapshot_id: str, paths: Sequence[str]) -> RollbackPlan
apply_rollback(root: Path, plan: RollbackPlan) -> RollbackPlan
```

- `RollbackOperation` is frozen: `path: str`, `action: Literal["restore", "recreate", "delete"]`, `current_sha256: str | None`, `target_sha256: str | None`. `RollbackPlan` is frozen: `snapshot_id: str`, `operations: tuple[RollbackOperation, ...]`, `applied: bool`.
- Selection is mandatory individual changed files; no full restore, directory, recursion, glob, prefix, short ID or latest alias. API `paths=[]` fails before element checks; otherwise raw paths are validated in input order and the first invalid one raises. Only valid paths are deduplicated/sorted lexicographically by POSIX string in Unicode code-point order; rejected paths are never sorted. Empty selection, absolute, `.`, `..` components, backslash (never normalized), existing directories and literal glob characters `*`, `?`, `[` or `]` anywhere in the input are invalid (even in a literal filename). Excluded paths are a separate rule from symlinks: an excluded component is `invalid path`, while a symlink encountered by `diff_snapshot` propagates `symlink`. The US-016 exclusion set is any component in `.git`, `.poseidon`, `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `node_modules`, or basename `.env`/`.env.*`. Structural/exclusion/directory/glob validation completes before `diff_snapshot` is called, so an excluded selection (including `.poseidon/snapshots/...`) fails `invalid path` without any symlink scan; only remaining paths can surface diff's `symlink` error, whose `<path>` is the current workspace-relative POSIX path, never snapshot storage. Then `invalid path` wins over `not changed`; every remaining path must exactly equal a current POSIX `FileChange.path`, otherwise `not changed: <path>` (including a non-exact prefix).
- `plan_rollback` calls certified `diff_snapshot`, validating ID/manifest/stored bytes, and returns `applied=False` with zero writes. Saved manifest sources define only the diff candidates; rollback accepts no new scope and selected exact paths are the sole write set. Mapping: `modified` → `restore` (current=new hash, target=old hash); `deleted` → `recreate` (current=None, target=old hash); `added` → `delete` (current=new hash, target=None).
- Both APIs begin with `root = root.resolve()` and require the resolved target to be an existing directory, else `invalid root`; an input symlink is accepted only when its resolved target satisfies that rule. CLI root is `get_working_dir().resolve()` under the same rule. `--apply` is valid only for restore; without it restore is a read-only dry-run. Existing create/list/diff behavior is unchanged.

### 3.2 Output and side-effect contract

- `apply_rollback` requires `plan.applied=False` and non-empty operations; an already applied plan fails `already applied`, and an empty plan fails `invalid rollback paths`, both before writes. A plan produced from a valid non-empty selection always has operations. It revalidates the complete plan before its first write: snapshot/stored bytes valid; for `restore`/`delete` the current path exists as a regular non-symlink file with hash `current_sha256`; for `recreate` the current path is absent (`current_sha256=None`); every restore/recreate stored hash still equals `target_sha256`; and every existing ancestor of each destination (including `root` for root-level files) is a non-symlink directory. Missing ancestors are allowed only for recreate and are created in the write phase; an existing ancestor that is a file or symlink is a mismatch. Any type/existence/hash/parent mismatch raises `stale rollback: <path>` with no selected writes/deletes. Planning-time symlinks retain and propagate the US-016 `symlink: <path>` error unchanged.
- After validation, restore/recreate write exact stored bytes via a temporary regular file in the destination parent plus `os.replace`; delete unlinks exactly the selected file. Parents are created only for recreate; restore/delete require the current file/parent to exist or the plan is stale. Empty dirs are never removed; snapshot storage is never modified. Return a new `RollbackPlan(snapshot_id=plan.snapshot_id, operations=plan.operations, applied=True)`.
- Apply is atomic **per file on the same filesystem** (temp and destination share a parent), not transactional across the plan. Parent creation for recreate happens in the write phase. Any `OSError` during parent/temp creation, write, replace (including EXDEV) or unlink is wrapped as `rollback failed: <path>` and aborts the remaining plan; earlier operations may already be applied and later ones are never attempted. The original OS exception is chained but not rendered. Concurrent mutation/crash mid-apply, undoing partial apply, cross-filesystem atomicity, metadata restoration and symlink restoration are out of scope.
- CLI emits `RESTORE <path>`, `RECREATE <path>` or `DELETE <path>` in sorted path order, where `N=len(plan.operations)`. Dry-run prints operations then `planned=<N>`. Apply prints operations and `applied=<N>` only after the entire apply succeeds; a failed apply emits no success plan/summary. Success is stdout/exit 0. CLI with missing ID or missing paths is `invalid arguments` and never reaches the API; API `paths=[]` is `invalid rollback paths`, while an individual empty path string is `invalid path: <path>`. These flag checks happen in `main.py` before any API call (the API has no flags): `--apply` outside restore is `invalid flag: --apply`; `--content` on restore is `invalid flag: --content`.
- API errors are `PoseidonError(detail)`, CLI prints `snapshot: <detail>` to stderr and exits 1: empty selection `invalid rollback paths`; invalid resolved root `invalid root`; malformed/directory/glob selection `invalid path: <path>`; selection absent from current diff (including a non-exact prefix) `not changed: <path>`; apply mismatch `stale rollback: <path>`; reapplied plan `already applied`; write-phase OS failure `rollback failed: <path>`. Existing US-016 errors propagate exactly: `invalid snapshot id`, `snapshot not found: <id>`, `manifest: invalid schema`, `snapshot corrupt: <path>`, `symlink: <path>`.
- `snapshots.py` remains stdlib plus `poseidon.exceptions` only: no core/LiteLLM/OTel, network, subprocess, Git, config/workspace integration, events, run hooks or autonomous restore.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Plan matrix: exact dataclasses, actions/hashes/order/dedup and zero writes |
| T-2 | AC-2,AC-5 | unit | Apply all actions: exact bytes, `applied=True`, unrelated/snapshot storage unchanged, empty parent remains |
| T-3 | AC-3 | integration | CLI dry-run vs apply: exact operation lines, planned/applied counts, channels/exits |
| T-4 | AC-4,AC-5 | unit | Parametrized empty/absolute/traversal/backslash/excluded/directory/glob/unknown/unchanged/arity errors before writes |
| T-5 | AC-4 | unit | Mutate current bytes/existence/parent symlink after planning and reapply an applied plan; exact errors, zero changes |
| T-6 | AC-4,AC-5 | unit | Symlink propagation, corrupt storage, parent conflicts, failed temp write preserves destination, EXDEV aborts remaining operations |
| T-7 | AC-3,AC-6 | e2e | Create → edit → selective plan/apply → clean diff while another change survives; errors |
| T-8 | AC-1,AC-6 | integration | Socket/Popen guards, fresh-import isolation, no plan/dry-run writes, and unchanged US-016 tests |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** certified US-016 `diff_snapshot`, manifest/storage and `PoseidonError`.
- **Main risk:** deleting/overwriting unrelated work, stale plans, symlink escape or overstated atomicity.
- **Mitigation:** explicit changed-file selection, dry-run default, full prevalidation, stored/current hashes, per-file atomic writes and no whole-plan guarantees.

## 7. [M] Exit Gate (self-check before Goldfish Audit)

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story in As-a/I-want/So-that format | [x] |
| G2 | Explicit out-of-scope list declared | [x] |
| G3 | 3–7 verifiable acceptance criteria | [x] |
| G4 | Every AC has at least one test in the plan | [x] |
| G5 | Interface contracts complete | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections added outside this template | [x] |

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
