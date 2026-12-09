---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-007
spec_version: 0.3.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-08
status: certified
goldfish_audit: specs/US-007-extended-doctor.audit.3.md
drift_report: specs/US-007-extended-doctor.drift.1.md
---

# SPEC: US-007 — Extended Offline Doctor

## 1. [M] User Story

**As a** Poseidón user preparing a workspace,
**I want** Doctor to detect broken executor overrides, missing runtime packages, malformed OTLP endpoints and workspace permission problems,
**so that** I can fix configuration before paying for a failed phase, without Doctor calling a model or network service.

**Bounded context:** cli (`docs/context/cli.md`); touchpoint: shared_kernel environment semantics.

**Explicit out of scope:**
- Model completions, provider validation, network/TCP/HTTP probes, subprocess/version checks, or token usage.
- Changes to phases/gates/executors, existing API-key warning semantics, auto-fixes, writes, or new CLI arguments.
- Printing credentials/full endpoints, importing LiteLLM/OpenTelemetry, or live Prometheus/Grafana checks.

---

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | Existing Doctor workspaces | `poseidon doctor [--strict]` runs | Current skills/templates/config/hc/CLI/API-key/hygiene rows, exit behavior and strict-only-hygiene failure remain; extended rows are additive. |
| AC-2 | A configured local executor has `POSEIDON_*_BIN` | its binary is checked | A nonempty override must be an existing file with `os.access(X_OK)`; missing/non-executable overrides fail with the variable name and reason. Without an override, existing `shutil.which` behavior remains. |
| AC-3 | API or OTLP integrations are enabled | dependencies are checked | API uses only `find_spec("litellm")`; traces/metrics use `importlib.metadata.distribution` for `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-http` (never dotted OTel `find_spec`). Missing packages fail; unused integrations add no rows. |
| AC-4 | `POSEIDON_OTLP_ENDPOINT` or `POSEIDON_OTLP_METRICS_ENDPOINT` is nonempty | its URL is checked locally | Require `http|https`, hostname and exact `/v1/traces` or `/v1/metrics` path, no query/fragment. Port is optional but, when present, must be 1–65535. Userinfo is allowed but URL/host/userinfo/secrets are never rendered; invalid values fail with variable/reason only. |
| AC-5 | A workspace is inspected | permissions are checked | One row requires a readable root and `os.access(root, W_OK)`, plus readable `.meta-skills` when present; failures name the path but no write/executable probe is performed. |
| AC-6 | Any workspace | extended checks run | No writes, network, subprocess, model/OTel imports or `PhaseRunner` creation; Doctor remains on-demand and phase behavior/cost is unchanged. |

---

## 3. [M] Interface Contracts

### 3.1 Input contract

- `poseidon doctor` signature is unchanged. New helper: `extended_checks(root, executors, environ, *, which: Callable[[str], str | None]) -> list[DoctorCheck]`; `main.py` passes its current `shutil.which` at call time so existing mocks keep working.
- `DoctorCheck`: `name: str`, `status: Literal["pass", "info", "fail"]`, `detail: str`; every `fail` sets the existing `all_ok=False`, `info` is non-fatal.
- Binary names/env vars reuse existing `_LOCAL_EXECUTORS`, `_LOCAL_EXECUTOR_BINARIES` and `_LOCAL_EXECUTOR_ENV_VARS`; paths use `expanduser`, never execute.
- `root = get_working_dir()`; only filesystem metadata, `os.access`, LiteLLM `find_spec`, OTel distribution metadata, URL parsing and environment values are used. `PackageNotFoundError` means a missing required distribution; no dotted OTel discovery or import is allowed.

### 3.2 Output contract / side effects

- Rendering stays in `main.py`: pass/info/fail map to existing green/dim/red styles. Each new row has a stable name and actionable detail with no secret material.
- No files/events are written, no SDK/model imported and no network/subprocess side effects. Existing checks and final readiness message remain in their current order; extended rows append before Hygiene.

---

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-1 | integration | Existing Doctor success/failure and strict hygiene behavior remain unchanged. |
| T-2 | AC-2 | unit/integration | Override present/missing/non-executable/PATH fallback with exact errors and no execution. |
| T-3 | AC-3 | unit | LiteLLM probe and OTel distribution matrix; missing packages fail, unused integrations are silent and no dotted OTel probe occurs. |
| T-4 | AC-4 | unit/integration | Both variables; optional/boundary/invalid ports, valid userinfo, exact paths and complete secret redaction. |
| T-5 | AC-5 | unit/integration | Root/skills permission matrix; no write probe and failing rows affect exit. |
| T-6 | AC-6 | integration | Files unchanged; blocked socket/subprocess/model/OTel/PhaseRunner; fresh subprocess has no `opentelemetry*`/`litellm`/`poseidon.core` modules after checks. |

**Expected initial state:** all **RED** (`FAIL`).

---

## 5. [O] Dependencies and Risks

- **Depends on:** current Doctor table, executor maps, US-002/US-005 package/endpoint semantics and `ConfigManager` roles.
- **Main risk:** false confidence from metadata-only checks, Windows executable-bit semantics, or secret disclosure.
- **Mitigation:** report these as preflight checks only, use `os.access` consistently, never execute/import integrations, and render no endpoint values.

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

- us_id: US-007 · spec_version: 0.3.0 · created_by: 01-sdd-spec-writer · created_at: 2026-12-08 · status: certified · goldfish_audit: specs/US-007-extended-doctor.audit.3.md · drift_report: specs/US-007-extended-doctor.drift.1.md
