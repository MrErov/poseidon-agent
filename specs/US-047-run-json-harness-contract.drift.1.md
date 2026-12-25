---
drift_control: true
version: 0.1.0
spec_id: US-047
spec_version_checked: 0.1.3
audit_reference: specs/US-047-run-json-harness-contract.audit.4.md
observation_reference: specs/US-047-run-json-harness-contract.observation.md
drift_round: 1
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
checked_at: 2026-12-25
checked_by: 05-drift-control
---

# DRIFT REPORT: US-047 — `poseidon run --json` harness contract

## 1. Gate Check & Verdict

- **Spec status at load:** `observed` (valid ∈ `{implemented, observed}`)
- **Goldfish audit:** `specs/US-047-run-json-harness-contract.audit.4.md` (`effective_verdict: audited`)
- **Section 6 observations:** Non-empty, Navigator-approved (`specs/US-047-run-json-harness-contract.observation.md`)
- **Counts:** Blocking `B = 0`, Overridden `O = 0`, Unaddressed `A = 0`
- **Verdict:** **`no-drift`**

## 2. Code Scope

Derived from spec `write_scope` and verified against `git status --short` / `git diff --stat HEAD` (base `1095126`; zero files modified outside declared scope; `src/poseidon/status.py`, `README*.md`, and `CHANGELOG.md` untouched):

- Production (3): `src/poseidon/run_output.py` (new, 237 lines), `src/poseidon/core.py` (+20/-1), `src/poseidon/main.py` (+366/-3)
- Documentation (6): `docs/harness-contract.md`, `docs/usage.md`, `docs/es/usage.md`, `docs/pt/usage.md`, `docs/context/cli.md`, `docs/context/orchestrator.md`
- Tests (1): `tests/test_run_json.py` (new, 1026 lines, 12 test functions)

## 3. Forward Traceability (Spec → Code)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test(s) | Verdict |
|----|------------------------------|---------|---------|
| AC-1 | `src/poseidon/main.py:1037-1067,1254-1347`; `src/poseidon/run_output.py:34-36,235-237` | `test_t1_precheck_invalid_arguments_and_zero_questionary`, `test_t1_stdout_pure_json_and_rich_markdown_routed_to_stderr`, `test_t1_local_cli_and_herdr_normal_route_output_to_stderr` | `match` |
| AC-2 | `src/poseidon/run_output.py:61-83,166-232`; `src/poseidon/core.py:347-359,1301-1346`; `src/poseidon/main.py:1178-1193,1344-1378,1452-1495` | `test_t2_phase_alias_custom_phase_and_phase_0_defaults`, `test_t2_goldfish_audited_rejected_effective_verdict_and_round_limit`, `test_t2_phase_2_tdd_phase_3_odd_and_phase_4_drift_verdicts`, `test_t2_valid_api_and_herdr_resume_json` | `match` |
| AC-3 | `src/poseidon/run_output.py:140-163`; `src/poseidon/core.py:208-229,347-359`; `src/poseidon/main.py:1219-1304,1338-1450` | `test_t3_pre_execution_and_pre_run_context_errors`, `test_t3_herdr_resume_and_in_run_errors_classification` | `match` |
| AC-4 | `src/poseidon/run_output.py:38-46,86-163`; `src/poseidon/main.py:1414-1418` | `test_t4_sanitization_static_details_and_zero_leakage` | `match` |
| AC-5 | `src/poseidon/main.py:1046-1169`; `src/poseidon/run_output.py:16-30` (`status.py` untouched) | `test_t5_run_output_import_isolation` | `match` |
| AC-6 | `docs/harness-contract.md:106-150`; `docs/{,es/,pt/}usage.md:33`; `docs/context/cli.md:15,43,48`; `docs/context/orchestrator.md:20,38` | `test_t6_docs_harness_contract_usage_and_context_updated` | `match` |

### 3.2 Interface Contracts (§3.1 & §3.2)

| Contract | Implementation (`file:line`) | Verdict |
|----------|------------------------------|---------|
| CLI `--json` strict pre-check order & `stderr_console` routing | `src/poseidon/main.py:1254-1347,1414-1418` | `match` |
| `PhaseRunner.run` reset, pre-`run_context` checks, `finally` `last_run_result`, `_last_verdict` | `src/poseidon/core.py:139-140,208-229,347-359,1301-1346` | `match` |
| `herdr --resume` (Phase `1b` guard, `classify_run_error`, measured duration) | `src/poseidon/main.py:1338-1378,1414-1449` | `match` |
| `run_output.py` exports, `classify_run_error` 11-code matrix, 19-key canonical JSON | `src/poseidon/run_output.py:32-237` | `match` |

## 4. Backward Traceability (Code → Spec)

| File in Scope | Spec Anchor | Verdict |
|---------------|-------------|---------|
| `src/poseidon/run_output.py` | §3.1, §3.2, AC-1..AC-5 (`confined_relative_posix`, `_non_negative_int`, `_non_negative_float` trivially inferable helpers) | `justified` |
| `src/poseidon/core.py` | §3.1 (`PhaseRunner.run`, `_update_spec_metadata`), AC-2, AC-3 | `justified` |
| `src/poseidon/main.py` | §3.1 (`poseidon run --json`, `herdr --resume`), §3.2, AC-1..AC-5 | `justified` |
| `docs/harness-contract.md` | AC-6 | `justified` |
| `docs/usage.md` | AC-6 | `justified` |
| `docs/es/usage.md` | AC-6 | `justified` |
| `docs/pt/usage.md` | AC-6 | `justified` |
| `docs/context/cli.md` | AC-6 | `justified` |
| `docs/context/orchestrator.md` | AC-6 | `justified` |

## 5. Test Traceability (`tests/test_run_json.py`)

| Test Function | Mapped AC | Assertion Check | Verdict |
|---------------|-----------|-----------------|---------|
| `test_t1_precheck_invalid_arguments_and_zero_questionary` | AC-1 | Asserts exit `2`, empty `stderr`, canonical JSON, zero `load_dotenv`/`questionary` | `match` |
| `test_t1_stdout_pure_json_and_rich_markdown_routed_to_stderr` | AC-1 | Asserts canonical JSON on `stdout`, Rich/Goldfish notices on `stderr` | `match` |
| `test_t1_local_cli_and_herdr_normal_route_output_to_stderr` | AC-1 | Asserts local CLI/Herdr Markdown on `stderr` and `herdr.console.stderr is True` | `match` |
| `test_t2_phase_alias_custom_phase_and_phase_0_defaults` | AC-2 | Asserts alias/custom parity, Phase 0 spec-less defaults, Phase 1a saved spec | `match` |
| `test_t2_goldfish_audited_rejected_effective_verdict_and_round_limit` | AC-2 | Asserts `rejected`/round-3 blockers, `effective_verdict` precedence, `spec_status_entry` parity | `match` |
| `test_t2_phase_2_tdd_phase_3_odd_and_phase_4_drift_verdicts` | AC-2 | Asserts Phase 2 (+`tdd_evidence`), Phase 3 `approved`, Phase 4 all 4 verdicts | `match` |
| `test_t2_valid_api_and_herdr_resume_json` | AC-2 | Asserts API `--resume` and `herdr --resume` fields + `stderr` Markdown | `match` |
| `test_t3_pre_execution_and_pre_run_context_errors` | AC-3 | Asserts `config-invalid`, pre-`run_context` errors, `spec: null`, native Click exit `2` | `match` |
| `test_t3_herdr_resume_and_in_run_errors_classification` | AC-3 | Asserts full error matrix, `herdr.resume` exceptions, gate-before-cold-memory, `last_run_result` reset & usage | `match` |
| `test_t4_sanitization_static_details_and_zero_leakage` | AC-4 | Asserts ANSI/URL/secret scrubbing, 500-char cap, `sanitize_usage`, static `executor-failed` | `match` |
| `test_t5_run_output_import_isolation` | AC-5 | Subprocess check verifies `run_output` avoids `core`/`litellm`/`opentelemetry` | `match` |
| `test_t6_docs_harness_contract_usage_and_context_updated` | AC-6 | Asserts `harness-contract.md`, trilingual `usage.md`, `docs/context/{cli,orchestrator}.md` tokens | `match` |

## 6. Observation Traceability (ODD)

| Observation (§6 / `observation.md`) | Covered by Test | Matches Current Code | Navigator Approved | Verdict |
|--------------------------------------|-----------------|----------------------|--------------------|---------|
| Negative real CLI cases 1–4 (missing `--phase`, `-i`, invalid `--executor`, broken `config.yaml`) → exit `2`, empty `stderr`, 19-key JSON | T-1, T-3, T-4 | Yes (`main.py:1254-1304`) | Yes (2026-12-25) | `match` |
| Real `GateError` (Phase 2 on `draft`) → exit `1`, `gate-blocked`, real `run_id`; Phase `1b --resume` → exit `1`, `invalid-input`, `run_id: null`, `0.0s` | T-3 | Yes (`main.py:1340-1449`, `core.py:224-228`) | Yes (2026-12-25) | `match` |
| Real positive `poseidon run --phase 0 --executor antigravity --model gemini-helium-medium --json` → exit `0`, 19-key canonical JSON, Rich/Markdown on `stderr` | T-1, T-2 | Yes (`main.py:1309-1495`) | Yes (2026-12-25) | `match` |

## 7. Findings

### 7.1 Blocking Findings (0)

None.

### 7.2 Non-Blocking Notes (0)

None.

## 8. Navigator Overrides

None.
