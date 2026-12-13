---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-012
spec_version: 0.10.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-12
status: certified
goldfish_audit: specs/US-012-evidence-manifest.audit.9.md
drift_report: specs/US-012-evidence-manifest.drift.1.md
---

# SPEC: `US-012` — Run Evidence Manifest (SHA-256)

## 1. [M] User Story

**As a** Poseidon maintainer responsible for auditable governance,
**I want** every run to leave a deterministic SHA-256 evidence manifest covering the input spec, the effective config, the saved artifact and the run's event chain,
**so that** later checks can detect tampering without trusting the agent and without adding signatures, a sandbox or an external service.

**Bounded context:** `shared_kernel` (new `evidence.py`); consumer: `orchestrator` (`core.py`, `config_manager.py`).

**Explicit out of scope:**
- Signatures, HMAC, PKI, notarization, WORM/remote storage, blockchain, retention, sandboxing, tamper prevention, per-run opt-in/out, CLI verify command (the verifier is programmatic only).
- New event types, JSONL envelope/OTLP schema changes, notification behavior changes, directory/env/session hashing; the in-scope `log_event` chain bookkeeping leaves emitted events, envelopes and sinks unchanged.

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | A run context, an outcome with `status`/`error_type`, and explicit input-time/current hashes | `build_run_manifest` is called | Returns schema v1 with exactly the 22 declared fields, copies the required values, keeps input-time `spec_input_hash` separate from manifest-time `spec_hash`, uses null for absent paths/hashes, including `spec_input_hash` when the phase had no input spec (1a/0), trusts caller-normalized POSIX paths and performs no file I/O; a missing or wrong-type required key raises `ValueError` |
| AC-2 | A path that exists, is absent, is a directory, a symlink to a file, a symlink to a directory, a broken symlink, a device/FIFO or is `None` | `hash_file` is called | Returns lowercase 64-char SHA-256 for regular files (following symlinks to files); `None` for every other case, including a symlink to a directory and any `OSError`; never raises |
| AC-3 | An ordered list of journal events | `hash_event_chain` is called | Returns `(count, head)` with `canonical = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`, `head = sha256((prev_head + canonical).encode("utf-8"))`, initial head 64 `"0"`; same input same head; any field value or event-order change changes head; empty is `(0, 64 zeros)`; when active, `event_chain_snapshot()` equals `hash_event_chain` over the JSONL events appended so far; inactive returns `(0, 64 zeros)` |
| AC-4 | A successful run, with JSONL enabled or disabled | The run ends | A manifest exists after metrics-export and OTLP-flush (both may be no-ops) and before cleanup/notify; `status: "success"` and `spec_hash`/`config_hash`/`artifact_hash` match; when JSONL is enabled, `events_hash` equals the chain recomputed from that run's parsed journal events in file order; when JSONL is disabled (OTLP on or both off), `event_count: 0` and 64-zero `events_hash` |
| AC-5 | A phase failure, or a preflight deny blocked in enforce mode | The run ends | Manifest exists with `status: "error"` and the original `error_type` (or `PolicyViolationError` for the block); an artifact saved before the failure keeps its path/hash, otherwise `artifact_hash: null`; the original exception still propagates; `phase_id` is copied from `run_context` |
| AC-6 | A manifest and unchanged files/events | `verify_run_manifest` is called with or without events | Returns `[]`; a structural failure returns exactly one `invalid manifest: <reason>` problem and skips content checks; otherwise a wrong file hash, event count or chain head yields one problem each; never raises |
| AC-7 | `write_run_manifest` raises during a single-threaded run | The terminal steps execute | Exactly one `error` event mentions the evidence manifest when the JSONL sink is enabled (`error_type` = exception class name string, `phase` = CLI phase string); run result and artifact are unchanged; metrics, flush, cleanup and notify still run |

## 3. [M] Interface Contracts

### 3.1 Input contract

```
hash_file(path: str | Path | None) -> str | None
build_run_manifest(*, phase: str, run_context: dict, outcome: dict,
    spec_path: str | None, spec_input_hash: str | None, spec_hash: str | None,
    config_path: str | None, config_hash: str | None,
    artifact_path: str | None, artifact_hash: str | None,
    event_count: int, events_hash: str, created_at: str | None = None) -> dict
write_run_manifest(manifest: dict, evidence_dir: Path | None = None) -> Path
verify_run_manifest(manifest: dict, *, root: Path = Path("."),
    events: Iterable[dict] | None = None) -> list[str]
hash_event_chain(events: Iterable[dict]) -> tuple[int, str]
event_chain_snapshot() -> tuple[int, str]          # new in poseidon.utils (US-012)
```

- `hash_file` streams regular files; `Path.is_file()` follows symlinks, so a symlink to a regular file is hashed and a symlink to a directory returns `None`; any non-regular path or `OSError` returns `None`; it never raises.
- `build_run_manifest` requires the six run-context keys (`run_id`, `phase_id`, `attempt`, `executor`, `model`, `policy_version`), `phase`, and an `outcome` with `status`/`error_type`; missing or wrong-type values raise `ValueError`. It is pure and copies those values; extra run-context keys (`spec_hash`, `parent_span_id`) are allowed and ignored, and the context `spec_hash` is the truncated event hash and is never used for the manifest. `phase` is the CLI phase string; `phase_id` is the canonical id from `run_context`; `run_id` is generated as a UUIDv4 by `_build_run_context()`, and the writer regex is only a path-safety check. `created_at` defaults to `datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")`.
- Hash timing: the caller computes `spec_input_hash = hash_file(spec_path)` **before phase execution**; it is null for phase 1a (spec is the output), phase 0 and any run without an input spec. `spec_hash` is hashed at manifest time after metadata updates. `config_path` is the effective `<working-dir>/config.yaml` (absent is valid) and `config_hash` is its hash at run-config load; the verifier re-hashes the same path. `artifact_hash` is hashed at manifest time. The caller resolves all paths against the run-start working directory (`get_working_dir()`) and passes absolute paths to `hash_file`; manifest fields store POSIX paths relative to that directory; null means absent.
- `write_run_manifest` requires `run_id` to match `^[A-Za-z0-9._-]+$`; it writes a temp file in the same directory, uses `os.replace`, and removes the temp file on failure. This is atomic on the same volume, has no cross-process lock, and concurrent readers may see the old or the new file.
- `verify_run_manifest` validates `schema_version`/`kind`/`hash_algorithm`/required types in that order (first failure wins); checks `spec_hash`/`config_hash`/`artifact_hash` (null path + null hash skipped; non-null path + null hash = missing); validates `spec_input_hash` shape (null or 64 hex) but does not re-hash it; with `events` as parsed JSONL dicts filtered by the manifest's `run_id` as an opaque string in file order (one writer per run_id; the JSONL sink is not process-safe), recomputes `event_count`/`events_hash`; without events it checks files only. The caller passes the run-start working directory as `root` (`Path(".")` is only valid when verifying from that directory). It returns problems and never raises. `event_chain_snapshot()` applies the same recurrence to the events appended so far.

### 3.2 Output contract / side effects

Manifest v1 fields (flat, exactly these):

```
schema_version=1; kind="run_evidence"; hash_algorithm="sha256"
run_id; phase; phase_id; attempt; executor; model; policy_version
status; error_type
spec_path; spec_input_hash; spec_hash
config_path; config_hash
artifact_path; artifact_hash
event_count; events_hash; created_at
```

- Chain: `canonical = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`; `head = sha256((prev_head + canonical).encode("utf-8"))`; initial head is 64 `"0"`. It advances only when `log_event` successfully appends the entry to the JSONL journal; with JSONL disabled it stays `(0, zeros)` regardless of OTLP, so the manifest always commits to the exact journal it can be verified against. The chain is private to `utils`, retains only `(count, head)`, resets on `clear_run_context()`; `parent_span_id` remains event-only. JSONL appends are serialized by `log_event`'s process-global lock, so per-run file order equals chain order. JSONL is UTF-8 with `ensure_ascii=False`.
- Run context is set before policy config load and preflight evaluation; a preflight block may chain its `policy_decision`/`error` events but no `phase_*`/`llm_*`/`artifact_written` events.
- Writes happen for successful, failed and preflight-blocked runs, after the metrics-export and OTLP-flush steps and before cleanup/notify; the orchestrator takes `event_chain_snapshot()` after flush, then builds and writes the manifest. The preceding metrics-export and flush steps are best-effort and never raise; a write failure is observable only when JSONL is enabled, because this step runs after the OTLP flush by design. On write failure, when JSONL is enabled, the run logs one `error` (`error` text mentions the evidence manifest, `error_type` = exception class name string, `phase` = CLI phase string from `run(phase, ...)`, not `phase_id`) and never changes the result or the certified terminal steps; logging remains best-effort.
- Files are UTF-8 JSON, sorted keys, 2-space indent, trailing newline under `.poseidon/evidence/<run_id>.json`. No new event types, event/OTLP schema fields, config keys or dependencies; the only new public API is `utils.event_chain_snapshot()`.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | unit | Pure builder returns all 22 fields, injected `created_at`, nulls for absent paths, normalized paths; missing and wrong-type keys raise `ValueError` |
| T-2 | AC-2 | unit | `hash_file` hashes regular files and symlinks to files; returns `None` for `None`, missing, directory, symlink-to-directory, broken symlink, unreadable and `OSError`, without raising |
| T-3 | AC-3 | unit | `hash_event_chain` is deterministic, order-sensitive and tamper-sensitive; empty is `(0, 64 zeros)` |
| T-4 | AC-4 | integration | Successful run with JSONL enabled; monkeypatched `metrics.export_otlp_metrics`, `utils.flush_otlp_events`, `utils.clear_run_context` and `notifications.notify_run_end` assert timing (manifest absent at flush, present at cleanup and notify); file hashes, POSIX-relative paths, journal chain and `event_chain_snapshot()` match |
| T-5 | AC-5 | integration | Phase failure writes an error manifest, preserves the original exception and uses a null artifact hash |
| T-6 | AC-5 | integration | Preflight deny + enforce writes the manifest with `PolicyViolationError` and no `phase_*`/`llm_*`/`artifact_written` events; `policy_decision`/`error` are allowed |
| T-7 | AC-6 | unit | Verifier returns `[]` when intact (with and without events) and one problem per wrong file hash, event count or chain head; structural errors do not raise |
| T-8 | AC-7 | integration | Writer failure logs exactly one `error`, keeps the run result/artifact, still runs metrics/flush/cleanup/notify, leaves no temp file after a successful or failed replace, and rejects an invalid `run_id` with `ValueError` |
| T-9 | AC-4 | integration | Successful run with JSONL disabled (OTLP on or both off) writes the manifest with matching file hashes, `event_count: 0` and 64-zero `events_hash` |
| T-10 | AC-3 | unit | `event_chain_snapshot()` equals `hash_event_chain` over JSONL-appended events and resets to `(0, 64 zeros)` on `clear_run_context()` |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** existing policy evaluation, metrics export, event envelope and notification order; consumer modules `core.py`/`config_manager.py` (existing; no new package dependency). Direction: `core.py` imports `evidence.py`; `shared_kernel` gains no internal dependency. Phase 2 updates `docs/context/shared_kernel.md` and `docs/context/orchestrator.md`.
- **Main risk:** the chain bookkeeping in `log_event` breaks JSONL/OTLP independence or the terminal insertion changes the certified notification order.
- **Mitigation:** pure builder, chain update isolated and non-raising, new timing and disabled-sink tests, full suite.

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
