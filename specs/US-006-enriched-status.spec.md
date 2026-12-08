---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-006
spec_version: 0.2.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-08
status: certified
goldfish_audit: specs/US-006-enriched-status.audit.2.md
drift_report: specs/US-006-enriched-status.drift.1.md
---

# SPEC: US-006 — Enriched Read-Only Status

## 1. [M] User Story

**As a** Poseidón user reviewing a workspace,
**I want** `poseidon status` to include audit rounds, drift verdicts and observability flags,
**so that** I can assess local progress without opening files or running any model, network service or phase.

**Bounded context:** cli (`docs/context/cli.md`); touchpoint: shared_kernel frontmatter helpers.

**Explicit out of scope:**
- Changes to phases, gates, artifacts, JSONL schema, traces or metrics; writes or new CLI arguments.
- LLM/Graphify/MCP calls, network, live Prometheus/Grafana queries, log parsing or background work.
- Exposing endpoint values/credentials or recomputing audits/drift.

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | An existing workspace | `poseidon status` runs | Existing role, phase, spec-path/status and config-error behavior remains; new information is additive and no output appears after a config error. |
| AC-2 | Current and/or archived audits exist | a spec row renders | Detail is `<status> · audits=<N>/3 · drift=<verdict>`. N is the sum of filename globs `root/specs/<name>.audit.*.md` and `root/.poseidon/archive/specs/<name>.audit.*.md`, including zero and forced rounds >3. |
| AC-3 | `drift_report` is resolved | its verdict renders | Missing/`pending` → `pending`; unsafe path → `invalid-path`; safe nonexistent/non-file → `missing-report`; otherwise frontmatter `effective_verdict`, then `verdict`, then `unknown`. Body text is ignored. |
| AC-4 | Environment variables vary | observability renders | One row shows `jsonl=on|off traces=on|off metrics=on|off`: JSONL only for `POSEIDON_LOG_JSON=1`; traces for nonempty `POSEIDON_OTLP_ENDPOINT`; metrics for nonempty `POSEIDON_OTLP_METRICS_ENDPOINT`. Values are never printed. |
| AC-5 | Any workspace | status is invoked | No writes, network, model/OTel/core imports or `PhaseRunner` creation; phase cost/behavior are unchanged. |
| AC-6 | Specs are absent, unreadable or malformed | status is invoked | No-specs keeps its placeholder. Unreadable spec: `status=unknown`, filename-based audit count, `drift=unknown`; malformed/missing spec metadata: `drift=pending`; malformed/unreadable report frontmatter: `drift=unknown`; other rows continue. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

- CLI keeps its no-argument signature. `root = get_working_dir().resolve()`; only local spec/frontmatter, audit filenames and `os.environ` are read.
- New `poseidon.status`: `collect_spec_info(spec_path: Path, root: Path) -> SpecInfo` and `observability_status(environ: Mapping[str, str]) -> ObservabilityStatus`.
- `SpecInfo`: `path`, `status`, `audit_rounds`, `drift`; `ObservabilityStatus`: `jsonl`, `traces`, `metrics` (booleans). Name is filename minus `.spec.md`.
- Preserve `read_status()` for status; use `read_frontmatter_fields()` only for metadata. Non-mapping/malformed YAML is treated as empty fields; read errors follow AC-6.
- `drift_report` must be relative without `..`. Resolve candidate and root, then require `candidate.is_relative_to(root)` before any read; absolute paths, traversal and symlink escapes → `invalid-path`. No path outside root is read.

### 3.2 Output contract / side effects

- Spec detail: `<status> · audits=<N>/3 · drift=<verdict>`; existing path/status substrings remain. One `Observability | environment | jsonl=<on|off> traces=<on|off> metrics=<on|off>` row.
- No files/events/endpoints emitted. Rendering stays in `main.py`; `status.py` only collects data and must not import `poseidon.core`, `litellm` or OpenTelemetry.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | Existing output and invalid-config exit remain; no table after config error. |
| T-2 | AC-2 | unit/integration | Zero, current+archive and >3 counts with exact detail. |
| T-3 | AC-3 | unit | Pending/missing/verdict fallback/malformed cases; absolute, `..`, absolute-outside and symlink-escape paths are never read. |
| T-4 | AC-4 | unit/integration | Named env matrix, exact flags and endpoint-secret absence. |
| T-5 | AC-5 | integration | File tree unchanged, patched socket/PhaseRunner unused; fresh-subprocess import has no core/litellm/OTel modules. |
| T-6 | AC-6 | integration | Empty workspace plus exact unreadable/malformed spec/report degradation. |

**Expected initial state:** all **RED** (`FAIL`).

---

## 5. [O] Dependencies and Risks

- **Depends on:** existing status table, `_discover_specs`, `SpecStateMachine` and US-005 env semantics.
- **Main risk:** stale metadata mistaken for revalidation, path traversal, secret disclosure or local I/O regressions.
- **Mitigation:** recorded values only, containment before reads, flags only, bounded spec/audit globs and no logs/recursive scans.

---

## 6. [O] Observation Notes (ODD)

- N/A — no Phase-3 observation is recorded at spec time.

---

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

---

## 8. [M] Traceability Metadata

- us_id: US-006 · spec_version: 0.2.0 · created_by: 01-sdd-spec-writer · created_at: 2026-12-08 · status: certified · goldfish_audit: specs/US-006-enriched-status.audit.2.md · drift_report: specs/US-006-enriched-status.drift.1.md
