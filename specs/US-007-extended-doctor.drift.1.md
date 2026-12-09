---
effective_verdict: no-drift
spec_id: US-007
spec_version_audited: 0.3.0
audit_path: specs/US-007-extended-doctor.audit.3.md
drift_round: 1
generated_at: 2026-12-08
generated_by: 05-drift-control
code_scope:
  type: files
  base_sha: d79e03b
  files:
    - src/poseidon/doctor.py
    - src/poseidon/main.py
    - tests/test_doctor_extended.py
    - tests/test_cli.py
    - docs/context/cli.md
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# DRIFT CONTROL REPORT: US-007 — Extended Offline Doctor

## 1. Gates and verdict

**no-drift** — B=0, O=0, A=0. Two independent passes reviewed the implementation. The first pass found B1 (the existing API-executor Doctor test depended on the optional `litellm` package); the Ultra pass found B2 (two additional legacy Doctor tests lacked the same mock). Both were fixed before certification, and the final Ultra pass re-verified **B=0**.

| Gate | Evidence | Result |
|------|----------|--------|
| G1-G3 | Spec was `implemented`; Goldfish audit.3 `effective_verdict: audited`; explicit scope approved | pass |
| G4 | 6/6 ACs traced forward | pass |
| G5 | 5/5 files in scope traced backward | pass |
| G6 | 27 new cases plus 8 existing Doctor regressions traced | pass |
| G7-G8 | No open findings; mechanical verdict | pass |
| G9-G12 | Metadata matches no-drift; report ≤250 lines; no code/test fixes by drift control | pass |

Validation supplied: **592 passed, 9 skipped**, `ruff check .` clean and `git diff --check` clean (only pre-existing CRLF notices). `config.yaml` remains excluded.

## 2. Forward traceability

| AC | Implementation and asserting tests | Verdict |
|----|------------------------------------|---------|
| AC-1 | `doctor_command` preserves skills/templates/config/hc/API-key rows, the readiness message and strict-only Hygiene failure; `extended_checks` rows are additive before Hygiene. The existing 8 Doctor CLI tests remain green; three API-executor tests now mock `find_spec` for hermeticity. | match |
| AC-2 | `_executor_checks` applies `expanduser`, `is_file` and `os.access(X_OK)` to nonempty overrides, reports the variable plus `not found`/`not executable`, never executes, and falls back to the injected `which`. T-2 covers all four paths. | match |
| AC-3 | `_api_check` uses only `find_spec("litellm")`; `_otel_checks` uses `importlib.metadata.distribution` for the two OTel distributions, treats `PackageNotFoundError` as failure and adds no rows for unused integrations. No dotted OTel discovery or import. T-3 covers the matrix and call list. | match |
| AC-4 | `_url_problem` validates both variables with `http|https`, hostname, exact `/v1/traces` or `/v1/metrics`, no query/fragment and optional port 1–65535; userinfo is accepted but details render only variable/reason. T-4 covers valid/invalid URLs and secret redaction at CLI level. | match |
| AC-5 | `_permission_checks` requires a readable/writable root and a readable `.meta-skills` when present, names paths on failure, and uses metadata only. T-5 covers missing root, non-writable root without file creation, and unreadable skills. | match |
| AC-6 | `doctor.py` imports stdlib only; no litellm/OTel/core/socket/subprocess usage. T-6 proves unchanged files, blocked socket/subprocess/PhaseRunner, and a fresh subprocess without `opentelemetry*`, `litellm` or `poseidon.core`. | match |

## 3. Interface and backward traceability

- `extended_checks(root, executors, environ, *, which)` returns `list[DoctorCheck]`; `DoctorCheck` carries `name`, `status` (`pass|info|fail`) and `detail`. `main.py` passes its current `shutil.which`, preserving existing mocks.
- Rendering remains in `main.py`; `fail` sets `all_ok=False`, `info` is non-fatal. No new CLI argument, event, state transition or phase behavior exists.
- `doctor.py` is a new production file justified by AC-2..AC-5 and §3.1. The scoped `main.py` hunk is justified by AC-1/§3.2: it moves the executor maps to the shared module, replaces the inline executor block with the validating helper, and appends the rows before Hygiene.
- Existing phases, gates, 15-field events, 12 event types, US-002 trace flush, US-005 metrics and the spec state machine are untouched.

## 4. Test traceability

| Plan | Cases | Coverage |
|------|------:|----------|
| T-1 | 8 existing | Doctor success/failure, missing skills/config, local executor success/failure, herdr requirement, strict/non-strict Hygiene; 3 API cases mock `find_spec` |
| T-2 | 4 | Existing executable override, missing, non-executable and injected PATH fallback |
| T-3 | 4 | LiteLLM probe matrix, both OTel integrations, missing distribution, unused integrations silent and probe call list |
| T-4 | 14 | Both variables, valid/invalid ports, paths, query/fragment, userinfo and CLI secret redaction |
| T-5 | 3 | Missing root, non-writable root without write probe, unreadable skills |
| T-6 | 2 | Files unchanged with blocked runtime services; fresh-subprocess import isolation |
| **Total** | **27 new + 8 existing** | **All match; no orphan/disabled cases** |

## 5. Non-blocking observations and certification

The Ultra reviewer recorded four non-blocking observations: the old inline executor block was replaced rather than duplicated (the same rows remain, now validated, before Hygiene); the ready test does not mock OTel distribution (no endpoint is set); Windows `os.access(X_OK)` follows `PATHEXT` rather than Unix execute bits (the spec mandates `os.access` consistently); and T-6 uses a synthetic `poseidon` package to avoid importing `PhaseRunner` (currently safe because `doctor.py` is stdlib-only). None contradicts an AC or requires a blocker.

No observation gate applies: the spec was `implemented`, not `observed`.

**B=0, O=0, A=B−O=0 → no-drift → certified.**

```yaml
us_id: US-007
drift_report: specs/US-007-extended-doctor.drift.1.md
verdict: no-drift
certified_by: 05-drift-control
certified_at: 2026-12-08
spec_version: 0.3.0
```
