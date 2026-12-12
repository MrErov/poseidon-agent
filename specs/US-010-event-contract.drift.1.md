---
effective_verdict: no-drift
spec_id: US-010
spec_version_audited: 0.6.0
audit_path: specs/US-010-event-contract.audit.7.md
drift_round: 1
generated_at: 2026-12-12
generated_by: 05-drift-control
code_scope:
  type: files
  base_sha: 24e9cf8
  files:
    - src/poseidon/utils.py
    - tests/test_event_contract.py
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# DRIFT CONTROL REPORT: US-010 — Versioned Event Contract v1 for the JSONL Run Journal

## 1. Gates and verdict

**no-drift** — B=0, O=0, A=0. The audited spec v0.6.0 was traced forward to
the implementation and tests, and the production diff was traced backward to
the acceptance criteria. No unanchored change, missing behavior or orphan test
was found. The seven Goldfish warnings are non-blocking clarifications and do
not require an implementation change.

| Gate | Evidence | Result |
|------|----------|--------|
| G1-G3 | Spec was `implemented`; audit.7 `effective_verdict: audited`; explicit two-file scope declared from `24e9cf8` | pass |
| G4 | 7/7 ACs traced forward | pass |
| G5 | `log_event` and `validate_event` traced backward; pre-existing helpers untouched | pass |
| G6 | T-1..T-8 traced; no orphan, overloaded or disabled case | pass |
| G7-G8 | No blocking findings; mechanical verdict | pass |
| G9-G12 | Metadata matches no-drift; report ≤250 lines; no code/test fixes by drift control | pass |

Validation evidence: the focused US-010 suite is **23/23 green**; the full
suite is **655 passed, 9 skipped**; `ruff check .` is clean; `git diff --check`
reports no issues. The spec and audit artifacts are untracked, as expected
before certification.

## 2. Forward traceability

| AC | Implementation and asserting tests | Verdict |
|----|------------------------------------|---------|
| AC-1 | `log_event` merges the active context over per-call data (`utils.py:182-184`), so `executor` from context wins over `executor="spoof"`. The entry is assembled as `{**safe_data, timestamp, event, schema_version, event_id}` (`199-205`), so the generated `timestamp` wins over the spoofed value. `set_run_context` stores the eight keyword-only fields (`60-83`). T-1 asserts the flat object, numeric timestamp, `schema_version: 1`, canonical UUIDv4 `event_id`, `message_count`, context `executor`/`model`, all six correlation fields and no `payload` wrapper. | match |
| AC-2 | With no context, `log_event` still appends `timestamp`, `event`, `schema_version` and `event_id` (`199-205`); no correlation keys are injected. T-2 asserts the five required fields plus `phase: "0"`, absence of the six correlation fields, and `validate_event(...) is True`. | match |
| AC-3 | `validate_event` accepts any line whose `schema_version` is absent when `event` and `timestamp` are valid (`utils.py:154-159`), so legacy v0 lines pass. Unknown event types only need to be non-empty strings (`148-152`); unknown top-level fields are never inspected. `log_event` preserves `new_field` through `**safe_data`. T-3 covers valid v1, legacy v0, unknown event/field acceptance and top-level preservation. | match |
| AC-4 | `validate_event` (`utils.py:136-172`) returns `False` for invalid JSON (`143-145`), non-object JSON (`146-147`), empty/non-string `event` (`149-152`), non-numeric `timestamp` with `type(...) in (int, float)` so booleans are rejected (`154-156`), a present version that is not exactly integer `1` (`161-163`), and a non-canonical `event_id` (`165-172`). The UUID check requires version 4 and `str(parsed) == event_id`, rejecting uppercase and v1 UUIDs. T-4 is a 16-case parametrization covering every branch. | match |
| AC-5 | `_is_log_enabled` reads `POSEIDON_LOG_JSON` at call time (`utils.py:115-117`). With neither sink active, `log_event` returns before touching the filesystem (`186-193`); `_get_log_file` also returns `None` when logging is disabled (`125-126`). With an OTLP endpoint and context, `should_buffer` is true and the event is appended to the thread-local buffer (`187-191, 207-213`) while JSONL is skipped (`215-216`). T-5 asserts no file, no raise, and an OTLP-only buffer carrying `schema_version` and UUIDv4. | match |
| AC-6 | Redaction runs before the entry is assembled (`utils.py:195-198`). Generated fields are placed after `**safe_data` (`199-205`), so caller-supplied `schema_version=99` and `event_id="spoof"` cannot win. `redact_sensitive` recurses through dicts and lists (`239-334`) and replaces string values under the seven keys with `"[REDACTED]"`. T-6 asserts the generated reserved fields, all seven masked keys and nested `meta.token`. | match |
| AC-7 | OTLP buffer append is wrapped in its own `try/except` (`utils.py:207-213`) and JSONL append in another (`215-229`), after the buffer has been populated. A failure in either sink is swallowed and cannot prevent the other. T-7 patches `Path.open` to raise and then replaces the buffer with an exploding list, asserting the opposite sink remains intact both times. | match |

## 3. Interface and backward traceability

- `log_event(event_type: str, **data: Any) -> None` keeps its signature and
  best-effort, never-raising behavior (`utils.py:175-229`).
- `set_run_context` keeps the pre-existing keyword-only, eight-argument
  signature (`utils.py:60-70`); it is referenced by the spec but unchanged by
  this story.
- `validate_event(line: str) -> bool` is the only new public function
  (`utils.py:136-172`); it never raises and is exported through `__all__`
  (`931-934`).
- The production diff is exactly four hunks: the `uuid` import, the new
  `validate_event`, the `log_event` entry reorder plus two reserved fields
  (`198-205`), and the `__all__` export. `_ObservabilityState`, `_STATE`,
  `set_run_context`, `clear_run_context`, `flush_otlp_events`,
  `_is_log_enabled`, `_get_log_file` and `redact_sensitive` are pre-existing
  and untouched.
- The JSONL shape remains one flat JSON object per line at
  `.poseidon/logs/poseidon.log.jsonl`; legacy v0 lines remain valid, so the
  change is additive and backward compatible.

## 4. Test traceability

| Plan | Cases | Coverage |
|------|------:|----------|
| T-1 | 1 | Context merge, generated timestamp, UUIDv4, flat schema, six correlation fields, no payload |
| T-2 | 1 | No-context v1 line, absent correlation fields, validator acceptance |
| T-3 | 1 | Valid v1, legacy v0, unknown event type and unknown top-level field |
| T-4 | 16 | Invalid JSON, non-object, missing/invalid `event`, missing/non-numeric `timestamp`, six invalid `schema_version` values, missing/invalid/non-canonical `event_id` |
| T-5 | 1 | JSONL disabled produces no file/no raise; OTLP+context buffers only |
| T-6 | 1 | Reserved fields cannot be spoofed; seven redaction keys plus nested `meta.token` |
| T-7 | 1 | Patched JSONL failure leaves OTLP intact; exploding OTLP buffer leaves JSONL intact |
| T-8 | 1 | Two events produce unique UUIDv4 ids and both pass `validate_event` |
| **Total** | **23** | **All match; no orphan or disabled cases** |

## 5. Non-blocking observations and certification

O1: `validate_event` uses `type(value) is not int` rather than `isinstance`
for `schema_version` so that `True` is rejected; this is intentional and
required by AC-4.

O2: `phase` (base field) and `phase_id` (correlation field) remain independent.
When a run context is active and the caller omits `phase`, only `phase_id` is
present; the spec's precedence rules and AC-1 only require `phase_id` from the
context, so this is not drift.

O3: The seven Goldfish warnings are clarification-level; no contract or
observable behavior changes are required by them. The code matches the
audited v0.6.0 contract as written.

**B=0, O=0, A=B−O=0 → no-drift → certified.**

```yaml
us_id: US-010
drift_report: specs/US-010-event-contract.drift.1.md
verdict: no-drift
certified_by: 05-drift-control
certified_at: 2026-12-12
spec_version: 0.6.0
```
