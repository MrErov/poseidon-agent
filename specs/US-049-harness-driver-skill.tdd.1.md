---
phase: tdd
test_plan: "Execute US-049 T-1..T-5 tests-first - harness driver skill and harness contract docs"
tests:
  - name: T-1 Skill file exists, is <=250 lines, pinned YAML frontmatter matches the 6 keys/exact values, and .meta-skills stays at 6 canonical files matching provision.SKILL_FILES
    path: tests/test_harness_driver_skill.py
  - name: T-2 SKILL.md matches live status/run_output schema-v1 envelopes, 19-key/6-key/4-key shapes, nested keys, enums, rules (0)-(5), catch-all, fail-closed nullability/parsing, Phase 3 human gate, and executor-failed diagnostics
    path: tests/test_harness_driver_skill.py
  - name: T-3 Security and governance invariants plus Navigator checkpoint reporting and no autonomous governance/override or observation approval
    path: tests/test_harness_driver_skill.py
  - name: T-4 Real CliRunner driver loop with stubbed LocalCLIDelegator verifies status, audit, run Phase 2, gate-blocked, approved implemented transition, executor-failed, and config-invalid parity
    path: tests/test_harness_driver_skill.py
  - name: T-5 Harness contract and trilingual usage/context docs reference the driver skill while budget, links, and docs sync tests pass
    path: tests/test_harness_driver_skill.py
passed: true
timestamp: "2026-12-26T03:20:00Z"
---

# TDD: US-049

## RED Phase

Created `tests/test_harness_driver_skill.py` covering T-1..T-5 before writing `skills/poseidon-harness-driver/SKILL.md` or updating documentation. Initial run of the new test file failed with `5 failed`, confirming strict RED for every planned test.

## GREEN Phase

- `skills/poseidon-harness-driver/SKILL.md`: added the repository-local, fail-closed schema-v1 harness driver skill (`130` lines, pinned 6-key YAML frontmatter with 8 `consumes_commands`), decision loop rules (0)-(5) plus catch-all, exact nullability/enum validation, human Navigator gate for Phase 3 and post-Phase-3 STOP, security/governance invariants, and structured Navigator checkpoints.
- Documentation: added `## Harness Driver Contract` to `docs/harness-contract.md`, linked the skill from trilingual `docs/{,es/,pt/}usage.md`, and recorded `US-049` in `docs/context/cli.md` within the `5500`-char budget.
- `.meta-skills/` remains the exact 6 canonical phase files; no runtime code, CLI contract, packaging, `CHANGELOG.md`, or out-of-scope files were modified.

## Verification

- `tests/test_harness_driver_skill.py`: `5 passed`.
- US-049 `test_command`: `263 passed, 1 skipped`.
- Full suite `pytest tests/`: `1953 passed, 21 skipped`.
- `ruff check .`: clean.
- `git diff --check`: clean.
- Real zero-mock smoke in temporary directories outside the repository: `status --json` (exit `0`, canonical 6-key envelope), `audit --help` (exit `0`) and disallowed flags `--context`/`--resume` (exit `2`), missing spec (exit `2`, `spec-not-found`), `config-invalid` (exit `2`), `run --phase 2 --json` on draft spec (exit `1`, `gate-blocked`), and real `poseidon audit --executor antigravity --model gemini-helium-medium --json` (exit `0`, `audited`, `next_action: "run:2"`, `requires_navigator_approval: true`) with post-run `status --json --spec` (`audit_evidence: "ok"`, `status: "audited"`).
