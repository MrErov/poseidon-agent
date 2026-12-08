# GOLDFISH AUDIT — US-006 Enriched Read-Only Status

- **Round:** 1
- **Verdict:** `changes-required`
- **Date:** 2026-12-08

## Summary

The spec follows the repository template (112 lines, six ACs and six tests) and preserves the read-only/offline goal. It needs sharper path-security and failure-mode contracts before TDD.

## Accepted findings

| ID | Severity | Finding | Required correction |
|----|----------|---------|---------------------|
| M-1 | blocker | `root` is not defined. | Define it as `get_working_dir()` resolved once; spec and report paths remain under that workspace. |
| M-2 | blocker | Absolute/traversal/symlink-escape `drift_report` behavior is undefined. | Never read before containment validation; reject absolute paths, `..` and resolved escapes as `invalid-path`; safe nonexistent paths are `missing-report`. |
| m-2 | major | Trace endpoint variable is not named. | Name `POSEIDON_OTLP_ENDPOINT` and `POSEIDON_OTLP_METRICS_ENDPOINT` explicitly. |
| m-3/m-4 | major | Malformed/unreadable spec and report outcomes are ambiguous. | Define unreadable spec (`unknown` status/drift, filename-based audits), malformed spec metadata (`pending`), and malformed/unreadable report (`unknown`). |
| m-5 | major | No-import test is not precise. | Require fresh-subprocess checks for forbidden `poseidon.core`, `litellm` and OTel imports plus patched socket/PhaseRunner in CLI integration. |
| m-1 | minor | Section 6 appears observed prematurely. | Mark N/A at spec time; no Phase-3 claim. |

## Rejected findings

- **Archived-audit discovery is not a blocker.** Counting `root/specs/<name>.audit.*.md` plus `root/.poseidon/archive/specs/<name>.audit.*.md` requires only filename globs in the new helper; no preexisting archive-listing API is necessary. The contract will state this explicitly.
- **The two frontmatter reads are intentional.** Existing `read_status()` preserves current status semantics; `read_frontmatter_fields()` is used only for `drift_report`/verdict metadata. No behavior is migrated.

## Required test refinements

T-2 must create both archive locations; T-3 must include absolute, traversal and symlink-escape cases; T-4 must assert all three named variables and secret absence; T-5 must specify fresh-subprocess import assertions; T-6 must assert the exact degraded values.
