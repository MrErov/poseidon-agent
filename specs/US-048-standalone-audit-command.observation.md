---
phase: odd
spec_id: US-048
spec_version: 0.1.1
verdict: approved
effective_verdict: approved
observed_by: Navigator
observed_at: 2026-12-25
---

# ODD Observation: US-048 — Standalone `poseidon audit` Command

Navigator approved Phase 3 observation on 2026-12-25 based on real, zero-mock smoke execution of `.venv\Scripts\poseidon.exe` across temporary directories outside the repository (temp directories deleted after runs, repository working tree untouched; all `--json` cases verified `KEY_COUNT=19`, `CANONICAL=True`, `ANSI=False`):

1. `poseidon audit --help` → `exit 0`, empty `stderr`; exposes only `--spec`, `--executor`, `--model`, `--role`, `--herdr-agent`, `--debug/--no-debug`, `--force`, `--approved-by`, `--override-reason`, `--json`, `--help`; `FOUND_DISALLOWED=[]` (covered by `tests/test_audit_command.py` T-1).
2. Disallowed flags (`poseidon audit --context x.md`, `--resume s.json`, `-i`) → `exit 2`, empty `stdout`, native Typer `No such option` error on `stderr` (covered by T-1).
3. Empty directory `poseidon audit --json` (0 specs) → `exit 2`, empty `stderr`, canonical 19-key JSON (`phase: "1b"`, `error: "invalid-arguments"`, `detail: "audit requires --spec when specs/ does not contain exactly one spec"`, `executor: null`, `model: null`, `spec: null`, `run_id: null`, `duration_seconds: 0.0`) (covered by T-2).
4. Invalid `--spec` paths with `--json` → `exit 2`, empty `stderr`, canonical 19-key JSON (`error: "invalid-arguments"`): `--spec ../outside.spec.md` returned `detail: "spec path is outside workspace"`; `--spec specs/missing.spec.md` returned `detail: "spec not found or not a regular file"` (covered by T-2).
5. Malformed `config.yaml` with valid unique auto-detected spec (`poseidon audit --json`) → `exit 2`, empty `stderr`, canonical 19-key JSON (`error: "config-invalid"`, `detail: "invalid config.yaml"`, `phase: "1b"`) (covered by T-4).
6. Preflight failure on incomplete spec (zero `config.yaml`, zero `.meta-skills/`, auto-detected unique spec, `antigravity`) → `exit 1`, canonical 19-key JSON (`error: "invalid-input"`, `detail: "spec gate failed: spec metadata"`, real `run_id`), auto-detect notice routed strictly to `stderr` (covered by T-4).
7. Real live Phase 1b Goldfish audit in zero-config/zero-`.meta-skills/` directory (`poseidon audit --executor antigravity --model gemini-helium-medium --json`, bundled `.meta-skills/02-egm-goldfish-audit.md` fallback + single-spec auto-detect) → `exit 0`, `ok: true`, `KEY_COUNT=19`, `CANONICAL=True`, `ANSI=False`, `duration_seconds: 27.719`, `verdict: "audited"`, `spec_status: "audited"`, `gate: "pass"`, `next_action: "run:2"`, `requires_navigator_approval: true`, `artifacts: ["specs/US-901-greeter.audit.1.md"]`; auto-detect notice, progress, and Markdown report routed strictly to `stderr` (`53` lines); `SpecStateMachine` updated spec frontmatter to `status: audited` and `goldfish_audit: specs/US-901-greeter.audit.1.md` (covered by T-2/T-3/T-4).
