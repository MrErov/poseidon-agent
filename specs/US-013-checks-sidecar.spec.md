---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-013
spec_version: 0.8.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-12
status: certified
goldfish_audit: specs/US-013-checks-sidecar.audit.7.md
drift_report: specs/US-013-checks-sidecar.drift.1.md
---

# SPEC: `US-013` — Checks Sidecar for Spec Integrity

## 1. [M] User Story

**As a** Poseidon maintainer responsible for auditable governance,
**I want** each spec to declare a small, non-executable checks sidecar that validates its files and run evidence,
**so that** drift or tampering is detected without trusting the agent, executing arbitrary commands, adding a sandbox or requiring an external service.

**Bounded context:** `shared_kernel` (new `checks.py`) and its `cli` consumer (`main.py`). The library API is testable without the CLI; the CLI parses arguments, wires the journal for manifest checks, calls the library and formats the result.

**Explicit out of scope:**
- Executing commands, tests, linters or Python callables from the sidecar.
- Sandboxing, signatures, HMAC, PKI, notarization, WORM, blockchain, transparency logs, retention.
- Auto-generating, updating or sealing sidecars; no `checks init/seal` command.
- TUI surface, orchestrator hook or automatic check on every run.
- Verifying directories, prompts, environment variables, sessions or deleted artifacts.
- Modifying `evidence.py`, `core.py`, event schemas, OTLP, policies, metrics or notifications.
- LLM-as-judge verdicts or natural-language checks.

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | A spec has a valid `specs/<base>.checks.yaml` sidecar with `file_exists` and `file_hash` checks | `poseidon checks verify <spec>` runs | Each check reports `PASS`/`FAIL` with the deterministic detail defined in §3.2; exit 0 if all pass, 1 if any fail |
| AC-2 | A spec has a `spec_status` check for `audited` | `verify_checks` runs | Passes when the frontmatter `status: audited` (lowercase on-disk value); unreadable file, no `---` block, malformed YAML, non-mapping frontmatter, or absent/non-string `status` fails `invalid spec frontmatter`; a `spec_path` resolving outside `root` fails `unsafe path: <id>`; never raises |
| AC-3 | `--manifest` is provided and the manifest is valid per US-012 | `verify_checks` runs with the manifest and its events | `manifest_field` and `manifest_artifact` checks compare against the manifest; `verify_run_manifest` problems become at most one synthetic `id="manifest"` result with detail `"; ".join(problems)`; an unsafe manifest path (`spec_path`/`config_path`/`artifact_path`) becomes that same synthetic result `unsafe manifest path: <field>` (first unsafe field in that order) without calling the verifier; `event_count == 0` checks the empty chain against `events=[]`, while a missing journal or no matching events yields exactly one `journal missing` / `no events for run_id` result |
| AC-4 | `--manifest` is provided but the JSON is unreadable, invalid, not a mapping or structurally invalid (missing `run_id`/`event_count`, wrong types) | `poseidon checks verify <spec> --manifest <path>` runs | Exit 2 with `{"ok": false, "error": "manifest-invalid", "detail": ...}` |
| AC-5 | The spec, sidecar or manifest cannot be read or is invalid, or a `manifest_*` check runs without `--manifest` | `poseidon checks verify <spec>` runs | Exit 2 with `spec-missing` (missing/unreadable spec), `checks-missing`, `checks-invalid` (from `load_checks`) or `manifest-invalid` (AC-4); `manifest_*` without `--manifest` exits 1 with `manifest not provided`; it never silently passes |
| AC-6 | A check path resolves outside the working directory (absolute, `..`, backslash, drive prefix, symlink escape) | `verify_checks` runs | That check fails with `unsafe path: <id>`; `path.resolve(strict=False)` must be `is_relative_to(root.resolve())`; syntactic validation in `load_checks` does not replace this resolution-time confinement; a symlink to a regular file inside `root` is allowed; a symlink to a directory, broken symlink or other non-regular file fails `missing file: <path>`; never raises |
| AC-7 | The sidecar has unknown top-level/per-check keys, wrong `schema_version`, duplicate/invalid ids, out-of-range check count or invalid type-specific values | `load_checks` is called | Raises `ChecksError` naming the offending key or id; unknown keys are rejected at both document and check level |

## 3. [M] Interface Contracts

### 3.1 Input contract

```
poseidon checks verify <spec> [--manifest PATH] [--json]
checks_path_for_spec(spec_path: str | Path) -> Path
load_checks(path: str | Path) -> dict
verify_checks(checks: dict, *, root: Path, spec_path: Path,
    manifest: dict | None = None,
    events: Iterable[dict] | None = None) -> list[CheckResult]
@dataclass(frozen=True) class CheckResult: id: str; ok: bool; detail: str
```

- `checks_path_for_spec` requires the name to end in `.spec.md` (otherwise `ChecksError`) and returns the sibling in the same parent directory: `specs/sub/X.spec.md` → `specs/sub/X.checks.yaml`; neither file needs to exist. The sidecar is authored and versioned with the spec: `schema_version: 1`, exactly 1–50 checks, ids match `^[a-z0-9][a-z0-9-]{0,63}$` and are unique, the ids `manifest` and `checks` are reserved, unknown document/check keys are invalid, order is preserved.
- Check types and keys (no extras): `file_exists(path)`; `file_hash(path, sha256)` where `sha256` is 64 lowercase hex; `spec_status(equals)` reads the spec at the `spec_path` parameter and compares `equals` against the six lowercase on-disk values `draft`, `audited`, `approved`, `implemented`, `observed`, `certified` (as serialized in frontmatter, e.g. this spec's `status: draft`), case-sensitively; `manifest_field(field, equals)` where `field` is one of `phase`, `phase_id`, `attempt`, `executor`, `model`, `policy_version`, `status`, `error_type`, `spec_path`, `config_path`, `artifact_path`, `event_count` (types: `attempt`/`event_count` are integers; the other ten are strings or null) and `equals` must have the exact type of that field (absent field fails; the value is not domain-validated); `manifest_artifact(glob)` matched with `fnmatch.fnmatchcase` against `artifact_path`, which US-012 stores as `str | null` (null/absent fails; an array makes the manifest structurally invalid; the glob is a non-empty pattern matched against the string, never resolved as a filesystem path). Equality uses `type(a) is type(b) and a == b` after `json.loads` (manifest) and `yaml.safe_load` (sidecar), so booleans never equal integers. This 12-field subset is deliberate: the scalar fields suitable for exact assertions; hashes, timestamps and schema metadata are covered by `verify_run_manifest`. `path` is a non-empty relative POSIX string: no `..`, absolute path, backslash or drive prefix.
- `load_checks` validates structure, path syntax and type-specific value formats (id pattern, count range, allowed type/keys, `sha256` length, `equals` membership, allowed `field`) and raises `ChecksError` with a precise message; it never resolves or reads target files. `verify_checks` enforces resolution-time confinement (`root.joinpath(*path.split("/"))` then resolve + `is_relative_to(root)`) for direct callers and for symlink escapes, which are syntactically valid; on Windows, `resolve` follows junctions and path comparison is case-insensitive. It returns one result per sidecar check plus **at most one synthetic result in total**: `id="manifest"` for manifest/verifier/journal problems or `id="checks"` for an unexpected internal error; they never coexist. It never raises. With a manifest, it calls `verify_run_manifest(manifest, root=root, events=events)` exactly once unless a manifest path is unsafe; that case emits only the synthetic result `unsafe manifest path: <field>`, reporting the first unsafe field in the order `spec_path`, `config_path`, `artifact_path`. `spec_path` is confined like check paths: if it resolves outside `root`, `spec_status` fails `unsafe path: <id>`; the check uses that parameter and has no path field of its own.
- CLI consumer: `verify_checks` never reads the journal. The manifest is the US-012 schema-v1 document with `run_id` (UUID string) and `event_count` (integer ≥ 0); a structurally invalid manifest is exit 2 before branching. The CLI reads `manifest["event_count"]` and passes `events=[]` when it is 0, or the journal events filtered by exact `run_id = manifest["run_id"]` equality in file order when it is greater. The journal is `.poseidon/logs/poseidon.log.jsonl` (one JSON object per line, written only when `POSEIDON_LOG_JSON=1`); lines without a matching `run_id` (including legacy v0 lines) are ignored. If some events match but fewer than `event_count`, they are passed and the verifier reports the count mismatch. If the journal is missing, unreadable or has no matching events, the CLI passes `events=None` (file checks only) and adds the single synthetic `id="manifest"` result (`journal missing` / `no events for run_id`); the verifier is not called twice.
- The CLI maps inputs to exit 2 codes: missing or unreadable spec → `spec-missing`; invalid spec name from `checks_path_for_spec` → `checks-invalid`; missing sidecar → `checks-missing`; `ChecksError` from `load_checks` → `checks-invalid`; unreadable/non-mapping or structurally invalid manifest (missing `run_id`/`event_count`, wrong types) → `manifest-invalid`. It never validates manifest paths itself; `verify_checks` owns that. It passes `root = get_working_dir()` unchanged (same frozen/script behavior as the rest of the CLI; the library never calls it and receives `root` explicitly), the spec path as given and the parsed manifest. `checks.py` imports only `poseidon.evidence`, `poseidon.types`, `poseidon.utils` and stdlib, with no direct OpenTelemetry import; `poseidon.utils` keeps its own lazy OTLP import.

### 3.2 Output contract / side effects

- Text: one line per check in sidecar order, `PASS <id>` or `FAIL <id>: <detail>`, then `checks=<N> passed=<N> failed=<N>`. The single synthetic result, when present, is printed as a normal line after the sidecar checks and counted in the totals, so `checks` equals sidecar checks plus at most one; `id="manifest"` and `id="checks"` never coexist. JSON: `{"ok": bool, "checks": [{"id", "ok", "detail"}], "passed": int, "failed": int}`.
- Deterministic details: PASS is `ok`; `file_exists`/`file_hash` fail `missing file: <path>` or `hash mismatch: <path>`; unsafe paths fail `unsafe path: <id>`; `spec_status`/`manifest_field` fail `expected <expected>, got <actual>`; invalid frontmatter fails `invalid spec frontmatter`; `manifest_artifact` fails `artifact does not match <glob>`; `manifest_*` without a manifest fails `manifest not provided`; journal problems fail `journal missing` / `no events for run_id`; unsafe manifest paths fail `unsafe manifest path: <field>`; verifier problems use `"; ".join(problems)`. The synthetic result appears at most once.
- Exit codes: 0 all checks pass; 1 at least one check fails (including `manifest_*` without `--manifest` and a missing journal). Exit 2 is reserved for invalid invocation or unreadable input (`spec-missing`, `checks-missing`, `checks-invalid`, `manifest-invalid`) with `{"ok": false, "error": "<code>", "detail": "<message>"}`; an invalid manifest document is never exit 1.
- Read-only: no file writes, state transitions, evidence mutation, config changes, network or model calls. It does not run on every `poseidon run`; only the explicit command invokes it.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-7 | unit | `load_checks` rejects invalid YAML: wrong `schema_version`, unknown document/check keys, duplicate/invalid ids, count out of range, invalid type-specific values and path syntax |
| T-2 | AC-1 | unit | `verify_checks` evaluates `file_exists` and `file_hash` with deterministic `ok`, `missing file` and `hash mismatch` details |
| T-3 | AC-6 | unit | `verify_checks` fails with `unsafe path` for absolute paths, `..`, backslashes, drive prefixes, symlink escapes; allows a symlink to a file inside `root`; rejects directory/broken symlinks as `missing file` |
| T-4 | AC-2 | unit | `verify_checks` evaluates `spec_status` via `_split_frontmatter` + `yaml.safe_load`; unreadable/no-delimiters/malformed/non-mapping/missing-status fails as `invalid spec frontmatter`; out-of-root `spec_path` fails `unsafe path` |
| T-5 | AC-3 | integration | `verify_checks` with manifest: `manifest_field` exact type/value match and absent field fails; `manifest_artifact` glob via `fnmatch.fnmatchcase`, null/absent artifact fails; unsafe manifest path yields the synthetic result and skips the verifier; invalid `artifact_path` type is structural |
| T-6 | AC-3 | integration | CLI passes journal events filtered by `manifest["run_id"]` and ignores legacy lines; `event_count == 0` uses `events=[]`; a short journal is passed to the verifier; missing journal or no matching events yields the single synthetic result and exit 1 |
| T-7 | AC-1,AC-3,AC-4 | e2e | CLI text/JSON output: deterministic order and details, synthetic line counted in totals, exit 0/1/2, payload shape, `spec-missing`/`checks-invalid` codes, structural manifest invalid, read-only isolation (no core/LLM imports) |
| T-8 | AC-5 | e2e | CLI on a spec without a sidecar exits 2 with `checks-missing`; `manifest_*` without `--manifest` exits 1 with `manifest not provided` |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** US-012 `evidence.verify_run_manifest`; PyYAML (already a dependency); `types._split_frontmatter`.
- **Main risk:** a sidecar edited together with the files it protects, and a check/use gap (TOCTOU) while hashing; the sidecar proves consistency, not authorship or non-repudiation. Windows symlinks need privileges; the symlink assertions are skipped when the OS cannot create them, and `Path.resolve` handles junctions.
- **Mitigation:** hash the current file at check time and report any mismatch; use `yaml.safe_load`; never auto-update or seal sidecars; keep verification read-only. TOCTOU remains an accepted limitation.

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

**If any gate fails, the spec is NOT sent to Goldfish Audit.**
Return to the Navigator with the failing gate and the reason.
