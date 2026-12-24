# Executors

[English](executors.md) · [Español](es/executors.md) · [Português](pt/executors.md)

Poseidon runs phases through six interchangeable executors. Choose one per run with `--executor`, or bind it to a role in `config.yaml`.

<img src="assets/diagrams/executor-architecture.svg" alt="Poseidon's execution engine connected to LiteLLM API, Claude Code, Codex, OpenCode and Herdr" width="100%">

| Agent | CLI / Flag | What you get |
|-------|-----------|--------------|
| **LiteLLM API** | `--executor api --model <model>` | 100+ providers (NVIDIA NIM, OpenAI, Anthropic, DeepSeek…), deterministic `temperature=0.0`, **session resume** — a network failure never re-spends tokens |
| **Claude Code** | `--executor claude-code` | Prompt via stdin, `claude -p --output-format text`, uses your existing subscription |
| **Codex** | `--executor codex` | Prompt via stdin, `codex exec -`, uses your existing subscription |
| **OpenCode** | `--executor opencode` | Prompt via stdin, `opencode run`, `--auto` approves permissions |
| **Antigravity** | `--executor antigravity [--model <model>]` | Prompt via stdin as `stream-json`, `agy --input-format stream-json --output-format stream-json --disable-slash-commands`, uses your Google AI Pro subscription; optional model ID per role or `--model` |
| **Herdr runtime** | `--executor herdr` | Runs any agent above inside a **persistent terminal**: session resume, artifact ownership, per-phase timeouts, `--resume t19` |

```bash
# API — deterministic and resumable
poseidon run --phase 1b --spec specs/US-001.md --model nvidia_nim/nemotron-3-ultra

# Local CLIs — bring your own subscription
poseidon run --phase 1b --spec specs/US-001.md --executor claude-code
poseidon run --phase 2  --spec specs/US-001.md --executor codex
poseidon run --phase 0  --executor opencode
poseidon run --phase 1b --spec specs/US-001.md --executor antigravity --model gemini-4-neon-high

# Herdr — a terminal that survives crashes and timeouts
poseidon run --phase 1b --spec specs/US-001.md --executor herdr
```

`--model` is required with `--executor api`; local executors manage their own auth. Phase subprocesses use `shell=False`, controlled errors, and configurable timeouts resolved in order `roles.<r>.timeout_seconds > cli_timeout_seconds > 300.0` seconds; notification commands use a 5 s timeout. When a local CLI times out, Poseidon kills the process tree first and adopts a newly written valid artifact fail-closed (emitting `artifact_adopted_after_timeout` after semantic validation passes) without retrying; missing, stale, or invalid artifacts still raise a timeout error. Override binaries with `POSEIDON_CLAUDE_CODE_BIN`, `POSEIDON_CODEX_BIN`, `POSEIDON_OPENCODE_BIN` or `POSEIDON_ANTIGRAVITY_BIN`.

**Antigravity (`antigravity` / `agy`):** Poseidon resolves `agy` from an explicit mapping, `POSEIDON_ANTIGRAVITY_BIN`, `PATH`, or `~/.gemini/bin/agy` (`agy.exe` on Windows) and always passes `--disable-slash-commands` for deterministic print-mode prompts. Prompts are written to stdin as one `{"event":"user","message":{"content":...}}` NDJSON line, so prompts never enter argv. `agy` emits NDJSON events; Poseidon reads the last `result` event and requires `status: SUCCESS` with a string `response`. Add `--model` (or a role `model` such as `gemini-4-neon-high` or `claude-sonnet-5-5-medium`, which is the single source of truth for effort tiers) to select an Antigravity model; without a model, `agy` uses its own default. No approval flags are added: Antigravity's native permissions apply.

<details>
<summary><strong>Advanced: Herdr persistent terminals</strong> — roles, timeouts, crash recovery</summary>

## Agent roles & Herdr

```yaml
version: 2
default_role: tester
roles:
  architect: { executor: api, model: nvidia_nim/moonshotai/kimi-k2-instruct }
  tester:    { executor: opencode, model: nvidia/nvidia/nemotron-3-ultra-550b-a55b, runtime: herdr, name_prefix: poseidon-tester }
phase_roles:
  0: architect
  1a: architect
  1b: tester
  2: tester
  3: tester
  4: architect
herdr:
  executable: hc
  wait_timeout_seconds: 900
  read_lines: 1000
  keep: true
  outlive_parent: true
  mode: persistent  # persistent | headless
  launch: headless_in_terminal  # interactive | headless_in_terminal
  agent_model: ""  # optional; adds --model "<model>" when set
  agent_args: []   # extra CLI arguments appended to the agent command
  auto_approve: true  # adds --auto to OpenCode; set false for manual permission prompts
  total_timeout_seconds: 3600  # total deadline; wait is a resumable check-in
  progress_interval_seconds: 30  # poll progress every 30 seconds
  phase_timeouts: {}  # optional per-phase deadlines, for example {'0': 14400}
  # error_markers: ["AI_APICallError", "Free usage limit"]  # optional override
```

Precedence: CLI flags → role → `phase_roles` → API defaults. Herdr uses one JSON-RPC 2.0 session per run over `hc connect`, with a stable caller identity and strict response validation.

**Headless-in-terminal (default):** Poseidon writes the prompt to `.poseidon/tmp/<uuid>.prompt.md`, starts a non-interactive command with `terminal.run`, waits for the command to exit with `terminal.wait`, and retrieves the response with `terminal.read`. Prompt files are always deleted in `finally`; `.poseidon/tmp/` is gitignored. Shell redirection keeps prompt contents out of Windows' 8191-character command-line limit. Set `herdr.agent_model` to add `--model "<model>"`; `agent_args` appends extra arguments. Paths with spaces are quoted. OpenCode also receives `--auto` by default, auto-approving permissions not explicitly denied (dangerous). Set `auto_approve: false` to require manual permission prompts.

**Model selection:** `herdr.agent_model` takes precedence. If it is empty, Poseidon uses the role's `model`, then an explicit `--model` CLI value. This prevents an empty model from silently falling back to an invalid OpenCode default.

**Debug logging:** add `--debug` to print the exact command sent to `hc connect`, JSON-RPC responses, the terminal ID, and the command to attach with `hc attach <id>`. Debug terminals remain alive for inspection; no `hc kill` or `hc rm` is issued by debug mode. Logs may include prompt and response content, so enable them only for local troubleshooting.

**Artifact ownership:** Poseidon calculates the exact report path before launch and injects it into the prompt for Herdr and local CLI executors (`claude-code`, `codex`, `opencode`, `antigravity`). The agent writes that file; Poseidon reads and validates it instead of overwriting it with stdout. If the agent wrote an invalid report, Poseidon fails and leaves the file untouched. Local CLIs fall back to stdout only when they wrote no artifact at all; Herdr requires the report.

**Interactive (experimental):** the existing TUI flow uses `terminal.send(wait: true)` with the **real terminal address as caller**, falling back to `terminal.wait` with the same address. This requires an agent that reports status to Herdr. OpenCode's TUI may report no status and no turn, so an interactive agent that answers and remains open cannot be waited on reliably. Use `launch: headless_in_terminal` for deterministic completion.

**Headless machine execution:** `herdr.mode: headless` still supports one-shot `machine.exec` calls with base64 stdin, capped at 600 seconds. OpenCode uses `opencode run --format json` with stdin (no `-` argument).

## Troubleshooting Herdr

### Long phases and resumable waiting

A `terminal.wait` timeout is only a check-in, not proof that the agent stopped. Poseidon resumes the wait until `herdr.total_timeout_seconds` (default 3600), checking in every `min(wait_timeout_seconds, progress_interval_seconds)` (30 seconds by default), polling `terminal.read` and showing the last meaningful output line. Per-phase deadlines can be set with `phase_timeouts`, for example `{"0": 14400, "1a": 7200}`.

Every check-in also scans recent output for fatal provider errors (quota, authentication, missing model). If one appears before an artifact exists, Poseidon kills the terminal and fails with the cause instead of waiting for the total deadline. Override the built-in patterns with `herdr.error_markers`.

If the total deadline is reached, the terminal remains alive. Reattach to the same work with `poseidon run --phase 0 --role tester --resume t19`. A subsequent run automatically reuses a live matching terminal. `machine.exec` is capped at 600 seconds; long phases require `headless_in_terminal`.

### Environment prerequisites (B1)

On Windows, the Python interpreter running Poseidon must have **Medium Mandatory Level** integrity. If you see `os error 5` when calling `hc connect`, check `icacls <project-path>` and `whoami /groups`: a project marked `Mandatory Label\Low Mandatory Level` runs Python in Low IL and cannot open Herdr's Medium-IL named pipe. Use Python outside the Low-IL directory or run `icacls ".venv" "/setintegritylevel" "(OI)(CI)M" "/T"` (works without admin).

The OpenCode model must exist in the catalog shown by `opencode models`. The default `nvidia/nvidia/moonshotai/kimi-k3.1-pro` does not exist; use `nvidia/nvidia/nemotron-3-ultra-550b-a55b` or pass a valid `herdr.agent_model`. An empty `agent_model` leaves model selection to OpenCode's default configuration, so an invalid default model can still fail.

### Verified headless-in-terminal recipe

```text
terminal.run  line='opencode run --model "<model>" < "<prompt_file>"'
terminal.wait timeout=300  → {"ended":true,"exit_code":0,"reason":"exit"}
terminal.read lines=300    → how=history complete=True → agent output
```

Herdr delivers pasted input after roughly 3 seconds of terminal quiet (or up to 60 seconds while a draft is active). A running interactive interface is not evidence of failure; Herdr distinguishes the **agent turn** from the **process lifetime**.

- `hc ls --all` — lists live and finished terminals, including exit codes.
- `hc attach tN` — attaches to a live terminal to inspect prompts or permission dialogs.
- `hc read tN` — reads current output without attaching.
- `hc get tN` — shows terminal state and last reported status.
- `hc kill tN` — stops a terminal while preserving its record for inspection.
- `hc rm tN` — removes a terminal record after you no longer need it.

When OpenCode pauses for file-read or command permissions, attach with `hc attach tN`, review the exact action, and respond in that terminal. Poseidon does not auto-approve those requests.

**Ctrl+C does not kill a Herdr terminal.** It only closes the client. The agent remains alive in `herdr-core` and can be recovered with `hc attach`. A timeout is a check-in, not proof that the agent stopped working; inspect `reason` and `status` before assuming failure.

Persistent-mode timeout errors include the terminal address and `attach`/`read`/`kill` hints. `reason: message` means another terminal sent your agent a message; `reason: not_started` means no agent turn began. A completed `read` with `how: stitched` is normal for a full-screen TUI.

</details>
