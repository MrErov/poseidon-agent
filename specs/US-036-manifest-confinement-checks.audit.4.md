---
audit: goldfish
version: 0.1.0
spec_id: US-036
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 4
findings_info: 3
audited_at: 2026-12-22
audited_by: 02-egm-goldfish-audit
audit_round: 4
---

# GOLDFISH AUDIT: US-036 — Manifest Path Confinement and Declarative Checks

## Verdict

**audited** — 0 blocking, 4 warning, 3 info.

## Blocking findings (0)

None.

## Warnings (4)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | CONTRADICTION | Frontmatter & §8 (`Traceability Metadata`) | Frontmatter records `status: implemented` and `goldfish_audit: specs/US-036-manifest-confinement-checks.audit.3.md`, whereas §8 records `status: draft` and `goldfish_audit: pending`. |
| W2 | CONTRADICTION | §4 (`Expected initial state`) vs §1 (Out of scope) & §3.1 | §4 states all tests start RED (`FAIL`), but T-4 verifies unchanged `evidence.hash_file` symlink behavior that §1 and §3.1 keep unmodified and T-6 includes existing passing regression suites. |
| W3 | GAP | Frontmatter (`test_command`) vs §2 (`AC-5`) & §4 (`T-6`) | Frontmatter `test_command` runs only `tests/test_evidence_manifest.py` and `tests/test_checks.py`, omitting `test_lens_evidence_signal.py`, `test_tdd_evidence.py`, and `ruff check .` required by AC-5 and T-6. |
| W4 | GAP | §4 (`T-1`, `T-2`) vs §2 (`AC-1`) | T-1 and T-2 omit explicit verification that `is_file()` is not called on unconfined targets and T-2 covers symlinks only for `spec_path` and `tdd_evidence_path`, whereas AC-1 covers all four fields and both `is_file()` and `hash_file()`. |

## Info (3)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | AMBIGUITY | §3.1 (`src/poseidon/checks.py`) | `_is_relative_posix` references `_DRIVE_PATTERN` without stating its regex (unlike `_DRIVE_RE` `^[A-Za-z]:` in `evidence.py`), leaving parity on slashless drive-relative strings such as `C:foo` unspecified. |
| I2 | HIDDEN_ASSUMPTION | §4 (`T-3`, `T-4`) vs `T-2` | T-2 specifies graceful skipping when the OS lacks symlink privilege, whereas T-3 and T-4 also depend on symlinks without stating equivalent privilege-skip behavior. |
| I3 | HIDDEN_ASSUMPTION | Frontmatter & `docs/context/shared_kernel.md`, `docs/context/cli.md` | Both referenced context documents already record US-036 as implemented (`2026-12-22`), indicating this Phase 1b audit is running after implementation rather than prior to code and test creation. |

## 8. Navigator overrides

None.

## Auditor's note

The acceptance criteria, interface contracts, and test mappings for manifest path confinement and `checks` hardening are internally coherent and testable with zero blocking defects. Warnings capture traceability metadata drift, test-command coverage scope, and minor test-seed coverage gaps.
