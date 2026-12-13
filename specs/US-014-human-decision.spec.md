---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-014
spec_version: 0.8.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-12
status: certified
goldfish_audit: specs/US-014-human-decision.audit.7.md
drift_report: specs/US-014-human-decision.drift.1.md
---

# SPEC: `US-014` — Human Decision Provenance for Audit-Limit Override

## 1. [M] User Story

**As a** Poseidon Navigator responsible for auditable governance,
**I want** every override of the Goldfish audit-round limit to be recorded with the actor, the decision, the reason and the exact spec hash,
**so that** a later reviewer can tell who authorized the extra round and which artifact they authorized, without trusting the agent or the terminal scrollback.

**Bounded context:** `orchestrator` (`core.py`), with `shared_kernel` evidence/event contracts and its `cli` consumer (`main.py`).

**Explicit out of scope:**
- Approving/rejecting spec status transitions, tool calls, shell commands, policy decisions or model outputs.
- A general decision ledger, approval queue, review UI, TUI surface or `poseidon approve` command. This feature only records the existing `--force` audit-limit bypass; it does not approve any other action.
- Cryptographic signatures, HMAC, PKI, non-repudiation, SSO, identity providers or user accounts.
- Changing `checks.py`, sidecar/policy schemas, event envelope/types, redaction, OTLP, notifications or the state machine.
- Automatic verification on every run, retention/rotation, or a new config key for the actor.
- Concurrency locking, audit artifact numbering/naming changes, spec-file TOCTOU during a run, timestamp-recency checks or filesystem/symlink validation of the recorded path.
- LLM-as-judge verdicts.

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Phase 1b on a spec with exactly `MAX_AUDIT_ROUNDS` sequential audit artifacts (currently `audit.1.md`–`audit.3.md`, limit 3) and `--force` | `--approved-by` is missing/blank, or `--override-reason` is provided blank | Exit 1 with the exact corresponding §3.1 message before any model/executor call; no new audit artifact, event, manifest object or metric increment |
| AC-2 | The same fixture and `--force --approved-by alice --override-reason "risk accepted"` | The run executes | Exit 0 and the next artifact (`audit.4.md` at the current limit); exactly one `human_override` event with `decision="override_audit_limit"`, `actor="alice"`, `reason="risk accepted"`, the run's computed `spec_path` and captured `spec_input_hash` as `spec_path`/`spec_hash`, `audit_rounds=MAX_AUDIT_ROUNDS`, `limit=MAX_AUDIT_ROUNDS` and UTC `created_at`; `poseidon_human_overrides=1`; an omitted reason uses `audit limit override` |
| AC-3 | The same valid non-bypass manifest in three forms: with a bound override object, with `human_override: null`, and with the field removed | `verify_run_manifest` is called | Bypass `human_override.spec_path` equals manifest `spec_path` and `spec_hash` equals `spec_input_hash`; non-bypass is `null`; all three return `[]` |
| AC-4 | Manifests with a non-object override, wrong/missing/extra fields, invalid field values or broken binding | `verify_run_manifest` is called | Each case returns the deterministic `human_override: <reason>` problem in §3.2; valid/null/absent return `[]`; it never raises |
| AC-5 | A phase-1b invocation that is not an actual bypass: below the limit with any flags, or at/over the limit without `--force` (even with actor/reason), through normal or `--resume` CLI paths | The run is invoked | Flags are forwarded; below the limit it runs normally; at/over the limit without `--force` it exits 1 with the exact §3.1 no-force message; in both cases no override event/object or counter is produced |

## 3. [M] Interface Contracts

### 3.1 Input contract

```
poseidon run ... --force --approved-by NAME [--override-reason TEXT]
build_human_override(*, actor: str, reason: str, spec_path: str, spec_hash: str,
    audit_rounds: int, limit: int, created_at: str | None = None) -> dict
build_run_manifest(..., human_override: dict | None = None) -> dict
verify_run_manifest(manifest: dict, *, root: Path = Path("."), events=None) -> list[str]
PhaseRunner.run(..., force: bool = False, approved_by: str | None = None,
    override_reason: str | None = None) -> str
PhaseRunner._audit_round_count(spec_name: str) -> int
```

- An actual bypass requires `phase_id == "1b"`, `force=True` and `audit_rounds >= limit`. `limit` is `MAX_AUDIT_ROUNDS`; `audit_rounds` is the existing internal `_audit_round_count(spec_name)` result (not new public API), the number of `specs/<base>.audit.*.md` files regardless of numbering gaps. Artifact naming is unchanged; the sequential AC fixture uses the existing next artifact `audit.4.md`.
- Actor/reason are stripped and validated only for an actual bypass. Exact messages (`<spec>` is the spec base name, `<limit>` its integer value): missing/blank actor → `Goldfish audit limit reached (<limit> rounds for <spec>). --force requires --approved-by NAME.`; provided blank reason → `Goldfish audit limit reached (<limit> rounds for <spec>). --override-reason must not be blank.`; no `--force` at/over the limit → `Goldfish audit limit reached (<limit> rounds for <spec>). Rerun with --force and --approved-by NAME after a Navigator override.`
- Below the limit the flags are forwarded but ignored for provenance. At/over the limit without `--force`, forwarding does not bypass validation: `PhaseRunner.run` applies the existing gate and rejects before building provenance. `main.py` forwards both values as kwargs to `PhaseRunner.run` in the normal path and in the API `--resume` path; the saved session payload is unchanged. At the CLI boundary an omitted reason option is `None` and becomes `audit limit override` before the builder; a supplied option preserves its string, including `--override-reason ""`, and is stripped. The builder rejects an empty reason when called directly.
- `core.py` computes the manifest `spec_path` and captures `spec_input_hash` before execution, then passes both to `build_human_override`; it never reads a manifest to build the override and never re-hashes for this field. The builder returns exactly `decision`, `actor`, `reason`, `spec_path`, `spec_hash`, `audit_rounds`, `limit`, `created_at` (mapping order is not contractual).
- Validation uses the fixed sequence `decision`, `actor`, `reason`, `spec_path`, `spec_hash`, `audit_rounds`, `limit`, `created_at`, independent of mapping order: `decision` is `"override_audit_limit"`; actor/reason are non-empty strings after strip; `spec_path` is relative POSIX (no absolute path, `..`, backslash or drive prefix); `spec_hash` is 64 lowercase hex; `audit_rounds` is an integer (not boolean) ≥ `limit`; `limit` is an integer (not boolean) > 0; `created_at` is UTC `%Y-%m-%dT%H:%M:%SZ` with whole seconds only (current UTC when `None`; tests pass it). Any violation raises `ValueError`.

### 3.2 Output contract / side effects

- US-010 envelope: `utils.log_event` adds `schema_version: 1`, UUIDv4 `event_id`, run correlation and UTC timestamp; `human_override` is a declared type. On a successful bypass the event is emitted after `phase_start` and before the executor invocation (`llm_call` for the API executor), with the 8 override keys as event data.
- US-012 manifest: `phase_id` is the run's phase identifier (`"1b"` for Goldfish), `spec_path` is relative POSIX and `spec_input_hash` is the 64-hex SHA-256 captured before execution. An actual bypass stores the same dict under `human_override`; otherwise the field is `null`. New manifests always carry it; absent is treated as `null`. Core never creates an override for another phase or a null input hash. A later execution failure retains the recorded decision; manifest status/error/artifact fields follow US-012.
- Metrics keep `human_override_reason="audit_limit"`. `poseidon_human_overrides` increments only when the §3.1 bypass predicate holds and actor/reason are non-blank. Otherwise its key is absent from the `counters` mapping returned by `build_run_metrics`, not emitted as zero.
- `verify_run_manifest` returns: `human_override: must be an object or null`; `human_override: unexpected fields`; `human_override: invalid <field>` (first missing/invalid key in the fixed §3.1 sequence; `<field>` is exactly one of the eight key names); `human_override: requires phase_id 1b`; `human_override: requires spec_input_hash`; `human_override: spec_path mismatch`; `human_override: spec_hash mismatch`. Binding compares override `spec_path`/`spec_hash` as strings with manifest `spec_path`/`spec_input_hash`; it does not resolve the recorded path. Existing structural failures keep `invalid manifest: `; it never raises.
- No changes to `checks.py`, sidecar/policy schemas, event envelope/types, redaction, OTLP, notifications or the state machine.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | e2e | Three separate inputs (missing actor, blank actor, blank reason) assert two distinct exact messages (both actor cases share one), exit 1, no completion call or `audit.4.md` |
| T-2 | AC-2 | e2e | Valid bypass: exit 0, `audit.4.md`, exactly one event with all values and `limit == MAX_AUDIT_ROUNDS`; omitted reason produces the default |
| T-3 | AC-3 | unit | Builder dict is embedded unchanged; binding matches `spec_path`/`spec_input_hash`; default `null` and legacy absent field verify as `[]` |
| T-4 | AC-4 | unit | Non-object, missing/extra keys and each invalid field return the exact deterministic problem |
| T-5 | AC-4 | unit | Wrong phase, missing `spec_input_hash`, path/hash mismatch; verifier never raises |
| T-6 | AC-5 | unit | CLI flags reach `PhaseRunner.run` in normal and API `--resume` paths (patched runner) |
| T-7 | AC-2,AC-5 | integration | Counter is 1 on the first bypass; its key is absent (not zero) below the limit and on the no-force failure |
| T-8 | AC-5 | integration | Below-limit flags are ignored for provenance; `audit.1`+`audit.3` count as 2 and stay below the limit; at-limit actor without `--force` gets the exact no-force message |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** certified US-010 event envelope (`utils.log_event`) and US-012 manifest/verifier (`evidence.py`).
- **Main risk:** provenance drifting from the manifest contract, or a bypass path that skips the event.
- **Mitigation:** pure validated builder, one immutable dict shared by event and manifest, additive schema change and verifier coverage for absent/invalid/bound cases.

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
