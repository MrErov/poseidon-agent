---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-001
spec_version: 0.1.0
created_by: 01-sdd-spec-writer
created_at: 2025-12-04
status: certified
goldfish_audit: specs/US-001-observability.audit.38.md
drift_report: specs/US-001-observability.drift.1.md
---

# SPEC: US-001 — Observabilidad completa para Poseidón

## 1. [M] User Story

**As a** platform engineer using Poseidón, **I want** observabilidad de extremo a extremo (ejecución → eventos → OTLP → dashboard), **so that** depurar fallos, medir coste/latencia y auditar decisiones de gates/policies.

**Bounded context:** shared_kernel (docs/context/shared_kernel.md)

**Explicit out of scope:** Rego/OPA policy backend; Alertas/SLOs; "hallucination score" metrics; proprietary backend integrations.

## 2. [M] Acceptance Criteria (7)

| ID | Given | When | Then |
|----|-------|------|------|
| AC-1 | `POSEIDON_LOG_JSON=1` | `poseidon run` any phase | JSONL (1 line/event) to `.poseidon/logs/poseidon.log.jsonl` (creates dir; OSError on perm/disk full); 12 event types; 15 fields (9 current + 6 correlation: run_id UUIDv4, phase_id∈{0,1a,1b,2,3,4}, attempt 1-based, spec_hash SHA256-12, executor, model, policy_version semver, parent_span_id W3C traceparent) |
| AC-2 | `POSEIDON_OTLP_ENDPOINT=http://host:4318/v1/traces` | `poseidon run` any phase | OTLP/HTTP protobuf spans (OTLP 1.0, 1 span/event, W3C TraceContext optional); 8 poseidon.* attrs: run_id, phase_id, attempt, spec_hash, executor, model, policy_version, parent_span_id |
| AC-3 | `POSEIDON_OTLP_ENDPOINT` not set | `poseidon run` any phase | opentelemetry.* absent in sys.modules after importing shared_kernel.utils and executing phase |
| AC-4 | Event has 7 sensitive string keys: prompt, code, credentials, secrets, api_key, token, password | Event exported (JSONL/OTLP) | Each key's string value → `[REDACTED]` recursively (max depth 10: root=0, nested object +1; array elements no +; object in array at array level; e.g. `{"prompt":"x"}` depth 0; `{"a":{"prompt":"x"}}` depth 1; `{"a":[{"prompt":"x"}]}` prompt at depth 1); circular-safe; exact keys; non-string intact; depth>10 ignored |
| AC-5 | `poseidon run --phase 1a` succeeds | Spec generated | `docs/observability/grafana-dashboard.json` created/overwritten (atomic: temp+os.replace); valid JSON, 8 panels: phase_duration/"Phase Duration", first_attempt_success/"First Attempt Success Rate", retries_resumes/"Retries & Resumes", illegal_transitions_blocked/"Illegal Transitions Blocked", invalid_artifacts_rejected/"Invalid Artifacts Rejected", provider_fatal_errors/"Provider Fatal Errors & Detection Time", human_overrides/"Human Overrides", tokens_cost/"Tokens & Cost" |
| AC-6 | Multiple phases in one run | Events emitted | All share run_id (UUID v4); phase_id ∈ {0,1a,1b,2,3,4}; attempt 1-based; spec_hash SHA256-12 (US-001.spec.md for 1a/1b, US-002.spec.md for 2/3/4, phase_id=0→""); executor, model, policy_version (semver from config.yaml.version default "0.0.0"), parent_span_id (W3C traceparent parent-id 16-char hex or ""); attempt++ on phase_retry/phase_resume, reset to 1 on new phase_start |
| AC-7 | config.yaml has version (default "0.0.0") + policies: [{id, when, action}] with when using ==,!=,in,not in,and,or,not,(),dot; precedence: ()>not>==/!=/in/not in>and>or; same-type coercion only; cross-type→false; null==null→true; null==else→false; missing→null; partial path→null; arrays out-of-range→null | Phase runs + evaluates policy | policy_decision event with rule_id, allow/deny, evidence (dict of all event fields in when + values incl. null); context: full 15-field event + config.yaml.version; when refs event fields and config.yaml.version via dot notation |

## 3. [M] Interface Contracts

### 3.1 Input
`POSEIDON_LOG_JSON=1` (env, opt) — JSONL logging; `POSEIDON_OTLP_ENDPOINT` (URL, opt) — OTLP collector; `config.yaml.version` (semver, opt, default "0.0.0"); `config.yaml.policies[]` (array, opt) — Rule={id,when,action}; W3C traceparent header (opt) — parent span

### 3.2 Output / Side Effects
- Appends JSONL to `.poseidon/logs/poseidon.log.jsonl` (creates dir; OSError on perm/disk full)
- Emits 12 event types with 15 fields (9 current + 6 correlation)
- Optionally exports OTLP spans (lazy-loaded, zero-cost when disabled); 8 poseidon.* span attrs: run_id, phase_id, attempt, spec_hash, executor, model, policy_version, parent_span_id
- Creates/overwrites `docs/observability/grafana-dashboard.json` on phase 1a success (atomic: temp+os.replace)
- Evaluates YAML policies, emits policy_decision events
- Redacts 7 sensitive string keys before any export

**Event schema (15 fields):** phase(string,Y), executor(string,Y,api\|herdr\|claude-code\|codex\|opencode), model(string,Y), message_count(int,Y), response_length(int,Y), error(string\|null,N), error_type(string\|null,N), status(string,Y,success\|error\|retry\|resume), event(string,Y,12 types), run_id(string,Y,UUIDv4), phase_id(string,Y,0\|1a\|1b\|2\|3\|4), attempt(int,Y,1-based), spec_hash(string,Y,SHA256-12 of spec file, "" if missing/unreadable, phase_id=0→"", 1a/1b→US-001.spec.md, 2/3/4→US-002.spec.md), policy_version(string,Y,semver from config.yaml.version "0.0.0" default), parent_span_id(string,Y,W3C traceparent parent-id 16-char hex or "")

**Extended `log_event` (backward compatible — correlation fields via **data**):**
```python
def log_event(event_type, **data) -> None
```
Orchestrator populates correlation fields via `data` dict.

**Correlation field population:** run_id=UUIDv4 once/run; phase_id=Phase enum/phase; attempt=1-based,++ on retry/resume, reset=1 on phase_start; spec_hash=SHA256(spec)[:12]/phase ("" if missing, phase_id=0→"", 1a/1b→US-001, 2/3/4→US-002); policy_version=config.yaml.version once/run ("0.0.0" default); parent_span_id=W3C traceparent header ("" if missing/malformed)

**Redaction (before any export):**
```python
def redact_sensitive(payload, depth=0, visited=None, max_depth=10) -> Any
```
Depth≤max_depth (root=0, nested object +1; array elements no +; object in array at array level); circular-safe; 7 keys redacted.

**policy_decision evidence:** `{"field_name": "value", ...}` — all event fields in when + values (incl. null)

## 4. [M] Test Plan

| Test | AC | Type | Description |
|------|----|------|-------------|
| T-1 | AC-1 | integration | `POSEIDON_LOG_JSON=1` writes JSONL (1 line/event) with 12 types + 15 fields, creates dir; verifies spec_hash fallback, policy_version default, parent_span_id format |
| T-2 | AC-2 | integration | OTLP `/v1/traces` exports protobuf spans (OTLP 1.0, 1 span/event) with 8 poseidon.* attrs |
| T-3 | AC-3 | integration | Fresh subprocess runs full phase; opentelemetry.* absent in sys.modules after phase |
| T-4 | AC-4 | unit | Recursive redaction (depth≤10, circular-safe) replaces 7 keys' strings; non-string intact; depth>10 ignored; circular ref detection; depth-10 boundary; non-string preservation; array depth: `{"a":[{"prompt":"x"}]}` → prompt at depth 1 |
| T-4b | AC-4 | unit | Redaction detects circular ref, terminates without stack overflow |
| T-5 | AC-5 | unit | Dashboard JSON has 8 expected id/title; atomic write (temp+os.replace), dir creation, no partial on failure, error handling |
| T-6 | AC-6 | integration | Multi-phase run: consistent correlation; spec_hash by phase_id ("" fallback, phase_id=0→""); attempt++ on retry/resume, reset=1 on phase_start, parent_span_id format |
| T-7 | AC-7 | integration | policy_decision events with rule_id, allow/deny, evidence; precedence, same-type coercion, missing→null, partial path→null, arrays→null |

Expected: all **RED** (`FAIL`).

## 5. [O] Dependencies & Risks

- **Depends on:** shared_kernel.utils.log_event() (9 fields, 4 types); config.yaml with version; specs/US-001.spec.md, specs/US-002.spec.md for spec_hash
- **Main risk:** OTLP lazy import failure; export blocks phase; redaction misses nested data >depth 10
- **Mitigation:** importlib.util.find_spec check; JSONL-only fallback on OTLP error; 5s timeout (2s conn + 3s read); unit test validates 9 fields preserved; depth-10 boundary + circular refs test; backward compat test for extended log_event signature

## 6. [O] Observation Notes

JSONL readable with jq; Correlation IDs propagate across phases; spec_hash = SHA256(full file bytes)[:12]; OTLP spans correlate via W3C traceparent.

## 7. [M] Exit Gate

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | User Story As-a/I-want/So-that | [x] |
| G2 | Explicit out-of-scope list | [x] |
| G3 | 7 verifiable ACs | [x] |
| G4 | Every AC has ≥1 test | [x] |
| G5 | Interface contracts complete | [x] |
| G6 | Total length ≤ 120 lines | [x] |
| G7 | No sections outside template | [x] |

If any gate fails, spec NOT sent to Goldfish Audit.

## 8. [M] Traceability

us_id: US-001; spec_version: 0.1.0; created_by: 01-sdd-spec-writer; created_at: 2025-12-04; status: certified; goldfish_audit: specs/US-001-observability.audit.38.md; drift_report: specs/US-001-observability.drift.1.md