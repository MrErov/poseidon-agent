---
audit: drift-control
version: 0.1.0
spec_id: US-050
spec_version_audited: 0.1.2
goldfish_audit: specs/US-050-human-decision-commands.audit.3.md
drift_round: 1
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
audited_at: 2026-12-26
audited_by: 05-drift-control
---

# DRIFT CONTROL: US-050 — Audited Human-Decision Commands (`approve` & `observe`)

## 1. Gate Check

| Check | Value | Status |
|-------|-------|--------|
| `spec.status` | `observed` | PASS |
| `goldfish_audit` file | `specs/US-050-human-decision-commands.audit.3.md` | PASS |
| Audit `effective_verdict` | `audited` | PASS |
| Section 6 non-empty (`observed`) | Present + `specs/US-050-human-decision-commands.observation.md` | PASS |
| Code scope declared | 10 files (`write_scope` matches `git status` / `git diff --stat`) | PASS |

## 2. Code Scope

Base: `HEAD` (`c87f11d`) vs working tree (10 files, exact match with spec `write_scope`; zero out-of-scope files modified):

- `src/poseidon/human_decisions.py` (new, 297 lines)
- `src/poseidon/main.py` (modified, +302 lines)
- `templates/observation-report.template.md` (new, 19 lines)
- `docs/harness-contract.md` (modified, +13/-1 lines)
- `docs/usage.md` (modified, +4 lines)
- `docs/es/usage.md` (modified, +4 lines)
- `docs/pt/usage.md` (modified, +4 lines)
- `docs/context/cli.md` (modified, +11/-10 lines)
- `skills/poseidon-harness-driver/SKILL.md` (modified, +1/-1 line)
- `tests/test_human_decisions.py` (new, 796 lines)

## 3. Forward Traceability (Spec → Code & Tests)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test ID & Function | Assertion Verified | Verdict |
|----|------------------------------|--------------------|--------------------|---------|
| AC-1 | `src/poseidon/human_decisions.py:126-165`, `src/poseidon/main.py:2624-2722` | T-1 (`test_t1_approve_transitions_audited_spec_plain_json_and_jsonl`) | Plain/JSON `exit 0`, empty `stderr`, 16-key canonical envelope, comment & frontmatter-key preservation, `SpecStateMachine` transition to `approved`, opt-in `human_approval` JSONL | `match` |
| AC-2 | `src/poseidon/human_decisions.py:168-297`, `src/poseidon/main.py:2725-2844` | T-2 (`test_t2_observe_verdicts_overwrite_frontmatter_status_and_jsonl`) | Normalized `approved`/`failed`/`blocked`, YAML frontmatter & headings matching template, `observed` transition only on `approved`, overwrite, refreshed `spec_status_entry`, opt-in `human_observation` JSONL | `match` |
| AC-3 | `src/poseidon/human_decisions.py:42-64,193-273`, `src/poseidon/main.py:2555-2621,2644-2698,2750-2819` | T-3 (`test_t3_validation_confinement_gates_symlinks_and_rollback`) | Control-char/blank args, confinement, static `exit 2` details, Click missing-option `exit 2`, wrong statuses (`illegal-transition`), missing audit (`gate-blocked`), symlinked `specs/`/target (`artifact-save-failed`), atomic rollback on `ArtifactSaveError` | `match` |
| AC-4 | `src/poseidon/human_decisions.py:1-24`, `src/poseidon/main.py:2643,2749` | T-4 (`test_t4_import_isolation_utf8_and_offline`) | Clean subprocess import isolation (no `core`/`litellm`/`opentelemetry`), `_configure_utf8_output()` called on both commands, zero `questionary`/socket/subprocess calls | `match` |
| AC-5 | `templates/observation-report.template.md:1-19`, `docs/harness-contract.md:72,152-164`, `skills/poseidon-harness-driver/SKILL.md:122`, `docs/{,es/,pt/}usage.md:69-71`, `docs/context/cli.md:1-50` | T-5 (`test_t5_template_and_documentation_contracts`) | Template keys/headings, harness contract 16-key/exit/error docs and old-note removal, `SKILL.md` §4 prohibition (`consumes_commands` unchanged), trilingual usage docs, `cli.md <= 5500` chars | `match` |

### 3.2 Interface Contracts (§3.1 & §3.2)

| Contract | Implementation (`file:line`) | Verdict |
|----------|------------------------------|---------|
| CLI signatures & pre-check order (`approve`, `observe`) | `src/poseidon/main.py:2587-2844` | `match` |
| `human_decisions.py` exports (`SCHEMA_VERSION`, `OBSERVE_VERDICTS`, `OBSERVE_ALLOWED_STATUSES`, `approve_spec`, `observe_spec`, `build_decision_payload`, `render_decision_json`) | `src/poseidon/human_decisions.py:26-40,67-297` | `match` |
| Canonical 16-key `schema_version: 1` JSON envelope & exit codes (`0`, `1`, `2`) | `src/poseidon/human_decisions.py:67-105`, `src/poseidon/main.py:2555-2584` | `match` |
| Atomic writes (`mkstemp` + `os.replace`), `os.lstat` symlink guards, rollback on `transition()` failure | `src/poseidon/human_decisions.py:108-123,193-273` | `match` |
| Best-effort JSONL provenance (`human_approval`, `human_observation`) | `src/poseidon/human_decisions.py:148-158,276-288` | `match` |

## 4. Backward Traceability (Code → Spec)

| File | Spec Anchor | Verdict |
|------|-------------|---------|
| `src/poseidon/human_decisions.py` | §3.1, §3.2, AC-1..AC-4 | `match` |
| `src/poseidon/main.py` | §3.1, §3.2, AC-1..AC-4 (`approve_command`, `observe_command`, `_emit_decision_error`, `_precheck_actor_and_text`) | `match` |
| `templates/observation-report.template.md` | AC-2, AC-5, §3.1 | `match` |
| `docs/harness-contract.md` | AC-5 | `match` |
| `docs/usage.md` | AC-5 | `match` |
| `docs/es/usage.md` | AC-5 | `match` |
| `docs/pt/usage.md` | AC-5 | `match` |
| `docs/context/cli.md` | AC-5, §5 | `match` |
| `skills/poseidon-harness-driver/SKILL.md` | AC-5 | `match` |

## 5. Test Traceability

| Test (`tests/test_human_decisions.py`) | Mapped AC | Status | Verdict |
|----------------------------------------|-----------|--------|---------|
| `test_t1_approve_transitions_audited_spec_plain_json_and_jsonl` | AC-1 (T-1) | active | `match` |
| `test_t2_observe_verdicts_overwrite_frontmatter_status_and_jsonl` | AC-2 (T-2) | active | `match` |
| `test_t3_validation_confinement_gates_symlinks_and_rollback` | AC-3 (T-3) | active | `match` |
| `test_t4_import_isolation_utf8_and_offline` | AC-4 (T-4) | active | `match` |
| `test_t5_template_and_documentation_contracts` | AC-5 (T-5) | active | `match` |

## 6. Observation Traceability (`status: observed`)

| Observation (§6) | Evidence (`specs/US-050-human-decision-commands.observation.md`) | Navigator Approved | Code Matches | Verdict |
|------------------|------------------------------------------------------------------|--------------------|--------------|---------|
| Zero-mock CLI smoke (`approve` `audited->approved`, `observe` `failed`/`approved`, `draft` `illegal-transition` exit `1`, outside-workspace exit `2`) | `verdict: approved`, `effective_verdict: approved`, `observed_by: Navigator`, `observed_at: 2026-12-26`; full suite 1970 passed, 21 skipped | yes | yes | `match` |

## 7. Findings

### 7.1 Blocking Findings (0)

| # | Category | Location | Finding |
|---|----------|----------|---------|

None.

## 8. Navigator Overrides (0)

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|

None.

## 9. Verdict

`B = 0`, `O = 0`, `A = B - O = 0` → **`no-drift`**.
