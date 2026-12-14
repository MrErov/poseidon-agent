---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-016
spec_version: 0.6.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-13
status: certified
goldfish_audit: specs/US-016-workspace-snapshots.audit.6.md
drift_report: specs/US-016-workspace-snapshots.drift.1.md
---

# SPEC: `US-016` — Workspace Snapshots/Diff

## 1. [M] User Story

**As a** Poseidon operator delegating file changes,
**I want** deterministic local snapshots of explicitly selected workspace paths and an offline diff against their current state,
**so that** I can inspect exactly what changed and later choose a bounded rollback without requiring Git, an agent loop or an LLM judge.

**Bounded context:** `cli` (new `snapshots.py` and its `main.py` consumer; references: `docs/context/cli.md`, `docs/context/artifacts.md`).

**Explicit out of scope:** rollback/restore (US-017), automatic run hooks, whole-repo defaults, ignore-file parsing, deletion/pruning, remote storage, encryption, timestamps, run events, config/policy/workspace-mirror changes, Git integration, TUI/Lens, background work, network/subprocess/LLM calls, source writes during list/diff, and concurrent creators/filesystem-specific atomicity guarantees.

## 2. [M] Acceptance Criteria

| ID | Given | When | Then |
|----|-------|------|------|
| AC-1 | Explicit relative files/directories with nested and excluded entries | `create_snapshot` runs | Exact bytes of every non-excluded captured file, v1 manifest/content-addressed `snapshot_id` and sorted paths are captured; unsafe sources/symlinks fail; source files stay unchanged |
| AC-2 | Two `create_snapshot` calls with equal `root` and `sources` and unchanged canonical source bytes | Create then `list_snapshots` runs | Identical content-addressed `snapshot_id` is reused; storage is not rewritten; refs are sorted by full ID; no timestamps or list writes |
| AC-3 | Added, deleted, modified and unchanged current files in saved scope | `diff_snapshot` or valid CLI diff runs | Only exact path-sorted changes, old/new hashes and counts are returned; valid CLI diff exits 0 with and without changes; errors follow AC-5 |
| AC-4 | Changed UTF-8 and binary files | Render with `content=True` | Status report is followed by unified text diffs or `BINARY <path>` in path order, including added/deleted files |
| AC-5 | Unsafe inputs, malformed IDs/manifests, altered stored bytes or symlink escapes | Any operation runs | Documented error/exit 1 occurs without source writes; list/diff create nothing; corruption is never an ordinary change |
| AC-6 | No config, export, network, subprocess or core/LiteLLM/OTel | CLI create/list/diff runs | Actions work offline with exact §3.2 channels; existing `workspace`, `run`, `doctor` and `clean` tests stay green without modification |

## 3. [M] Interface Contracts

### 3.1 Input and storage contract

```
poseidon snapshot create PATH [PATH ...]
poseidon snapshot list
poseidon snapshot diff SNAPSHOT_ID [--content]
create_snapshot(root: Path, sources: Sequence[str]) -> SnapshotRef
list_snapshots(root: Path) -> list[SnapshotRef]
diff_snapshot(root: Path, snapshot_id: str) -> list[FileChange]
render_snapshot_diff(root: Path, snapshot_id: str, *, content: bool = False) -> str
```

- Sources are existing, non-root, relative paths to regular files or directories. Empty, non-existent, absolute, `.`, any `..` component and any literal backslash (including Windows-style input) are invalid sources. A source that is itself a symlink, or contains a non-excluded symlink/junction at any depth, aborts without following it; devices, pipes and special entries are invalid. Excluded directories are pruned before descending or inspecting their children. Stored paths are deduplicated, lexicographically sorted relative POSIX and confined to `root`.
- Excluded directory components at any depth are `.git`, `.poseidon`, `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `node_modules`; nested directories are pruned. Regular files with those names are not excluded. At any depth, files named exactly `.env` or with a `.env.` prefix are excluded. An explicitly requested excluded file/directory is an error; a directory becoming empty after exclusions is a valid zero-file source.
- Storage is `.poseidon/snapshots/<full-id>/manifest.json` plus `files/<relative POSIX paths>` containing exact bytes. Only `create` may create/write `.poseidon/snapshots`; source files are never modified. The `.poseidon` exclusion includes snapshot storage itself and prevents recursive capture. Empty dirs have no entries. Creation uses a sibling temporary directory and atomic rename. Before reusing an existing ID, create validates its manifest and every stored file size/hash; valid storage is reused without rewriting, while corruption fails without replacing it.
- Manifest has exactly `version: 1`, sorted `sources: list[str]`, and `files` mapping each POSIX path to exactly `sha256` (64 lowercase hex) and `size` (non-negative integer). Canonical bytes are `json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")` with manifest strings normalized to Unicode NFC; no trailing newline. `snapshot_id = sha256(canonical_bytes)` (full 64 lowercase hex). `file_count` is the number of manifest files and `total_bytes` is the sum of their `size` values.
- `SnapshotRef` is frozen: `snapshot_id: str`, `sources: tuple[str, ...]`, `file_count: int`, `total_bytes: int`. `FileChange` is frozen: `path: str`, `status: Literal["added", "deleted", "modified"]`, `old_sha256: str | None`, `new_sha256: str | None`.

### 3.2 Output and side-effect contract

- `list_snapshots` ignores non-ID entries; any full-ID directory with a missing/unreadable/invalid manifest fails the whole list with `manifest: invalid schema` (never skipped). List validates manifests only, not stored file hashes; refs use `sources=tuple(manifest_sources)` and sort by ID. Missing storage returns `[]`. List/diff never create `.poseidon` or write anywhere.
- `diff_snapshot` validates the full lowercase ID and manifest, verifies every stored file size/hash, then scans saved sources using the same exclusions. Current-only → `added` (`old=None`), snapshot-only → `deleted` (`new=None`), different bytes → `modified`; unchanged files are omitted and results sort by path. Current scanning applies the same exclusions and symlink/special-entry errors as create, except a missing saved source is valid and makes all its snapshot files `deleted` (a file→directory change is compared by the resulting file set). Any current symlink is never followed.
- With changes, default render is `<ADDED|DELETED|MODIFIED> <path>` per change, then `added=<N> deleted=<N> modified=<N>` and a final newline. With no changes it is exactly `no changes\nadded=0 deleted=0 modified=0\n`; the `no changes` line never appears otherwise.
- With `content=True`, append one section per change in path order: UTF-8 text uses `difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile="a/<path>", tofile="b/<path>")` with empty old/new content for added/deleted respectively; both `---`/`+++` headers always appear and the section ends with a newline. For `added`, only current bytes must decode; for `deleted`, only stored bytes; for `modified`, both sides must decode. Any required UTF-8 decode failure emits `BINARY <path>` instead; the empty side of added/deleted is not classified. No extra headings or Git/subprocess call.
- All success output goes to stdout: create → `snapshot: <id> (<N> files, <B> bytes)`; list → `<id> <N> files <B> bytes` per ref or `no snapshots`; diff → rendered report and exit 0 regardless of changes. `N`/`B` are `SnapshotRef.file_count`/`total_bytes`. Valid actions are exactly `create` (≥1 source), `list` (0 operands) and `diff` (exactly 1 ID). The `--content` flag is accepted only by `diff`; any other flag or unknown flag on any action is an error with detail `invalid flag: <flag>`. Absent action or wrong arity uses detail `invalid arguments`; an unknown action uses `invalid action: <action>`.
- CLI resolves `root = get_working_dir().resolve()` for every action; there is no root flag. API validation/storage failures raise `PoseidonError(detail)` with `str(exc) == detail`: invalid/missing/escaping/non-regular source `invalid source: <source>`; explicitly excluded source `excluded source: <source>`; encountered symlink `symlink: <path>`; ID not matching `[0-9a-f]{64}` `invalid snapshot id`; regex-valid ID without a snapshot directory `snapshot not found: <id>`; malformed manifest `manifest: invalid schema`; missing/size/hash-mismatched stored file `snapshot corrupt: <path>`. CLI writes `snapshot: <detail>` to stderr and exits 1 before any source write.
- `snapshots.py` uses stdlib plus `poseidon.exceptions` only: no `poseidon.core`, LiteLLM, OpenTelemetry, workspace/config/executor imports, network or subprocess. Existing `workspace`, `run`, `doctor` and `clean` behavior is unchanged.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Nested create: exact bytes/manifest/ID, sorted deduplicated sources, exclusions and unchanged inputs |
| T-2 | AC-2 | unit | Repeated create reuse; list refs/counts/bytes/order and deterministic empty list |
| T-3 | AC-3 | integration | Added/deleted/modified/unchanged matrix, hashes/order/counts/no-change report and exit 0 |
| T-4 | AC-4 | integration | Unified added/deleted/modified UTF-8 diffs, labels/newline, binary marker and no subprocess |
| T-5 | AC-5 | unit | Exact errors for absolute/traversal/root/backslash, excluded directory and `.env` file, malformed ID and symlink |
| T-6 | AC-5 | unit | Malformed manifests and altered/missing stored files fail; list/diff have zero writes |
| T-7 | AC-6 | e2e | CLI success/empty output, invalid action/arity stderr/exit 1, differences exit 0 |
| T-8 | AC-1,AC-6 | integration | Socket/Popen guards during create/diff, before/after source bytes and fresh-import isolation |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** `get_working_dir()` and `PoseidonError`; snapshot storage is fixed under repo `.poseidon`, while US-004 requires its mirror root outside the repo, so no shared path or runtime config check is needed.
- **Main risk:** incomplete snapshots, secret copying, unsafe path/symlink handling or destructive diff behavior. Accepted limits: no quota, concurrency control or cross-filesystem atomicity guarantee; the operator chooses bounded local sources.
- **Mitigation:** explicit bounded sources, fixed exclusions, content hashes, stored-byte verification, fail-closed validation and read-only tests.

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
