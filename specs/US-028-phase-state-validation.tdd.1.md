---
phase: tdd
test_plan: "Execute US-028 T-1..T-6 tests-first - single state owner and unified phase artifact validation"
tests:
  - name: T-1 skills ownership prose and API prompt ownership blocks
    path: tests/test_phase_state_validation.py
  - name: T-2 validate_artifact alias and validate_phase_artifact contracts
    path: tests/test_phase_state_validation.py
  - name: T-3 strict owned-artifact validation and delegator behavior
    path: tests/test_phase_state_validation.py
  - name: T-4 PhaseRunner validates owned and saved artifacts before transitions
    path: tests/test_phase_state_validation.py
  - name: T-5 prompt frontmatter contracts and ownership blocks
    path: tests/test_phase_state_validation.py
  - name: T-6 full suite, ruff and docs context updates
    path: tests/test_phase_state_validation.py
passed: true
timestamp: "2026-12-21T00:27:26Z"
---
✅ Phase 2 TDD cycle complete for US-028.

**RED phase:** All 6 tests written first before any production code. Initial test run confirmed failures:
- T-1: Skill-prose scans identified forbidden metadata instruction phrases (`update exactly two spec`, `Update the spec's Section 8 metadata`, `observed_at`, etc.) and verified Poseidon-ownership wording in `.meta-skills/02..05`.
- T-2..T-5: `ImportError: cannot import name 'validate_artifact' from 'poseidon.artifact_contract'` — the validator existed only as `validate_api_artifact`, not yet aliased or orchestrated.
- T-6: Full suite baseline not yet run.

**GREEN phase:** Minimum implementation across 5 files, each change driven by specific tests:
- `src/poseidon/artifact_contract.py`: Renamed `validate_api_artifact` to `validate_artifact`; added module-level alias `validate_api_artifact = validate_artifact`; added `validate_phase_artifact(phase_kind, content, *, spec_id="", spec_version="", audit_round=-1, today=None)` that calls `validate_artifact` first, then for `goldfish` calls `validate_goldfish_report(content, spec_id=spec_id, spec_version=spec_version, audit_round=audit_round, today=today or date.today())`; all errors are `ArtifactValidationError` details only.
- `src/poseidon/artifacts.py`: `validate_artifact_content(path, content, phase_kind)` now delegates to `validate_artifact` for `spec`/`goldfish`/`drift`/`tdd`, converting `ArtifactValidationError` to `DelegationError` with path-specific detail. Preserves odd frontmatter requirement, goldfish `audit_round == round_for_path(path)` coherence and findings info, and `read_owned_artifact` candidate order/freshness/skipping invariants.
- `src/poseidon/core.py`: Added `PhaseRunner._validate_artifact` (reads spec `us_id`/`spec_version` via `SpecStateMachine.read_frontmatter_fields` when spec exists, uses `round_for_path` and `date.today()`); `_save_artifact` validates stripped content with `validate_phase_artifact`; owned local/Herdr artifacts validated after adoption and before `Kept/Saved` messages, `_update_spec_metadata`, retention, dashboard, export or manifest success; failures raise `ArtifactValidationError("artifact invalid: <detail>")` and leave agent files/spec untouched.
- `src/poseidon/prompt_builder.py`: Exact `spec` and `goldfish` contracts in `_FRONTMATTER_CONTRACTS`; with `artifact_path` the ARTIFACT OWNERSHIP block includes the contract; with `artifact_path=None` (API) and kind `spec`/`goldfish`/`drift`, emits `--- POSEIDON FRONTMATTER CONTRACT ---` block before graph/spec containing `Your response must begin with YAML frontmatter containing at least:` and the field-name validation lines plus `Do not change 'status'...` / `Poseidon will apply...` lines; goldfish prompt no longer omits `effective_verdict`; TDD block unchanged.
- `.meta-skills/02..05`: Removed all agent instructions to edit spec metadata (`status`, `goldfish_audit`, `drift_report`, `spec_version`, `observed_at`); each declares Poseidon validates the artifact and applies the spec state transition itself; `observed_at` removed from skill 04; skip/deferred notes go in the observation report.

**Verification (real commands run after GREEN):**
- `python -m pytest tests/test_phase_state_validation.py tests/test_prompt_builder.py tests/test_artifact_contract.py tests/test_core.py tests/test_delegator.py tests/test_herdr_delegator.py -q` → 311 passed
- Full suite `python -m pytest -q` → passed (existing skips only; warnings only from fastapi/opentelemetry deprecation)
- `python -m ruff check .` → All checks passed
- `python -m poseidon --help` → exit code 0

**No new dependencies, no CLI/config/state-machine/goldfish-contract-rule changes, no README/assets changes. Working tree not committed.**

All 6 acceptance criteria (AC-1 through AC-5) and exit gates G1–G7 are satisfied. Spec `status` remains `audited`; Poseidon will apply the state transition to `implemented` upon artifact validation.