<div align="center">
  <img src="docs/assets/logo.png" alt="Poseidon Agent with lantern and trident" width="150">
  <h1>🔱 Poseidon Agent</h1>
  <p><strong>Put Claude Code, Codex or OpenCode inside a gated 6-phase workflow.</strong></p>
  <p>Auditable AI agents with isolated memory, deterministic gates, strict TDD and drift control — on the plan you already pay for.</p>
  <p>
    <a href="https://github.com/MrErov/poseidon-agent/releases/latest">
      <img alt="Release" src="https://img.shields.io/github/v/release/MrErov/poseidon-agent?include_prereleases&sort=semver" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/actions/workflows/ci.yml">
      <img alt="Build Status" src="https://img.shields.io/github/actions/workflow/status/MrErov/poseidon-agent/ci.yml?branch=main" />
    </a>
    <img alt="Runs on Claude Code, Codex and OpenCode" src="https://img.shields.io/badge/runs%20on-Claude%20Code%20%7C%20Codex%20%7C%20OpenCode-blueviolet.svg" />
    <a href="https://github.com/MrErov/poseidon-agent/blob/main/LICENSE">
      <img alt="License" src="https://img.shields.io/badge/license-MIT-green.svg" />
    </a>
    <a href="https://github.com/MrErov/poseidon-agent/tree/main/tests">
      <img alt="Tests" src="https://img.shields.io/badge/tests-545%20passing-brightgreen.svg" />
    </a>
    <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-blue.svg" />
    <a href="https://github.com/MrErov/poseidon-agent/stargazers">
      <img alt="Stars" src="https://img.shields.io/github/stars/MrErov/poseidon-agent?style=social" />
    </a>
  </p>
</div>

<p align="center">
    <strong>English</strong> ·
    <a href="./README.pt.md">Português</a> ·
    <a href="./README.es.md">Español</a>
</p>

<img src="docs/assets/demo.gif" alt="Terminal recording: poseidon demo runs the real gates offline and Phase 2 stays blocked until the spec is audited" width="100%">

Poseidon is the deterministic execution engine for the **[Keel Nav](https://github.com/MrErov/keel-nav)** protocol. It turns a guided map into auditable software: it isolates memory, delegates inference, persists artifacts and enforces state transitions — the Navigator stays in control of every step.

---

## Quickstart

**Use the AI plan you already have.** Poseidon drives Claude Code, Codex or OpenCode through six gated phases; it never asks for its own API key.

```bash
# 1. Install (Python 3.10+). Not on PyPI yet, so install from Git.
uv tool install "git+https://github.com/MrErov/poseidon-agent"
# No Python? Download a standalone binary from Releases:
# https://github.com/MrErov/poseidon-agent/releases/latest

# 2. Add the phase templates to your project
#    Copy .meta-skills/ from this repository into your project root.

# 3. Choose how phases run
poseidon config init
#   Claude Code → your Claude subscription
#   Codex       → your ChatGPT subscription
#   OpenCode    → your configured provider
#   API key     → LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

# 4. Verify and run
poseidon doctor
poseidon run -i
# Artifacts land in specs/.
```

**See a gate reject a spec in seconds** — offline, no config, no API key:

```bash
poseidon demo
```

**See it working first?** Clone and inspect the six phases without config or API key:

```bash
git clone --depth 1 https://github.com/MrErov/poseidon-agent
cd poseidon-agent
uv sync
uv run poseidon status
```

**One-off run** with any local CLI:

```bash
poseidon run --phase 1a --executor claude-code   # or codex / opencode
```

**Prefer an API key?** Pick **"API key via LiteLLM"** in the wizard, then set a provider key in `.env`:

```dotenv
NVIDIA_NIM_API_KEY=...
```

`poseidon models list` shows routing; `poseidon models check` validates OpenCode model IDs against the local `opencode models` catalog. The API path supports 100+ providers through LiteLLM.

> The `.meta-skills/` directory holds the phase templates Poseidon resolves against your project. They are defined by [Keel Nav](https://github.com/MrErov/keel-nav), and **this repository ships a complete copy**, so a fresh clone can run `poseidon status` and see all six phases as `ready`.

---

## Why Poseidon?

AI coding agents are fast at producing code and weak at proving it is correct. Poseidon turns the session into a controlled pipeline:

| The usual failure | What Poseidon does |
|:---|:---|
| Context drifts as the chat grows | **3-layer memory**: immutable cold memory on disk, fresh hot memory per run, context and graph data injected only where needed |
| The agent says "done" and you have to trust it | **Evidence, not self-reports**: verdicts are parsed from audit frontmatter; free text is ignored |
| Tests get deleted to make the build green | **Hard gates**: Phase 2 refuses to start until the spec is `audited` or `approved` |
| Nothing survives the session | **Atomic artifacts + JSONL logs**: every phase writes a file you can diff, review and resume |
| You are locked into one vendor | **Bring your own executor**: Claude Code, Codex, OpenCode, or 100+ models through LiteLLM |

> **Poseidon doesn't replace the Navigator — it makes the Navigator's intent executable and verifiable.**

---

## Who is this for?

- Engineers using Claude Code, Codex or OpenCode on code that needs a review trail.
- Teams that want TDD enforced by the tool, not by discipline.
- Anyone who has to explain, weeks later, why an AI change was accepted.

---

## Four Pillars

| Pillar | Description |
|--------|-------------|
| **🎯 Guided 6-Phase Engine** (Keel Nav Native) | Context Bootstrap → Spec Writer → Goldfish Audit → Strict TDD → ODD Vertical Slice → Drift Control. Every phase gated by deterministic transitions. |
| **🧠 3-Layer Cognitive Memory** | Cold memory on disk, a fresh hot memory per run, and context injected only where it belongs — no context drift between turns. |
| **🛡️ Human-in-the-Loop** | The gatekeeper blocks unapproved work; artifacts and verdicts keep every decision inspectable. The human stays in command. |
| **🔌 Your agent, your plan** | Run the same workflow through Claude Code, Codex, OpenCode, LiteLLM or a persistent Herdr terminal. |

---

## Architecture

```mermaid
graph LR
    UI["CLI / TUI"] --> Runner["PhaseRunner<br/>(thin orchestrator)"]
    Runner --> SM["SpecStateMachine<br/>frontmatter · gates · atomic writes"]
    Runner --> PB["PromptBuilder<br/>cold memory · context · Graphify"]
    Runner --> EE["ExecutionEngine"]
    EE --> API["LiteLLM / NVIDIA NIM"]
    EE --> CLI["Claude Code · Codex · OpenCode"]
    EE --> HERDR["Herdr (JSON-RPC 2.0)"]
    API --> ART["Artifacts + Spec status"]
    CLI --> ART
    HERDR --> ART
    ART --> SM
```

### Ecosystem

| Component | Responsibility |
|-----------|----------------|
| **[Keel Nav](https://github.com/MrErov/keel-nav)** | Defines the phases, templates, gates and conventions that make up Cold Memory. |
| **Poseidon Agent** | Resolves phases, isolates memory, delegates inference, saves artifacts and enforces the state machine. |
| **NVIDIA NIM or local CLIs** | Execute inference through LiteLLM or Claude Code, Codex and OpenCode. |
| **Graphify MCP** | Optionally injects dynamic code-graph context into Phases 1a and 1b. |

---

## Installation

### Requirements

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recommended) or `pip`
- An AI coding subscription with one CLI installed: [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Codex](https://github.com/openai/codex) or [OpenCode](https://opencode.ai)
- Or, if you prefer pay-per-token: an API key for LiteLLM (NVIDIA NIM, OpenAI, Anthropic...)

### Install from source

```bash
uv venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv/Scripts/Activate.ps1
uv pip install -e .
```

### Credentials

**Subscription executors need no key.** Poseidon shells out to `claude`, `codex` or `opencode`, and each CLI uses the login and plan you already have.

Only the API executor needs a key. Create a `.env` file with your provider credential (Graphify is optional):

```dotenv
NVIDIA_NIM_API_KEY=...
# GRAPHIFY_MCP_URL=https://api.graphify.com/mcp
```

### Standalone binary

If you don't want to use Python, download the executable from the [releases page](https://github.com/MrErov/poseidon-agent/releases/latest):

- `poseidon.exe` — Windows (an Inno Setup installer, `poseidon-agent-setup.exe`, is also published)
- `poseidon-linux-amd64` — Linux
- `poseidon-macos-arm64` — macOS

Or build it locally with PyInstaller:

```powershell
# Windows
./scripts/build_binary.ps1
```

```bash
# Linux / macOS
./scripts/build_binary.sh
```

The one-file executables are written to `dist/`.

---

## Usage

Run Poseidon from the project root containing `.meta-skills/`. These examples use your existing subscription:

```bash
poseidon run --phase 00-context-bootstrap --executor claude-code
poseidon run --phase 1a --spec specs/US-001.md --context docs/context/api.md --executor claude-code
poseidon run --phase 1b --spec specs/US-001.md --context docs/context/api.md --executor codex
```

With the API executor, pass a LiteLLM model instead:

```bash
poseidon run --phase 1a --spec specs/US-001.md --model nvidia_nim/<available-model>
```

### Smart defaults & interactive wizard

`--spec` and `--role` are optional:

```bash
poseidon run --phase 1b
```

- When `specs/` contains exactly one `*.spec.md`, Poseidon uses it and prints `ℹ️ Auto-detected spec: specs/US-002.spec.md`.
- The role is resolved from `--role`, then `phase_roles`, then `default_role` in `config.yaml`, and finally `tester`.
- `poseidon run` without arguments or with `-i` opens a wizard for phase, spec, and role.
- `poseidon status` shows the phases, the default role, each spec's `status · audits=N/3 · drift=verdict`, and whether JSONL, traces and metrics are enabled, without printing endpoint values.

### Power-user commands

```bash
# Environment health: skills, config, executor binaries, dependencies,
# OTLP URL syntax, workspace permissions and local residue
poseidon doctor

# Model routing: see which model handles each phase
poseidon models list

# Validate OpenCode role, Herdr and agent model IDs (JSON for automation)
poseidon models check
poseidon models check --json

# Reconfigure executor (Claude Code/Codex/OpenCode/API) and models interactively
poseidon config init

# MCP registry: see every MCP server across your agents
poseidon mcp list

# Copy an MCP server from one agent to another (safe merge, nothing deleted)
poseidon mcp sync graphify --from opencode --to claude

# Resume a failed phase instead of paying for it again (API executor)
poseidon run --phase 1a --spec specs/US-001.md --resume

# Resume a Herdr terminal after a crash
poseidon run --phase 1b --executor herdr --resume t19
```

`poseidon models check` reads `config.yaml` and the OpenCode agents directory, runs only `opencode models`, and writes nothing. It exits `0` when every reference is valid, `1` for invalid or unreadable entries, and `2` when the catalog or config cannot be read.

Sessions are saved to `.poseidon/sessions/` after every successful API call, so a timeout or network drop costs you nothing on retry.

### Observability and audit policies

JSONL logging, OTLP traces and OTLP metrics are independent opt-ins:

```bash
export POSEIDON_LOG_JSON=1
export POSEIDON_OTLP_ENDPOINT=http://localhost:4318/v1/traces          # optional
export POSEIDON_OTLP_METRICS_ENDPOINT=http://localhost:4318/v1/metrics # optional
pip install "poseidon-agent[otlp]"  # only needed for OTLP export
```

Logs go to `.poseidon/logs/poseidon.log.jsonl`. With a trace endpoint, Poseidon buffers the run's correlated events and flushes them at the terminal state with a 5-second budget and one retry. With a metrics endpoint, it exports the phase duration, outcome counters, and LiteLLM token/cost usage once, also with an independent 5-second budget. Export failures never change the phase result. Local executors do not emit token or cost metrics.

A successful phase 1a also generates `docs/observability/grafana-dashboard.json` with eight importable Prometheus panels. See `examples/observability/README.md` for a local Collector/Prometheus/Grafana stack and import instructions. Optional policies in `config.yaml` are evaluated once against the terminal event:

```yaml
version: "1.0.0"
policies:
  - id: deny-herdr
    when: "executor == 'herdr'"
    action: deny       # allow | deny
```

The first matching rule emits a correlated `policy_decision` with evidence to the enabled sinks. `deny` is audit-only: it records the decision but never blocks or changes a phase.

### Terminal notifications (optional)

Get an alert when a phase run finishes instead of polling:

```bash
export POSEIDON_NOTIFY_DESKTOP=1
export POSEIDON_NOTIFY_WEBHOOK_URL=https://hooks.example/poseidon
```

Each enabled channel sends at most one alert per started run, on success or failure; validation failures before a run starts send none. Desktop notifications use PowerShell on Windows, `osascript` on macOS and `notify-send` on Linux. The webhook receives one JSON POST with `event`, `status`, `phase`, `phase_id`, `run_id`, `attempt`, `executor`, `model` and `error_type`, with a 5-second timeout and no retries.

Notifications are best-effort and independent: a channel failure is logged as a sanitized event and never changes the phase result, artifact or exit code. They run after policy evaluation, metrics export, trace flush and context cleanup. Configuration is environment-only; `config.yaml` is unchanged.

### Optional workspace mirror (ICM / Obsidian)

Poseidon can mirror the artifacts it already writes into a file-only ICM workspace outside the repository. The mirror is opt-in, non-destructive and never calls a model, MCP server or the network; canonical files stay byte-identical.

```yaml
workspace:
  export: icm          # none | icm | obsidian
  root: ~/poseidon-workspace
  auto: false          # true = export after every successful phase
```

```bash
poseidon workspace init     # create the scaffold and indexes
poseidon workspace export   # mirror specs, audits, drifts, context and templates
poseidon workspace check    # validate links, reachability and the manifest
```

`root` must be absolute (or `~`-prefixed) and outside the repository. `export: obsidian` emits path-qualified wikilinks for Obsidian vaults; `icm` uses relative Markdown links. `export: none` turns the feature off. Audits and drifts stay linked to their specs, and only artifacts that still exist in the repository remain in the mirror.

### Agents & executors

Poseidon runs phases through five interchangeable executors. Choose one per run with `--executor`, or bind it to a role in `config.yaml`.

| Agent | CLI / Flag | What you get |
|-------|-----------|--------------|
| **LiteLLM API** | `--executor api --model <model>` | 100+ providers (NVIDIA NIM, OpenAI, Anthropic, DeepSeek…), deterministic `temperature=0.0`, **session resume** — a network failure never re-spends tokens |
| **Claude Code** | `--executor claude-code` | Prompt via stdin, `claude -p --output-format text`, uses your existing subscription |
| **Codex** | `--executor codex` | Prompt via stdin, `codex exec -`, uses your existing subscription |
| **OpenCode** | `--executor opencode` | Prompt via stdin, `opencode run`, `--auto` approves permissions |
| **Herdr runtime** | `--executor herdr` | Runs any agent above inside a **persistent terminal**: session resume, artifact ownership, per-phase timeouts, `--resume t19` |

```bash
# API — deterministic and resumable
poseidon run --phase 1b --spec specs/US-001.md --model nvidia_nim/nemotron-3-ultra

# Local CLIs — bring your own subscription
poseidon run --phase 1b --spec specs/US-001.md --executor claude-code
poseidon run --phase 2  --spec specs/US-001.md --executor codex
poseidon run --phase 0  --executor opencode

# Herdr — a terminal that survives crashes and timeouts
poseidon run --phase 1b --spec specs/US-001.md --executor herdr
```

`--model` is required with `--executor api`; local executors manage their own auth. Phase subprocesses use `shell=False`, a 300 s timeout and controlled errors; notification commands use a 5 s timeout. Override binaries with `POSEIDON_CLAUDE_CODE_BIN`, `POSEIDON_CODEX_BIN` or `POSEIDON_OPENCODE_BIN`.

<details>
<summary><strong>Advanced: Herdr persistent terminals</strong> — roles, timeouts, crash recovery</summary>

### Agent roles & Herdr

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

**Artifact ownership:** Poseidon calculates the exact report path before launch and injects it into the prompt for Herdr and local CLI executors (`claude-code`, `codex`, `opencode`). The agent writes that file; Poseidon reads and validates it instead of overwriting it with stdout. If the agent wrote an invalid report, Poseidon fails and leaves the file untouched. Local CLIs fall back to stdout only when they wrote no artifact at all; Herdr requires the report.

**Interactive (experimental):** the existing TUI flow uses `terminal.send(wait: true)` with the **real terminal address as caller**, falling back to `terminal.wait` with the same address. This requires an agent that reports status to Herdr. OpenCode's TUI may report no status and no turn, so an interactive agent that answers and remains open cannot be waited on reliably. Use `launch: headless_in_terminal` for deterministic completion.

**Headless machine execution:** `herdr.mode: headless` still supports one-shot `machine.exec` calls with base64 stdin, capped at 600 seconds. OpenCode uses `opencode run --format json` with stdin (no `-` argument).

### Troubleshooting Herdr

#### Long phases and resumable waiting

A `terminal.wait` timeout is only a check-in, not proof that the agent stopped. Poseidon resumes the wait until `herdr.total_timeout_seconds` (default 3600), checking in every `min(wait_timeout_seconds, progress_interval_seconds)` (30 seconds by default), polling `terminal.read` and showing the last meaningful output line. Per-phase deadlines can be set with `phase_timeouts`, for example `{"0": 14400, "1a": 7200}`.

Every check-in also scans recent output for fatal provider errors (quota, authentication, missing model). If one appears before an artifact exists, Poseidon kills the terminal and fails with the cause instead of waiting for the total deadline. Override the built-in patterns with `herdr.error_markers`.

If the total deadline is reached, the terminal remains alive. Reattach to the same work with `poseidon run --phase 0 --role tester --resume t19`. A subsequent run automatically reuses a live matching terminal. `machine.exec` is capped at 600 seconds; long phases require `headless_in_terminal`.

#### Environment prerequisites (B1)

On Windows, the Python interpreter running Poseidon must have **Medium Mandatory Level** integrity. If you see `os error 5` when calling `hc connect`, check `icacls <project-path>` and `whoami /groups`: a project marked `Mandatory Label\Low Mandatory Level` runs Python in Low IL and cannot open Herdr's Medium-IL named pipe. Use Python outside the Low-IL directory or run `icacls ".venv" "/setintegritylevel" "(OI)(CI)M" "/T"` (works without admin).

The OpenCode model must exist in the catalog shown by `opencode models`. The default `nvidia/nvidia/moonshotai/kimi-k3.1-pro` does not exist; use `nvidia/nvidia/nemotron-3-ultra-550b-a55b` or pass a valid `herdr.agent_model`. An empty `agent_model` leaves model selection to OpenCode's default configuration, so an invalid default model can still fail.

#### Verified headless-in-terminal recipe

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

### Textual TUI

```bash
poseidon tui
```

<img src="docs/assets/tui.png" alt="Poseidon Agent TUI: six Keel Nav phases, run configuration and live output" width="100%">

Select a phase, fill **Spec Path** / **Context Path**, press **Ctrl+R** to run in a background worker, **Ctrl+X** to cancel, **Ctrl+Q** to quit. Output is forwarded to the `RichLog` without blocking the interface.

The layout adapts to the terminal size:

- **72+ columns:** phase sidebar and output panel side by side.
- **40–71 columns:** the sidebar collapses into a phase selector above the inputs.
- **Below 40 columns or 12 rows:** a minimum-size notice replaces the workspace.

A spinner and symbolic status (`● Ready`, `✓ Completed`, `! Cancelled`, `✗ Error`) show what the app is doing, and every color comes from Textual theme tokens so light and dark themes stay readable.

---

## How It Works

### Memory model

- **Cold Memory:** instructions resolved from `.meta-skills/` using a phase alias or exact filename; phases belong to the target project, not to Poseidon.
- **Hot Memory:** a new message list for every call, with no previous history.
- **Context:** the content of `--context` is injected before `--spec` into Hot Memory.
- **Goldfish Audit:** any phase resolved as `02-egm-goldfish-audit` displays its memory-isolation warning and runs without history.

### Phase aliases

| Alias | File in `.meta-skills/` |
|-------|--------------------------|
| `0`, `00`, `context` | `00-context-bootstrap.md` |
| `1a`, `spec` | `01-sdd-spec-writer.md` |
| `1b`, `goldfish` | `02-egm-goldfish-audit.md` |
| `2`, `tdd` | `03-tdd-cycle.md` |
| `3`, `odd` | `04-odd-vertical-slice.md` |
| `4`, `drift` | `05-drift-control.md` |

You can also provide the exact filename, with or without `.md`. If the phase does not match an alias, Poseidon searches for a Markdown file whose name starts with or contains the phase. If no match is found, it stops with a controlled error.

### Automatic artifacts

| Phase | Generated file |
|-------|----------------|
| `1a` | `specs/<name>.spec.md` |
| `1b` | `specs/<name>.audit.<N>.md` |
| `2` | Console only |
| `3` | `specs/<name>.observation.md` |
| `4` | `specs/<name>.drift.<N>.md` |

Writes are atomic (temp file + `os.replace`). Verdicts come only from the report frontmatter via `yaml.safe_load`; free text is ignored.

### Spec state machine

Valid transitions: `draft → audited → {approved, observed} → certified`. Illegal jumps raise `IllegalTransitionError`. Phase 2 requires `audited` or `approved` before any inference call.

---

## Development

```bash
uv pip install -e ".[dev]"
uv run pytest
uv run ruff check .
```

This repository ships a working `.meta-skills/` directory, so a fresh clone can run every phase without copying templates from Keel Nav.

---

## Changelog Highlights

- **v4.7.0 — OpenCode provisioning and authenticated Graphify:** authenticated Graphify MCP handshake, read-only `provision plan` and repo-local `provision apply` with backups, canonical skills bundled in standalone binaries, and a Goldfish title fix.
- **v4.6.0 — Auditable governance and workspace control:** versioned events, staged policy enforcement, SHA-256 evidence manifests, checks sidecars, human override provenance, security doctor, snapshots and selective rollback, Poseidon Lens, artifact integrity gates and reproducible CI.
- **v4.5.0 — Notifications and CLI checks:** opt-in desktop/webhook alerts on terminal runs, `poseidon models check`, enriched `status` and extended `doctor` coverage.
- **v4.4.0 — Real observability metrics:** one-shot OTLP run metrics, live Prometheus panels, LiteLLM tokens/cost, and a verified local Grafana stack.
- **v4.3.0 — End-to-end observability:** correlated OTLP export, automatic Grafana dashboards, and auditable YAML policy decisions.

See [CHANGELOG.md](CHANGELOG.md) for the full history, including the 3.x line.

---

## Support

- [Contributing](CONTRIBUTING.md) — development setup, the ground rules, and how to map a change onto a Keel Nav phase.
- [Security policy](SECURITY.md) — supported versions, private vulnerability reporting, and the local attack surface.
- [Issues](https://github.com/MrErov/poseidon-agent/issues) — bugs and feature requests, with a form for each.

**If Poseidon saves you a bad merge, [star the repository](https://github.com/MrErov/poseidon-agent/stargazers).** Stars help other engineers find it.

---

## License

MIT License. See [LICENSE](LICENSE).
