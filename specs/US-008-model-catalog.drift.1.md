---
effective_verdict: no-drift
spec_id: US-008
spec_version_audited: 0.4.0
audit_path: specs/US-008-model-catalog.audit.4.md
drift_round: 1
generated_at: 2026-12-09
generated_by: 05-drift-control
code_scope:
  type: files
  base_sha: f70a189
  files:
    - src/poseidon/model_catalog.py
    - src/poseidon/main.py
    - tests/test_model_catalog.py
    - docs/context/cli.md
findings_blocking: 0
findings_overridden: 0
findings_unaddressed: 0
---

# DRIFT CONTROL REPORT: US-008 — Model Catalog Validation

## 1. Gates and verdict

**no-drift** — B=0, O=0, A=0. An independent Ultra `#high` review traced the audited spec v0.4.0 forward to code and tests and the production diff backward to the acceptance criteria. It found no unanchored change, no missing behavior and no orphan test. Goldfish W1–W3 are covered in both implementation and tests; I1 remains documentation-only.

| Gate | Evidence | Result |
|------|----------|--------|
| G1-G3 | Spec was `implemented`; Goldfish audit.4 `effective_verdict: audited`; explicit file scope approved | pass |
| G4 | 5/5 ACs traced forward | pass |
| G5 | 2/2 production files traced backward | pass |
| G6 | T-1..T-9 traced; no orphan or disabled case | pass |
| G7-G8 | No open findings; mechanical verdict | pass |
| G9-G12 | Metadata matches no-drift; report ≤250 lines; no code/test fixes by drift control | pass |

Validation supplied by the Navigator: **9/9** US-008 tests, **601 passed, 9 skipped** in the full suite, `ruff check .` clean, `git diff --check` clean (only pre-existing CRLF notices), and a real `python -m poseidon models check` run reporting `catalog_size=44`, `checked=5`, all `valid`. The local `config.yaml` change remains excluded from the certification scope.

## 2. Forward traceability

| AC | Implementation and asserting tests | Verdict |
|----|------------------------------------|---------|
| AC-1 | `fetch_catalog` calls the injected `which("opencode")` and exactly one `runner([binary, "models"], capture_output=True, text=True, timeout=timeout, check=False)`; it rejects a missing binary, timeout, non-zero exit and empty catalog with sanitized `opencode`-named messages. `evaluate` strips one `#variant` suffix from both sides while preserving the raw reference string. `models_check` skips the fetch when no references exist. T-1 covers the signature, argv, timeout forwarding, all four failures, variant matching and zero-reference evaluation. | match |
| AC-2 | `_collect_config_references` derives the effective executor as `runtime | executor | api` and validates role models only for `opencode`. For `herdr`, it resolves the effective agent as explicit `agent`, then the role executor when `runtime=herdr`, then `claude-code`, and validates only `opencode`; the model source follows role `model` > role `herdr.agent_model` > global `herdr.agent_model`, skipping blank values. `model_routing` is ignored. T-2 and T-3 cover the executor matrix, blank models and the Herdr precedence. | match |
| AC-3 | `_resolve_agents_dir` honors `--agents-dir`, then non-empty `XDG_CONFIG_HOME/opencode/agents`, then `~/.config/opencode/agents`. Only top-level `*.md` entries are considered; a missing or non-directory path returns no rows. `_read_agent_reference` ignores missing, null, empty and whitespace-only `model:`, treats non-string values, malformed frontmatter, directory reads and YAML errors as `unreadable`, and renders paths under home as `~/...`. T-4 and T-8 cover resolution, ignored values, unreadable cases, missing directory and non-directory `--agents-dir`. | match |
| AC-4 | `evaluate` produces one entry per reference with `valid | invalid | unreadable`, preserves the original model, counts `checked`, non-valid `invalid` and unique non-empty catalog IDs, and fixes `catalog="opencode"`. `models_check` renders source/model/status plus `catalog=opencode models=<n> checked=<n>`, exits 0 only when every entry is valid, 1 for any finding and 2 for config/catalog errors. `--json` emits `{ok,catalog,catalog_size,checked,entries}` or `{ok:false,error,detail}` with no Rich markup; unreadable entries carry `model: null`. T-5, T-6 and T-8 cover human/JSON output, all exit codes and both error schemas. | match |
| AC-5 | `model_catalog.py` imports only stdlib and PyYAML; it contains no `poseidon.core`, `litellm` or `PhaseRunner` reference. The check path reads configuration and agent files, performs no write or network operation and constructs no PhaseRunner. T-7 proves file immutability, exactly one catalog subprocess, blocked sockets and PhaseRunner, and source-level import isolation; T-9 proves `models list`, Doctor, run/config precedence, `ConfigManager.resolve` and `ModelRouter.resolve` are unchanged. | match |

## 3. Interface and backward traceability

- `fetch_catalog(*, which=shutil.which, runner=subprocess.run, timeout=30.0) -> tuple[str, ...]` preserves the contract signature and forwards the timeout unchanged. No shell, `--refresh` or second subprocess exists.
- `collect_references(config, agents_dir)`, `evaluate(references, catalog)`, `ModelReference`, `CheckEntry` and `ModelCheckResult` are the only new module API. Rendering, JSON serialization and exit codes stay in `main.py`.
- The new `model_catalog.py` is justified by AC-1..AC-5 and §3.1. The scoped `main.py` hunk adds only the `json`/module imports and the `models check` command; Doctor, run, phases, gates, events, state machine, config schema and model routing are untouched.
- `docs/context/cli.md` documents the new command and its read-only behavior; no configuration key or default was added.

## 4. Test traceability

| Plan | Cases | Coverage |
|------|------:|----------|
| T-1 | 1 test, 22 assertions | Signature/keyword-only/timeout default, exact argv, one call, duplicate/blank parsing, missing/timeout/exit/empty errors, sanitized message, variant matching both sides, zero-reference evaluation |
| T-2 | 1 test | OpenCode role included; `api`, `claude-code`, `codex`, blank/null/missing model and `model_routing` ignored |
| T-3 | 1 test | Herdr role-model, role-agent-model and global precedence; blank fallthrough; non-OpenCode and explicit non-OpenCode agents skipped |
| T-4 | 1 test | XDG/default/override resolution, ignored missing/null/empty model, malformed/non-string/list frontmatter and directory reads unreadable, non-directory path empty, top-level-only |
| T-5 | 1 test | Human rows, unreadable marker, summary, exit 1 and exit 0, secret absent |
| T-6 | 1 test | JSON schema, `model: null`, membership, no markup, catalog/config error schemas, exit 2, secrets absent |
| T-7 | 1 test | File tree unchanged, only argv `["C:/fake/opencode", "models"]`, blocked subprocess/socket/PhaseRunner, source import isolation |
| T-8 | 1 test | Human config error on stderr with empty stdout, four catalog error fragments, zero-reference short circuit, non-directory `--agents-dir` |
| T-9 | 1 test | Existing `models list`, Doctor, `run`-style resolution, `ConfigManager.resolve` and `ModelRouter.resolve` regressions |
| **Total** | **9 new/regression tests** | **All match; no orphan/disabled cases** |

## 5. Non-blocking observations and certification

The independent review recorded no blocking findings. W1 is addressed by `_base_id` stripping both reference and catalog IDs while retaining the raw strings. W2 is addressed by `_collect_agent_references` returning `[]` before any glob when the path is not a directory. W3 is addressed by never reading or rendering subprocess stderr and by using `markup=False` plus plain JSON. I1 (`fetch_catalog` placement described in §3.1 versus a summary sentence in §3.2) has no code impact and does not contradict an AC.

The reviewer could not execute commands in its sandbox, so its pass was static; the Navigator independently supplied the full-suite, focused-test, lint and real-catalog evidence above. No observation gate applies because the spec is `implemented`, not `observed`.

**B=0, O=0, A=B−O=0 → no-drift → certified.**

```yaml
us_id: US-008
drift_report: specs/US-008-model-catalog.drift.1.md
verdict: no-drift
certified_by: 05-drift-control
certified_at: 2026-12-09
spec_version: 0.4.0
```
