---
phase: odd
spec_id: US-047
spec_version: 0.1.3
verdict: approved
effective_verdict: approved
observed_by: Navigator
observed_at: 2026-12-25
---

# ODD Observation: US-047 — `poseidon run --json` Harness Contract

Navigator approved Phase 3 observation on 2026-12-25 based on real, zero-mock smoke execution of `.venv\Scripts\poseidon.exe` across temporary directories outside the repository (all 7 cases verified `CANONICAL_MATCH=True`, `STDOUT_HAS_ANSI=False`, `KEY_COUNT=19`, temp dir deleted, repo untouched):

1. `poseidon run --json` (missing `--phase`) → `exit 2`, `STDERR_LEN=0`, `error: "invalid-arguments"`, `detail: "--json requires --phase"`, `phase: null`, `executor: null`, `model: null`, `run_id: null`, `duration_seconds: 0.0` (covered by `tests/test_run_json.py` T-1/T-3).
2. `poseidon run --phase 0 -i --json` → `exit 2`, `STDERR_LEN=0`, `error: "invalid-arguments"`, `detail: "--json cannot be combined with --interactive"` (covered by T-1/T-3).
3. `poseidon run --phase 0 --executor bogus --json` → `exit 2`, `STDERR_LEN=0`, `error: "invalid-arguments"`, `detail: "invalid --executor value"` (covered by T-1/T-3).
4. `poseidon run --phase 0 --json` with malformed `config.yaml` → `exit 2`, `STDERR_LEN=0`, `error: "config-invalid"`, `detail: "invalid config.yaml"`, `executor: null`, `model: null` (covered by T-3/T-4).
5. `poseidon run --phase 2 --spec specs/US-SMOKE.spec.md --json` on a `draft` spec → `exit 1`, `error: "gate-blocked"`, `gate: "blocked"`, `executor: "antigravity"`, real `run_id` UUID, `spec: "specs/US-SMOKE.spec.md"` (covered by T-3).
6. `poseidon run --phase 1b --spec specs/US-SMOKE.spec.md --executor api --model test/m --resume s.json --json` → `exit 1`, `error: "invalid-input"`, `run_id: null`, `duration_seconds: 0.0`, `executor: "api"`, `model: "test/m"` (covered by T-3).
7. Real positive `poseidon run --phase 0 --executor antigravity --model gemini-helium-medium --json` → `exit 0`, `ok: true`, `duration_seconds: 29.156`, real `run_id`, `gate: "pass"`, `next_action: "run:1b"`, `spec: "specs/US-SMOKE.spec.md"`, `spec_status: "draft"`, `STDOUT_HAS_ANSI=False`, with `Auto-detected spec` and Phase 0 Markdown routed cleanly to `stderr` (`STDERR_LEN=204`) (covered by T-1/T-2).
