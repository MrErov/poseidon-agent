---
effective_verdict: no-drift
spec_id: US-004
spec_version_audited: 0.1.0
audit_path: specs/US-004-icm-workspace.audit.15.md
drift_round: 1
generated_at: 2026-12-06
generated_by: 05-drift-control
code_scope:
  type: files
  files:
    - src/poseidon/workspace.py
    - src/poseidon/config_manager.py
    - src/poseidon/main.py
    - src/poseidon/core.py
    - tests/test_workspace.py
  base_sha: e25ba4f9d282f38efc2644d6cabcacade02be2f0
---

# DRIFT CONTROL REPORT: US-004 — ICM Workspace Export + Obsidian Mirror

## 1. Gate Status

| Gate | Criterion | Status |
|------|-----------|--------|
| G1 | Spec status ∈ {implemented, observed} | ✅ implemented |
| G2 | Audit effective_verdict: audited | ✅ audited (audit.15.md; B1–B3 overridden) |
| G3 | Code scope declared and Navigator-approved | ✅ 5 files; base=e25ba4f |
| G4 | Every AC in §2 appears in forward traceability | ✅ 7/7 ACs traced |
| G5 | Every production file appears in backward traceability | ✅ 4/4 production files traced |
| G6 | Every test appears in test traceability | ✅ 148/148 tests traced |
| G7 | Every finding has category, location, one-sentence body | ✅ 0 findings |
| G8 | Verdict computed mechanically from §6 and §7 counts | ✅ B=0, O=0, A=0 |
| G9 | Spec metadata updated per verdict table | ✅ status=certified; drift_report set |
| G10 | No file outside specs/ and spec metadata modified | ✅ |
| G11 | Report body ≤ 250 lines | ✅ |
| G12 | No fix proposed, no code modified, no test modified | ✅ |

## 2. Forward Check: Spec → Code

### 2.1 Acceptance Criteria Traceability

| AC | Implementation (file:line) | Test Group | Test Assertion Matches AC | Verdict |
|----|----------------------------|------------|---------------------------|---------|
| AC-1 | workspace.py:112-163 `WorkspaceConfig.normalize`; config_manager.py:437-480 workspace validation; main.py:800-806 loader | 20 tests (T-1 + config/CLI hardening) | Defaults, enum/type/unknown-key rejection, raw-relative rejection, repo_root equality/ancestor/descendant overlap, allowed outside root, CLI exit 1 | match |
| AC-2 | workspace.py:303-361 scaffold generators; 813-856 `init`; 858-895 scaffold-once/collision state | 17 tests (T-2) | Exact AGENTS/CONTEXT/index content, code-point sort, percent-encoding, scaffold-once vs regenerated, root/collision failures, byte-identical second run | match |
| AC-3 | workspace.py:254-296 `_read_manifest`; 897-975 `export`; 977-1040 collision/unowned; 1042-1169 copy/index/stale/manifest | 31 tests (T-3) | Five-glob destination set, exact manifest, stale cases, unowned/force scope, canonical immutability, deterministic re-export | match |
| AC-4 | workspace.py:370-469 link rewrite; 471-592 token/relations; 682-702 section apply; 704-752 audit_path | 24 tests (T-4) | Mapped/unmapped diagnostics, relpath/percent-encoding, exact stems, frontmatter value-only rewrite, no spec forward links, Relations boundaries | match |
| AC-5 | workspace.py:594-680 Obsidian relations; 777-796 wikilink scan; 1360-1389 wikilink validation | 9 tests (T-5) | Path-qualified links, alias omission, `#` omission, no `../`, same edges as ICM, ambiguity, body links preserved | match |
| AC-6 | workspace.py:1171-1221 `check`; 1223-1288 BFS; 1290-1389 link/audit/wikilink validation | 26 tests (T-6/T-7) | Artifact set, non-traversal of Relations, orphan/depth detection, root/io/broken diagnostics, no writes | match |
| AC-7 | workspace.py:225-252 root-safe atomic write; 1391-1412 auto hook; core.py:319-333 phase hook; main.py:809-889 CLI | 21 tests (T-8/T-9/T-10) | Zero-token/network, six phase kinds, export-only, failure logging/no-op/stderr, path safety, POSIX diagnostics | match |

**Summary:** All 7 ACs have implementation anchors and asserting tests for their observable results. No CODE_DRIFT or CONTRACT_DRIFT.

### 2.2 Interface Contract Traceability

| Contract Element | Implementation | Test Coverage | Verdict |
|------------------|----------------|---------------|---------|
| `workspace` defaults and validation (none/icm/obsidian, absolute/~/overlap) | config_manager.py:437-480; workspace.py:120-163 | AC-1 group | match |
| `workspace init\|export [--force]\|check`, exit 0/1, `export: none` no-op | main.py:809-889 | AC-1/AC-3/AC-7 groups | match |
| Manifest exactly `{version, export, files}`, sorted keys, no timestamp | workspace.py:254-296, 1158-1169 | AC-3 group | match |
| Diagnostics: stdout success line; stderr `skip/unowned/collision/orphan/depth/root/unmapped/omitted/broken/io` with POSIX paths and 1-based lines | workspace.py:1223-1389; main.py:856-895 | AC-4/AC-6 groups | match |
| Drift `audit_path` rewritten to workspace-relative value; other frontmatter bytes preserved | workspace.py:704-752 | AC-4 group (incl. quoted/indented key) | match |
| Auto-export after artifact/metadata, all six phase kinds, export only | core.py:319-333; workspace.py:1391-1412 | AC-7 group | match |
| Atomic writes confined to resolved root; traversal/symlink/permission failures exit 1 | workspace.py:225-252 | AC-7 group | match |

### 2.3 Scope Notes

- `src/poseidon/main.py`, `src/poseidon/core.py` and `src/poseidon/config_manager.py` also contain hygiene/tooling changes (clean/doctor/audit retention/round limits). Those hunks are outside US-004 and are not traced here; only the workspace config, CLI and auto-hook regions listed above are in scope.
- `src/poseidon/hygiene.py`, `tests/test_hygiene.py`, `tests/test_cli.py` and `tests/test_core.py` are hygiene-only and out of scope. `docs/context/config.md` documents the B3 contract and is supporting documentation, not production code.
- Pre-report TDD hardening corrected three literal-contract defects before this report: POSIX normalization of orphan/depth/io diagnostics, explicit per-glob source sorting, and value-only `audit_path` rewriting. The certified tree includes their regression tests.

## 3. Backward Check: Code → Spec

| Production File | Spec Anchor | Justification |
|-----------------|-------------|---------------|
| src/poseidon/workspace.py | §2 AC-1..AC-7; §3.1 input; §3.2 output/side effects/diagnostics | Single dedicated module for config normalization, scaffold, export, link rewriting, manifest, check and auto hook; every public/private helper serves a traced AC (the one-line `_extract_context_tokens` is a test seam for T-4) |
| src/poseidon/config_manager.py | §2 AC-1; §3.1 input | `workspace` top-level validation: enum, boolean, string, required/absolute/~/overlap, unknown keys |
| src/poseidon/main.py | §2 AC-1/AC-3/AC-7; §3.2 diagnostics/exit codes | `workspace` command actions, success line, diagnostics, PoseidonError/ConfigError → exit 1; hygiene commands excluded |
| src/poseidon/core.py | §2 AC-7; §3.2 auto-export side effect | Hook after artifact save and `_update_spec_metadata`, for all six phase kinds |

**Summary:** All four production files have explicit spec anchors. No UNJUSTIFIED code or SPEC_DRIFT.

## 4. Test Traceability

| AC | Tests | Classification |
|----|-------|----------------|
| AC-1 (20) | test_config_absent_yaml_returns_empty_dict, test_config_without_workspace_normalizes_to_none, test_workspace_present_without_export_defaults_to_none, test_workspace_absent_auto_defaults_to_false, test_root_required_when_export_not_none, test_raw_relative_root_rejected_before_expansion, test_auto_true_with_export_none_rejected, test_unknown_keys_under_workspace_rejected, test_repo_root_is_cwd_no_parent_search, test_root_overlap_rejection_equal, test_root_overlap_rejection_ancestor, test_root_overlap_rejection_descendant, test_root_outside_repo_allowed, test_no_workspace_behavior_unchanged, test_config_manager_workspace_empty_is_valid, test_config_manager_auto_true_without_export_rejected, test_config_manager_rejects_relative_workspace_root, test_config_manager_rejects_workspace_root_inside_repo, test_config_manager_accepts_workspace_root_outside_repo, test_workspace_cli_invalid_config_exits_1 | match |
| AC-2 (17) | test_init_creates_root_and_scaffold, test_init_exact_context_sentences, test_init_index_heading_and_line_format, test_init_unicode_codepoint_index_sort, test_init_scaffold_once_never_overwrites, test_init_index_always_regenerated, test_init_zero_match_glob_yields_heading_only, test_init_templates_absent_not_error, test_init_missing_root_creates_it, test_init_root_exists_as_file_aborts, test_init_file_vs_directory_collision, test_init_byte_identical_skip_behavior, test_init_differing_files_kept_and_reported, test_init_second_run_byte_identical, test_init_no_writes_outside_root, test_init_scaffold_file_directory_collision, test_workspace_cli_reports_differing_scaffold | match |
| AC-3 (31) | test_export_only_five_globs_mirrored, test_export_templates_absent_only_affects_export, test_export_deterministic_sorted_expansion, test_export_destination_collision_aborts, test_export_exact_manifest_schema, test_export_manifest_includes_scaffold_once_and_generated_index, test_export_malformed_manifest_aborts, test_export_full_destination_set_before_writes, test_export_canonical_hashes_unchanged, test_export_stale_missing_on_disk_dropped, test_export_stale_symlink_not_followed, test_export_stale_symlink_target_outside_globs_not_exported, test_export_stale_symlink_at_destination_aborts, test_export_stale_entries_never_in_new_manifest, test_export_before_init_creates_scaffold, test_export_source_docs_context_context_collision, test_export_no_manifest_first_run, test_export_unowned_regular_file_aborts, test_export_unowned_directory_aborts_even_with_force, test_export_unowned_symlink_aborts_even_with_force, test_export_unowned_outside_root_aborts_even_with_force, test_export_known_workspace_paths_not_unowned, test_export_unrelated_user_files_ignored, test_export_manifest_invalid_schema_message_prefix, test_export_manifest_unsupported_version_message_prefix, test_export_force_overwrites_only_unowned_regular_files, test_export_unchanged_sources_byte_identical_reexport, test_export_manifest_extra_key_aborts, test_export_folder_file_collision_aborts_before_writes, test_export_unowned_symlink_inside_root_aborts_even_with_force, test_workspace_cli_collision_exits_1 | match |
| AC-4 (24) | test_export_icm_mapped_vs_unmapped_links, test_export_icm_unmapped_link_replaced_by_label, test_export_icm_posixpath_relpath_rewrite, test_export_icm_audit_path_rewrite, test_export_icm_audit_path_not_in_globs_left_verbatim, test_export_icm_exact_stem_derivation, test_export_icm_bounded_context_token_parsing, test_export_icm_wrapped_continuation_line_skipped, test_export_icm_nested_context_path_non_match, test_export_icm_empty_label_unchanged, test_export_icm_missing_target_omitted_reported, test_export_icm_no_spec_forward_links, test_export_icm_urls_anchors_code_untouched, test_export_icm_frontmatter_byte_identical_except_audit_path, test_export_icm_audit_path_preserves_key_formatting, test_export_icm_relations_append_replace_boundaries, test_export_icm_multiple_relations_heading_aborts, test_export_icm_no_wikilinks, test_export_icm_frontmatter_links_not_rewritten, test_export_icm_unmapped_reports_line_number, test_export_icm_omitted_reports_line_number, test_export_icm_relations_omitted_reports_line_number, test_export_icm_audit_path_unmapped_reports_line_number, test_workspace_cli_reports_diagnostics_on_stderr | match |
| AC-5 (9) | test_export_obsidian_path_qualified_wikilinks, test_export_obsidian_alias_omitted_for_pipe_brackets, test_export_obsidian_hash_omits_entire_wikilink, test_export_obsidian_no_dotdot_in_wikilinks, test_export_obsidian_same_edges_as_icm, test_export_obsidian_index_ambiguous, test_export_obsidian_unqualified_full_filename_unique, test_export_obsidian_body_relative_links_preserved, test_export_obsidian_works_without_dot_obsidian | match |
| AC-6 (26) | test_check_validates_markdown_links, test_check_validates_wikilinks_path_qualified, test_check_validates_wikilinks_unqualified_unique, test_check_wikilink_hash_literal_not_anchor, test_check_ignores_urls_anchors_images_code, test_check_supports_special_chars_in_links, test_check_broken_reports_exact_stderr_format, test_check_validates_drift_audit_path, test_check_artifact_set_exact_four_globs, test_check_non_md_files_ignored, test_check_excludes_templates_tools, test_check_support_readmes_reachable_not_artifacts, test_check_empty_folder_valid, test_check_relations_validated_not_traversed, test_check_bfs_scaffold_index_only, test_check_icm_relative_link_validation, test_check_obsidian_wikilink_validation, test_check_missing_non_directory_root, test_check_depth_1_context, test_check_depth_2_index, test_check_depth_3_artifact, test_check_reachability_le_3, test_check_orphan_definition, test_check_relations_not_traversed, test_check_reports_depth_over_3, test_check_no_writes | match |
| AC-7 (21) | test_init_zero_token_network, test_export_zero_token_network, test_check_zero_token_network, test_export_none_noop, test_auto_triggers_for_all_six_phase_kinds, test_auto_triggers_for_context_tdd_no_artifact, test_auto_runs_export_only_not_check, test_auto_triggers_on_rejected_audit, test_auto_failure_logs_event, test_auto_failure_jsonl_noop_no_network, test_auto_failure_stderr_fallback, test_auto_failure_phase_result_unchanged, test_write_path_traversal_blocked, test_write_symlink_escape_blocked, test_write_atomic_temp_replace, test_write_poseidon_error_exit_1, test_write_windows_wsl_posix_normalization, test_atomic_write_rejects_path_outside_root, test_atomic_write_wraps_oserror, test_workspace_cli_success_and_export_none, test_auto_export_runs_after_goldfish_metadata_update | match |

**Summary:** All 148 tests map to exactly one primary AC and assert its behavior. No unconditional skips; platform-conditional tests (symlink privileges, case-sensitive filesystem) execute on POSIX. No ORPHAN, OVERLOADED, or DISABLED tests. No TEST_DRIFT.

## 5. Observation Traceability (§6)

Not applicable — spec status is `implemented`, not `observed`. Phase 3 was not executed for this story.

## 6. Findings Summary

| Category | Blocking | Overridden | Unaddressed |
|----------|----------|------------|-------------|
| SPEC_DRIFT | 0 | 0 | 0 |
| CODE_DRIFT | 0 | 0 | 0 |
| TEST_DRIFT | 0 | 0 | 0 |
| CONTRACT_DRIFT | 0 | 0 | 0 |
| OBSERVATION_DRIFT | 0 | 0 | 0 |
| **Total** | **0** | **0** | **0** |

## 7. Navigator Overrides

None for drift. The audit overrides for B1–B3 (audit.15.md §8) are Phase 1 decisions and do not create residual drift findings.

## 8. Verdict

**B = 0** blocking findings, **O = 0** overridden, **A = 0** unaddressed.

| Condition | Verdict | New Spec Status |
|-----------|---------|-----------------|
| B = 0 | **no-drift** | **certified** |

The implemented code matches the audited spec. No drift detected.

---

## Certification

```yaml
us_id: US-004
drift_report: 'specs/US-004-icm-workspace.drift.1.md'
verdict: no-drift
certified_by: 05-drift-control
certified_at: 2026-12-06
spec_version: 0.1.0
```
