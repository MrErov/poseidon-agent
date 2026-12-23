---
audit: goldfish
version: 0.1.0
spec_id: US-035
spec_version_audited: 0.1.0
verdict: audited
effective_verdict: audited
findings_blocking: 0
findings_warning: 9
findings_info: 6
audited_at: 2026-12-22
audited_by: 02-egm-goldfish-audit
audit_round: 1
---

# GOLDFISH AUDIT: US-035 — SpecStateMachine hardening

## Verdict

**audited** — 0 blocking, 9 warning, 6 info.

## Blocking findings (0)

None.

## Warnings (9)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| W1 | AMBIGUITY | AC-2 / §3.1 `_set_frontmatter_field` bullet 2 | The spec does not say whether a quote character opens a quoted value only when it is the first non-space character of the value, or anywhere in it; the two readings split `title: don't # note` differently. |
| W2 | AMBIGUITY | AC-2 / §3.1 `_set_frontmatter_field` bullet 3 | The spec does not say whether a missing top-level key is still appended when `only_if` is set (the key is absent, so `only_if` cannot match). |
| W3 | AMBIGUITY | AC-2 Then | The spec does not say whether replacing a quoted value (e.g. `status: "draft"`) keeps the original quoting or writes the new value unquoted. |
| W4 | HIDDEN_ASSUMPTION | AC-3 / §3.1 `validate_gate`, `_display_path` | The spec relies on `get_working_dir()` but never names its module, what it means, or how it is imported, and T-5 needs that to monkeypatch it; the context doc's Dependencies section does not list it either. |
| W5 | HIDDEN_ASSUMPTION | AC-1 / §3.2 `_atomic_write` | On POSIX, `tempfile.mkstemp` creates the temp file with mode 0600 and `os.replace` gives that mode to `path`; the spec does not say whether the original file's permissions must be kept. |
| W6 | GAP | T-6 vs AC-4 Then | No test in Section 4 covers the AC-4 rule that `report_field == "drift_report"` leaves `drift_report` untouched. |
| W7 | UNTESTABLE | AC-5 / T-6 | "Documents the hardened write, frontmatter update, `get_working_dir()`, and re-audit reset" and "reflects US-035" do not name the terms a test should look for in the new content; only the terms that must be preserved are named. |
| W8 | GAP | AC-5 vs frontmatter `test_command` / §4 | `ruff check .` and `tests/test_audit_evidence_gate.py`, both required by AC-5, are not run by `test_command` and are not covered by any test in Section 4. |
| W9 | GAP | AC-5 regression list | AC-2 and AC-4 change shared `transition`/`_set_frontmatter_field` behavior, but the regression set leaves out the existing transition tests (the context doc's Commands section names `tests/test_core.py`). |

## Info (6)

| # | Category | Location | Finding |
|---|----------|----------|---------|
| I1 | AMBIGUITY | AC-2 Then `^[field][ \t]*:` | Read as a regex, `[field]` is a character class that matches one of the letters f, i, e, l, d, which conflicts with `re.escape(field)` in §3.1. |
| I2 | AMBIGUITY | AC-2 vs §3.1 bullet 2 | AC-2 names the `\"` escape while §3.1 names `\\` escapes; handling only `\"` and handling every backslash escape give different results for `"a \\" # c`. |
| I3 | GAP | §3.2 `_atomic_write` vs T-2 | The §3.2 rule to close `fd` when `os.fdopen` fails has no test in Section 4. |
| I4 | AMBIGUITY | AC-4 Given | The example status `certified` is not in the context doc's vocabulary, which lists DRAFT/AUDITED/APPROVED/IMPLEMENTED/OBSERVED in `VALID_TRANSITIONS`. |
| I5 | AMBIGUITY | AC-4 When vs §3.2 | AC-4 fixes `report_field="goldfish_audit"`, but §3.2 resets `drift_report` for any `report_field != "drift_report"`, including `None`; AC-4 does not state what should happen in that case. |
| I6 | HIDDEN_ASSUMPTION | AC-3 | The spec does not say how a relative `spec_path` is resolved when `get_working_dir()` differs from `Path.cwd()`, given that the status read opens the path against the cwd while the evidence check uses the working-dir root. |

## 8. Navigator overrides

| # | Overrides finding | Navigator | Date | Justification | Scope |
|---|-------------------|-----------|------|---------------|-------|

None.

## Auditor's note

The parser semantics in AC-2 (W1–W3) are the main source of untested variation that Phase 2 is likely to hit.
