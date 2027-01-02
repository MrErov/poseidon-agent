# Usage

[English](usage.md) · [Español](es/usage.md) · [Português](pt/usage.md)

Run Poseidon from your project root (repo-local `.meta-skills/` overrides take priority per file; otherwise Poseidon falls back to its bundled canonical skills automatically). These examples use your existing subscription:

```bash
poseidon run --phase 00-context-bootstrap --executor claude-code
poseidon run --phase 1a --spec specs/US-001.md --context docs/context/api.md --executor claude-code
poseidon run --phase 1b --spec specs/US-001.md --context docs/context/api.md --executor codex
poseidon run --phase 1a --spec specs/US-001.md --executor antigravity --model gemini-4-neon-high
```

With the API executor, pass a LiteLLM model instead:

```bash
poseidon run --phase 1a --spec specs/US-001.md --model nvidia_nim/<available-model>
```

`antigravity` accepts `agy` model IDs (for example `gemini-4-neon-high` or `claude-sonnet-5-5-medium`) through `--model` or a role-level `model`; without one, `agy` uses its default.

## Smart defaults & interactive wizard

`--spec` and `--role` are optional:

```bash
poseidon run --phase 1b
```

- When `specs/` contains exactly one `*.spec.md`, Poseidon uses it and prints `ℹ️ Auto-detected spec: specs/US-002.spec.md`.
- The role is resolved from `--role`, then `phase_roles`, then `default_role` in `config.yaml`, and finally `tester`.
- `poseidon run` without arguments or with `-i` opens a wizard for phase, spec, and role.
- `poseidon status` shows the phases, the default role, each spec's `status · audits=N/3 · drift=verdict · audit=ok|missing|invalid`, and whether JSONL, traces and metrics are enabled, without printing endpoint values. `audit=ok` means valid historical audit evidence, `audit=missing` an absent report, and `audit=invalid` invalid metadata, path, round, report or verdict. Pass `poseidon status --json` (and optional `--spec PATH`) or `poseidon run --phase <phase> --json` (strictly non-interactive; canonical schema-v1 JSON on `stdout`, Rich progress on `stderr`; add `--verify-only` on Phase `2` to verify `test_command` and write `.tdd.<N>.md` without invoking a second LLM) for external harnesses (see [harness-contract.md](harness-contract.md) and the canonical driver skill [skills/poseidon-harness-driver/SKILL.md](../skills/poseidon-harness-driver/SKILL.md)).
- When `--context` is omitted, Phase 1b deterministically pre-loads `audit_round` and referenced `docs/context/*.md` files, and Phase 4 pre-loads `drift_round`, the confined `goldfish_audit` report, and a bounded `write_scope` inventory. Passing `--context` explicitly always wins. Run `poseidon audit --preflight --spec <path>` to validate a spec offline (zero LLM, zero audit rounds) before auditing.
- Configure local CLI timeouts in `config.yaml` with top-level `cli_timeout_seconds` or per-role `timeout_seconds`, and enable raw scrubbed CLI traces with `POSEIDON_TRACE=1`.

## Power-user commands

```bash
# Environment health: skills, config, executor binaries, dependencies,
# OTLP URL syntax, workspace permissions and local residue
poseidon doctor

# Model routing: see which model handles each phase
poseidon models list

# Validate OpenCode role, Herdr and agent model IDs (JSON for automation)
poseidon models check
poseidon models check --json

# Reconfigure executor (Claude Code/Codex/OpenCode/Antigravity/API) and models interactively
poseidon config init

# Non-interactive minimal config (no herdr block) + specs/ directory
poseidon config init --minimal --executor claude-code

# Write user-global fallback config at ~/.poseidon/config.yaml (add --strict for scope_gate: enforce + evidence_mode: enforce)
poseidon config init --global --minimal --executor antigravity --strict

# MCP registry: see every MCP server across your agents
poseidon mcp list

# Copy an MCP server from one agent to another (safe merge, nothing deleted)
poseidon mcp sync graphify --from opencode --to claude

# Run the read-only MCP stdio server for external MCP clients
poseidon mcp serve --workspace .

# Run the offline deterministic CI/PR governance gate (exit 0/1/2)
poseidon ci check --json

# Resume a failed phase instead of paying for it again (API executor)
poseidon run --phase 1a --spec specs/US-001.md --resume

# Run a blind Goldfish audit (Phase 1b) without --context or --resume (canonical JSON optional)
poseidon audit --spec specs/US-001.spec.md --json

# Record human Navigator approval (audited -> approved) or ODD observation offline
poseidon approve --spec specs/US-001.spec.md --approved-by "Navigator" --reason "Reviewed" --json
poseidon observe --spec specs/US-001.spec.md --verdict approved --observed-by "Navigator" --notes "Smoke passed" --json

# Verify declarative sidecar checks (.checks.yaml) against evidence manifests
poseidon checks verify specs/US-001.spec.md --json

# Print the bundled harness driver skill to stdout (read-only)
poseidon skill print

# Resume a Herdr terminal after a crash (Phase 1b cannot be resumed)
poseidon run --phase 2 --executor herdr --resume t19
```

`poseidon models check` reads `config.yaml` and the OpenCode agents directory, runs only `opencode models`, and writes nothing. It exits `0` when every reference is valid, `1` for invalid or unreadable entries, and `2` when the catalog or config cannot be read.

Sessions are saved to `.poseidon/sessions/` after every successful API call, so a timeout or network drop costs you nothing on retry.

## Textual TUI

```bash
poseidon tui
```

<img src="assets/tui.png" alt="Poseidon Agent TUI: six Keel Nav phases, run configuration and live output" width="100%">

Select a phase, fill **Spec Path** / **Context Path**, press **Ctrl+R** to run in a background worker, **Ctrl+X** to cancel, **Ctrl+Q** to quit. Output is forwarded to the `RichLog` without blocking the interface.

The layout adapts to the terminal size:

- **72+ columns:** phase sidebar and output panel side by side.
- **40–71 columns:** the sidebar collapses into a phase selector above the inputs.
- **Below 40 columns or 12 rows:** a minimum-size notice replaces the workspace.

A spinner and symbolic status (`● Ready`, `✓ Completed`, `! Cancelled`, `✗ Error`) show what the app is doing, and every color comes from Textual theme tokens so light and dark themes stay readable.
