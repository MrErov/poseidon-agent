---
template: spec
version: 0.1.0
phase: 1
consumed_by: [01-sdd-spec-writer, 02-egm-goldfish-audit, 03-tdd-cycle, 05-drift-control]
estimated_tokens_to_fill: 2000-4000
max_lines: 120
us_id: US-018
spec_version: 0.5.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: certified
goldfish_audit: specs/US-018-poseidon-lens.audit.4.md
drift_report: specs/US-018-poseidon-lens.drift.1.md
---

# SPEC: US-018 - Poseidon Lens

## 1. [M] User Story
As a Poseidon operator auditing an agent run, I want a read-only view of the run journal that reconstructs a recorded run (replay) and follows new events live, together with its evidence manifest and checks sidecar results, so that I can see exactly what happened without giving the viewer any write or execution authority.

Out of scope: --json/machine formats; file export; TUI/Textual/desktop/gateway/daemon; journal write/truncate/rotate; filters by phase/date/severity/text; search/grep/tail -f/watchers; websockets/HTTP; notifications; new crypto verification/signatures/hash chains; change US-010/011/012/013 contracts; auto-fix artifacts; LLM judges; network/subprocess/Git/config changes.

## 2. [M] Acceptance Criteria
AC-1 Replay: given journal with valid/invalid events from multiple runs, `replay RUN_ID` prints header, run events in file order with exact format and footer `events=N skipped=M`, zero writes.
AC-2 Live: `live` follows journal tail by default; `--from-start` replays from beginning; `--count N` exits 0 after N events; `--run` filters exact equality; read-only.
AC-3 Evidence: replay verifies US-012 manifest against displayed events, emits `EVIDENCE ok|invalid|missing` with exact detail, never alters exit code.
AC-4 Checks: with usable manifest and sibling sidecar, replay evaluates US-013, emits `FAIL` per failed check and exact summary; missing sidecar/unusable manifest/invalid sidecar produce `missing|skipped|invalid`.
AC-5 CLI: actions, flags, arity, channels and exit codes are exact; missing journal, unknown run, wrong arity and negative count fail with the contracted `lens: <detail>` strings; unknown options exit 2.
AC-6 Isolation: replay/live offline read-only; no core/LiteLLM/OTel/network/subprocess/Git/LLM; no file creation/modification; existing commands/tests unchanged.

## 3. [M] Interface Contracts
### 3.1 CLI surface
`poseidon lens replay RUN_ID` (exactly one RUN_ID; wrong arity is `lens: invalid arguments`, exit 1); `poseidon lens live [--run RUN_ID] [--from-start] [--count N]` (flags live-only; unknown options exit 2 with Typer's usage message on stderr). Errors to stderr as `lens: <detail>`, exit 1; success to stdout, exit 0.

### 3.2 Journal reading
Single source: `.poseidon/logs/poseidon.log.jsonl` under working dir. Never created/truncated/rotated/written. Missing journal -> `lens: journal missing`, exit 1. Each line validated via `validate_event` (US-010). `skipped` counts every line that is not a displayed event: invalid JSON, invalid event, missing `run_id` or `run_id` different from RUN_ID; a legacy v0 line has no `run_id` and can never be displayed for an explicit RUN_ID. `run not found` is emitted iff the displayed-event count is zero. Replay streams the file line by line and keeps only displayed events. The live loop calls module-private `_tail_once(path, offset, run_id)`, which reads complete lines after a byte offset and returns displayed events plus the new offset without blocking or sleeping; it is not exported in `__all__`, and T-5 may import it directly as a test seam. The poll interval lives only in the CLI loop and is not contractual.

### 3.3 Replay output
Output order: header, event lines, EVIDENCE section, CHECKS section, footer. Header: `RUN <run_id>`. Event lines: `#<n> <event> phase=<phase> attempt=<attempt> status=<status>` where `<n>` starts at 1. `<event>` is the value of the `event` key. Fields are read by their US-010 names only: `event`, `run_id`, `phase_id`, `phase`, `attempt`, `status`; any other name is ignored. `<phase>` is the first non-empty string among `phase_id` and `phase`, else `-`; `<attempt>` is an integer (excluding bool) in decimal, else `-`; `<status>` is a non-empty string, else `-`. Footer: `events=<n> skipped=<m>`. Zero displayed events aborts before any section or footer: `lens: run not found: <run_id>` on stderr, exit 1.

### 3.4 Evidence
Replay only. If `.poseidon/evidence/<run_id>.json` exists: unreadable, invalid JSON or non-object JSON -> `EVIDENCE invalid: manifest unreadable`; any JSON object is passed unchanged to `verify_run_manifest(manifest, root=root, events=<displayed events>)`, even when US-012 fields are missing, so schema problems appear as returned problems; no problems -> `EVIDENCE ok`; problems -> `EVIDENCE invalid: <p1>; <p2>`. Missing manifest -> `EVIDENCE missing`. Never changes exit code.

### 3.5 Checks
Replay only. A manifest is usable for checks iff its evidence file parsed as a JSON object in 3.4 and its `spec_path` is a non-empty string matching `^[A-Za-z0-9._/-]+$`, with no `.` or `..` component, no backslash, no leading `/` and no drive prefix (`^[A-Za-z]:`). Evidence verification in 3.4 and checks usability are independent: every parsed JSON object is verified, and checks run only when `spec_path` is usable, even if 3.4 reported problems; this is intentional because stale artifacts must not hide checks. With a usable manifest the sidecar path is exactly `checks_path_for_spec(root / spec_path)`, which receives a `Path`; missing sidecar -> `CHECKS missing`; `ChecksError` from `load_checks` -> `CHECKS invalid: <detail>`; otherwise `verify_checks(checks, root=root, spec_path=root/spec_path, manifest=manifest, events=<displayed>)`, then one `FAIL <id>: <detail>` line per failed result in result order (`FAIL <id>` when detail is empty), then `CHECKS ok passed=<p> failed=0` or `CHECKS failed passed=<p> failed=<f>`. Never changes exit code.

### 3.6 Live mode
Default starts at current journal end (new events only); `--from-start` processes from beginning then follows. Header: `LIVE <run_id>` when `--run` is given, `LIVE *` when it is absent. Event lines same format as replay; `#<n>` counts printed events from 1; without `--run`, events with any `run_id` and v0 lines without `run_id` are printed. `--count N`: integer `>=0`; `N>0` exits 0 after N events; `N=0` (default) runs until `KeyboardInterrupt`, which the CLI catches and turns into exit 0 without extra output (T-5 injects that exception instead of using real signals or wall-clock); `N<0` -> `lens: invalid count: <n>`, exit 1 (a non-integer is rejected by Typer). No timeout/interval flags; the CLI loop may sleep between `_tail_once` calls and tests never assert wall-clock timing. If the journal is missing at start, live also fails `lens: journal missing`, exit 1. No EVIDENCE/CHECKS sections. Never writes.

### 3.7 Read-only/isolation
New module `src/poseidon/lens.py` (stdlib + `poseidon.exceptions`, `poseidon.utils`, `poseidon.evidence`, `poseidon.checks`); it consumes and does not reimplement US-010/012/013. Pure read/parse/render plus a thin live loop. No `poseidon.core`, LiteLLM, OpenTelemetry, network, subprocess, Git, LLM. Strict read-only: no `.poseidon` creation, no journal touch, no spec/manifest/sidecar/snapshot modification. `tests/test_lens.py` with exactly 8 tests T-1..T-8; all existing tests unchanged.

## 4. [M] Test Plan (TDD seed)
T-1 (AC-1): mixed journal; exact line format, order, numbering, footer, zero writes.
T-2 (AC-1,AC-5): exact run filtering; v0/other runs/invalid counted skipped; `run not found` no events.
T-3 (AC-3): manifest ok, hash/chain altered, missing, unreadable → exact EVIDENCE lines.
T-4 (AC-4): sidecar ok, one check failed, sidecar missing, manifest no usable spec_path, sidecar invalid.
T-5 (AC-2): live `--from-start --count 1`; module-private `_tail_once` from a saved offset after append; `--run` filter; missing journal; injected `KeyboardInterrupt` during `--count 0` exits 0; no wall-clock assertions.
T-6 (AC-5): wrong arity, invalid count, stdout/stderr channels, exit codes.
T-7 (AC-1,AC-3,AC-4): E2E journal+manifest+sidecar; exact replay output; full tree unchanged byte-for-byte.
T-8 (AC-6): socket/Popen guards and fresh-process imports prove the offline isolation required by AC-6; replay/live create no `.poseidon` entries or files.

## 5. [O] Dependencies & Risks
Dependencies: US-010 `validate_event` (journal line validation); US-012 `verify_run_manifest` (evidence verification, relied on to return problems and never raise); US-013 `checks_path_for_spec`/`load_checks`/`verify_checks` (checks evaluation); `poseidon.exceptions.PoseidonError` for contracted errors. Risks: private APIs in utils/evidence/checks may change; large journal memory/performance in replay and live tail; live loop blocking on poll; stale manifests giving false confidence. Mitigations: depend only on documented return types; stream journal line by line; internal tail helper with a deterministic test seam; manifest verification uses only displayed events.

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
us_id: US-018
spec_version: 0.5.0
created_by: 01-sdd-spec-writer
created_at: 2026-12-16
status: certified
goldfish_audit: specs/US-018-poseidon-lens.audit.4.md
drift_report: specs/US-018-poseidon-lens.drift.1.md
