---
phase: tdd
test_plan: "Execute US-030 T-1..T-7 tests-first - verifiable TDD evidence linked to the run manifest"
tests:
  - name: T-1 config evidence_mode template test_command and run signature validation
    path: tests/test_tdd_evidence.py
  - name: T-2 parse_test_command precedence blank and off-mode no-op
    path: tests/test_tdd_evidence.py
  - name: T-3 test path validation command execution evidence JSON and manifest link
    path: tests/test_tdd_evidence.py
  - name: T-4 non-off TDD verified warn enforce override and invalid contract behavior
    path: tests/test_tdd_evidence.py
  - name: T-5 CLI normal and API resume evidence modes overrides and exit codes
    path: tests/test_tdd_evidence.py
  - name: T-6 module isolation error hierarchy docs ADR and template updates
    path: tests/test_tdd_evidence.py
  - name: T-7 scope gate and TDD evidence ordering without false violations
    path: tests/test_tdd_evidence.py
passed: true
timestamp: "2026-12-21T01:32:13Z"
---
# TDD: US-030

## RED phase

- Tests written first (38 test cases covering T-1..T-7) before any production code
- Initial test run failed with `ImportError: cannot import name 'TestEvidenceError' from 'poseidon.exceptions'` and `poseidon.tdd_evidence` did not exist yet
- Test command `.venv\Scripts\python.exe -X utf8 -m pytest -q tests/test_tdd_evidence.py` could not collect tests; collection error prevented any assertions

## GREEN phase

- `src/poseidon/tdd_evidence.py` (new): frozen dataclass TestCommandResult; constants DEFAULT_TEST_TIMEOUT_SECONDS=300.0, MAX_OUTPUT_CHARS=8000, DEFAULT_OVERRIDE_REASON="unverified TDD"; parse_test_command, evidence_path_for_artifact, extract_test_paths, validate_test_paths, run_test_command, write_tdd_evidence
- `src/poseidon/exceptions.py`: added TestEvidenceError(PoseidonError)
- `src/poseidon/config_manager.py`: added evidence_mode to _TOP_LEVEL_KEYS and validation (off default when absent, warn or enforce; ConfigValidationError naming the key); create_default_config unchanged
- `src/poseidon/evidence.py`: build_run_manifest gained nullable tdd_evidence_path and tdd_evidence_hash (always emitted); structural, verification and historical_changes handle tdd_evidence while legacy manifests still verify cleanly
- `src/poseidon/core.py`: PhaseRunner.run gained trailing test_command and allow_unverified_tdd arguments and evidence_mode resolution (config > off). Only non-off tdd runs parse the command and validate override flags before snapshot or execution
- `src/poseidon/main.py`: added --test-command and --allow-unverified-tdd, forwarded to PhaseRunner.run in normal and API --resume paths
- templates/spec.template.md: added test_command: ""
- docs/context/cli.md, docs/context/config.md, docs/context/orchestrator.md, docs/context/artifacts.md and docs/adr/0001-phase-governed-execution.md updated for TDD evidence behavior
- tests/test_evidence_manifest.py: exact-field fixture updated only for the two intentional nullable manifest fields
- No new dependencies, no README/asset changes, snapshots.py untouched

## Verification

- `pytest -o addopts="" -q tests/test_tdd_evidence.py` -> 38 passed
- Full suite `pytest -o addopts="" -q --disable-warnings` -> 1515 passed, 11 skipped, 1 warning (existing baseline 1477 + 38 new)
- `python -m ruff check .` -> All checks passed!
- Spec status remains audited; Poseidon will apply the transition to implemented upon artifact validation. Working tree not committed.

✅ Spec state is left for Poseidon to transition upon artifact validation.