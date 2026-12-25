---
drift_control: true
version: 0.1.0
spec_id: US-046
spec_version: 0.1.2
audit_ref: specs/US-046-bundled-skills-fallback-and-minimal-init.audit.3.md
observation_ref: specs/US-046-bundled-skills-fallback-and-minimal-init.observation.md
drift_round: 1
verdict: no-drift
effective_verdict: no-drift
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
certified_at: 2026-12-25
certified_by: 05-drift-control
---

# DRIFT CONTROL: US-046 — Bundled Skills Fallback and Minimal Init

## 1. Verdict

**`no-drift`** — `B = 0` blocking, `O = 0` overridden, `A = 0` unaddressed. Observation gate passed (`status: observed`, Navigator-approved). Poseidon applies the spec state transition to `certified`.

## 2. Gate & Code Scope

- **Gates:** `spec.status = observed`; `goldfish_audit` (`audit.3.md`) has `effective_verdict: audited` for `spec_version: 0.1.2`; Section 6 non-empty with `observation.md` (`effective_verdict: approved`, Navigator, 2026-12-25).
- **Code scope (`git diff --stat HEAD`, base `0c0718c`):** 26 files modified, matching `spec.write_scope` 1:1 (4 production files, 16 docs, 6 test files). Out-of-scope files (`src/poseidon/status.py`, `src/poseidon/doctor.py`, `CHANGELOG.md`, `provision` 8-item OpenCode contract) are untouched.

## 3. Forward Traceability (Spec → Code)

### 3.1 Acceptance Criteria

| AC | Implementation (`file:line`) | Test IDs / Functions | Verdict |
|----|------------------------------|----------------------|---------|
| AC-1 | `src/poseidon/provision.py:57-58,154-216`; `src/poseidon/core.py:1629-1772` | T-1 (`test_us046_t1_resolve_bundled_and_effective_allowlist`, `test_us046_t1_resolve_bundled_prefers_package_and_skips_symlink_to_checkout`, `test_us046_t1_resolve_effective_skill_local_bundled_and_fail_closed_symlinks`, `test_us046_t1_frozen_layout_resolve_bundled_skill_prefers_meipass`, `test_us046_t1_resolve_phase_file_falls_back_to_bundled_skills`, `test_us046_t1_resolve_phase_file_prefers_local_override_per_file`, `test_us046_t1_resolve_phase_file_local_symlink_fails_closed_for_alias_and_non_alias`, `test_us046_t1_gate_still_runs_before_cold_memory_when_bundle_unavailable`) | `match` |
| AC-2 | `src/poseidon/main.py:1415-1463,1542-1590` | T-2 (`test_us046_t2_doctor_unified_skill_resolution_matrix`, `test_doctor_command_reports_missing_meta_skills`, `test_us046_t2_status_effective_resolution_labels_symlinks_and_schema`, `test_t1_json_zero_one_and_many_specs_and_spec_filter`) | `match` |
| AC-3 | `src/poseidon/config_manager.py:643-668`; `src/poseidon/main.py:326-452` | T-3 (`test_us046_t3_create_minimal_config_and_cli_happy_path`, `test_us046_t3_minimal_init_custom_path_and_idempotent_specs`) | `match` |
| AC-4 | `src/poseidon/config_manager.py:652-659`; `src/poseidon/main.py:345-413` | T-4 (`test_us046_t4_minimal_init_fail_closed_guards_and_force_overwrite`) + existing interactive wizard tests untouched | `match` |
| AC-5 | `src/poseidon/main.py:358-452,1415-1463,1542-1590`; `src/poseidon/core.py:1629-1772` | T-5 (`test_us046_t5_minimal_onboarding_e2e_empty_workspace`, `test_us046_t5_runner_injects_bundled_spec_writer_in_empty_workspace`) | `match` |
| AC-6 | `README{,.es,.pt}.md`, `docs/{,es/,pt/}{installation,quickstart,usage}.md`, `docs/harness-contract.md`, `docs/context/{cli,config,orchestrator}.md` | T-6 (`test_us046_t6_docs_and_harness_contract_updated`) | `match` |

### 3.2 Interface Contracts (§3.1 & §3.2)

| Contract | Implementation (`file:line`) | Verdict |
|----------|------------------------------|---------|
| `resolve_bundled_skill` & `resolve_effective_skill` exports, allowlist, `os.lstat` non-symlink checks, `_read_canonical_skill` delegation | `src/poseidon/provision.py:57-58,154-216` | `match` |
| `PhaseRunner._resolve_phase_file` alias & non-alias resolution, fail-closed local symlinks, first-match canonical stop, gate-before-cold-memory fallback | `src/poseidon/core.py:1629-1772` | `match` |
| `MINIMAL_EXECUTORS` (5 executors) & `create_minimal_config` normalization, validation, exact 4-key payload matching `_DEFAULT_PHASE_ROLES` | `src/poseidon/config_manager.py:643-668` | `match` |
| `config init --minimal --executor` flag pairing, `os.lstat` pre-checks on `target` & `specs`, atomic `save_config`, zero `questionary` calls, exit `0`/`1` | `src/poseidon/main.py:326-452` | `match` |
| `doctor` `.meta-skills/` 6-canonical count (`M>0` fail-closed first, exact §3.2 strings for `L==6`, `0<L<6`, `L==0` empty/absent, `M>0`) | `src/poseidon/main.py:1542-1590` | `match` |
| `status` plain 1:1 labels (`ready`, `ready (bundled)`, `missing cold memory`) & `status --json` `schema_version: 1` `{id, label, ready}` | `src/poseidon/main.py:1415-1463` | `match` |

## 4. Backward Traceability (Code → Spec)

| File in Scope | Change Summary | Spec Anchor | Verdict |
|---------------|----------------|-------------|---------|
| `src/poseidon/provision.py` | Export `resolve_bundled_skill`, `resolve_effective_skill`; delegate `_read_canonical_skill` | §3.1, AC-1 | `match` |
| `src/poseidon/core.py` | Update `PhaseRunner._resolve_phase_file` for unified local-first + bundled fallback & symlink fail-closed | §3.1, AC-1 | `match` |
| `src/poseidon/config_manager.py` | Add `MINIMAL_EXECUTORS` and `create_minimal_config` | §3.1, AC-3 | `match` |
| `src/poseidon/main.py` | Add `--minimal`/`--executor` branch in `config_init`; update `status_command` & `doctor_command` | §3.1, §3.2, AC-2..4 | `match` |
| `docs/harness-contract.md` | Update `phases[].ready` contract for unified resolution & fail-closed symlinks | AC-6 | `match` |
| `README.md`, `README.es.md`, `README.pt.md` | Document `--minimal --executor` & bundled `.meta-skills/` fallback | AC-6 | `match` |
| `docs/{,es/,pt/}installation.md` | Reference `poseidon config init --minimal --executor <cli>` for local CLI install | AC-6 | `match` |
| `docs/{,es/,pt/}quickstart.md` | Update 3-step minimal onboarding & bundled `.meta-skills/` note | AC-6 | `match` |
| `docs/{,es/,pt/}usage.md` | Document bundled fallback & `--minimal --executor claude-code` example | AC-6 | `match` |
| `docs/context/{cli,config,orchestrator}.md` | Record `US-046` contracts and update `Last updated` | AC-6 | `match` |

## 5. Test Traceability

| Test File | Test Function (new or modified) | Mapped AC | Assertion Check | Verdict |
|-----------|---------------------------------|-----------|-----------------|---------|
| `tests/test_provision.py` | `test_us046_t1_resolve_bundled_and_effective_allowlist` | AC-1 | Asserts `__all__` and allowlist rejection | `match` |
| `tests/test_provision.py` | `test_us046_t1_resolve_bundled_prefers_package_and_skips_symlink_to_checkout` | AC-1 | Asserts pkg priority, symlink skip to checkout, `None` on both | `match` |
| `tests/test_provision.py` | `test_us046_t1_resolve_effective_skill_local_bundled_and_fail_closed_symlinks` | AC-1 | Asserts absent/empty/local/symlink/non-dir fail-closed | `match` |
| `tests/test_packaging.py` | `test_us046_t1_frozen_layout_resolve_bundled_skill_prefers_meipass` | AC-1 | Asserts `_MEIPASS` priority over checkout | `match` |
| `tests/test_core.py` | `test_missing_phase_stops_before_calling_litellm` (mod) | AC-1 | Patches bundle empty per §5; asserts `InputValidationError` | `match` |
| `tests/test_core.py` | `test_us046_t1_resolve_phase_file_falls_back_to_bundled_skills` | AC-1 | Asserts all 13 aliases, stems, `03`, `EGM` resolve bundled | `match` |
| `tests/test_core.py` | `test_us046_t1_resolve_phase_file_prefers_local_override_per_file` | AC-1 | Asserts per-file local override + bundled fallback | `match` |
| `tests/test_core.py` | `test_us046_t1_resolve_phase_file_local_symlink_fails_closed_for_alias_and_non_alias` | AC-1 | Asserts `InputValidationError` on alias/non-alias/dir symlinks | `match` |
| `tests/test_core.py` | `test_us046_t1_gate_still_runs_before_cold_memory_when_bundle_unavailable` | AC-1 | Asserts `GateError` before cold memory when bundle absent | `match` |
| `tests/test_core.py` | `test_us046_t5_runner_injects_bundled_spec_writer_in_empty_workspace` | AC-5 | Asserts bundled `01-sdd-spec-writer.md` in prompt & output | `match` |
| `tests/test_status.py` | `test_t1_json_zero_one_and_many_specs_and_spec_filter` (mod) | AC-2 | Patches bundle empty per §5; preserves schema assertions | `match` |
| `tests/test_status.py` | `test_us046_t2_status_effective_resolution_labels_symlinks_and_schema` | AC-2 | Asserts `schema_version: 1`, keys, `ready`, plain 1:1 labels | `match` |
| `tests/test_cli.py` | `test_cli_reports_missing_phase_in_red_error_flow` (mod) | AC-1 | Patches bundle empty per §5; preserves missing-phase check | `match` |
| `tests/test_cli.py` | `test_doctor_command_reports_missing_meta_skills` (mod) | AC-2 | Patches bundle empty per §5; asserts `(6 missing)` & exit `1` | `match` |
| `tests/test_cli.py` | `test_us046_t2_doctor_unified_skill_resolution_matrix` | AC-2 | Asserts all 5 §3.2 doctor `.meta-skills/` strings & exits | `match` |
| `tests/test_cli.py` | `test_us046_t5_minimal_onboarding_e2e_empty_workspace` | AC-5 | Asserts init → status --json → doctor → `PhaseRunner.run("1a")` | `match` |
| `tests/test_config_init.py` | `test_us046_t3_create_minimal_config_and_cli_happy_path` | AC-3 | Asserts 5 executors, 0 `questionary`, keys, `ConfigManager` | `match` |
| `tests/test_config_init.py` | `test_us046_t3_minimal_init_custom_path_and_idempotent_specs` | AC-3 | Asserts `--path` & idempotent `specs/` creation | `match` |
| `tests/test_config_init.py` | `test_us046_t4_minimal_init_fail_closed_guards_and_force_overwrite` | AC-4 | Asserts all negative flags/executors/conflicts & `--force` | `match` |
| `tests/test_config_init.py` | `test_us046_t6_docs_and_harness_contract_updated` | AC-6 | Asserts EN/ES/PT docs, `harness-contract.md`, context docs | `match` |

## 6. Observation Traceability (Phase 3 ODD)

| # | Observation (`observation.md` / §6) | Automated Coverage | Navigator Approved | Code Match |
|---|-------------------------------------|--------------------|--------------------|------------|
| 1 | `config init --minimal --executor claude-code` exits `0`, writes minimal `config.yaml` (no `herdr`/`model_routing`), creates `specs/` | `test_us046_t3_create_minimal_config_and_cli_happy_path`, `test_us046_t5_minimal_onboarding_e2e_empty_workspace` | Yes (2026-12-25) | `match` |
| 2 | `status --json` exits `0` (`schema_version: 1`, 6 phases `ready: true`) & plain `status` shows `ready (bundled)` | `test_us046_t2_status_effective_resolution_labels_symlinks_and_schema`, `test_us046_t5_minimal_onboarding_e2e_empty_workspace` | Yes (2026-12-25) | `match` |
| 3 | `doctor` exits `0` with `Using 6 bundled canonical skill(s)` and real `claude.EXE` | `test_us046_t2_doctor_unified_skill_resolution_matrix`, `test_us046_t5_minimal_onboarding_e2e_empty_workspace` | Yes (2026-12-25) | `match` |
| 4 | Negative `config init --minimal` without `--executor` exits `1` with stderr and `0` files written | `test_us046_t4_minimal_init_fail_closed_guards_and_force_overwrite` | Yes (2026-12-25) | `match` |

## 7. Findings

### 7.1 Blocking Findings (0)

None.

### 7.2 Non-Blocking Notes (0)

None.

## 8. Navigator Overrides

None.
