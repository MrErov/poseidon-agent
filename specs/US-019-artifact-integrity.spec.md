---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-019
spec_version: 0.6.1
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: certified
goldfish_audit: specs/US-019-artifact-integrity.audit.4.md
drift_report: specs/US-019-artifact-integrity.drift.1.md
---

# SPEC: US-019 — Artifact integrity for the API executor

## 1. [M] User Story
As a Navigator running Poseidon phases with an API model, I want Poseidon to reject model responses that are not valid phase artifacts before writing them or advancing the spec state, so that a green phase means a real, parseable artifact with no silent corruption.

**Bounded context:** `core` (reference: `docs/context/cli.md`).

**Explicit out of scope:** phase 2 `implemented` gate; historical evidence hashes (F4); Lens checks/exit codes (F7/F8); changes to `artifacts.py` or to artifacts already written by local executors; retries, repair, LLM judges; journal format, OTel, policies, snapshots; new dependencies.

## 2. [M] Acceptance Criteria
AC-1 Validator: `validate_api_artifact(phase_kind, content)` is pure and follows exactly the algorithm in §3.1. Rejections, in order: `empty response`; `tool-call envelope`; `missing frontmatter`; `invalid frontmatter`; for `spec`, `missing status`, `spec status must be draft` or `invalid reset metadata`; for `goldfish`/`drift`, `missing verdict` or `invalid verdict: <value>`. Goldfish verdicts are `audited`/`rejected`; drift verdicts are `no-drift`/`drifted`/`drifted-accepted`; both case-insensitive. Spec `status` must be exactly `draft` and reset metadata exactly `pending` (case-sensitive). `audit_round`, findings counts and body content are explicitly not validated. Any other phase kind returns `None` without inspecting content (see §3.1, scope boundary).
AC-2 Phase 1a invalid: no spec is created and an existing spec is byte-identical; `status`, `goldfish_audit` and `drift_report` stay unchanged; the CLI exits 1 with `Error: artifact invalid: <detail>` on stderr; the US-012 manifest records `status: error`, `error_type: ArtifactValidationError`, `artifact_path: null`, `artifact_hash: null`. A valid 1a artifact is written with its own frontmatter, so the lifecycle resets to `status: draft`, `goldfish_audit: pending`, `drift_report: pending`; prior lifecycle metadata is not preserved.
AC-3 Phase 1b invalid: no audit file is written and the spec is byte-identical. A valid `audited` report saves at the audit path of §3.2 and sets `status: audited`, including on re-audit; a valid `rejected` report saves at that path, leaves the current status (`draft`, `audited` or `certified`) unchanged, and records the new `goldfish_audit` path. The effective verdict is the first key among `effective_verdict` and `verdict` whose value is a non-empty string after `.strip()`; if both are present and disagree, `effective_verdict` wins.
AC-4 Phase 4 invalid: no drift file is written and the spec is byte-identical. A valid `no-drift` or `drifted-accepted` report saves at the drift path of §3.2, sets `status: certified` and records `drift_report`; a valid `drifted` report saves at that same path, leaves the status unchanged and does not update `drift_report`.
AC-5 Compatibility: §3.2 fence stripping is applied before validation; `odd` and phase 2 behavior is unchanged; a valid fenced artifact still saves; the full suite stays green.

## 3. [M] Interface Contracts
### 3.1 Validator algorithm
`validate_api_artifact(phase_kind: str, content: str) -> None` in `src/poseidon/artifact_contract.py`; raises `ArtifactValidationError(PoseidonError)` whose message is the detail only. Steps, in order:
1. `trimmed = content.strip()`; if empty, raise `empty response`.
2. Frontmatter detection on `trimmed`: present iff line 1 is exactly `---` and a later line is exactly `---`; the YAML body is the text between them.
3. If no frontmatter: try `json.loads(trimmed)`; then, if that did not detect an envelope, try `json.loads(line.strip())` for each non-empty line of `trimmed.splitlines()` in order. A parse that yields a JSON object containing the key `tool` raises `tool-call envelope`; parses yielding non-objects or objects without `tool` are ignored; parse errors are ignored. If no envelope is detected, raise `missing frontmatter`. Multi-line pretty JSON is caught by the whole-content parse; JSON embedded inside a larger line is not an envelope. When frontmatter exists this scan never runs, so a valid body containing a `tool` JSON object is never inspected.
4. If frontmatter exists: parse the YAML body with safe-load; a YAML error or a result that is not a mapping raises `invalid frontmatter`.
5. Phase `spec`: missing or non-string `status` raises `missing status`; a string other than exactly `draft` raises `spec status must be draft`. Then `goldfish_audit` and `drift_report`: a missing key, a non-string value, or any value other than exactly `pending` raises `invalid reset metadata`.
6. Phase `goldfish`/`drift`: select the effective verdict per AC-3; none raises `missing verdict`; a value outside the allowed set raises `invalid verdict: <value>` with the raw value verbatim.
7. Any other `phase_kind` returns `None` at step 0 without inspecting content. This is a deliberate scope boundary, not silent trust: this spec defines contracts only for `spec`, `goldfish` and `drift`; `odd`, `tdd` and `context` artifacts keep their existing handling, and phase 2 evidence gating belongs to US-020.

### 3.2 Save path and fence stripping
Artifact paths under `specs/`: spec = `<name>.spec.md`; audit = `<name>.audit.<N>.md`; drift = `<name>.drift.<N>.md`, where `<name>` is the spec filename without `.spec.md` and `N` is 1 plus the count of existing sibling files matching the same `audit.*`/`drift.*` pattern. The same formula applies whether a drift verdict is `drifted` or `no-drift`. Save sequence: compute the path; trim the response; strip one outer fence; validate; only then create parent directories and write. On validation failure nothing is created or modified, no audit/drift path is recorded and no transition is attempted. Fence stripping: with `T = response.strip()`, if `T` matches `^```(?:markdown|md)?\s*\n(.*?)\n```\s*$` (DOTALL, case-insensitive) the saved/validated content is group 1; otherwise it is the response unchanged. Only an empty, `markdown` or `md` info string is recognized: ```yaml, ```markdown content and any other info string are not stripped, nested or multiple fences are not interpreted, and such responses normally fail with `missing frontmatter`. This is intentional: the executor contract requests plain Markdown or a plain markdown fence.

### 3.3 State semantics
"Certified" means `status: certified` plus `drift_report: <path>`; "audited" means `status: audited` plus `goldfish_audit: <path>`. A rejected audit or a drifted report is a valid artifact but not a certification: it leaves the status unchanged and, for audits, records the new report path. An audited report sets `status: audited` regardless of the current status; this restates existing re-audit behavior as a contract and adds no new transition rule.

### 3.4 CLI and evidence
Errors surface as `Error: artifact invalid: <empty response|tool-call envelope|missing frontmatter|invalid frontmatter|missing status|spec status must be draft|invalid reset metadata|missing verdict|invalid verdict: <value>>` on stderr, exit 1; success output, channels and exit codes are unchanged. Empty or whitespace-only API responses are already rejected before the save path by the execution engine's existing `CompletionError` contract (unchanged here); the validator's `empty response` rule applies whenever empty content reaches the save path, and the remaining details surface from the CLI as above. On validation failure the existing end-of-run manifest write still happens with the fields of AC-2; `artifact_path` and `artifact_hash` are nullable per the US-012 contract, and this spec adds no manifest fields or journal events.

## 4. [M] Test Plan (TDD seed)
T-1 (AC-1): unit table for every detail; valid spec/audited/rejected/no-drift/drifted artifacts; verdict precedence with empty/non-string `effective_verdict`; case rules; missing vs non-`pending` reset keys; tool-call on line 2, pretty-printed JSON, non-object JSON and JSON without `tool`; valid body containing a `tool` object is not scanned; `odd`/`2` pass-through; explicit non-validation of `audit_round`/findings/body.
T-2 (AC-2, AC-5): 1a integration with tool-call, missing-frontmatter, `status: audited`, wrong/missing reset metadata and fenced-valid responses: no file or existing file byte-identical, exact stderr, exit 1, manifest error fields, valid fence saves and resets lifecycle; empty content at the save path raises `artifact invalid: empty response`, while an empty API response keeps the existing `CompletionError` contract with no file written.
T-3 (AC-3): 1b integration: invalid missing-verdict and tool-call responses write no audit; valid `audited` transitions, including re-audit; valid `rejected` leaves the current status unchanged and records the new path; `effective_verdict` wins on disagreement.
T-4 (AC-4): drift integration: invalid verdict writes no file; valid `drifted` saves at the numbered drift path, leaves status unchanged without `drift_report`; valid `no-drift`/`drifted-accepted` certifies and records the path.
T-5 (AC-5): `odd` and phase 2 unchanged; fence stripping accepts empty/`md`/`markdown` info strings and rejects ```yaml or ```markdown content; purity is enforced by code review (no I/O in the validator module) and by T-2/T-3/T-4 no-write assertions.

**Expected initial state:** all **RED** (`FAIL`).

## 5. [O] Dependencies and Risks
Depends on the existing frontmatter/YAML helpers, `PoseidonError`, the US-012 nullable manifest fields and the current save/metadata order. Risk: `tests/test_core.py` has 1a/1b cases with plain Markdown that encode the old permissive behavior; Phase 2 updates those fixtures to minimal valid frontmatter (including reset metadata) while preserving their behavioral intent: memory isolation, audit numbering, prompt order and limit assertions stay intact. No change to `artifacts.py` or local-executor adoption.

## 7. [M] Exit Gate
- [x] G1 Section 1 has As-a/I-want/So-that format
- [x] G2 Out-of-scope list is non-empty
- [x] G3 3–7 acceptance criteria, all testable
- [x] G4 Every AC has ≥1 test in Section 4
- [x] G5 Section 3 complete with all required literal strings
- [x] G6 Total file ≤ 120 lines
- [x] G7 No sections added or reordered
- [x] G8 Section 8 metadata fully filled

## 8. [M] Traceability Metadata
us_id: US-019
spec_version: 0.6.1
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: audited
goldfish_audit: specs/US-019-artifact-integrity.audit.4.md
drift_report: pending
