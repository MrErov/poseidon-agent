---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-015
spec_version: 0.2.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-13
status: certified
goldfish_audit: specs/US-015-security-doctor.audit.1.md
drift_report: specs/US-015-security-doctor.drift.1.md
---

# SPEC: `US-015` — Security Posture Doctor

## 1. [M] User Story

**As a** Poseidon operator reviewing the trust boundary before a run,
**I want** an opt-in `poseidon doctor --security` report of approval mode, policy enforcement, declared write scope, sandbox limits and credential-like environment variables,
**so that** I can see risky delegation honestly without Poseidon pretending to be a sandbox or exposing secrets.

**Bounded context:** `cli` (`doctor.py` and its `main.py` consumer; reference: `docs/context/cli.md`).

**Explicit out of scope:**
- Sandbox implementation/detection, system-call inspection or process confinement.
- Changing approvals, executors, policies, workspace roots or configuration schemas.
- Remediation, blocking risky configurations, new exit codes or treating `info` as readiness failure.
- Secret-value output, file secret scanning, arbitrary environment reporting or secret redaction.
- New network/subprocess/executable/filesystem probes, JSON output, TUI, agent loop or LLM security scoring.

## 2. [M] Acceptance Criteria

| ID | Given (context) | When (action) | Then (observable result) |
|----|-----------------|---------------|--------------------------|
| AC-1 | A ready workspace and `doctor --security` | The command runs | Security rows appear after extended checks and before Hygiene in §3.2 order, use only `pass`/`info`, leave exit readiness unchanged, and perform no network, subprocess, integration import or write |
| AC-2 | Configurations covering API, direct local, Herdr/OpenCode auto true/false and another Herdr agent | `security_checks` runs | It emits the exact role-sorted approval rows/statuses in §3.2; only Herdr/OpenCode auto true warns about `--auto` |
| AC-3 | An environment with matching/non-matching names, empty values and secret values | `security_checks` runs | Only non-empty matching names are reported sorted with the exact count/detail; no secret value appears; no matches is `pass` |
| AC-4 | Configs with no workspace export and with a non-none export root | `security_checks` runs | `Declared write scope` uses raw root/`none` text and `Sandbox boundary` states the exact §3.2 limitation; neither path is resolved or probed |
| AC-5 | Missing/`observe` and `enforce` policy modes | `security_checks` runs | It emits the exact advisory `info` or blocking-capable `pass` row without modifying policy behavior |
| AC-6 | `config=None`, `{}` and multiple roles | `security_checks` runs | `None` yields exactly the single config-info row; `{}` yields no-roles/default rows; valid rows follow §3.2 deterministic order |

## 3. [M] Interface Contracts

### 3.1 Input contract

```
poseidon doctor [--strict] [--security]
security_checks(config: Mapping[str, Any] | None,
    environ: Mapping[str, str], *, root: Path) -> list[DoctorCheck]
```

- `config` is validated data, `{}` for missing config or `None` for invalid config. `environ` is inspected by name; `root` is used only as `str(root)`. The function is pure: no probes, mutation, integration imports, subprocess, network or writes, and no `poseidon.core`/LiteLLM/OpenTelemetry imports.
- `main.py` calls it only with `--security`; existing no-flag behavior/output is unchanged. Rows go immediately after the existing US-007 `extended_checks` rows and before the existing Hygiene row. Existing readiness failures still apply; security rows never alter `all_ok`.

### 3.2 Output contract / side effects

- `None` returns exactly `Security configuration` / `info` / `Not evaluated: invalid config.yaml; see config.yaml row.` Otherwise rows are: `Executor approval: <role>` rows sorted lexicographically by role name (or one no-roles row), then `Policy enforcement`, `Declared write scope`, `Sandbox boundary`, `Credentials in environment`. Missing or `{}` `roles` means no roles; a non-mapping `roles` value is invalid config and reaches the CLI as `None`. No roles emits `Executor approval` / `info` / `No configured roles; API default has no local tool approvals.`
- Role executor is `runtime or executor or "api"`. Herdr agent is explicit `agent`, else the underlying role `executor` when `runtime="herdr"`, else `claude-code`; effective `auto_approve` merges defaults (true), top-level `herdr`, then role `herdr`. Approval details (`Role '<role>': ` prefix): API → `info`, `API executor; no local tool approval mode.`; direct local → `info`, `<executor> uses executor-native approvals; Poseidon adds no approval flags.`; Herdr/OpenCode auto true → `info`, `Herdr/OpenCode auto_approve=true adds --auto; permissions not explicitly denied are auto-approved.`; auto false → `pass`, `Herdr/OpenCode auto_approve=false; manual permission prompts remain.`; other Herdr agent → `info`, `Herdr/<agent> uses executor-native approvals; auto_approve only affects OpenCode.`
- `Policy enforcement`: missing/`observe` → `info`, `policy_mode=observe; policy denies are advisory and do not block runs.`; `enforce` → `pass`, `policy_mode=enforce; binding deny rules can block preflight/terminal runs.` Here `pass` reports an explicitly enforced posture, not a guarantee that no deny fires.
- `Declared write scope` → always `info`, `Executors inherit user write permissions; workspace root: <root>; extra export root: <raw workspace.root or none>.` `Sandbox boundary` → always `info`, `Poseidon is not a sandbox; executors inherit user permissions. External sandboxing is neither provided nor probed.`
- Credentials match uppercase name suffixes `_API_KEY`, `_TOKEN`, `_SECRET`, `_PASSWORD` only with non-empty values. None → `pass`, `No credential-like environment variables found.` Found → `info`, `<N> credential-like environment variable(s) present: <sorted original names comma-separated>; values are not rendered.` Values/URLs/environment dumps are never rendered.
- Every security row is `pass` or `info`, never `fail`. No state, config, policy or executor behavior changes.

## 4. [M] Test Plan (TDD seed)

| Test ID | Covered AC | Type | Short description |
|---------|------------|------|-------------------|
| T-1 | AC-2 | unit | Approval matrix: API, direct local, Herdr/OpenCode true/false and other agent; exact rows and role sorting |
| T-2 | AC-4,AC-5 | unit | Policy observe/enforce plus write-scope/sandbox rows; raw export root and no path probing |
| T-3 | AC-3 | unit | Credential suffixes, empty exclusion, deterministic names/count and secret non-disclosure |
| T-4 | AC-6 | unit | `None` single row, `{}` defaults/no-roles, full row order and no `fail` statuses |
| T-5 | AC-1,AC-2 | e2e | CLI with `--security` renders OpenCode auto warning and exits 0 in a ready workspace |
| T-6 | AC-1 | e2e | CLI without `--security` does not call `security_checks` and contains no security rows |
| T-7 | AC-6 | integration | Invalid config adds only `Security configuration` info while existing config failure exits 1 |
| T-8 | AC-1,AC-3 | integration | Offline/read-only isolation, no secret output, fresh-import isolation from core/LiteLLM/OTel |

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks

- **Depends on:** US-007 offline `DoctorCheck`/Doctor rendering and US-011 `policy_mode` semantics.
- **Main risk:** reporting a trust property Poseidon does not actually control, or leaking a secret through output.
- **Mitigation:** derive only from validated config/environment names, use explicit trust-boundary text, never probe external sandboxes and test value non-disclosure.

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
